import json
import re
from datetime import date
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from .services import BookingError


SIGNING_SALT = "booking-dispatch-tms"
start_lock = Lock()


def tms_request(action, **params):
    query = urlencode({"appKey": settings.TMAP_TMS_APP_KEY, **params})
    request = Request(f"https://apis.openapi.sk.com/tms/{action}?{query}",
                      headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=8) as response:
            result = json.load(response)
    except HTTPError as error:
        if error.code in (401, 403):
            raise BookingError("T map TMS 앱 키의 배차 권한을 확인해 주세요.", 502) from error
        raise BookingError("T map TMS 요청에 실패했습니다.", 502) from error
    except (URLError, TimeoutError, ValueError) as error:
        raise BookingError("T map TMS 응답을 받지 못했습니다.", 502) from error

    if not isinstance(result, dict):
        raise BookingError("T map TMS 응답 형식이 올바르지 않습니다.", 502)
    code = str(result.get("resultCode"))
    if code == "4003" and action == "allocationData":
        return None
    if code != "200":
        raise BookingError(f"T map TMS가 요청을 완료하지 못했습니다 (코드 {code}).", 502)
    return result


def start_dispatch(payload):
    ids = payload.get("reservations")
    people = payload.get("people")
    visit_date = payload.get("visitDate")
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 100
            or any(not isinstance(item, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,40}", item) for item in ids)
            or len(set(ids)) != len(ids)
            or type(people) is not int or not 1 <= people <= min(len(ids), 15)
            or not isinstance(visit_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", visit_date)):
        raise BookingError("선택한 예약과 배정 인원수를 확인해 주세요.")
    date.fromisoformat(visit_date)

    request_key = json.dumps([visit_date, people, sorted(ids)])
    cache_key = f"dispatch-tms:{signing.Signer(salt=SIGNING_SALT).signature(request_key)}"
    with start_lock:
        submission = cache.get(cache_key)
        if not submission:
            centers = tms_request("centerList").get("resultData", [])
            vehicles = tms_request("vehicleList").get("resultData", [])
            if not centers or not vehicles:
                raise BookingError("TMS 프로젝트에 출발 센터와 기사별 차량을 등록해 주세요.", 409)
            if len(vehicles) != people:
                raise BookingError(f"TMS 프로젝트에 입력한 인원수와 같은 차량 {people}대를 등록해 주세요.", 409)
            vehicle_ids = {str(vehicle["vehicleId"]) for vehicle in vehicles if vehicle.get("vehicleId") is not None}
            if len(vehicle_ids) != people:
                raise BookingError("TMS 등록 차량의 ID를 확인해 주세요.", 502)
            orders = tms_request("orderList").get("resultData", [])
            order_ids = [str(order.get("orderId")) for order in orders]
            if len(order_ids) != len(ids) or set(order_ids) != set(ids):
                raise BookingError("TMS에 이번에 선택한 예약만 배송지로 등록하고 배송지 ID를 예약번호와 맞춰 주세요.", 409)
            result = tms_request("allocation", allocationType="1",
                                 startTime=settings.TMAP_TMS_START_TIME, centerReturnYn="N")
            mapping_key = result.get("mappingKey")
            if not isinstance(mapping_key, str) or not mapping_key:
                raise BookingError("TMS 배차 결과의 조회 키를 받지 못했습니다.", 502)
            submission = {"key": mapping_key, "vehicles": sorted(vehicle_ids)}
            cache.set(cache_key, submission, timeout=120)

    token = signing.dumps({**submission, "reservations": ids}, salt=SIGNING_SALT)
    return JsonResponse({"token": token}, status=202)


def dispatch_result(token):
    try:
        query = signing.loads(token, salt=SIGNING_SALT, max_age=300)
    except signing.BadSignature as error:
        raise BookingError("배차 결과 조회 시간이 지났습니다. 다시 요청해 주세요.") from error

    result = tms_request("allocationData", routeYn="Y", mappingKey=query["key"])
    if result is None:
        return JsonResponse({"pending": True}, status=202)

    ids = set(query["reservations"])
    vehicle_ids = set(query["vehicles"])
    assigned = set()
    routes = result.get("vehicleList")
    if not isinstance(routes, list):
        raise BookingError("TMS 배차 결과에서 차량별 방문 목록을 읽을 수 없습니다.", 502)

    plans = []
    seen_vehicles = set()
    for route in routes:
        vehicle_id = str(route.get("vehicleId"))
        if vehicle_id not in vehicle_ids:
            continue
        if vehicle_id in seen_vehicles:
            raise BookingError("TMS 배차 결과에 같은 차량이 중복되었습니다.", 502)
        seen_vehicles.add(vehicle_id)
        reservations = []
        for order in route.get("orderList", []):
            booking_id = str(order.get("orderId"))
            if booking_id not in ids or booking_id in assigned:
                raise BookingError("TMS 배차 결과와 선택한 예약이 일치하지 않습니다.", 502)
            assigned.add(booking_id)
            reservations.append(booking_id)
        if reservations:
            plans.append({"reservations": reservations, "suggestedTechnician": route.get("vehicleName")})

    plans.extend({"reservations": []} for _ in range(len(vehicle_ids) - len(plans)))
    return JsonResponse({"routes": plans, "unassigned": sorted(ids - assigned)})


@require_POST
@csrf_protect
def optimize_dispatch(request):
    # The current admin screen is a local browser demo without sign-in.
    host = request.get_host()
    local_host = re.fullmatch(r"(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?", host)
    if not settings.DEBUG or not local_host or request.META.get("REMOTE_ADDR") not in ("127.0.0.1", "::1"):
        return JsonResponse({"message": "TMS 배정은 로컬 관리자 데모에서 사용할 수 있습니다."}, status=403)
    if not settings.TMAP_TMS_APP_KEY:
        return JsonResponse({"message": "서버에 T map TMS 앱 키를 설정해 주세요."}, status=503)
    if request.content_type != "application/json" or len(request.body) > 8192:
        return JsonResponse({"message": "배차 요청 형식을 확인해 주세요."}, status=400)
    try:
        payload = json.loads(request.body)
        if not isinstance(payload, dict):
            raise BookingError("배차 요청 내용을 확인해 주세요.")
        token = payload.get("token")
        return dispatch_result(token) if isinstance(token, str) else start_dispatch(payload)
    except BookingError as error:
        return JsonResponse({"message": str(error)}, status=error.status)
    except (ValueError, TypeError, AttributeError):
        return JsonResponse({"message": "배차 요청 또는 TMS 응답 형식을 확인해 주세요."}, status=400)
