from datetime import datetime, timezone

from django.db import transaction

from .admin_edit import booking_detail
from .models import Booking, BookingStatusHistory
from .services import BookingError, normalize_phone


def identity(payload):
    name = payload.get("customerName")
    phone = normalize_phone(payload.get("customerPhone"))
    if not isinstance(name, str) or not name.strip() or len(name) > 100 or not (
        phone.isascii() and phone.isdigit() and 9 <= len(phone) <= 15
    ):
        raise BookingError("일치하는 예약이 없습니다.", 404)
    return name.strip(), phone


def customer_detail(detail):
    # Expose positions within this version, never database or storage keys.
    for index, item in enumerate(detail["items"]):
        item["recordId"] = str(index)
        item["photoCount"] = len(item.pop("photoIds"))
    detail.pop("customerPhone")
    return detail


def customer_bookings(payload):
    name, phone = identity(payload)
    bookings = Booking.objects.filter(customer_name=name, customer_phone=phone).order_by("-created_at", "-pk")
    # MySQL collations can match names that are not identical.
    from operations.billing import billing_data
    from operations.reports import customer_result

    results = [{**customer_detail(booking_detail(row)), "billing": billing_data(row, public=True),
                "result": customer_result(row)} for row in bookings
               if (row.customer_name, row.customer_phone) == (name, phone)]
    if not results:
        raise BookingError("일치하는 예약이 없습니다.", 404)
    return {"bookings": results}


def check_owner(booking, payload):
    if not booking or (booking.customer_name, booking.customer_phone) != identity(payload):
        raise BookingError("일치하는 예약이 없습니다.", 404)


def require_received(booking):
    if booking.status != "RECEIVED" or booking.confirmed_visit_at is not None:
        raise BookingError("접수 상태에서만 변경할 수 있습니다. 다시 조회해 주세요.", 409)


def check_customer_edit(booking, payload):
    check_owner(booking, payload)
    require_received(booking)
    ids = {str(i): str(pk) for i, pk in enumerate(booking.items.order_by("pk").values_list("pk", flat=True))}
    for item in payload["items"]:
        position = item.get("recordId")
        if position is not None:
            if not isinstance(position, str) or position not in ids:
                raise BookingError("작업 대상을 다시 확인해 주세요.", 409)
            item["recordId"] = ids[position]


@transaction.atomic
def change_received_status(receipt_no, payload, *, confirm=False):
    booking = Booking.objects.select_for_update().filter(receipt_no=receipt_no).first()
    if confirm:
        if not booking:
            raise BookingError("예약을 찾을 수 없습니다.", 404)
        try:
            visit = datetime.strptime(payload["confirmedVisitAt"], "%Y-%m-%dT%H:%M")
            if visit.year < 1000:
                raise ValueError
        except (KeyError, ValueError, TypeError):
            raise BookingError("확정 일정을 확인해 주세요.")
        status = "CONFIRMED"
    else:
        check_owner(booking, payload)
        visit = None
        status = "CANCELLED"
    detail = booking_detail(booking)
    if booking.status == status and booking.confirmed_visit_at == visit:
        return detail
    require_received(booking)
    if payload.get("version") != detail["version"]:
        raise BookingError("예약이 변경되었습니다. 다시 조회해 주세요.", 409)
    BookingStatusHistory.objects.create(
        booking=booking, previous_status=booking.status, new_status=status,
        changed_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    booking.status = status
    booking.confirmed_visit_at = visit
    booking.save(update_fields=["status", "confirmed_visit_at"])
    return booking_detail(booking)
