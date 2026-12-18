from datetime import date, datetime, timezone
from hashlib import sha256

from django.conf import settings
from django.db import DatabaseError, transaction
from django.db.models import F
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from bookings.admin_edit import booking_detail
from bookings.models import Booking, BookingStatusHistory
from bookings.services import BookingError

from .models import DispatchDay, Technician
from .roster import FIELD_STATUSES, active_day_teams, day_member_ids, lock_dispatch_day
from .views import booking_photo


def worker_team(day, visit_date, technician):
    teams = active_day_teams(day).in_bulk()
    members = day_member_ids(visit_date, day, teams.keys())
    for team_id, ids in members.items():
        if technician in ids:
            crew = list(Technician.objects.filter(pk__in=ids).order_by("pk").values("id", "display_name"))
            if crew:
                return teams[team_id], crew
    return None, []


def next_status(status):
    index = FIELD_STATUSES.index(status)
    return FIELD_STATUSES[index + 1] if index + 1 < len(FIELD_STATUSES) else None


def visit_version(detail, assignment):
    values = (detail["version"], assignment.pk, assignment.route_id, assignment.stop_number, assignment.assigned_at)
    return sha256(str(values).encode()).hexdigest()


def visit_data(booking, leader):
    assignment = booking.assignment
    location = getattr(booking, "visit_location", None)
    detail = booking_detail(booking)
    detail["version"] = visit_version(detail, assignment)
    return {
        **detail, "sequence": assignment.stop_number, "team": assignment.route.team_id,
        "next": next_status(booking.status) if leader else None,
        "coordinates": [float(location.latitude), float(location.longitude)] if location else None,
    }


@transaction.atomic
def worker_request(request, action):
    if action == "technicians":
        return JsonResponse({"technicians": list(Technician.objects.order_by("display_name", "pk")
                                                .values("id", "display_name"))})
    fields = request.POST
    visit_date = date.fromisoformat(fields["date"])
    technician = int(fields["technician"])
    if not 0 < technician < 2**63 or not 1000 <= visit_date.year <= 9998:
        raise ValueError
    changing = action == "status"
    day = lock_dispatch_day(visit_date) if changing else DispatchDay.objects.filter(visit_date=visit_date).first()
    team, crew = worker_team(day, visit_date, technician)
    if not team and action == "schedule":
        return JsonResponse({"visits": [], "team": None, "crew": []})
    missing = BookingError("현재 팀에 배정된 방문을 찾을 수 없습니다. 일정을 다시 확인해 주세요.", 404)
    if not team:
        raise missing
    leader = crew[0]["id"] == technician
    visits = Booking.objects.filter(
        assignment__route__visit_date=visit_date, assignment__route__team=team,
        confirmed_visit_at__date=visit_date, status__in=FIELD_STATUSES,
    ).select_related("assignment__route")
    if action == "schedule":
        visits = visits.select_related("visit_location").order_by(
            F("assignment__stop_number").asc(nulls_last=True), "confirmed_visit_at", "pk",
        )
        return JsonResponse({"visits": [visit_data(row, leader) for row in visits],
                             "team": team.name, "crew": crew})
    if changing:
        visits = visits.select_for_update()
    booking = visits.filter(receipt_no=fields["receipt"]).first()
    if not booking:
        raise missing
    if action == "photo":
        photo_id = int(fields["photo"])
        if not 0 < photo_id < 2**63:
            raise ValueError
        return booking_photo(request, booking.receipt_no, photo_id)
    if not leader:
        raise BookingError("대표 기사만 작업 상태를 변경할 수 있습니다.", 403)
    if int(fields["team"]) != team.pk:
        raise missing
    target = fields["status"]
    if target != booking.status:
        version = visit_version(booking_detail(booking), booking.assignment)
        if target != next_status(booking.status) or fields["version"] != version:
            raise BookingError("예약이 변경되었거나 작업 순서가 다릅니다. 일정을 새로고침해 주세요.", 409)
        BookingStatusHistory.objects.create(
            booking=booking, previous_status=booking.status, new_status=target,
            changed_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        booking.status = target
        booking.save(update_fields=["status"])
    return JsonResponse(visit_data(booking, leader))


@never_cache
@require_POST
@csrf_protect
def worker(request, action):
    if not settings.DEBUG:
        return JsonResponse({"message": "기사 선택은 로컬 테스트 환경에서만 사용할 수 있습니다."}, status=403)
    try:
        return worker_request(request, action)
    except BookingError as error:
        return JsonResponse({"message": str(error)}, status=error.status)
    except (ValueError, KeyError, OverflowError):
        return JsonResponse({"message": "기사와 방문 정보를 확인해 주세요."}, status=400)
    except DatabaseError:
        return JsonResponse({"message": "일정을 다시 조회해 주세요."}, status=503)
