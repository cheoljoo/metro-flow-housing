"""Monthly arrays per region, read from the hub (no download)."""

import csv
from dataclasses import dataclass

import numpy as np

from . import DATA, factors, macro
from .stations import line_name, station_name

FIELDS = ("sale_index", "jeonse_index", "sale_price_m2", "jeonse_price_m2", "trades")


@dataclass
class Panel:
    months: list      # 'YYYY-MM-01', without gaps
    regions: list     # keys with a complete sale and jeonse index
    values: dict      # field: array[region, month], nan where missing
    riders: np.ndarray  # [station, month] boardings + alightings per day, nan where the station has no figure
    member: np.ndarray  # [region, station] bool
    macro: dict         # name: array, see macro.py
    macro_newest: dict  # name: newest month stored in the hub
    factors: dict       # name: array, see factors.py
    factors_newest: dict


def month_range(first, last):
    year, month = int(first[:4]), int(first[5:7])
    out = []
    while f"{year}-{month:02d}-01" <= last:
        out.append(f"{year}-{month:02d}-01")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def days_in(month):
    year, number = int(month[:4]), int(month[5:7])
    following = np.datetime64(f"{year + number // 12}-{number % 12 + 1:02d}-01")
    return int((following - np.datetime64(month)).astype(int))


def load():
    from market_data_hub import Hub

    with open(DATA / "station_region.csv", encoding="utf-8") as handle:
        place = {row["station"]: row["region"] for row in csv.DictReader(handle)}
    hub = Hub("metro-flow-housing")
    housing = {key: hub.get("rone_apt", key) for key in hub.keys("rone_apt") if key.split("/")[0] in ("서울", "인천", "경기") and "/" in key}
    ridership = {key: hub.get("seoul_subway_monthly", key) for key in hub.keys("seoul_subway_monthly")}
    if not housing or not ridership:
        raise SystemExit("no data in the hub: run make collect-all first")
    first = min(min(d) for d in housing.values() if d)
    # both sources must have the month; a later month of only one of them is not used
    last = min(max(m for d in housing.values() for m, v in d.items() if "sale_index" in v), max(max(d) for d in ridership.values() if d))
    months = month_range(first, last)
    economy, newest = macro.load(hub, months)
    complete = [k for k, d in housing.items() if all("sale_index" in d.get(m, {}) and "jeonse_index" in d.get(m, {}) for m in months)]
    # a city is left out when its districts are in the list, so that no area counts twice
    regions = sorted(k for k in complete if not any(other.startswith(k + "/") for other in complete))
    other, other_newest = factors.load(hub, regions, months)
    hub.close()
    values = {f: np.array([[housing[r].get(m, {}).get(f, np.nan) for m in months] for r in regions]) for f in FIELDS}
    # one row per physical line and station; renamed spellings of the same one are joined
    merged = {}
    for key, series in ridership.items():
        region = place.get(key)
        if not region:
            continue
        line, name = key.split("/", 1)
        row = merged.setdefault((region, line_name(line), station_name(name)), np.zeros(len(months)))
        for i, month in enumerate(months):
            figures = series.get(month)
            if figures:
                row[i] += (figures.get("boardings", 0) + figures.get("alightings", 0)) / days_in(month)
    keys = sorted(merged)
    riders = np.array([merged[k] for k in keys])
    riders[riders < 100] = np.nan  # closed, not yet open, or a stray row of a few riders
    member = np.array([[k[0] == r or k[0].startswith(r + "/") for k in keys] for r in regions])
    return Panel(months, regions, values, riders, member, economy, newest, other, other_newest)
