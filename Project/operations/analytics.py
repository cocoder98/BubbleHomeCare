from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from functools import wraps
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import DatabaseError
from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from bookings.models import Booking
from .billing import PAYABLE, history, outstanding
from .models import BillingEntry, Payment, PaymentRefund

SEOUL = ZoneInfo("Asia/Seoul")
DAY = timedelta(days=1)


def admin_stats(view):
    @never_cache
    @require_safe
    @wraps(view)
    def respond(request):
        if not settings.DEBUG:
            return JsonResponse({"message": "관리자 통계는 개발 환경에서만 사용할 수 있습니다."}, status=403)
        try:
            result = view(request, datetime.now(SEOUL).date())
            return JsonResponse(result, status=400 if "error" in result else 200)
        except DatabaseError:
            return JsonResponse({"message": "통계를 불러오지 못했습니다. 다시 조회해 주세요."}, status=503)
    return respond


def utc_start(day):
    # Visit timestamps are Seoul wall time. Ledger and creation timestamps are naive UTC.
    return datetime.combine(day, time.min, SEOUL).astimezone(timezone.utc).replace(tzinfo=None)


def bucket():
    return {"paid": 0, "refunded": 0, "net": 0, "payments": 0, "refunds": 0}


def add(group, kind, value):
    if kind == "PAY":
        group["paid"] += value
        group["payments"] += 1
        group["net"] += value
    else:
        group["refunded"] += value
        group["refunds"] += 1
        group["net"] -= value


def service_weights(booking, rows):
    names = [item.service.name if item.service else "서비스 미지정"
             for item in sorted(booking.items.all(), key=lambda i: i.pk)]
    if len(set(names)) == 1:
        return {names[0]: 1}
    products = next((r["details"]["products"] for r in reversed(rows) if r["kind"] == "QUOTE"), [])
    if not names or len(products) != len(names):
        return {"품목별 금액 미확인": 1}
    weights = defaultdict(int)
    for name, product in zip(names, products):
        weights[name] += product["price"]
    return weights if sum(weights.values()) else {"품목별 금액 미확인": 1}


def allocate(amount, weights):
    # Distribute whole won by largest remainder, breaking ties in booking item order.
    total = sum(weights.values())
    parts = {name: divmod(amount * weight, total) for name, weight in weights.items()}
    remainder = amount - sum(value for value, _ in parts.values())
    for index, name in enumerate(sorted(parts, key=lambda name: -parts[name][1])):
        yield name, parts[name][0] + int(index < remainder)


def ledger_bookings(start, end):
    entries = BillingEntry.objects.filter(kind__in=("PAY", "REFUND"), created_at__gte=start, created_at__lt=end)
    payments = Payment.objects.filter(paid_at__gte=start, paid_at__lt=end)
    refunds = PaymentRefund.objects.filter(refunded_at__gte=start, refunded_at__lt=end)
    return Booking.objects.filter(
        Q(pk__in=entries.values("booking_id")) | Q(pk__in=payments.values("booking_id")) |
        Q(pk__in=refunds.values("payment__booking_id"))
    ).select_related("payment__recorded_by", "payment__refund__recorded_by", "job_report__technician").prefetch_related(
        "billing_entries", "items__service",
    )


def sales(start, end, period="day", detailed=True):
    periods = {}
    cursor = start
    while cursor <= end:
        key = cursor.isoformat()[:7 if period == "month" else 10]
        periods.setdefault(key, bucket())
        cursor += DAY
    methods, services, workers = (defaultdict(bucket) for _ in range(3))
    total = bucket()
    transactions = []
    for booking in ledger_bookings(utc_start(start), utc_start(end + DAY)).iterator(chunk_size=250):
        rows = history(booking)
        weights = service_weights(booking, rows) if detailed else None
        report = getattr(booking, "job_report", None)
        worker = f"{report.technician.display_name} · #{report.technician_id}" if report else "보고서 미등록"
        for row in rows:
            kind, value = row["kind"], row["amount"]
            if kind == "QUOTE":
                continue
            local = datetime.fromisoformat(row["at"]).astimezone(SEOUL)
            if not start <= local.date() <= end:
                continue
            add(total, kind, value)
            add(periods[local.date().isoformat()[:7 if period == "month" else 10]], kind, value)
            if not detailed:
                continue
            add(methods[row["method"]], kind, value)
            add(workers[worker], kind, value)
            for name, share in allocate(value, weights):
                if share:
                    add(services[name], kind, share)
            transactions.append({
                "at": local.isoformat(timespec="seconds"), "receipt": booking.receipt_no,
                "workerId": report.technician_id if report else None,
                "customer": booking.customer_name, "kind": kind, "method": row["method"], "amount": value,
            })
    transactions.sort(key=lambda r: r["at"], reverse=True)
    return {"total": total, "periods": periods, "methods": methods, "services": services,
            "workers": workers, "transactions": transactions}


@admin_stats
def revenue(request, today):
    try:
        start = date.fromisoformat(request.GET.get("start", today.replace(day=1).isoformat()))
        end = date.fromisoformat(request.GET.get("end", today.isoformat()))
        period = request.GET.get("period", "day")
        page = int(request.GET.get("page", 1))
        if not (1000 <= start.year and end.year < 9999 and 0 <= (end - start).days < 366
                and period in ("day", "month") and page > 0):
            raise ValueError
    except ValueError:
        return {"error": "조회 기간은 시작일부터 최대 366일까지 선택해 주세요."}
    data = sales(start, end, period)
    rows = data["transactions"]
    pages = max(1, (len(rows) + 19) // 20)
    page = min(page, pages)
    data.update(start=start, end=end, period=period, page=page, pages=pages,
                transactions=rows[(page - 1) * 20:page * 20])
    return data


def open_balances():
    bookings = Booking.objects.filter(status__in=PAYABLE).annotate(
        collected=Sum("billing_entries__amount", filter=Q(billing_entries__kind="PAY")),
    ).values("receipt_no", "customer_name", "status", "quote__amount", "payment__amount", "collected")
    due, pending = [], []
    for row in bookings.iterator():
        if row["quote__amount"] is None:
            pending.append({"receipt": row["receipt_no"], "customer": row["customer_name"]})
            continue
        paid = (row["payment__amount"] or 0) + (row["collected"] or 0)
        balance = outstanding(row["status"], row["quote__amount"], paid)
        if balance:
            due.append({"receipt": row["receipt_no"], "customer": row["customer_name"], "amount": balance})
    due.sort(key=lambda row: -row["amount"])
    return {"count": len(due), "amount": sum(row["amount"] for row in due), "top": due[:5],
            "unquoted": len(pending), "pending": pending[:5]}


def reservation(row):
    assignment = getattr(row, "assignment", None)
    team = assignment.route.team if assignment else None
    return {"receipt": row.receipt_no, "customer": row.customer_name, "status": row.status,
            "visit": (row.confirmed_visit_at or row.preferred_visit_at).isoformat(timespec="minutes"),
            "team": team.name if team else "", "sequence": assignment.stop_number if assignment else None}


@admin_stats
def dashboard(request, today):
    counts = dict(Booking.objects.values_list("status").annotate(n=Count("pk")))
    source = Booking.objects.select_related("assignment__route__team")
    visits = source.filter(confirmed_visit_at__date=today).exclude(status="CANCELLED").order_by("confirmed_visit_at", "pk")
    recent = source.order_by("-created_at", "-pk")[:6]
    waiting = source.filter(status="RECEIVED").order_by("created_at", "pk")[:5]
    week = sales(today - 6 * DAY, today, detailed=False)
    return {"today": today, "counts": counts, "balances": open_balances(),
            "visits": [reservation(b) for b in visits], "recent": [reservation(b) for b in recent],
            "waiting": [reservation(b) for b in waiting],
            "week": week["periods"], "sales": week["periods"][today.isoformat()]}
