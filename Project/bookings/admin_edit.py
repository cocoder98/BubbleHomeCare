import json
from datetime import datetime, timezone
from hashlib import sha256

from django.conf import settings
from django.db import DatabaseError, transaction

from .models import Booking, BookingItemPhoto, Service
from .photos import clean_up_photos
from .services import (
    MAX_BOOKING_TARGETS, BookingError, attach_item_photos, booking_photos, normalize_booking, save_visit_coordinates,
)


def booking_detail(booking):
    detail = {
        "receiptNo": booking.receipt_no,
        "status": booking.status,
        "customerName": booking.customer_name,
        "customerPhone": booking.customer_phone,
        "visitAddress": booking.visit_address,
        "visitAddressDetail": booking.visit_address_detail,
        "customerNote": booking.customer_note,
        "preferredVisitAt": booking.preferred_visit_at.isoformat(timespec="minutes"),
        "confirmedVisitAt": booking.confirmed_visit_at.isoformat(timespec="minutes") if booking.confirmed_visit_at else None,
        "items": [{
            "recordId": str(item.pk),
            "serviceCode": item.service.code if item.service else None,
            "serviceName": item.service.name if item.service else None,
            "label": item.label,
            "model": item.model_name,
            "photoIds": sorted(str(photo.pk) for photo in item.bookingitemphoto_set.all()),
        } for item in booking.items.select_related("service").prefetch_related("bookingitemphoto_set").order_by("pk")],
    }
    version_data = [detail, booking.preferred_visit_at.isoformat()]
    detail["version"] = sha256(json.dumps(version_data, sort_keys=True).encode()).hexdigest()
    return detail


def update_booking(receipt_no, payload, files, *, validate_address, check_booking=None):
    updated = normalize_booking(payload)
    if len(updated["items"]) > MAX_BOOKING_TARGETS or any("quantity" in item for item in updated["items"]):
        raise BookingError("작업 대상을 한 대씩 최대 100대까지 입력해 주세요.")
    photos = booking_photos(files, updated)
    created_files = []
    removed_files = []
    try:
        with transaction.atomic():
            booking = Booking.objects.select_for_update().filter(receipt_no=receipt_no).first()
            if check_booking:
                check_booking(booking, payload)
            if booking is None:
                raise BookingError("예약을 찾을 수 없습니다.", 404)
            if hasattr(booking, "quote"):
                raise BookingError("견적 확정 후에는 예약 품목을 변경할 수 없습니다.", 409)
            if hasattr(booking, "job_report"):
                raise BookingError("작업을 시작한 예약은 수정할 수 없습니다.", 409)
            if payload.get("version") != booking_detail(booking)["version"]:
                raise BookingError("예약이 변경되었습니다. 창을 닫고 최신 정보를 다시 열어 주세요.", 409)
            if booking.visit_address != updated["visitAddress"]:
                validate_address(payload)

            existing = {str(item.pk): item for item in booking.items.all()}
            codes = {item["serviceCode"] for item in updated["items"] if item["serviceCode"]}
            services = {service.code: service for service in Service.objects.filter(code__in=codes)}
            now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
            for index, (source, target) in enumerate(zip(payload["items"], updated["items"])):
                record_id = source.get("recordId")
                if record_id is not None and (not isinstance(record_id, str) or record_id not in existing):
                    raise BookingError("작업 대상 정보가 변경되었습니다. 예약을 다시 열어 주세요.", 409)
                item = existing.pop(record_id) if record_id is not None else None
                code = target["serviceCode"]
                service = services.get(code)
                if code and (service is None or not service.is_active and (item is None or item.service_id != service.pk)):
                    raise BookingError("신청할 수 없는 서비스입니다.")
                values = {"service": service, "label": target["label"], "model_name": target["modelName"]}
                if item is None:
                    item = booking.items.create(**values)
                else:
                    for field, value in values.items():
                        setattr(item, field, value)
                    item.save(update_fields=values)
                if source.get("removePhotos") is True:
                    remove_item_photos(item, removed_files)
                additions = photos.get(str(index), [])
                if additions and item.bookingitemphoto_set.count() + len(additions) > settings.BOOKING_PHOTO_MAX_COUNT:
                    raise BookingError("품목별 사진 개수 제한을 초과했습니다.")
                attach_item_photos(item, additions, created_files, now)

            for item in existing.values():
                remove_item_photos(item, removed_files)
                item.delete()
            booking.customer_name = updated["customerName"]
            booking.customer_phone = updated["customerPhone"]
            if booking.visit_address != updated["visitAddress"]:
                location = getattr(booking, "visit_location", None)
                if location:
                    location.delete()
            booking.visit_address = updated["visitAddress"]
            if "visitAddressDetail" in payload:
                booking.visit_address_detail = updated.get("visitAddressDetail", "")
            booking.preferred_visit_at = datetime.fromisoformat(updated["preferredVisitAt"])
            booking.customer_note = updated["customerNote"]
            booking.save(update_fields=["customer_name", "customer_phone", "visit_address", "visit_address_detail", "preferred_visit_at", "customer_note"])
            save_visit_coordinates(booking, payload)
            result = booking_detail(booking)
            transaction.on_commit(lambda: clean_up_photos(removed_files), robust=True)
            return result
    except BookingError:
        clean_up_photos(created_files)
        raise
    except DatabaseError:
        if created_files:
            reconcile_created_photos(created_files)
        raise


def remove_item_photos(item, removed_files):
    photos = item.bookingitemphoto_set.all()
    removed_files.extend(settings.BOOKING_PHOTO_DIR / key for key in photos.values_list("storage_key", flat=True))
    photos.delete()


def reconcile_created_photos(paths):
    try:
        saved = set(BookingItemPhoto.objects.filter(storage_key__in=[path.name for path in paths])
                    .values_list("storage_key", flat=True))
    except DatabaseError:
        return
    clean_up_photos(path for path in paths if path.name not in saved)
