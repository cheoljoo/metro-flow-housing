"""Housing rules from data/policy/*.csv as monthly figures, kept in the hub as 'kr_housing_policy'.

zones: a partial designation counts 0.5 and a partial release is ignored; a month shows the state on its last day.
"""

import csv

from . import DATA
from .macro import shift

SOURCE = "kr_housing_policy"
ZONES = ("adjusted", "speculative", "landpermit")
LEVELS = ("ltv_regulated", "dsr_stage", "stress_dsr_stage", "mortgage_cap_eok")  # a value that holds until changed
EVENTS = ("policy", "tax")  # +1 tightening, -1 easing, in the month it was announced
FIRST = "2015-01-01"  # the rules were looked up from here on; nothing earlier is stored, as that would read as "no rule"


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


# field: (name, unit, meaning)
MEANING = {
    "adjusted": ("조정대상지역", "0/0.5/1", "시군구. 집값이 빨리 올라 대출·세금·청약 규칙을 더 엄하게 하는 지역. 1 지정, 0.5 일부만 지정, 0 아님"),
    "speculative": ("투기과열지구", "0/0.5/1", "시군구. 조정대상지역보다 더 엄한 규제 지역. 값의 뜻은 조정대상지역과 같음"),
    "landpermit": ("토지거래허가구역", "0/0.5/1", "시군구. 그 안의 부동산을 사려면 관청 허가가 필요. 시군구 전체 단위의 지정만 담음"),
    "ltv_regulated": ("투기과열지구 LTV 한도", "%", "key national. 투기과열지구에서 일반 무주택 구입자가 집값의 몇 %까지 빌릴 수 있는지의 대표값"),
    "ltv_other": ("수도권 비규제지역 LTV 한도", "%", "key national. 규제지역이 아닌 수도권의 대표값. event 표에만 있고 월별 값은 저장하지 않음"),
    "dsr_stage": ("차주단위 DSR 단계", "0~3", "key national. 소득 대비 빚 갚는 돈의 규칙. 0 시행 전, 숫자가 클수록 적용 대상이 넓음"),
    "stress_dsr_stage": ("스트레스 DSR 단계", "0~3", "key national. 금리가 오를 것까지 가정해 한도를 계산하는 규칙의 단계"),
    "mortgage_cap_eok": ("수도권·규제지역 주택담보대출 금액 한도", "억원", "key national. 집을 살 때 빌릴 수 있는 최대 금액의 대표값. 0 은 절대 한도 없음"),
    "policy": ("대책의 방향", "+1/-1", "key national. 주요 부동산·대출 대책: +1 강화, -1 완화. observation 은 그 달의 합"),
    "tax": ("주택 세금의 방향", "+1/-1", "key national. 취득세·종부세·양도세의 큰 변화: +1 강화, -1 완화. observation 은 그 달의 합"),
}
ACTION = {"designate": "지정", "release": "해제"}


def event_rows(zones, national):
    """(region or national, date, field, change, value, text, url, checked) for the hub's event table."""
    out = [(r["region"], r["effective_date"], r["zone_type"], r["action"], 1.0 if r["action"] == "designate" else 0.0,
            f"{MEANING[r['zone_type']][0]} {ACTION[r['action']]}", r["source_url"], r["verified"]) for r in zones]
    last = {}
    for r in national:
        name, value = r["variable"], float(r["value"])
        if name in EVENTS:
            change, words = "tighten" if value > 0 else "ease", r["note"]
        else:
            change = "set"
            before = f"{last[name]:g} → " if name in last else "처음 값 "
            words = f"{MEANING[name][0]} {before}{value:g}: {r['note']}"
            last[name] = value
        out.append(("national", r["effective_date"], name, change, value, words, r["source_url"], r["verified"]))
    return out


def indicator_rows(zones, national):
    """(field, name, category, unit, provider, symbol, meaning with an example of how it changed)."""
    out = []
    for field, (name, unit, meaning) in MEANING.items():
        if field in ZONES:
            mine = [r for r in zones if r["zone_type"] == field]
            region = "서울/강남구" if any(r["region"] == "서울/강남구" for r in mine) else mine[0]["region"] if mine else ""
            steps = [f"{r['effective_date']} {ACTION[r['action']]}" for r in mine if r["region"] == region]
            example = f"예({region}): " + " → ".join(steps) if steps else "예: 기록 없음"
        elif field in EVENTS:
            mine = [r for r in national if r["variable"] == field]
            example = f"예(전체 {len(mine)}건 중 최근): " + " / ".join(f"{r['effective_date']} {float(r['value']):+g} {r['note']}" for r in mine[-4:])
        else:
            example = "변화: " + " → ".join(f"{r['effective_date']} {float(r['value']):g}" for r in national if r["variable"] == field)
        out.append((field, name, "policy", unit, "metro-flow-housing data/policy (AI 정리, 근거는 event 표)", "", f"{meaning}. {example}"))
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
    events = hub.put_events(SOURCE, event_rows(zones, national))
    meanings = hub.put_indicators(SOURCE, indicator_rows(zones, national))
    hub.close()
    print(f"{SOURCE}: {len(regions)} regions and national until {last[:7]}, {changed} values, {events} events, {meanings} descriptions changed")
