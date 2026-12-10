import json
import logging
import re
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, OperationalError, transaction
from django.db.models import Prefetch
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST, require_safe

from bookings.models import Booking, BookingItem

from .dispatch import DISPATCHABLE_STATUSES, assign_bookings_for_visit
from .models import DispatchTeam, VisitAssignment

logger = logging.getLogger(__name__)
DISPATCH_PERMISSION = "operations.change_visitassignment"


def is_local_development(request):
    return settings.DEBUG and request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}


def visit_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError
    return date.fromisoformat(value)


def order_data(booking):
    visit = booking.confirmed_visit_at
    assignment = getattr(booking, "assignment", None)
    location = getattr(booking, "visit_location", None)
    quote = getattr(booking, "quote", None)
    payment = getattr(booking, "payment", None)
    route = assignment.route if assignment else None
    team = route.team if route else None
    technician = route.technician if route else None
    payment_status = "미결제"
    if payment:
        payment_status = "환불 완료" if hasattr(payment, "refund") else "결제 완료"
    items = [
        {"label": item.label or (item.service.name if item.service else "서비스 미지정"),
         "model": item.model_name}
        for item in booking.items.all()
    ]
    return {
        "id": booking.receipt_no,
        "name": booking.customer_name,
        "phone": booking.customer_phone,
        "address": booking.visit_address,
        "note": booking.customer_note,
        "date": visit.date().isoformat(),
        "time": visit.strftime("%H:%M"),
        "status": "배정 완료" if booking.status == "ASSIGNED" else "예약 확정",
        "type": ", ".join(dict.fromkeys(item["label"] for item in items)),
        "items": items,
        "qty": len(items),
        "price": quote.amount if quote else None,
        "pay": payment_status,
        "assignedTeamId": team.code if team else "",
        "assignedTechnician": technician.display_name if technician else None,
        "sequence": assignment.stop_number if assignment else None,
        "coordinates": [float(location.latitude), float(location.longitude)] if location else None,
    }


@never_cache
@require_safe
def orders(request):
    if not is_local_development(request):
        if not request.user.is_authenticated:
            return JsonResponse({"message": "관리자 로그인이 필요합니다."}, status=401)
        if not request.user.has_perm("bookings.view_booking"):
            return JsonResponse({"message": "작업 할당 조회 권한이 없습니다."}, status=403)

    try:
        starts_at = datetime.combine(visit_date(request.GET.get("date")), time.min)
        ends_at = starts_at + timedelta(days=1)
    except (ValueError, OverflowError):
        return JsonResponse({"message": "방문 날짜를 확인해 주세요."}, status=400)

    try:
        bookings = list(
            Booking.objects.filter(
                status__in=DISPATCHABLE_STATUSES,
                confirmed_visit_at__gte=starts_at, confirmed_visit_at__lt=ends_at,
            ).select_related(
                "quote", "payment__refund", "visit_location", "assignment__route__team",
                "assignment__route__technician",
            ).prefetch_related(
                Prefetch("items", queryset=BookingItem.objects.select_related("service").order_by("id")),
            ).order_by("confirmed_visit_at", "receipt_no")
        )
        assigned_teams = {
            booking.assignment.route.team_id for booking in bookings
            if hasattr(booking, "assignment") and booking.assignment.route.team_id
        }
        teams = [
            {"id": team.code, "name": team.name, "active": team.is_active,
             "color": team.map_color if re.fullmatch(r"#[0-9a-fA-F]{6}", team.map_color) else "#64748b"}
            for team in DispatchTeam.objects.order_by("code")
            if team.is_active or team.pk in assigned_teams
        ]
        can_dispatch = is_local_development(request) or request.user.has_perm(DISPATCH_PERMISSION)
        reserved_stops = {}
        if can_dispatch:
            reserved = VisitAssignment.objects.filter(
                route__visit_date=starts_at.date(), route__team__isnull=False, stop_number__isnull=False,
            ).exclude(booking_id__in=[booking.pk for booking in bookings])
            for team, stop in reserved.values_list("route__team__code", "stop_number"):
                reserved_stops.setdefault(team, []).append(stop)
        return JsonResponse({
            "orders": [order_data(booking) for booking in bookings],
            "teams": teams,
            "canDispatch": can_dispatch,
            "reservedStops": reserved_stops,
        })
    except DatabaseError:
        logger.exception("Order history database lookup failed")
        return JsonResponse({"message": "작업 할당 정보를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요."}, status=503)


def read_assignments(request):
    body = json.loads(request.body)
    if not isinstance(body, dict):
        raise ValueError
    day = visit_date(body.get("date"))
    changes = body.get("assignments")
    if not isinstance(changes, list) or not 1 <= len(changes) <= 1000:
        raise ValueError

    assignments = {}
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError
        receipt = change.get("receipt")
        team = change.get("team")
        previous_team = change.get("previousTeam")
        sequence = change.get("sequence")
        previous_sequence = change.get("previousSequence")
        if not isinstance(receipt, str) or not 1 <= len(receipt) <= 40 or receipt in assignments:
            raise ValueError
        if not isinstance(team, str) or len(team) > 20:
            raise ValueError
        if not isinstance(previous_team, str) or len(previous_team) > 20:
            raise ValueError
        if sequence is not None and (not team or type(sequence) is not int or not 1 <= sequence <= 32767):
            raise ValueError
        if previous_sequence is not None and (type(previous_sequence) is not int or not 1 <= previous_sequence <= 32767):
            raise ValueError
        assignments[receipt] = {
            "team": team, "sequence": sequence, "previousTeam": previous_team, "previousSequence": previous_sequence,
        }
    return day, assignments


@require_POST
@csrf_protect
def save_dispatch(request):
    actor = request.user
    has_permission = actor.has_perms(("bookings.view_booking", DISPATCH_PERMISSION))
    if not has_permission and not is_local_development(request):
        return JsonResponse({"message": "팀 배정 권한이 없습니다."}, status=403)
    if request.content_type != "application/json":
        return JsonResponse({"message": "지원하지 않는 요청 형식입니다."}, status=415)
    try:
        day, assignments = read_assignments(request)
    except ValueError:
        return JsonResponse({"message": "배정할 예약, 방문 날짜와 순번을 확인해 주세요."}, status=400)

    try:
        with transaction.atomic():
            if not has_permission:
                actor, _ = get_user_model().objects.get_or_create(
                    username="bhc-local-dispatch", defaults={"password": "!", "is_active": False},
                )
            assign_bookings_for_visit(visit_date=day, assignments=assignments, actor=actor)
    except ValidationError as error:
        return JsonResponse({"message": error.messages[0]}, status=409)
    except IntegrityError:
        return JsonResponse({"message": "방문 순번이 겹칩니다. 작업 할당 화면에서 새로고침해 주세요."}, status=409)
    except OperationalError:
        logger.exception("Dispatch database operation failed")
        return JsonResponse({"message": "팀 배정을 저장하지 못했습니다. 다시 시도해 주세요."}, status=503)
    return JsonResponse({"saved": len(assignments)})
