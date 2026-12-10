from datetime import datetime, timezone

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from bookings.models import Booking, BookingStatusHistory

from .models import DispatchTeam, VisitAssignment, VisitAssignmentHistory, VisitRoute


@transaction.atomic
def assign_booking_team(*, booking_id, actor, team_id=None, stop_number=None):
    if not actor.has_perm("operations.change_visitassignment"):
        raise PermissionDenied
    if stop_number is not None and (team_id is None or not 1 <= stop_number <= 32767):
        raise ValidationError("팀을 선택하고 올바른 방문 순번을 입력해 주세요.")

    booking = Booking.objects.select_for_update().get(pk=booking_id)
    if booking.status not in ("CONFIRMED", "ASSIGNED") or booking.confirmed_visit_at is None:
        raise ValidationError("방문 일정이 확정된 예약만 배정할 수 있습니다.")

    current = VisitAssignment.objects.filter(booking=booking).first()
    previous_route_id = current.route_id if current else None
    previous_stop = current.stop_number if current else None
    route = None
    if team_id is not None:
        team = DispatchTeam.objects.get(pk=team_id, is_active=True)
        route, _ = VisitRoute.objects.get_or_create(team=team, visit_date=booking.confirmed_visit_at.date())
    route_id = route.pk if route else None
    if route_id == previous_route_id:
        if stop_number is None or stop_number == previous_stop:
            return current

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if route is not None:
        assignment, _ = VisitAssignment.objects.update_or_create(
            booking=booking, defaults={"route": route, "stop_number": stop_number, "assigned_at": now}
        )
    else:
        current.delete()
        assignment = None
    VisitAssignmentHistory.objects.create(
        booking=booking, previous_route_id=previous_route_id, new_route=route,
        previous_stop_number=previous_stop, new_stop_number=stop_number, changed_by=actor, changed_at=now,
    )

    new_status = "ASSIGNED" if assignment else "CONFIRMED"
    if booking.status != new_status:
        BookingStatusHistory.objects.create(
            booking=booking, previous_status=booking.status, new_status=new_status, changed_at=now,
        )
        booking.status = new_status
        booking.save(update_fields=["status"])
    return assignment
