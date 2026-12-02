"""Which 시·군·구 each station lies in: Seoul Open Data coordinates inside 2018 KOSTAT boundaries.

Writes data/station_region.csv (committed), so forecasting needs neither the network nor the boundaries.
"""

import csv
import json
import re
import urllib.parse
import urllib.request

from . import DATA

BOUNDARIES = "https://raw.githubusercontent.com/southkorea/southkorea-maps/master/kostat/2018/json/skorea-municipalities-2018-geo.json"
PROVINCE = {"11": "서울", "23": "인천", "31": "경기"}
# names in the ridership data that the station list writes differently
ALIAS = {"당고개": "불암산", "동두천 중앙": "동두천중앙", "평택지제": "지제", "한국항공대": "화전", "자양": "뚝섬유원지"}


def station_name(name):
    return re.sub(r"\(.*?\)", "", name).strip()


def line_name(line):
    return "9호선" if line.startswith("9호선") else line


def inside(x, y, ring):
    found = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            found = not found
    return found


def region_of(x, y, features):
    for feature in features:
        code = feature["properties"]["code"]
        if code[:2] not in PROVINCE:
            continue
        shape = feature["geometry"]
        polygons = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
        for polygon in polygons:
            if inside(x, y, polygon[0]) and not any(inside(x, y, hole) for hole in polygon[1:]):
                return region_key(PROVINCE[code[:2]], feature["properties"]["name"])
    return ""


def region_key(province, name):
    """The key R-ONE figures are stored under in the hub."""
    if province == "인천" and name == "남구":
        name = "미추홀구"
    if name.startswith("부천시") or name.startswith("화성시"):  # districts re-created lately: only the city has a long series
        name = name[:3]
    city = re.fullmatch(r"(.+?시)(.+구)", name)
    return "/".join([province, *(city.groups() if city else [name])])


def choose(line, name, listed):
    """Coordinates of a station among the entries of the list; stations sharing a name are told apart by line."""
    found = listed.get(ALIAS.get(name, name)) or listed.get(name)
    if not found:
        return None
    spread = max(abs(a[1] - b[1]) + abs(a[2] - b[2]) for a in found for b in found)
    if spread > 0.02:  # about 2 km: different places
        wanted = {"중앙선": ("중앙선", "경의중앙선"), "경의선": ("경의중앙선",), "공항철도 1호선": ("공항철도1호선",)}.get(line, (line,))
        found = [f for f in found if f[0] in wanted]
        if not found:
            return None
    return sum(f[1] for f in found) / len(found), sum(f[2] for f in found) / len(found)


def build():
    from market_data_hub import Hub, secret, sources

    raw = DATA / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    boundaries = raw / "municipalities-2018.json"
    if not boundaries.exists():
        with urllib.request.urlopen(BOUNDARIES, timeout=120) as response:
            boundaries.write_bytes(response.read())
    features = json.loads(boundaries.read_text(encoding="utf-8"))["features"]
    key = secret("SEOUL_OPEN_API_KEY")
    if not key:
        raise SystemExit("SEOUL_OPEN_API_KEY is not set")
    answer = sources.download(f"http://openapi.seoul.go.kr:8088/{urllib.parse.quote(key.split()[0], safe='')}/json/subwayStationMaster/1/1000/")
    listed = {}
    for row in json.loads(answer)["subwayStationMaster"]["row"]:
        listed.setdefault(station_name(row["BLDN_NM"]), []).append((row["ROUTE"], float(row["LOT"]), float(row["LAT"])))
    hub = Hub("metro-flow-housing")
    rows = []
    for item in hub.keys("seoul_subway_monthly"):
        line, name = item.split("/", 1)
        place = choose(line, station_name(name), listed)
        rows.append((item, region_of(*place, features) if place else "", "" if place else "no coordinates"))
    hub.close()
    with open(DATA / "station_region.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["station", "region", "note"])
        writer.writerows(rows)
    print(f"{len(rows)} stations, {sum(bool(r[1]) for r in rows)} inside Seoul/Incheon/Gyeonggi, "
          f"{sum(bool(r[2]) for r in rows)} without coordinates")
