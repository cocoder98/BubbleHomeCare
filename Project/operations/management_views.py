import calendar
import json
from datetime import date, datetime, timezone
from functools import wraps

from django.conf import settings
from django.core.paginator import Paginator
from django.db import DatabaseError, transaction
from django.http import JsonResponse
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from bookings.models import Booking
from .analytics import DAY, SEOUL, add, bucket, sales, utc_start
from .billing import PAYABLE, billing_data
from .models import CustomerMemo, JobReport, Technician, TechnicianSettlement
from .reports import now


def error(message, status=400):
    return JsonResponse({"message": message}, status=status)


def management(view):
    @never_cache
    @csrf_protect
    @require_http_methods(["GET", "POST"])
    @wraps(view)
    def respond(request):
        if not settings.DEBUG:
            return error("관리자 인증 도입 전에는 개발 환경에서만 사용 가능합니다.", 403)
        try:
            data = json.loads(request.body) if request.method == "POST" else request.GET
            if not isinstance(data, dict):
                return error("입력 형식을 확인하세요.")
            with transaction.atomic():
                return view(data, request.method == "POST")
        except (ValueError, TypeError, KeyError, OverflowError):
            return error("입력값을 확인하세요.")
        except DatabaseError:
            return error("저장 상태를 다시 조회해 주세요.", 503)
    return respond


def identity(booking):
    value = json.dumps([booking.customer_name.strip(), booking.customer_phone])
    return salted_hmac("crm", value, algorithm="sha256").hexdigest()


def stale():
    return error("다른 변경이 있습니다. 다시 조회해 주세요.", 409)


@management
def customers(data, save):
    if save:
        booking = Booking.objects.select_for_update().filter(receipt_no=data["receipt"]).first()
        note = data["note"]
        if not booking or identity(booking) != data["id"] or not isinstance(note, str) or len(note) > 1000:
            return error("고객과 메모(최대 1,000자)를 확인하세요.")
        memo = CustomerMemo.objects.select_for_update().filter(identity=data["id"]).first()
        if not memo:
            memo = CustomerMemo(identity=data["id"])
        if memo.revision != data["revision"]:
            return stale()
        memo.note = note.strip()
        memo.revision += 1
        memo.updated_at = now()
        memo.save()
        return JsonResponse({"revision": memo.revision})

    groups = {}
    query = data.get("q", "").strip().lower()
    bookings = Booking.objects.select_related(
        "quote", "payment__recorded_by", "payment__refund__recorded_by",
    ).prefetch_related("billing_entries", "items__service").order_by("-created_at", "-pk")
    for b in bookings.iterator(chunk_size=200):
        key = identity(b)
        group = groups.setdefault(key, dict(id=key, name=b.customer_name, phone=b.customer_phone,
                                           count=0, visits=0, net=0, due=0, history=[], match=False))
        group["match"] |= (query in b.customer_name.lower() or query in b.receipt_no.lower()
                           or query.replace("-", "") in b.customer_phone)
        bill = billing_data(b, public=True)
        group["count"] += 1
        group["visits"] += int(b.status in PAYABLE)
        group["net"] += bill["net"]
        group["due"] += bill["due"]
        group["history"].append(dict(receipt=b.receipt_no, status=b.status, net=bill["net"], due=bill["due"],
                                     visit=b.confirmed_visit_at or b.preferred_visit_at,
                                     services=", ".join(i.service.name for i in b.items.all() if i.service)))
    rows = [g for g in groups.values() if g["match"]]
    returning = sum(g["visits"] >= 2 for g in rows)
    if data.get("returning") == "1":
        rows = [g for g in rows if g["visits"] >= 2]
    page = Paginator(rows, 15).get_page(data.get("page", 1))
    detail = None
    for g in page:
        visits = g.pop("history")
        if g["id"] == data.get("id"):
            memo = CustomerMemo.objects.filter(identity=g["id"]).first()
            detail = dict(**g, history=visits, note=memo.note if memo else "", revision=memo.revision if memo else 0)
    return JsonResponse(dict(rows=list(page), page=page.number, pages=page.paginator.num_pages,
                             count=len(rows), returning=returning, detail=detail))


def performance(start, technician=None):
    end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
    workers = Technician.objects.order_by("pk")
    if technician:
        workers = workers.filter(pk=technician.pk)
    rows = {t.pk: dict(id=t.pk, name=t.display_name, completed=0, partial=0, unable=0, **bucket())
            for t in workers}
    reports = JobReport.objects.filter(completed_at__gte=utc_start(start), completed_at__lt=utc_start(end + DAY))
    for worker, status in reports.values_list("technician_id", "booking__status"):
        if worker in rows and status in (*PAYABLE, "UNABLE"):
            rows[worker][status.lower()] += 1
    unassigned = bucket()
    for entry in sales(start, end)["transactions"]:
        worker = entry["workerId"]
        if worker in rows or worker is None:
            add(rows.get(worker, unassigned), entry["kind"], entry["amount"])
    return rows, unassigned


def local_time(value):
    return value.replace(tzinfo=timezone.utc).astimezone(SEOUL).isoformat(timespec="minutes") if value else None


@management
def settlements(data, save):
    start = date.fromisoformat(data["month"] + "-01")
    if not 2000 <= start.year <= 2100:
        return error("정산 월을 확인하세요.")
    records = TechnicianSettlement.objects.filter(month=start)
    if not save:
        rows, unassigned = performance(start)
        for record in records:
            rows[record.technician_id]["record"] = dict(
                revision=record.revision, net=record.net, rate=record.rate, adjustment=record.adjustment,
                reason=record.reason, amount=record.amount, confirmed=local_time(record.confirmed_at),
                paid=local_time(record.paid_at),
            )
        return JsonResponse(dict(rows=list(rows.values()), unassigned=unassigned))

    if type(data["id"]) is not int:
        return error("기사를 선택하세요.")
    worker = Technician.objects.select_for_update().filter(pk=data["id"]).first()
    if not worker:
        return error("기사를 찾을 수 없습니다.", 404)
    record = records.select_for_update().filter(technician=worker).first()
    if not record:
        record = TechnicianSettlement(technician=worker, month=start)
    if record.revision != data["revision"]:
        return stale()
    action = data["action"]
    net = performance(start, worker)[0][worker.pk]["net"]
    if data["net"] != net:
        return stale()
    if action in ("draft", "confirm") and not record.confirmed_at:
        rate, adjustment, reason = data["rate"], data["adjustment"], data["reason"]
        if type(rate) is not int or not 0 <= rate <= 100:
            return error("수당률은 0~100 사이 정수로 입력하세요.")
        if type(adjustment) is not int or abs(adjustment) > 100000000:
            return error("조정액은 ±1억 원 이내의 정수로 입력하세요.")
        if not isinstance(reason, str) or len(reason) > 300 or (adjustment and not reason.strip()):
            return error("조정 사유를 300자 이내로 입력하세요.")
        record.net, record.rate, record.adjustment, record.reason = net, rate, adjustment, reason.strip()
        record.amount = net * rate // 100 + adjustment
        if action == "confirm":
            if record.amount < 0:
                return error("음수 정산액은 조정 후 확정하세요.")
            record.confirmed_at = now()
    elif action == "pay" and record.confirmed_at and not record.paid_at:
        if record.net != net:
            return error("확정 이후 순매출 변동이 있어 지급 기록을 보류합니다.", 409)
        record.paid_at = now()
    else:
        return error("정산 상태를 확인하세요.", 409)
    record.revision += 1
    record.save()
    return JsonResponse(dict(amount=record.amount, revision=record.revision))
