"""Interest rates, housing loans and supply: series other projects keep in the hub (Bank of Korea ECOS). Read only.

A figure enters a forecast made at month t only from the month it would have been published by.
"""

import numpy as np

PAD = 60  # months kept before the panel starts, for changes over past years
FILL = 3  # a series that is late may repeat its last figure for this many months
# name: (ECOS key, months until published, what it is)
SERIES = {
    "base": ("722Y001/M/0101000", 0, "한국은행 기준금리"),
    "bond1": ("721Y001/M/5030000", 0, "국고채 1년 금리"),
    "mortgage": ("121Y006/M/BECBLA0302", 1, "주택담보대출 금리(신규취급액)"),
    "loans": ("151Y005/M/11100A0", 2, "예금취급기관 주택관련대출 잔액"),
    "permits": ("901Y105/M/ALL", 2, "주택건설 인허가 실적(전국)"),
    "unsold": ("901Y074/M/I410R", 2, "수도권 미분양 주택"),
}
NAMES = ("rate_level", "rate_chg6", "rate_chg12", "mortgage_level", "mortgage_chg6", "bond_chg3",
         "loan_yoy", "loan_3m", "permits_recent", "permits_pipeline", "unsold_level", "unsold_yoy")


def shift(month, k):
    year, number = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + k, 12)
    return f"{year}-{number + 1:02d}-01"


def monthly_flow(cumulative):
    """The permits table counts from January of each year: {month: value} of the month alone."""
    out = {}
    for month, value in cumulative.items():
        before = cumulative.get(shift(month, -1))
        if month[5:7] == "01":
            out[month] = value
        elif before is not None:
            out[month] = value - before
    return out


def aligned(figures, months):
    """Array over PAD months before the panel and the panel itself, late months filled for at most FILL months."""
    out = np.full(PAD + len(months), np.nan)
    last, age = np.nan, FILL
    for i in range(len(out)):
        value = figures.get(shift(months[0], i - PAD))
        if value is not None:
            last, age = value, 0
        else:
            age += 1
        if age <= FILL:
            out[i] = last
    return out


def load(hub, months):
    """({name: aligned array}, {name: newest month stored})."""
    arrays, newest = {}, {}
    for name, (key, _, label) in SERIES.items():
        figures = {m: v["value"] for m, v in hub.get("ecos", key).items() if "value" in v}
        if not figures:
            raise SystemExit(f"the hub has no ECOS series {key} ({label}); it is collected by other projects")
        newest[name] = max(figures)
        arrays[name] = aligned(monthly_flow(figures) if name == "permits" else figures, months)
    return arrays, newest


def features(macro, t):
    """The NAMES values for a forecast made at panel month t."""
    def at(name, back=0):
        return macro[name][PAD + t - SERIES[name][1] - back]

    def year(name, back):
        end = PAD + t - SERIES[name][1] - back
        return macro[name][end - 11:end + 1].sum()

    with np.errstate(invalid="ignore", divide="ignore"):
        return np.array([
            at("base"), at("base") - at("base", 6), at("base") - at("base", 12),
            at("mortgage"), at("mortgage") - at("mortgage", 6), at("bond1") - at("bond1", 3),
            np.log(at("loans") / at("loans", 12)), np.log(at("loans") / at("loans", 3)),
            np.log(year("permits", 0) / year("permits", 12)),
            # homes permitted two to three years ago are the ones being completed about now
            np.log(year("permits", 22) / year("permits", 34)),
            np.log(at("unsold")), np.log(at("unsold") / at("unsold", 12)),
        ])
