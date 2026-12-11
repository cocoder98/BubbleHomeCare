import json
import logging
from threading import Lock
from time import time

from django.conf import settings
from django.core.exceptions import SuspiciousOperation
from django.db import DatabaseError
from django.http import JsonResponse
from django.http.multipartparser import MultiPartParserError
from django.views.decorators.http import require_POST, require_safe

from .models import Service
from .services import BookingError, create_booking, lookup_booking

logger = logging.getLogger(__name__)
lookup_lock = Lock()
lookup_minute = None
lookup_counts = {}


def error_response(error):
    return JsonResponse({"message": str(error)}, status=error.status)


def database_error():
    logger.exception("Booking database operation failed")
    return JsonResponse({"message": "잠시 뒤 다시 시도해 주세요."}, status=500)


@require_safe
def services(request):
    try:
        catalog = [
            {"code": service.code, "name": service.name, "basePrice": service.base_price}
            for service in Service.objects.filter(is_active=True).order_by("id")
        ]
    except DatabaseError:
        return database_error()
    return JsonResponse(catalog, safe=False)


def read_booking(request):
    if request.content_type != "multipart/form-data":
        raise BookingError("지원하지 않는 요청 형식입니다.", 415)
    length = int(request.META.get("CONTENT_LENGTH") or 0)
    if length > settings.BOOKING_MAX_REQUEST_BYTES:
        raise BookingError("첨부 요청 용량 제한을 초과했습니다.", 413)
    fields, files = request.POST, request.FILES
    if set(fields) - {"booking"}:
        raise BookingError("지원하지 않는 예약 첨부 항목입니다.")
    uploads = files.getlist("booking")
    values = fields.getlist("booking")
    if len(uploads) + len(values) != 1:
        raise BookingError("예약 신청 내용 한 건을 제출해 주세요.")
    if uploads:
        values = [uploads[0].read(settings.DATA_UPLOAD_MAX_MEMORY_SIZE + 1)]
        if len(values[0]) > settings.DATA_UPLOAD_MAX_MEMORY_SIZE:
            raise BookingError("예약 신청 내용이 너무 큽니다.", 413)
    return json.loads(values[0]), files


# These public endpoints use no session credentials. Creating a booking requires
# a custom header, and lookup accepts JSON only; browsers cannot submit either
# from a different origin without a successful CORS preflight.
@require_POST
def book(request):
    return submit_booking(request)


def submit_booking(request, validate=None):
    key = request.headers.get("Idempotency-Key", "")
    if not key:
        return error_response(BookingError("요청 키가 필요합니다."))
    try:
        payload, files = read_booking(request)
        if validate:
            validate(payload)
        return JsonResponse(create_booking(key, payload, files))
    except BookingError as error:
        return error_response(error)
    except (ValueError, SuspiciousOperation, MultiPartParserError):
        return error_response(BookingError("예약 신청 내용을 확인해 주세요."))
    except DatabaseError:
        return database_error()


def allow_lookup(address):
    global lookup_minute
    minute = int(time()) // 60
    with lookup_lock:
        if lookup_minute != minute:
            lookup_counts.clear()
            lookup_minute = minute
        count = lookup_counts.get(address, 0)
        if count >= settings.BOOKING_LOOKUP_MAX_PER_MINUTE or (
            address not in lookup_counts and len(lookup_counts) >= 10_000
        ):
            return False
        lookup_counts[address] = count + 1
        return True


@require_POST
def lookup(request):
    if request.content_type != "application/json":
        return error_response(BookingError("지원하지 않는 요청 형식입니다.", 415))
    if not allow_lookup(request.META.get("REMOTE_ADDR", "")):
        return error_response(BookingError("잠시 뒤 다시 시도해 주세요.", 429))
    try:
        return JsonResponse(lookup_booking(json.loads(request.body)))
    except BookingError as error:
        return error_response(error)
    except (ValueError, SuspiciousOperation):
        return error_response(BookingError("조회 내용을 확인해 주세요."))
    except DatabaseError:
        return database_error()
