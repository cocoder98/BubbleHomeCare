import json
import logging
import re
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.core.exceptions import SuspiciousOperation, ValidationError
from django.core.paginator import Paginator
from django.db import DatabaseError, IntegrityError, OperationalError, transaction
from django.db.models import Prefetch, Q
from django.db.models.deletion import ProtectedError
from django.http import JsonResponse
from django.http.multipartparser import MultiPartParserError
from django.utils.timezone import get_default_timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST, require_http_methods, require_safe

from bookings.admin_edit import booking_detail, update_booking
from bookings.models import Booking, BookingItem, Service
from bookings.services import BookingError
from bookings.views import allow_lookup, read_booking, submit_booking

from .dispatch import assign_bookings_for_visit
from .models import DispatchDay, DispatchDayTeam, DispatchTeam, Technician, VisitAssignment
from .roster import DISPATCHABLE_STATUSES, active_day_teams, day_member_ids, save_daily_roster
from .tmap import search_addresses

logger = logging.getLogger(__name__)
DISPATCH_PERMISSION = "operations.change_visitassignment"
ROSTER_PERMISSION = "operations.change_dispatchday"
ADD_DISPATCH_TEAM_PERMISSION = "operations.add_dispatchteam"
ADD_TECHNICIAN_PERMISSION = "operations.add_technician"
DELETE_TECHNICIAN_PERMISSION = "operations.delete_technician"
ADDRESS_SELECTION_SALT = "operations.tmap.booking-address"


def is_local_development(request):
    return settings.DEBUG and request.META.get("REMOTE_ADDR") in {"127.0.0.1", "::1"}


def visit_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError
    return date.fromisoformat(value)


@never_cache
@require_safe
def booking_directory(request):
    local = is_local_development(request)
    if not local:
        if not request.user.is_authenticated:
            return JsonResponse({"message": "관리자 로그인이 필요합니다."}, status=401)
        if not request.user.has_perm("bookings.view_booking"):
            return JsonResponse({"message": "예약 목록 조회 권한이 없습니다."}, status=403)

    can_add = local or request.user.has_perm("bookings.add_booking")
    try:
        bookings = Booking.objects.prefetch_related(
            Prefetch("items", queryset=BookingItem.objects.select_related("service").order_by("id")),
        ).order_by("-created_at", "-id")
        page = Paginator(bookings, 30).get_page(request.GET.get("page") or 1)
        return JsonResponse({
            "page": page.number,
            "pages": page.paginator.num_pages,
            "total": page.paginator.count,
            "canAdd": can_add,
            "services": list(Service.objects.filter(is_active=True).order_by("name", "code")
                             .values("code", "name")) if can_add else [],
            "bookings": [{
                "receiptNo": booking.receipt_no,
                "customerName": booking.customer_name,
                "customerPhone": booking.customer_phone,
                "visitAddress": booking.visit_address,
                "visitAddressDetail": booking.visit_address_detail,
                "preferredVisitAt": booking.preferred_visit_at.isoformat(timespec="minutes"),
                "confirmedVisitAt": booking.confirmed_visit_at.isoformat(timespec="minutes")
                if booking.confirmed_visit_at else None,
                "status": booking.status,
                "items": [
                    item.label or (item.service.name if item.service else "서비스 미지정")
                    for item in booking.items.all()
                ],
            } for booking in page],
        })
    except DatabaseError:
        logger.exception("Admin booking list lookup failed")
        return JsonResponse({"message": "예약 목록을 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요."}, status=503)


@require_POST
@csrf_protect
def add_booking(request):
    if not is_local_development(request):
        if not request.user.is_authenticated:
            return JsonResponse({"message": "관리자 로그인이 필요합니다."}, status=401)
        if not request.user.has_perms(("bookings.view_booking", "bookings.add_booking")):
            return JsonResponse({"message": "예약을 추가할 권한이 없습니다."}, status=403)
    return submit_booking(request, validate_address_selection)


def validate_address_selection(payload):
    token = payload.get("addressSelectionToken") if isinstance(payload, dict) else None
    if isinstance(token, str) and len(token) <= 2048:
        try:
            selected_address = signing.loads(token, salt=ADDRESS_SELECTION_SALT, max_age=86400)
            if isinstance(selected_address, str) and payload.get("visitAddress") == selected_address:
                return
        except signing.BadSignature:
            pass
    raise BookingError("TMAP 검색 결과에서 방문 주소를 선택해 주세요.")


@never_cache
@require_POST
@csrf_protect
def booking_address_search(request):
    local = is_local_development(request)
    if not local:
        if not request.user.is_authenticated:
            return JsonResponse({"message": "관리자 로그인이 필요합니다."}, status=401)
        if not request.user.has_perm("bookings.view_booking") or not (
            request.user.has_perm("bookings.add_booking") or request.user.has_perm("bookings.change_booking")
        ):
            return JsonResponse({"message": "예약 주소 검색 권한이 없습니다."}, status=403)
    return address_search_response(request, local)


@never_cache
@require_POST
@csrf_protect
def customer_booking_address_search(request):
    address = request.META.get("REMOTE_ADDR", "")
    if not allow_lookup(f"booking-address:{address}"):
        return JsonResponse({"message": "검색 요청이 많습니다. 잠시 뒤 다시 검색해 주세요."}, status=429)
    return address_search_response(request, is_local_development(request))


def address_search_response(request, local):
    if request.content_type != "application/json":
        return JsonResponse({"message": "지원하지 않는 요청 형식입니다."}, status=415)
    try:
        data = json.loads(request.body)
    except (ValueError, SuspiciousOperation):
        data = None
    query = data.get("query") if isinstance(data, dict) else None
    if not isinstance(query, str) or not 2 <= len(query.strip()) <= 150:
        return JsonResponse({"message": "검색할 주소를 2~150자로 입력해 주세요."}, status=400)

    key = settings.TMAP_REST_APP_KEY or (settings.TMAP_WEB_APP_KEY if local else "")
    if not key:
        return JsonResponse({"message": "TMAP 주소 검색 키가 설정되지 않았습니다."}, status=503)
    try:
        return JsonResponse({"results": [
            {**result, "selectionToken": signing.dumps(result["address"], salt=ADDRESS_SELECTION_SALT)}
            for result in search_addresses(query.strip(), key)
        ]})
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return JsonResponse({"message": "TMAP 주소를 검색하지 못했습니다. 잠시 뒤 다시 검색해 주세요."}, status=502)


@never_cache
@require_http_methods(["GET", "HEAD", "POST"])
@csrf_protect
def manage_booking(request, receipt_no):
    local = is_local_development(request)
    if not local and not request.user.is_authenticated:
        return JsonResponse({"message": "관리자 로그인이 필요합니다."}, status=401)
    if not local and not request.user.has_perm("bookings.view_booking"):
        return JsonResponse({"message": "예약 조회 권한이 없습니다."}, status=403)
    can_change = local or request.user.has_perm("bookings.change_booking")
    try:
        if request.method == "POST":
            if not can_change:
                return JsonResponse({"message": "예약 수정 권한이 없습니다."}, status=403)
            payload, files = read_booking(request)
            detail = update_booking(receipt_no, payload, files, validate_address=validate_address_selection)
        else:
            booking = Booking.objects.filter(receipt_no=receipt_no).first()
            if not booking:
                return JsonResponse({"message": "예약을 찾을 수 없습니다."}, status=404)
            detail = booking_detail(booking)
        detail["canEdit"] = can_change
        if detail["canEdit"]:
            existing_codes = {item["serviceCode"] for item in detail["items"] if item["serviceCode"]}
            detail["services"] = list(Service.objects.filter(Q(is_active=True) | Q(code__in=existing_codes))
                                      .order_by("name", "code").values("code", "name"))
        return JsonResponse(detail)
    except BookingError as error:
        return JsonResponse({"message": str(error)}, status=error.status)
    except (ValueError, SuspiciousOperation, MultiPartParserError):
        return JsonResponse({"message": "예약 내용을 확인해 주세요."}, status=400)
    except DatabaseError:
        logger.exception("Admin booking detail operation failed")
        return JsonResponse({"message": "예약 정보를 처리하지 못했습니다. 잠시 뒤 다시 시도해 주세요."}, status=503)


@never_cache
@require_safe
def technicians(request):
    if not is_local_development(request):
        if not request.user.is_authenticated:
            return JsonResponse({"message": "관리자 로그인이 필요합니다."}, status=401)
        if not request.user.has_perm("operations.view_technician"):
            return JsonResponse({"message": "기사 목록 조회 권한이 없습니다."}, status=403)

    today = datetime.now(get_default_timezone()).date()
    can_add = is_local_development(request) or request.user.has_perm(ADD_TECHNICIAN_PERMISSION)
    try:
        day = DispatchDay.objects.filter(visit_date=today).first()
        teams = dict(active_day_teams(day).values_list("pk", "name"))
        team_by_technician = {
            technician_id: teams[team_id]
            for team_id, member_ids in day_member_ids(today, day, teams).items()
            for technician_id in member_ids
        }
        profiles = Technician.objects.prefetch_related("services").order_by("display_name", "pk")
        return JsonResponse({
            "date": today.isoformat(),
            "canAdd": can_add,
            "canDelete": is_local_development(request) or request.user.has_perm(DELETE_TECHNICIAN_PERMISSION),
            "services": list(Service.objects.filter(is_active=True).order_by("name", "code")
                             .values("code", "name")) if can_add else [],
            "technicians": [
                {
                    "id": str(profile.pk),
                    "name": profile.display_name,
                    "available": profile.is_available,
                    "team": team_by_technician.get(profile.pk),
                    "services": sorted(service.name for service in profile.services.all()),
                }
                for profile in profiles
            ],
        })
    except DatabaseError:
        logger.exception("Technician list database lookup failed")
        return JsonResponse({"message": "기사 목록을 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요."}, status=503)


@require_POST
@csrf_protect
def add_technician(request):
    if not is_local_development(request):
        if not request.user.is_authenticated:
            return JsonResponse({"message": "관리자 로그인이 필요합니다."}, status=401)
        if not request.user.has_perms(("operations.view_technician", ADD_TECHNICIAN_PERMISSION)):
            return JsonResponse({"message": "기사를 추가할 권한이 없습니다."}, status=403)
    if request.content_type != "application/json":
        return JsonResponse({"message": "지원하지 않는 요청 형식입니다."}, status=415)
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeError):
        data = None
    if not isinstance(data, dict):
        return JsonResponse({"message": "기사 정보를 확인해 주세요."}, status=400)

    name = data.get("name")
    username = data.get("username")
    available = data.get("available")
    service_codes = data.get("services")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
        return JsonResponse({"message": "기사 이름을 1~100자로 입력해 주세요.", "field": "name"}, status=400)
    if not isinstance(username, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{2,39}", username):
        return JsonResponse({"message": "관리용 아이디를 영문 소문자 또는 숫자로 시작하는 3~40자로 입력해 주세요. 하이픈과 밑줄을 사용할 수 있습니다.", "field": "username"}, status=400)
    if type(available) is not bool:
        return JsonResponse({"message": "근무 상태를 선택해 주세요.", "field": "available"}, status=400)
    if not isinstance(service_codes, list) or any(
        not isinstance(code, str) or not 1 <= len(code) <= 40 for code in service_codes
    ):
        return JsonResponse({"message": "등록 서비스를 확인해 주세요.", "field": "services"}, status=400)

    try:
        with transaction.atomic():
            codes = set(service_codes)
            services = list(Service.objects.filter(is_active=True, code__in=codes))
            if {service.code for service in services} != codes:
                return JsonResponse({"message": "사용할 수 없는 서비스가 있습니다. 목록을 새로고침해 주세요.", "field": "services"}, status=400)
            account, created = get_user_model().objects.get_or_create(
                username=username, defaults={"is_active": False, "password": "!"},
            )
            if not created:
                return JsonResponse({"message": "이미 사용 중인 관리용 아이디입니다.", "field": "username"}, status=409)
            profile = Technician.objects.create(account=account, display_name=name.strip(), is_available=available)
            profile.services.set(services)
    except DatabaseError:
        logger.exception("Technician creation failed")
        return JsonResponse({"message": "기사를 저장하지 못했습니다. 잠시 뒤 다시 시도해 주세요."}, status=503)
    return JsonResponse({"id": str(profile.pk), "message": "기사를 추가했습니다."}, status=201)


@require_POST
@csrf_protect
def delete_technician(request, technician_id):
    if not is_local_development(request):
        if not request.user.is_authenticated:
            return JsonResponse({"message": "관리자 로그인이 필요합니다."}, status=401)
        if not request.user.has_perms(("operations.view_technician", DELETE_TECHNICIAN_PERMISSION)):
            return JsonResponse({"message": "기사를 삭제할 권한이 없습니다."}, status=403)
    if not 1 <= technician_id <= 9223372036854775807:
        return JsonResponse({"message": "기사를 찾을 수 없습니다."}, status=404)

    try:
        with transaction.atomic():
            profile = Technician.objects.select_for_update().filter(pk=technician_id).first()
            if profile is None:
                return JsonResponse({"message": "이미 삭제되었거나 등록되지 않은 기사입니다."}, status=404)
            if DispatchDayTeam.objects.filter(members=profile).exists():
                return JsonResponse({"message": "날짜별 운영 팀에 등록된 기사는 삭제할 수 없습니다."}, status=409)
            profile.services.clear()
            profile.delete()
    except (ProtectedError, IntegrityError):
        return JsonResponse({"message": "팀 소속이나 작업 기록에 연결된 기사는 삭제할 수 없습니다."}, status=409)
    except DatabaseError:
        logger.exception("Technician deletion failed")
        return JsonResponse({"message": "기사를 삭제하지 못했습니다. 잠시 뒤 다시 시도해 주세요."}, status=503)
    return JsonResponse({"message": "기사를 삭제했습니다."})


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
        "address": booking.full_visit_address,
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
        day = DispatchDay.objects.filter(visit_date=starts_at.date()).first()
        active_ids = set(active_day_teams(day).values_list("id", flat=True))
        members = day_member_ids(starts_at.date(), day, active_ids | assigned_teams)
        can_configure = is_local_development(request) or request.user.has_perm(ROSTER_PERMISSION)
        technician_query = Technician.objects.order_by("display_name", "id")
        if not can_configure:
            technician_query = technician_query.filter(pk__in={pk for ids in members.values() for pk in ids})
        technicians = dict(technician_query.values_list("pk", "display_name"))
        catalog = list(DispatchTeam.objects.filter(is_active=True).order_by("code"))
        visible_teams = [team for team in catalog if team.pk in active_ids]
        visible_teams.extend(DispatchTeam.objects.filter(pk__in=assigned_teams - active_ids).order_by("code"))
        teams = [
            {"id": team.code, "name": team.name, "active": team.pk in active_ids,
             "members": sorted(technicians[pk] for pk in members.get(team.pk, []) if pk in technicians),
             "color": team.map_color if re.fullmatch(r"#[0-9a-fA-F]{6}", team.map_color) else "#64748b"}
            for team in visible_teams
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
            "roster": {
                "revision": day.revision if day else 0,
                "canAddTeam": is_local_development(request) or request.user.has_perm(ADD_DISPATCH_TEAM_PERMISSION),
                "canAddTechnician": is_local_development(request) or request.user.has_perm(ADD_TECHNICIAN_PERMISSION),
                "technicians": [{"id": str(pk), "name": name} for pk, name in technicians.items()],
                "teams": [
                    {"id": team.code, "name": team.name, "enabled": team.pk in active_ids,
                     "members": [str(pk) for pk in members.get(team.pk, [])]}
                    for team in catalog
                ],
            } if can_configure else None,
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


def read_daily_roster(request):
    body = json.loads(request.body)
    if not isinstance(body, dict):
        raise ValueError
    day = visit_date(body.get("date"))
    revision = body.get("revision")
    teams = body.get("teams")
    new_technicians = body.get("newTechnicians", {})
    if type(revision) is not int or revision < 0 or not isinstance(teams, list) or not isinstance(new_technicians, dict):
        raise ValueError
    if any(not re.fullmatch(r"N-[0-9a-f]{16}", code) or not isinstance(name, str)
           or not 1 <= len(name.strip()) <= 100 for code, name in new_technicians.items()):
        raise ValueError
    selections = {}
    assigned = set()
    for entry in teams:
        if not isinstance(entry, dict):
            raise ValueError
        code = entry.get("id")
        name = entry.get("newName", "")
        members = entry.get("members")
        if not isinstance(code, str) or not 1 <= len(code) <= 20 or code in selections:
            raise ValueError
        if not isinstance(name, str) or (name and (
            not name.strip() or len(name.strip()) > 80 or not re.fullmatch(r"D-[0-9a-f]{16}", code)
        )):
            raise ValueError
        if not isinstance(members, list) or any(
            not isinstance(pk, str) or (pk not in new_technicians
                and (not re.fullmatch(r"[1-9][0-9]{0,18}", pk) or int(pk) > 9223372036854775807))
            for pk in members
        ):
            raise ValueError
        member_ids = set(members)
        if len(member_ids) != len(members) or assigned & member_ids:
            raise ValidationError("기사는 같은 날 한 팀에만 배정할 수 있습니다.")
        assigned.update(member_ids)
        selections[code] = {"name": name.strip(), "members": sorted(member_ids)}
    if set(new_technicians) - assigned:
        raise ValidationError("새로 추가한 기사를 운영 팀에 선택해 주세요.")
    return day, revision, selections, {code: name.strip() for code, name in new_technicians.items()}


@require_POST
@csrf_protect
def configure_dispatch_day(request):
    if not is_local_development(request) and not request.user.has_perms(("bookings.view_booking", ROSTER_PERMISSION)):
        return JsonResponse({"message": "날짜별 팀 설정 권한이 없습니다."}, status=403)
    if request.content_type != "application/json":
        return JsonResponse({"message": "지원하지 않는 요청 형식입니다."}, status=415)
    try:
        day, revision, selections, new_technicians = read_daily_roster(request)
        if not is_local_development(request):
            if new_technicians and not request.user.has_perm(ADD_TECHNICIAN_PERMISSION):
                return JsonResponse({"message": "기사를 추가할 권한이 없습니다."}, status=403)
            if any(details["name"] for details in selections.values()) and not request.user.has_perm(ADD_DISPATCH_TEAM_PERMISSION):
                return JsonResponse({"message": "팀을 추가할 권한이 없습니다."}, status=403)
        saved_revision = save_daily_roster(day, revision, selections, new_technicians)
    except ValueError:
        return JsonResponse({"message": "방문 날짜, 팀 이름과 팀원 선택을 확인해 주세요."}, status=400)
    except ValidationError as error:
        return JsonResponse({"message": error.messages[0]}, status=409)
    except DatabaseError:
        logger.exception("Daily dispatch roster save failed")
        return JsonResponse({"message": "날짜별 팀 설정을 저장하지 못했습니다. 다시 시도해 주세요."}, status=503)
    return JsonResponse({"revision": saved_revision})
