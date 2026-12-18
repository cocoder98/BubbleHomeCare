import json
import logging
import re
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from django.db import DatabaseError, IntegrityError, connection, transaction

from .models import Booking, BookingItem, BookingItemPhoto, BookingStatusHistory, Service
from .photos import InvalidPhoto, clean_up_photos, save_photo, validate_photos

logger = logging.getLogger(__name__)
MAX_BOOKING_TARGETS = 100


class BookingError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def required_text(value, limit, label):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise BookingError(f"{label}을 확인해 주세요.")
    return value.strip()


def normalize_phone(value):
    if not isinstance(value, str):
        return ""
    return re.sub(r"[\s-]", "", value)


def normalize_booking(payload):
    if not isinstance(payload, dict):
        raise BookingError("예약 신청 내용을 확인해 주세요.")
    name = required_text(payload.get("customerName"), 100, "고객명")
    address = required_text(payload.get("visitAddress"), 300, "작업 주소")
    address_detail = payload.get("visitAddressDetail", "")
    if not isinstance(address_detail, str) or len(address_detail.strip()) > 200:
        raise BookingError("상세 주소는 200자까지 입력할 수 있습니다.")
    address_detail = address_detail.strip()
    phone = normalize_phone(payload.get("customerPhone"))
    preferred = payload.get("preferredVisitAt")
    note = payload.get("customerNote")
    if (
        not re.fullmatch(r"[0-9]{9,15}", phone)
        or not isinstance(preferred, str)
        or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.0{1,9})?)?",
            preferred,
        )
        or (note is not None and (not isinstance(note, str) or len(note.strip()) > 4000))
    ):
        raise BookingError("휴대폰 번호, 희망 일시 또는 요청사항을 확인해 주세요.")
    try:
        preferred_date = datetime.fromisoformat(preferred)
    except ValueError as error:
        raise BookingError("희망 일시를 확인해 주세요.") from error
    if preferred_date.year < 1000:
        raise BookingError("희망 일시를 확인해 주세요.")

    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise BookingError("서비스를 하나 이상 선택해 주세요.")
    legacy_items = any(isinstance(item, dict) and "quantity" in item for item in items)
    quantities = {}
    targets = []
    for item in items:
        if not legacy_items:
            targets.append(normalize_target(item))
            continue
        if not isinstance(item, dict):
            raise BookingError("서비스 코드와 수량을 확인해 주세요.")
        code = item.get("serviceCode")
        quantity = item.get("quantity")
        if (
            not isinstance(code, str)
            or not re.fullmatch(r"[A-Z0-9_]{1,40}", code)
            or type(quantity) is not int
            or not 1 <= quantity <= 2_147_483_647
            or code in quantities
            or "label" in item
            or "modelName" in item
        ):
            raise BookingError("서비스 코드, 중복 선택 또는 수량을 확인해 주세요.")
        quantities[code] = quantity
    # Keep the field order and date representation of the previous API's hash.
    return {
        "customerName": name,
        "customerPhone": phone,
        "visitAddress": address,
        **({"visitAddressDetail": address_detail} if address_detail else {}),
        "preferredVisitAt": preferred_date.isoformat(timespec="seconds"),
        "customerNote": (note or "").strip() or None,
        "items": targets if not legacy_items else [
            {"serviceCode": code, "quantity": quantity}
            for code, quantity in sorted(quantities.items())
        ],
    }


def normalize_target(item):
    if not isinstance(item, dict):
        raise BookingError("작업 대상 형식을 확인해 주세요.")
    code = item.get("serviceCode")
    if code is not None and (not isinstance(code, str) or not re.fullmatch(r"[A-Z0-9_]{1,40}", code)):
        raise BookingError("서비스 코드를 확인해 주세요.")
    target = {"serviceCode": code}
    for field in ("label", "modelName"):
        value = item.get(field)
        if value is not None and (not isinstance(value, str) or len(value.strip()) > 100):
            raise BookingError("제품 구분명과 모델명은 100자까지 입력할 수 있습니다.")
        target[field] = (value or "").strip() or None
    return target


def booking_photos(files, booking):
    photos = {}
    items = booking["items"]
    selected = (
        {item["serviceCode"] for item in items}
        if "quantity" in items[0]
        else {str(index) for index in range(len(items))}
    )
    for part, uploads in files.lists():
        if part == "booking":
            continue
        if not part.startswith("photos.") or part[7:] not in selected:
            raise BookingError("선택한 품목에만 사진을 첨부할 수 있습니다.")
        try:
            photos[part[7:]] = validate_photos(uploads)
        except InvalidPhoto as error:
            raise BookingError(str(error)) from error
    return photos


def fingerprint(booking, photos):
    digests = {
        code: sorted(photo.digest for photo in photos[code])
        for code in sorted(photos)
    }
    encoded = json.dumps([booking, digests], ensure_ascii=False, separators=(",", ":"))
    encoded = re.sub(
        r"\\\\|\\u[0-9a-f]{4}|[\U00010000-\U0010ffff]",
        jackson_escape,
        encoded,
    )
    return sha256(encoded.encode()).hexdigest()


def jackson_escape(match):
    value = match.group()
    if value.startswith("\\"):
        return value[:2] + value[2:].upper()
    codepoint = ord(value) - 0x10000
    return f"\\u{0xD800 + (codepoint >> 10):04X}\\u{0xDC00 + (codepoint & 0x3FF):04X}"


def receipt(booking):
    items = []
    grouped = {}
    for item in booking.items.select_related("service").order_by("id"):
        service = item.service
        entry = {
            "serviceCode": service.code if service else None,
            "name": service.name if service else None,
            "quantity": 1,
        }
        if service is None or item.label or item.model_name:
            items.append({**entry, "label": item.label, "modelName": item.model_name})
        elif service.code in grouped:
            grouped[service.code]["quantity"] += 1
        else:
            grouped[service.code] = entry
            items.append(entry)
    return {
        "receiptNo": booking.receipt_no,
        "status": booking.status,
        "items": items,
    }


def replay(booking, request_fingerprint):
    if booking.request_fingerprint != request_fingerprint:
        raise BookingError("같은 요청 키에 다른 내용이 제출되었습니다.", 409)
    return receipt(booking)


def attach_item_photos(item, photos, created_files, now):
    for photo in photos:
        try:
            storage_key = save_photo(photo, created_files)
        except OSError as error:
            raise BookingError("사진 저장에 실패했습니다.", 500) from error
        BookingItemPhoto.objects.create(
            booking_item=item, storage_key=storage_key, content_type=photo.content_type,
            file_size_bytes=len(photo.content), created_at=now,
        )


def save_visit_coordinates(booking, payload):
    from operations.models import BookingVisitLocation
    from operations.tmap import selected_address

    selection = selected_address(payload)
    if selection and selection.get("coordinates"):
        latitude, longitude = selection["coordinates"]
        BookingVisitLocation.objects.update_or_create(
            booking=booking, defaults={"latitude": latitude, "longitude": longitude},
        )


def insert_booking(key, booking, photos, request_fingerprint, receipt_no, created_files, payload):
    with transaction.atomic():
        now = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
        booked = Booking.objects.create(
            receipt_no=receipt_no,
            customer_name=booking["customerName"],
            customer_phone=booking["customerPhone"],
            visit_address=booking["visitAddress"],
            visit_address_detail=booking.get("visitAddressDetail", ""),
            preferred_visit_at=datetime.fromisoformat(booking["preferredVisitAt"]),
            customer_note=booking["customerNote"],
            status="RECEIVED",
            created_at=now,
            idempotency_key=key,
            request_fingerprint=request_fingerprint,
        )
        save_visit_coordinates(booked, payload)
        codes = {item["serviceCode"] for item in booking["items"] if item["serviceCode"] is not None}
        services = {
            service.code: service
            for service in Service.objects.select_for_update().filter(code__in=codes, is_active=True).order_by("id")
        }
        if len(services) != len(codes):
            raise BookingError("신청할 수 없는 서비스입니다.")
        for index, item in enumerate(booking["items"]):
            code = item["serviceCode"]
            booked_item = BookingItem.objects.create(
                booking=booked, service=services.get(code), label=item.get("label"),
                model_name=item.get("modelName"),
            )
            BookingItem.objects.bulk_create([
                BookingItem(booking=booked, service=services[code])
                for _ in range(item.get("quantity", 1) - 1)
            ])
            photo_key = code if "quantity" in item else str(index)
            attach_item_photos(booked_item, photos.get(photo_key, []), created_files, now)
        BookingStatusHistory.objects.create(booking=booked, new_status=booked.status, changed_at=now)
        return receipt(booked)


def reconcile_photos(receipt_no, created_files):
    if not created_files:
        return
    try:
        if not connection.in_atomic_block:
            connection.close()
        committed = Booking.objects.filter(receipt_no=receipt_no).exists()
    except DatabaseError:
        logger.exception("Could not verify the booking commit for %s; retained photos", receipt_no)
        return
    if not committed:
        clean_up_photos(created_files)


def create_booking(key, payload, files):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key):
        raise BookingError("요청 키 형식이 올바르지 않습니다.")
    booking = normalize_booking(payload)
    photos = booking_photos(files, booking)
    request_fingerprint = fingerprint(booking, photos)
    existing = Booking.objects.filter(idempotency_key=key).first()
    if existing:
        return replay(existing, request_fingerprint)
    if sum(item.get("quantity", 1) for item in booking["items"]) > MAX_BOOKING_TARGETS:
        raise BookingError("예약 한 건에는 작업 대상을 최대 100대까지 추가할 수 있습니다.")

    receipt_no = f"BHC-{uuid4().hex.upper()}"
    created_files = []
    try:
        return insert_booking(key, booking, photos, request_fingerprint, receipt_no, created_files, payload)
    except BookingError:
        clean_up_photos(created_files)
        raise
    except DatabaseError as error:
        reconcile_photos(receipt_no, created_files)
        if isinstance(error, IntegrityError):
            existing = Booking.objects.filter(idempotency_key=key).first()
            if existing:
                return replay(existing, request_fingerprint)
        raise


def lookup_booking(payload):
    not_found = BookingError("일치하는 예약이 없습니다.", 404)
    if not isinstance(payload, dict):
        raise not_found
    number = payload.get("receiptNo")
    phone = normalize_phone(payload.get("customerPhone"))
    if not isinstance(number, str) or not re.fullmatch(r"[0-9]{9,15}", phone):
        raise not_found
    number = number.strip().upper()
    if not re.fullmatch(r"BHC-[A-F0-9]{32}", number):
        raise not_found
    booking = Booking.objects.filter(receipt_no=number, customer_phone=phone).first()
    if not booking:
        raise not_found
    return {
        **receipt(booking),
        "preferredVisitAt": booking.preferred_visit_at.isoformat(timespec="seconds"),
        "confirmedVisitAt": (
            booking.confirmed_visit_at.isoformat(timespec="seconds") if booking.confirmed_visit_at else None
        ),
    }
