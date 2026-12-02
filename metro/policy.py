"""Housing rules from data/policy/*.csv as monthly figures, kept in the hub as 'kr_housing_policy'.

zones: a partial designation counts 0.5 and a partial release is ignored; a month shows the state on its last day.
"""

import csv

from . import DATA
from .macro import PAD, shift

SOURCE = "kr_housing_policy"
ZONES = ("adjusted", "speculative", "landpermit")
LEVELS = ("ltv_regulated", "dsr_stage", "stress_dsr_stage", "mortgage_cap_eok")  # a value that holds until changed
EVENTS = ("policy", "tax")  # +1 tightening, -1 easing, in the month it was announced
FIRST = shift("2015-01-01", -PAD)


def read(name):
    with open(DATA / "policy" / f"{name}.csv", encoding="utf-8") as handle:
        return sorted(csv.DictReader(handle), key=lambda r: r["effective_date"])


def months_until(last):
    month = FIRST
    while month <= last:
        yield month
        month = shift(month, 1)


def zone_figures(rows, region, last):
    """{month: {zone: 0 | 0.5 | 1}} of one region."""
    state = dict.fromkeys(ZONES, 0.0)
    mine = [r for r in rows if r["region"] == region]
    out, at = {}, 0
    for month in months_until(last):
        while at < len(mine) and mine[at]["effective_date"][:7] <= month[:7]:
            row, partial = mine[at], mine[at]["verified"].startswith("partial")
            if row["action"] == "release":
                if not partial:
                    state[row["zone_type"]] = 0.0
            else:
                state[row["zone_type"]] = max(state[row["zone_type"]], 0.5 if partial else 1.0)
            at += 1
        out[month] = dict(state)
    return out


def national_figures(rows, last):
    out, level, at = {}, dict.fromkeys(LEVELS, 0.0), 0
    for month in months_until(last):
        events = dict.fromkeys(EVENTS, 0.0)
        while at < len(rows) and rows[at]["effective_date"][:7] <= month[:7]:
            row = rows[at]
            if row["variable"] in level:
                level[row["variable"]] = float(row["value"])
            elif row["variable"] in events and row["effective_date"][:7] == month[:7]:
                events[row["variable"]] += float(row["value"])
            at += 1
        out[month] = {**level, **events}
    return out


def store(today=None):
    import datetime as dt

    from market_data_hub import Hub

    last = (today or dt.date.today()).strftime("%Y-%m-01")
    zones, national = read("zones"), read("national")
    with open(DATA / "station_region.csv", encoding="utf-8") as handle:
        regions = {r["region"] for r in csv.DictReader(handle) if r["region"]}
    regions |= {r["region"] for r in zones}
    hub = Hub("metro-flow-housing")
    # every region with housing figures, so that "never designated" is stored as zero rather than missing
    regions |= {k for k in hub.keys("rone_apt") if k.split("/")[0] in ("서울", "인천", "경기") and "/" in k}
    changed = 0
    with hub.bulk():
        for region in sorted(regions):
            figures = zone_figures(zones, region, last)
            changed += hub.put(SOURCE, region, [(m, z, v) for m, values in figures.items() for z, v in values.items()], kind="policy")
        figures = national_figures(national, last)
        changed += hub.put(SOURCE, "national", [(m, k, v) for m, values in figures.items() for k, v in values.items()], kind="policy")
    hub.close()
    print(f"{SOURCE}: {len(regions)} regions and national until {last[:7]}, {changed} values changed")
