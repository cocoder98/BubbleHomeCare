from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from .models import DispatchDay, DispatchDayTeam, DispatchTeam, TeamMembership, Technician, VisitAssignment

DISPATCHABLE_STATUSES = ("CONFIRMED", "ASSIGNED")
FIELD_STATUSES = ("ASSIGNED", "EN_ROUTE", "ARRIVED", "IN_PROGRESS", "COMPLETED", "PARTIAL", "UNABLE")
TEAM_COLORS = ("#1d4ed8", "#047857", "#7e22ce", "#b45309", "#be185d", "#0e7490")


def lock_dispatch_day(visit_date):
    DispatchDay.objects.get_or_create(visit_date=visit_date)
    return DispatchDay.objects.select_for_update().get(visit_date=visit_date)


def active_day_teams(day):
    teams = DispatchTeam.objects.filter(is_active=True)
    if day and day.revision:
        return teams.filter(pk__in=day.teams.values("team_id"))
    return teams.filter(is_default=True)


def day_member_ids(visit_date, day, team_ids):
    if day and day.revision:
        return {
            entry.team_id: [member.pk for member in entry.members.all()]
            for entry in day.teams.filter(team_id__in=team_ids).prefetch_related("members")
        }
    members = {}
    seen = set()
    memberships = TeamMembership.objects.filter(
        team_id__in=team_ids, starts_on__lte=visit_date,
    ).filter(Q(ends_on__isnull=True) | Q(ends_on__gte=visit_date)).order_by("-starts_on", "id")
    for membership in memberships:
        if membership.technician_id not in seen:
            members.setdefault(membership.team_id, []).append(membership.technician_id)
            seen.add(membership.technician_id)
    return members


@transaction.atomic
def save_daily_roster(visit_date, revision, selections, new_technicians):
    day = lock_dispatch_day(visit_date)
    added_members = {}
    for code, name in new_technicians.items():
        account, _ = get_user_model().objects.get_or_create(
            username=f"bhc-roster-{code}", defaults={"is_active": False, "password": "!"},
        )
        if account.is_active or account.has_usable_password():
            raise ValidationError("추가할 기사 계정이 기존 계정과 충돌했습니다.")
        technician, _ = Technician.objects.get_or_create(account=account, defaults={"display_name": name})
        if technician.display_name != name:
            raise ValidationError("추가할 기사 정보가 변경되었습니다. 팀 설정을 다시 열어 주세요.")
        added_members[code] = technician.pk
    selections = {
        code: {"name": details["name"], "members": [
            added_members[member] if member in added_members else int(member) for member in details["members"]
        ]}
        for code, details in selections.items()
    }
    member_ids = {pk for details in selections.values() for pk in details["members"]}
    if sum(len(details["members"]) for details in selections.values()) != len(member_ids):
        raise ValidationError("기사는 같은 날 한 팀에만 배정할 수 있습니다.")
    teams = DispatchTeam.objects.filter(is_active=True, code__in=selections).in_bulk(field_name="code")
    if day.revision:
        current = {entry.team.code: set(entry.members.values_list("id", flat=True))
                   for entry in day.teams.select_related("team")}
        if current == {code: set(details["members"]) for code, details in selections.items()} and all(
            code in teams and (not details["name"] or details["name"] == teams[code].name)
            for code, details in selections.items()
        ):
            return day.revision
    if day.revision != revision:
        raise ValidationError("다른 곳에서 팀 설정이 변경되었습니다. 새로고침한 뒤 다시 설정해 주세요.")

    if set(Technician.objects.filter(pk__in=member_ids).values_list("id", flat=True)) != member_ids:
        raise ValidationError("등록된 기사를 다시 선택해 주세요.")
    for index, (code, details) in enumerate(selections.items()):
        if code not in teams and details["name"]:
            team, _ = DispatchTeam.objects.get_or_create(code=code, defaults={
                "name": details["name"], "map_color": TEAM_COLORS[index % len(TEAM_COLORS)], "is_default": False,
            })
            if team.name == details["name"] and team.is_active:
                teams[code] = team
        if code not in teams or (details["name"] and teams[code].name != details["name"]):
            raise ValidationError("사용할 수 없는 팀입니다. 팀 설정을 다시 열어 주세요.")

    team_ids = [team.pk for team in teams.values()]
    if VisitAssignment.objects.filter(
        route__visit_date=visit_date, route__team__isnull=False, booking__status__in=DISPATCHABLE_STATUSES,
    ).exclude(route__team_id__in=team_ids).exists():
        raise ValidationError("예약이 배정된 팀은 제외할 수 없습니다. 먼저 해당 예약을 이동하거나 배정을 해제해 주세요.")

    # Keep the crew attached to visits that already started.
    running = set(VisitAssignment.objects.filter(
        route__visit_date=visit_date, route__team__isnull=False, booking__status__in=FIELD_STATUSES[1:],
    ).values_list("route__team_id", flat=True))
    if running:
        previous = day_member_ids(visit_date, day, running)
        proposed = {teams[code].pk: set(details["members"]) for code, details in selections.items()}
        if any(proposed.get(pk) != set(previous.get(pk, [])) for pk in running):
            raise ValidationError("이동을 시작했거나 완료된 방문의 팀 구성은 변경할 수 없습니다.")

    day.teams.exclude(team_id__in=team_ids).delete()
    for code, details in selections.items():
        entry, _ = day.teams.get_or_create(team=teams[code])
        entry.members.set(details["members"])
    day.revision += 1
    day.save(update_fields=["revision"])
    return day.revision
