"""How each input goes along with the price change that followed. Association, not proof of cause."""

import numpy as np

from . import factors, model, policy
from .macro import NAMES as ECONOMY, PAD

LABELS = {
    "ret1": "지난 1개월 집값 변화", "ret3": "지난 3개월 집값 변화", "ret12": "지난 12개월 집값 변화", "jeonse3": "지난 3개월 전셋값 변화",
    "jeonse12": "지난 12개월 전셋값 변화", "jeonse_ratio": "전세가율", "trade_heat": "최근 거래가 평소보다 많은 정도", "market3": "수도권 전체 3개월 흐름",
    "market12": "수도권 전체 12개월 흐름", "riders_yoy3": "지하철 승하차 증감(3개월)", "riders_yoy12": "지하철 승하차 증감(12개월)",
    "riders_vs_market": "다른 지역보다 승하차가 더 는 정도", "riders_accel": "승하차 증가의 빨라짐", "rate_level": "기준금리 수준", "rate_chg6": "기준금리 6개월 변화",
    "rate_chg12": "기준금리 12개월 변화", "mortgage_level": "주담대 금리 수준", "mortgage_chg6": "주담대 금리 6개월 변화", "bond_chg3": "국고채 1년 금리 3개월 변화",
    "loan_yoy": "전국 주택관련대출 증감(1년)", "loan_3m": "전국 주택관련대출 증감(3개월)", "permits_recent": "전국 인허가 증감", "permits_pipeline": "2~3년 전 전국 인허가 증감",
    "unsold_level": "수도권 미분양 수준", "unsold_yoy": "수도권 미분양 증감", **factors.LABELS,
}
CALM = ("2020", "2021", "2022", "2023")  # years whose ridership comparisons the epidemic distorted
GROUPS = {"가격·거래": model.PRICE, "지하철": model.RIDERS, "금리·대출·인허가(전국)": ECONOMY, "지역 공급·대출·지가": factors.SUPPLY + factors.LOCAL,
          "규제·LTV·DSR·세금": factors.POLICY}


def correlation(x, y):
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 30 or x[ok].std() < 1e-12 or y[ok].std() < 1e-12:
        return np.nan
    return float(np.corrcoef(x[ok], y[ok])[0, 1])


def residual(values, basis):
    design = np.column_stack([basis, np.ones(len(basis))])
    return values - design @ np.linalg.lstsq(design, values, rcond=None)[0]


def with_range(x, y, years, draws=500, seed=0):
    """(correlation, 5%, 95%) resampling whole years."""
    names = np.unique(years)
    rows = [np.flatnonzero(years == n) for n in names]
    rng = np.random.default_rng(seed)
    found = []
    for _ in range(draws):
        take = np.concatenate([rows[i] for i in rng.integers(0, len(names), len(names))])
        found.append(correlation(x[take], y[take]))
    found = np.array(found)[np.isfinite(found)]
    low, high = np.quantile(found, [0.05, 0.95]) if len(found) else (np.nan, np.nan)
    return correlation(x, y), float(low), float(high)


def correlations(panel, cases):
    """Per input: how it goes with the change h months later, alone and after removing what recent prices already say."""
    origins = [t for t in cases.y]
    x = np.vstack([cases.x[t][cases.usable[t]] for t in origins])
    y = np.concatenate([cases.y[t][cases.usable[t]] for t in origins])
    years = np.concatenate([[panel.months[t][:4]] * int(cases.usable[t].sum()) for t in origins])
    basis = x[:, [model.ALL.index(n) for n in ("ret1", "ret3", "ret12")]]
    left = residual(y, basis)
    out = []
    for group, names in GROUPS.items():
        for name in names:
            column = x[:, model.ALL.index(name)]
            quiet = ~np.isin(years, CALM)
            alone = with_range(column, y, years)
            beyond = with_range(residual(column, basis), left, years) if name not in ("ret1", "ret3", "ret12") else (np.nan,) * 3
            tidy = lambda values: [None if not np.isfinite(v) else round(float(v), 3) for v in values]
            without = tidy([correlation(column[quiet], y[quiet])])[0]
            out.append({"name": name, "label": LABELS[name], "group": group, "alone": tidy(alone), "beyond": tidy(beyond), "without_covid": without})
    return out


def zone_events(panel, before=6, after=6):
    """Price change of regions around the month their designation count rose or fell, minus the average of all regions."""
    sale = panel.values["sale_index"]
    strict = sum(panel.factors[z] for z in policy.ZONES)[:, PAD:]
    found = {"지정·강화": [], "해제·완화": []}
    for t in range(max(before, 1), len(panel.months) - after):
        step = strict[:, t] - strict[:, t - 1]
        for kind, chosen in (("지정·강화", step > 0), ("해제·완화", step < 0)):
            for r in np.flatnonzero(chosen):
                prior = sale[:, t - 1] / sale[:, t - 1 - before] if t - 1 - before >= 0 else None
                if prior is None:
                    continue
                later = sale[:, t + after] / sale[:, t]
                found[kind].append((panel.months[t], (prior[r] - prior.mean()) * 100, (later[r] - later.mean()) * 100))
    out = []
    for kind, events in found.items():
        if events:
            out.append({"kind": kind, "count": len(events), "dates": len({e[0] for e in events}), "months": before,
                        "before": round(float(np.mean([e[1] for e in events])), 2), "after": round(float(np.mean([e[2] for e in events])), 2)})
    return out
