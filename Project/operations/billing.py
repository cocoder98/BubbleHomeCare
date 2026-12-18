import json
import re
from hashlib import sha256

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import DatabaseError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods

from bookings.models import Booking
from bookings.services import BookingError
from .chat_pricing import find_variant, variant_context
from .models import BillingEntry, Quote
from .reports import now

METHODS = ("CASH", "CARD", "TRANSFER")
PAYABLE = ("COMPLETED", "PARTIAL")
MAX_AMOUNT = 2147483647


def digest(value):
    return sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def amount(value, minimum=0):
    if type(value) is not int or not minimum <= value <= MAX_AMOUNT:
        raise BookingError("금액을 원 단위 정수로 확인해 주세요.")
    return value


def reason(data, key, required):
    text = data.get(key, "")
    if not isinstance(text, str) or len(text) > 300 or (required and not text.strip()):
        raise BookingError("추가 요금·할인 또는 환불 사유를 300자 이내로 입력해 주세요.")
    return text.strip()


def product_prices(booking):
    items = sorted(booking.items.all(), key=lambda item: item.pk)
    lines = []
    for item in items:
        service = item.service
        guide = getattr(service, "chatserviceguide", None)
        price = service.base_price if service else None
        variants = guide.price_variants if guide else []
        description = " ".join(filter(None, [item.label, item.model_name]))
        selected = find_variant(variant_context(description), variants)
        variant = next((v for v in variants if v["label"] == selected), None)
        hint = "기본가" if price is not None else "금액 입력 필요"
        if variant:
            price = variant["minimum"]
            upper = variant["maximum"]
            hint = variant["label"]
            if upper != price:
                hint += f" · {price:,}원부터" if upper is None else f" · {price:,}~{upper:,}원"
        elif price is None and guide and guide.starting_price:
            price = guide.starting_price
            hint = "시작가"
        title = " · ".join(filter(None, [service.name if service else "서비스 미지정", description]))
        lines.append({"title": title, "price": price, "hint": hint})
    return lines


def history(booking):
    rows = []
    # Read original one-payment bookings without rewriting their audit records.
    legacy = getattr(booking, "payment", None)
    if legacy:
        rows.append({"id": "legacy", "kind": "PAY", "amount": legacy.amount, "method": legacy.method,
                     "at": legacy.paid_at.isoformat() + "Z", "actor": legacy.recorded_by.username, "details": {}})
        refund = getattr(legacy, "refund", None)
        if refund:
            rows.append({"kind": "REFUND", "amount": legacy.amount, "method": legacy.method,
                         "at": refund.refunded_at.isoformat() + "Z", "actor": refund.recorded_by.username,
                         "details": {"payment": "legacy", "reason": refund.reason}})
    for entry in sorted(booking.billing_entries.all(), key=lambda e: e.pk):
        rows.append({"id": str(entry.pk), "kind": entry.kind, "amount": entry.amount, "method": entry.method,
                     "at": entry.created_at.isoformat() + "Z", "actor": entry.actor_label, "details": entry.details})
    return rows


def outstanding(status, total, paid):
    # A refund reverses a sale without creating new debt.
    return max(0, (total or 0) - paid) if status in PAYABLE else 0


def billing_data(booking, public=False):
    rows = history(booking)
    quote = getattr(booking, "quote", None)
    latest = next((row for row in reversed(rows) if row["kind"] == "QUOTE"), None)
    total = quote.amount if quote else None
    payments = {r["id"]: r for r in rows if r["kind"] == "PAY"}
    paid = sum(r["amount"] for r in payments.values())
    refunds = 0
    for payment in payments.values():
        payment["refundable"] = payment["amount"]
    for row in rows:
        if row["kind"] == "REFUND":
            refunds += row["amount"]
            payments[row["details"]["payment"]]["refundable"] -= row["amount"]
    due = outstanding(booking.status, total, paid)
    if refunds:
        state = "전액 환불" if paid == refunds else "부분 환불"
    elif paid:
        state = "부분 결제" if total and paid < total else "결제 완료"
    elif booking.status in ("CANCELLED", "UNABLE"):
        state = "결제 대상 아님"
    else:
        state = "미결제" if total else "견적 미확정"
    quote_data = latest["details"] if latest else {}
    result = {"total": total, "paid": paid, "refunded": refunds, "net": paid - refunds,
              "due": due, "state": state, "quote": quote_data}
    if public:
        result["quote"] = {name: quote_data[name] for name in (
            "products", "extra", "extraReason", "discount", "discountReason",
        ) if name in quote_data}
        return result
    lines = product_prices(booking)
    return {
        **result, "lines": lines, "history": rows, "receipt": booking.receipt_no,
        "customer": booking.customer_name, "status": booking.status,
        "canQuote": not paid and booking.status not in ("RECEIVED", "CANCELLED", "UNABLE") and bool(lines),
        "version": digest([booking.status, rows, total, lines]),
    }


def quote_details(data, lines):
    prices = data.get("prices")
    if not isinstance(prices, list) or len(prices) != len(lines):
        raise BookingError("견적 품목을 다시 확인해 주세요.")
    products = [{"title": line["title"], "price": amount(price)} for line, price in zip(lines, prices)]
    extra = amount(data.get("extra", 0))
    discount = amount(data.get("discount", 0))
    total = amount(sum(item["price"] for item in products) + extra - discount, 1)
    return total, {"products": products, "extra": extra, "discount": discount,
                   "extraReason": reason(data, "extraReason", extra), "discountReason": reason(data, "discountReason", discount)}


def record_entry(booking, payload, technician=None):
    # Caller holds the booking lock for the full read/check/write sequence.
    if not isinstance(payload, dict) or payload.get("receipt", booking.receipt_no) != booking.receipt_no:
        raise BookingError("결제 요청을 확인해 주세요.")
    key, kind = payload.get("key"), payload.get("kind")
    if not isinstance(key, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,64}", key):
        raise BookingError("요청 키를 확인해 주세요.")
    if technician and kind == "REFUND":
        raise BookingError("환불은 관리자만 기록할 수 있습니다.", 403)
    fingerprint = digest([payload, technician.pk if technician else "admin"])
    previous = booking.billing_entries.filter(request_key=key).first()
    current = billing_data(booking)
    if previous:
        if previous.fingerprint != fingerprint:
            raise BookingError("같은 요청 키로 다른 거래를 기록할 수 없습니다.", 409)
        return current
    if current["version"] != payload.get("version"):
        raise BookingError("견적 또는 결제 내역이 변경됐습니다. 새로고침해 주세요.", 409)
    method = ""
    details = {}
    if kind == "QUOTE":
        if not current["canQuote"]:
            raise BookingError("지금은 견적을 변경할 수 없습니다.", 409)
        value, details = quote_details(payload, current["lines"])
        if current["total"] is not None:
            details["previousTotal"] = current["total"]
    elif kind == "PAY":
        value = amount(payload.get("amount"), 1)
        method = payload.get("method")
        if method not in METHODS or value > current["due"]:
            raise BookingError("작업 종료 후 미수금 범위에서 결제 수단과 금액을 확인해 주세요.", 409)
    elif kind == "REFUND":
        value = amount(payload.get("amount"), 1)
        payment = next((r for r in current["history"] if r["kind"] == "PAY" and r["id"] == payload.get("payment")), None)
        if not payment or value > payment["refundable"]:
            raise BookingError("선택한 결제의 환불 가능 금액을 확인해 주세요.", 409)
        method = payment["method"]
        details = {"payment": payment["id"], "reason": reason(payload, "reason", True)}
    else:
        raise BookingError("거래 종류를 확인해 주세요.")
    actor = technician.account if technician else get_user_model().objects.get_or_create(
        username="bhc-local-billing", defaults={"is_active": False, "password": "!"},
    )[0]
    timestamp = now()
    if kind == "QUOTE":
        quote, _ = Quote.objects.update_or_create(
            booking=booking, defaults={"amount": value, "confirmed_by": actor, "confirmed_at": timestamp},
        )
        booking.quote = quote
    BillingEntry.objects.create(
        booking=booking, kind=kind, amount=value, method=method, details=details, actor=actor,
        actor_label=technician.display_name if technician else "관리자", created_at=timestamp,
        request_key=key, fingerprint=fingerprint,
    )
    return billing_data(booking)


@never_cache
@require_http_methods(["GET", "POST"])
@csrf_protect
def admin_billing(request):
    if not settings.DEBUG:
        return JsonResponse({"message": "개발 환경에서만 사용할 수 있습니다."}, status=403)
    try:
        if request.method == "GET":
            term = request.GET.get("q", "").strip()[:100]
            bookings = Booking.objects.exclude(status="RECEIVED").select_related(
                "quote", "payment__recorded_by", "payment__refund__recorded_by",
            ).prefetch_related("items__service__chatserviceguide", "billing_entries").order_by("-created_at", "-pk")
            if term:
                bookings = bookings.filter(Q(receipt_no__icontains=term) | Q(customer_name__icontains=term))
            page = Paginator(bookings, 15).get_page(request.GET.get("page"))
            return JsonResponse({"bookings": [billing_data(b) for b in page], "page": page.number,
                                 "pages": page.paginator.num_pages})
        payload = json.loads(request.body)
        if not isinstance(payload, dict) or not isinstance(payload.get("receipt"), str):
            raise ValueError
        with transaction.atomic():
            booking = Booking.objects.select_for_update().get(receipt_no=payload["receipt"])
            return JsonResponse(record_entry(booking, payload))
    except BookingError as error:
        return JsonResponse({"message": str(error)}, status=error.status)
    except (ValueError, Booking.DoesNotExist):
        return JsonResponse({"message": "예약과 입력값을 확인해 주세요."}, status=400)
    except DatabaseError:
        return JsonResponse({"message": "거래 내역을 다시 확인해 주세요."}, status=503)
