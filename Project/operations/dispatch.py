from datetime import datetime, timezone
from itertools import count

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from bookings.models import Booking, BookingStatusHistory

from .models import VisitAssignment, VisitAssignmentHistory, VisitRoute
from .roster import DISPATCHABLE_STATUSES, active_day_teams, lock_dispatch_day


@transaction.atomic
def assign_booking_team(*, booking_id, actor, team_id=None, stop_number=None):
    if not actor.has_perm("operations.change_visitassignment"):
        raise PermissionDenied
    if stop_number is not None and (team_id is None or not 1 <= stop_number <= 32767):
        raise ValidationError("팀을 선택하고 올바른 방문 순번을 입력해 주세요.")

    pending_visit = Booking.objects.values_list("confirmed_visit_at", flat=True).get(pk=booking_id)
    day = lock_dispatch_day(pending_visit.date()) if pending_visit else None
    booking = Booking.objects.select_for_update().get(pk=booking_id)
    validate_booking_for_dispatch(booking)
    if day is None or day.visit_date != booking.confirmed_visit_at.date():
        raise ValidationError("방문 날짜가 변경되었습니다. 다시 조회해 주세요.")

    current = VisitAssignment.objects.select_for_update().filter(booking=booking).first()
    route = None
    if team_id is not None:
        team = active_day_teams(day).get(pk=team_id)
        route, _ = VisitRoute.objects.get_or_create(team=team, visit_date=booking.confirmed_visit_at.date())
    if assignment_is_unchanged(current, route, stop_number):
        return current
    return save_assignment(booking, current, route, stop_number, actor)


def validate_booking_for_dispatch(booking):
    if booking.status not in DISPATCHABLE_STATUSES or booking.confirmed_visit_at is None:
        raise ValidationError("방문 일정이 확정된 예약만 배정할 수 있습니다.")


def assignment_is_unchanged(current, route, stop_number):
    return (current.route_id if current else None) == (route.pk if route else None) and (
        stop_number is None or (current and current.stop_number == stop_number)
    )


def save_assignment(booking, current, route, stop_number, actor):
    previous_route_id = current.route_id if current else None
    previous_stop = current.stop_number if current else None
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


@transaction.atomic
def assign_bookings_for_visit(*, visit_date, assignments, actor):
    day = lock_dispatch_day(visit_date)
    bookings = {
        booking.receipt_no: booking
        for booking in Booking.objects.select_for_update()
        .filter(receipt_no__in=assignments).order_by("id")
    }
    if set(bookings) != set(assignments):
        raise ValidationError("예약을 찾을 수 없습니다. 작업 할당 화면에서 새로고침해 주세요.")
    current_by_booking = {
        assignment.booking_id: assignment
        for assignment in VisitAssignment.objects.select_for_update()
        .filter(booking_id__in=[booking.pk for booking in bookings.values()]).order_by("booking_id")
    }
    team_codes = {change["team"] for change in assignments.values()} - {""}
    teams = active_day_teams(day).filter(code__in=team_codes).in_bulk(field_name="code")
    if set(teams) != team_codes:
        raise ValidationError("배정 가능한 팀을 선택해 주세요.")
    routes = {
        code: VisitRoute.objects.get_or_create(team=teams[code], visit_date=visit_date)[0]
        for code in sorted(teams)
    }
    changes = {}
    affected_routes = {}
    requested_stops = {}
    for receipt_no, booking in bookings.items():
        validate_booking_for_dispatch(booking)
        if booking.confirmed_visit_at.date() != visit_date:
            raise ValidationError("방문 날짜가 변경되었습니다. 작업 할당 화면에서 새로고침해 주세요.")
        current = current_by_booking.get(booking.pk)
        change = assignments[receipt_no]
        route = routes.get(change["team"])
        stop_number = change["sequence"]
        if stop_number is not None:
            requested_stops[booking.pk] = stop_number
        if assignment_is_unchanged(current, route, stop_number):
            if route and current.stop_number is None:
                affected_routes[route.pk] = route
            continue
        previous_team = current.route.team.code if current and current.route.team_id else ""
        previous_stop = current.stop_number if current else None
        if (previous_team, previous_stop) != (change["previousTeam"], change["previousSequence"]):
            raise ValidationError("기존 배정이 변경되었습니다. 작업 할당 화면에서 새로고침해 주세요.")
        changes[booking.pk] = (booking, current, route, stop_number)
        if current and current.route.team_id:
            affected_routes[current.route_id] = current.route
        if route:
            affected_routes[route.pk] = route

    for route_id in sorted(affected_routes):
        route = affected_routes[route_id]
        resequence_route(route, changes, requested_stops)

    # Free changed slots before swapping them. Keep the original objects for audit history.
    VisitAssignment.objects.filter(pk__in=[
        current.pk for _, current, _, _ in changes.values() if current and current.stop_number is not None
    ]).update(stop_number=None)
    for booking, current, route, stop_number in changes.values():
        save_assignment(booking, current, route, stop_number, actor)


def resequence_route(route, changes, requested_stops):
    reserved = set()
    pending = []
    for current in VisitAssignment.objects.select_for_update().select_related("booking").filter(route=route).order_by("pk"):
        if current.booking_id in changes:
            continue
        booking = current.booking
        if booking.status not in DISPATCHABLE_STATUSES or (
            booking.confirmed_visit_at is None or booking.confirmed_visit_at.date() != route.visit_date
        ) or booking.pk in requested_stops:
            reserved.add(current.stop_number)
            continue
        pending.append((booking, current, current.stop_number))

    occupied = reserved | {stop for _, _, stop in pending if stop is not None}
    for booking, current, destination, stop in changes.values():
        if destination != route:
            continue
        if stop is None:
            pending.append((booking, current, None))
        else:
            if stop in occupied:
                raise ValidationError("방문 순번이 겹칩니다. 작업 할당 화면에서 새로고침해 주세요.")
            occupied.add(stop)
            reserved.add(stop)

    pending.sort(key=lambda entry: (
        entry[2] is None, entry[2] or 0, entry[0].confirmed_visit_at, entry[0].receipt_no,
    ))
    available = (number for number in count(1) if number not in reserved)
    for (booking, current, _), stop in zip(pending, available):
        if stop > 32767:
            raise ValidationError("이 경로에 방문 순번을 더 지정할 수 없습니다.")
        if not assignment_is_unchanged(current, route, stop):
            changes[booking.pk] = (booking, current, route, stop)
