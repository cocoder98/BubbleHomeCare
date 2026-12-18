from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings
from django.utils.crypto import salted_hmac
from django.core.paginator import Paginator
from django.db import transaction
from django.http import FileResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from bookings.photos import InvalidPhoto, clean_up_photos, save_photo, validate_photos
from bookings.services import BookingError
from .models import ChecklistItem, JobChecklistEntry, JobPhoto, JobReport, JobTarget

STAGES = ("BEFORE", "AFTER")
OUTCOMES = ("DONE", "PARTIAL", "UNABLE")


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def start_report(booking, technician):
    report, created = JobReport.objects.get_or_create(
        booking=booking, defaults={"technician_id": technician, "started_at": now()},
    )
    if created:
        started = booking.bookingstatushistory_set.filter(new_status="IN_PROGRESS").order_by("-pk").first()
        if started:
            report.started_at = started.changed_at
            report.save(update_fields=["started_at"])
        checks = list(ChecklistItem.objects.filter(is_active=True).values("code", "label"))
        targets = []
        for item in booking.items.select_related("service").order_by("pk"):
            checklist = [dict(check, checked=False) for check in checks]
            code = item.service.code if item.service else ""
            if code.startswith("AC_"):
                checklist.append(dict(code="ac_drain", label="냉방 및 배수 상태 확인", checked=False))
            elif code == "WASHING_MACHINE":
                checklist.append(dict(code="washer_drain", label="급수·배수 및 탈수 확인", checked=False))
            targets.append(JobTarget(report=report, booking_item=item, checklist=checklist))
        JobTarget.objects.bulk_create(targets)
    return report


def report_data(report):
    targets = []
    for target in report.targets.select_related("booking_item__service").prefetch_related("photos").order_by("pk"):
        item = target.booking_item
        title = " · ".join(filter(None, [item.service.name if item.service else None, item.label, item.model_name]))
        targets.append({
            "id": target.pk, "title": title or "서비스 미지정", "checks": target.checklist,
            "outcome": target.outcome, "notes": target.notes,
            "photos": [{"id": p.pk, "stage": p.stage, "public": p.is_public} for p in target.photos.all()],
        })
    return {
        "receipt": report.booking.receipt_no, "customer": report.booking.customer_name,
        "technician": report.technician.display_name, "revision": report.revision,
        "started": report.started_at.isoformat(timespec="seconds") + "Z",
        "completed": report.completed_at.isoformat(timespec="seconds") + "Z" if report.completed_at else None,
        "outcome": report.outcome, "notes": report.notes, "publicNotes": report.public_notes, "targets": targets,
    }


def notes(fields, name):
    value = fields[name].strip()
    if len(value) > 4000:
        raise BookingError("작업 내용은 4,000자 이내로 작성해 주세요.")
    return value


def check_revision(report, fields):
    if report.completed_at or int(fields["revision"]) != report.revision:
        raise BookingError("보고서가 변경됐습니다. 다시 조회해 주세요.", 409)


def save_draft(report, request, created_files):
    fields = request.POST
    check_revision(report, fields)
    report.notes = notes(fields, "notes")
    if "publicNotes" in fields:
        report.public_notes = notes(fields, "publicNotes")
    removed = []
    targets = list(report.targets.order_by("pk"))
    allowed = {f"{stage}.{t.pk}" for t in targets for stage in STAGES}
    if set(request.FILES) - allowed:
        raise BookingError("사진의 작업 대상을 확인해 주세요.")
    for target in targets:
        key = target.pk
        target.notes = notes(fields, f"notes.{key}")
        target.outcome = fields[f"outcome.{key}"]
        if target.outcome not in ("", *OUTCOMES):
            raise BookingError("작업 결과를 확인해 주세요.")
        checked = set(fields.getlist(f"checks.{key}"))
        if checked - {entry["code"] for entry in target.checklist}:
            raise BookingError("체크 항목을 확인해 주세요.")
        for entry in target.checklist:
            entry["checked"] = entry["code"] in checked
        target.save(update_fields=["outcome", "notes", "checklist"])
        remove_ids = set(fields.getlist(f"remove.{key}"))
        for photo in target.photos.all():
            if str(photo.pk) in remove_ids:
                removed.append(settings.BOOKING_PHOTO_DIR / photo.storage_key)
                photo.delete()
            elif "publicNotes" in fields:
                publish = str(photo.pk) in fields.getlist(f"publish.{key}")
                if publish != photo.is_public:
                    photo.is_public = publish
                    photo.save(update_fields=["is_public"])
        for stage in STAGES:
            existing = set(target.photos.filter(stage=stage).values_list("digest", flat=True))
            try:
                uploads = validate_photos(request.FILES.getlist(f"{stage}.{key}"))
            except InvalidPhoto as error:
                raise BookingError(str(error))
            for upload in uploads:
                if upload.digest in existing:
                    continue
                if len(existing) >= settings.BOOKING_PHOTO_MAX_COUNT:
                    raise BookingError("제품별 작업 전·후 사진 수 제한을 확인해 주세요.")
                storage_key = save_photo(upload, created_files)
                JobPhoto.objects.create(
                    report=report, target=target, stage=stage, digest=upload.digest, storage_key=storage_key,
                    is_public=fields.get(f"publishNew.{stage}.{key}") == "on",
                    content_type=upload.content_type, file_size_bytes=len(upload.content), created_at=now(),
                )
                existing.add(upload.digest)
    report.revision += 1
    report.save(update_fields=["notes", "public_notes", "revision"])
    transaction.on_commit(lambda: clean_up_photos(removed), robust=True)


def finish_report(report, fields):
    check_revision(report, fields)
    targets = list(report.targets.prefetch_related("photos"))
    if not targets or not report.notes.strip():
        raise BookingError("작업 대상과 보고서 내용을 입력하고 저장해 주세요.", 409)
    common = None
    outcomes = set()
    for index, target in enumerate(targets, 1):
        prefix = f"제품 {index} · "
        outcomes.add(target.outcome)
        if target.outcome not in OUTCOMES:
            raise BookingError(prefix + "작업 결과를 선택해 주세요.", 409)
        checked = {entry["code"] for entry in target.checklist if entry["checked"]}
        common = checked if common is None else common & checked
        if target.outcome == "DONE":
            if not checked or len(checked) != len(target.checklist):
                raise BookingError(prefix + "필수 체크리스트를 완료해 주세요.", 409)
        elif not target.notes.strip():
            raise BookingError(prefix + "부분 완료 또는 작업 불가 사유를 작성해 주세요.", 409)
        stages = {photo.stage for photo in target.photos.all()}
        if "BEFORE" not in stages or (target.outcome != "UNABLE" and "AFTER" not in stages):
            raise BookingError(prefix + "작업 전 사진과 작업한 제품의 작업 후 사진이 필요합니다.", 409)
    report.outcome = next(iter(outcomes)) if len(outcomes) == 1 else "PARTIAL"
    report.completed_at = now()
    report.revision += 1
    report.save(update_fields=["outcome", "completed_at", "revision"])
    for item in ChecklistItem.objects.filter(code__in=common):
        JobChecklistEntry.objects.get_or_create(report=report, item=item, defaults={"checked_at": report.completed_at})
    return {"DONE": "COMPLETED", "PARTIAL": "PARTIAL", "UNABLE": "UNABLE"}[report.outcome]


def photo_response(receipt, photo_id):
    photo = JobPhoto.objects.filter(report__booking__receipt_no=receipt, pk=photo_id).first()
    if photo and Path(photo.storage_key).name == photo.storage_key:
        try:
            return FileResponse((settings.BOOKING_PHOTO_DIR / photo.storage_key).open("rb"),
                                content_type=photo.content_type)
        except OSError:
            pass
    return JsonResponse({"message": "작업 사진을 열 수 없습니다."}, status=404)


@never_cache
@require_safe
def admin_reports(request):
    if not settings.DEBUG:
        return JsonResponse({"message": "개발 환경에서만 사용할 수 있습니다."}, status=403)
    reports = JobReport.objects.select_related("booking", "technician").order_by("-started_at", "-pk")
    page = Paginator(reports, 10).get_page(request.GET.get("page"))
    return JsonResponse({"reports": [report_data(r) for r in page], "page": page.number,
                         "pages": page.paginator.num_pages})


@never_cache
@require_safe
def admin_photo(request, receipt_no, photo_id):
    if not settings.DEBUG or not 0 < photo_id < 2**63:
        return JsonResponse({"message": "작업 사진을 열 수 없습니다."}, status=404)
    return photo_response(receipt_no, photo_id)


def public_photo_key(photo):
    return salted_hmac("customer-job-photo", photo.storage_key, algorithm="sha256").hexdigest()


def customer_result(booking):
    report = getattr(booking, "job_report", None)
    if not report or not report.completed_at:
        return None
    return {
        "completed": report.completed_at.isoformat(timespec="seconds") + "Z",
        "notes": report.public_notes,
        "targets": [{
            "outcome": target.outcome,
            "photos": [{"stage": p.stage, "key": public_photo_key(p)}
                       for p in target.photos.all() if p.is_public],
        } for target in report.targets.prefetch_related("photos").order_by("booking_item_id")],
    }


def customer_photo(booking, key):
    photos = JobPhoto.objects.filter(report__booking=booking, report__completed_at__isnull=False,
                                     target__isnull=False, is_public=True)
    for photo in photos:
        if public_photo_key(photo) == key:
            return photo_response(booking.receipt_no, photo.pk)
    raise BookingError("공개된 작업 사진을 찾을 수 없습니다.", 404)
