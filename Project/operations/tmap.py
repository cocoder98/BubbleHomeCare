import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.core import signing

ADDRESS_SELECTION_SALT = "operations.tmap.booking-address"
FULL_ADDRESS_URL = "https://apis.openapi.sk.com/tmap/geo/fullAddrGeo"
RESULT_LIMIT = 10


def search_addresses(query, app_key):
    params = urlencode({
        "version": 1, "format": "json", "addressFlag": "F00", "coordType": "WGS84GEO",
        "fullAddr": query, "page": 1, "count": RESULT_LIMIT,
    })
    request = Request(f"{FULL_ADDRESS_URL}?{params}", headers={"appKey": app_key, "Accept": "application/json"})
    try:
        with urlopen(request, timeout=5) as response:
            payload = json.load(response)
    except HTTPError as error:
        with error:
            if error.code in (400, 404) and b"[A2C500]" in error.read(4096):
                return []
        raise
    records = payload["coordinateInfo"].get("coordinate") or []
    addresses = {}
    for record in records[:RESULT_LIMIT]:
        region = " ".join(filter(None, (record.get("city_do"), record.get("gu_gun"), record.get("eup_myun"))))
        road = record.get("newRoadName")
        building = record.get("newBuildingIndex")
        bunji = record.get("bunji")
        if road and building:
            address = f"{region} {road} {building}".strip()
        elif bunji:
            district = record.get("legalDong") or record.get("adminDong")
            parts = dict.fromkeys([*region.split(), district, record.get("ri"), bunji])
            address = " ".join(filter(None, parts))
        else:
            continue
        if region and len(address) <= 300:
            coordinates = address_coordinates(record)
            addresses.setdefault(address, {
                **({"coordinates": coordinates} if coordinates else {}),
                "address": address,
                "building": record.get("newBuildingName") or record.get("buildingName") or "",
            })
    return list(addresses.values())


def address_coordinates(record):
    for lat, lon in (("newLat", "newLon"), ("lat", "lon"), ("newLatEntr", "newLonEntr"), ("latEntr", "lonEntr")):
        try:
            latitude, longitude = float(record[lat]), float(record[lon])
        except (KeyError, ValueError, TypeError):
            continue
        if 0 < latitude <= 90 and 0 < longitude <= 180:
            return [round(latitude, 6), round(longitude, 6)]


def selected_address(payload):
    token = payload.get("addressSelectionToken") if isinstance(payload, dict) else None
    if not isinstance(token, str) or len(token) > 2048:
        return None
    try:
        selection = signing.loads(token, salt=ADDRESS_SELECTION_SALT, max_age=86400)
    except signing.BadSignature:
        return None
    # Existing tokens carry only the address.
    if isinstance(selection, str):
        selection = {"address": selection}
    if isinstance(selection, dict) and selection.get("address") == payload.get("visitAddress"):
        return selection
    return None
