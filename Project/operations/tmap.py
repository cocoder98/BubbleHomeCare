import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FULL_ADDRESS_URL = "https://apis.openapi.sk.com/tmap/geo/fullAddrGeo"
RESULT_LIMIT = 10


def search_addresses(query, app_key):
    params = urlencode({
        "version": 1, "format": "json", "addressFlag": "F00",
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
            addresses.setdefault(address, {
                "address": address,
                "building": record.get("newBuildingName") or record.get("buildingName") or "",
            })
    return list(addresses.values())
