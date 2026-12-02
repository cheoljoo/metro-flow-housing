"""Inputs of the second analysis: regional supply, regional loans and land prices, and housing rules. Read from the hub."""

import warnings

import numpy as np

from . import extra, policy
from .macro import PAD, aligned, monthly_flow, shift

SUPPLY = ("completions_yoy", "starts_pipeline", "permits_yoy", "local_unsold_level", "local_unsold_yoy", "province_unsold_yoy")
LOCAL = ("area_loan_yoy", "land_price3")
POLICY = ("zone_adjusted", "zone_speculative", "zone_permit", "zone_change6", "zone_ltv_cut", "ltv_regulated",
          "dsr_stage", "stress_dsr_stage", "loan_cap", "policy_net6", "tax_net12")
NAMES = SUPPLY + LOCAL + POLICY
LABELS = {
    "completions_yoy": "시도 준공(입주) 물량 증감", "starts_pipeline": "2~3년 전 착공 증감(곧 입주할 물량)", "permits_yoy": "시도 아파트 인허가 증감",
    "local_unsold_level": "시군구 미분양(많고 적음)", "local_unsold_yoy": "시군구 미분양 증감", "province_unsold_yoy": "시도 미분양 증감",
    "area_loan_yoy": "시도 주택관련대출 증감", "land_price3": "시도 지가 변동(3개월)",
    "zone_adjusted": "조정대상지역", "zone_speculative": "투기과열지구", "zone_permit": "토지거래허가구역", "zone_change6": "규제지역 지정·해제(6개월 변화)",
    "zone_ltv_cut": "투기과열지구의 LTV 축소 폭", "ltv_regulated": "투기과열지구 LTV 한도", "dsr_stage": "DSR 단계", "stress_dsr_stage": "스트레스 DSR 단계",
    "loan_cap": "주담대 금액 한도 시행", "policy_net6": "대책 방향(6개월, +강화)", "tax_net12": "세금 방향(12개월, +강화)",
}
SUPPLY_LAG = 2  # months until R-ONE publishes supply figures
FIELD_NAMES = {"completions": "준공", "starts": "착공", "permits_ytd": "아파트 인허가", "unsold": "미분양"}


def province_of(region):
    return region.split("/")[0]


def load(hub, regions, months):
    """({name: array}, {description: newest month stored})."""
    def series(source, key, field):
        return {m: v[field] for m, v in hub.get(source, key).items() if field in v}

    out, newest = {}, {}
    for area in extra.AREAS:
        for field in ("completions", "starts", "permits_ytd", "unsold"):
            figures = series("rone_supply", area, field)
            if not figures:
                raise SystemExit(f"no rone_supply {area} {field} in the hub: run make collect-all")
            newest[f"R-ONE {area} {FIELD_NAMES[field]}"] = max(figures)
            out[f"{field}:{area}"] = aligned(monthly_flow(figures) if field == "permits_ytd" else figures, months)
        for kind in ("loans", "land"):
            key, _, label = extra.ECOS[f"{kind}_{area}"]
            figures = series("ecos", key, "value")
            newest[label] = max(figures)
            out[f"{kind}:{area}"] = aligned(figures, months)
    # unsold homes are published by city; its districts share the figure
    out["unsold"] = np.array([aligned(series("rone_supply", "/".join(r.split("/")[:2]), "unsold"), months) for r in regions])
    zones = [hub.get(policy.SOURCE, r) for r in regions]
    if not all(zones):
        raise SystemExit("the housing rules are not in the hub: run make policy")
    for zone in policy.ZONES:
        out[zone] = np.array([aligned({m: v[zone] for m, v in z.items()}, months) for z in zones])
    national = hub.get(policy.SOURCE, "national")
    for name in policy.LEVELS + policy.EVENTS:
        out[name] = aligned({m: v[name] for m, v in national.items()}, months)
    return out, newest


def features(data, regions, t):
    """array[region, NAMES] for forecasts made at panel month t."""
    def window(x, back, width):
        end = PAD + t - back
        return x[..., end - width + 1:end + 1]

    def growth(x, lag, width=12, apart=12):
        return np.log(window(x, lag, width).sum(axis=-1) / window(x, lag + apart, width).sum(axis=-1))

    def at(x, back=0):
        return x[..., PAD + t - back]

    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        province = {}
        for area in extra.AREAS:
            unsold = data[f"unsold:{area}"]
            province[area] = [
                growth(data[f"completions:{area}"], SUPPLY_LAG),
                growth(data[f"starts:{area}"], SUPPLY_LAG + 24),
                growth(data[f"permits_ytd:{area}"], SUPPLY_LAG),
                np.log((at(unsold, SUPPLY_LAG) + 1) / (at(unsold, SUPPLY_LAG + 12) + 1)),
                np.log(at(data[f"loans:{area}"], 2) / at(data[f"loans:{area}"], 14)),
                window(data[f"land:{area}"], 1, 3).sum(),
            ]
        mine = np.array([province[province_of(r)] for r in regions])
        now, before = at(data["unsold"], SUPPLY_LAG), at(data["unsold"], SUPPLY_LAG + 12)
        strict = sum(data[z] for z in policy.ZONES)
        same = np.ones(len(regions))
        columns = {
            "completions_yoy": mine[:, 0], "starts_pipeline": mine[:, 1], "permits_yoy": mine[:, 2],
            "local_unsold_level": np.log(now + 1), "local_unsold_yoy": np.log((now + 1) / (before + 1)), "province_unsold_yoy": mine[:, 3],
            "area_loan_yoy": mine[:, 4], "land_price3": mine[:, 5],
            "zone_adjusted": at(data["adjusted"]), "zone_speculative": at(data["speculative"]), "zone_permit": at(data["landpermit"]),
            "zone_change6": at(strict) - at(strict, 6),
            "zone_ltv_cut": at(data["speculative"]) * (70 - at(data["ltv_regulated"])),
            "ltv_regulated": at(data["ltv_regulated"]) * same, "dsr_stage": at(data["dsr_stage"]) * same,
            "stress_dsr_stage": at(data["stress_dsr_stage"]) * same, "loan_cap": float(at(data["mortgage_cap_eok"]) > 0) * same,
            "policy_net6": window(data["policy"], 0, 6).sum() * same, "tax_net12": window(data["tax"], 0, 12).sum() * same,
        }
    return np.column_stack([columns[name] for name in NAMES])
