"""Forecast of the sale index change h months ahead, and its walk-forward test.

Every figure used for a forecast made at month t is dated t or earlier, and a model tested at t is fitted only on
cases whose outcome was already known at t (origin + h <= t).
"""

import warnings
from dataclasses import dataclass

import numpy as np

from . import factors, macro

HORIZONS = (3, 6, 12)
TEST_FROM = "2019-01-01"
PENALTY = 10.0  # ridge penalty on standardised features, fixed in advance (not tuned on the test)
PRICE = ("ret1", "ret3", "ret12", "jeonse3", "jeonse12", "jeonse_ratio", "trade_heat", "market3", "market12")
RIDERS = ("riders_yoy3", "riders_yoy12", "riders_vs_market", "riders_accel")
ECONOMY = macro.NAMES
ALL = PRICE + RIDERS + ECONOMY + factors.NAMES
EVERY = ALL
PENALTIES = (1.0, 10.0, 100.0, 1000.0)


@dataclass(frozen=True)
class Study:
    inputs: tuple    # every column a case needs to take part
    fitted: dict     # model: its ridge inputs
    models: dict     # model: name shown
    effects: dict    # name: (without, with): what adding a group of inputs does to the error
    optimised: bool = False


# 1: the question the project started with
SUBWAY = Study(
    inputs=PRICE + RIDERS,
    fitted={"price": PRICE, "subway": PRICE + RIDERS},
    models={"flat": "변화 없음", "trend": "최근 3개월 추세 연장", "price": "가격·전세·거래량", "subway": "가격·전세·거래량 + 지하철"},
    effects={"subway": ("price", "subway")})
# 2: with money, supply and rules, and the search for the best combination
FACTORS = Study(
    inputs=ALL,
    fitted={"price": PRICE, "subway": PRICE + RIDERS, "macro": PRICE + ECONOMY, "supply": PRICE + factors.SUPPLY + factors.LOCAL,
            "policy": PRICE + factors.POLICY, "all": ALL},
    models={"flat": "변화 없음", "trend": "최근 3개월 추세 연장", "price": "가격·전세·거래량(기준)", "subway": "+ 지하철",
            "macro": "+ 금리·대출·인허가", "supply": "+ 지역 공급·대출·지가", "policy": "+ 규제·LTV·DSR·세금", "all": "전부 (선형)",
            "boost": "전부 (비선형, 부스팅)", "auto": "월별 자동 선택"},
    effects={"subway": ("price", "subway"), "macro": ("price", "macro"), "supply": ("price", "supply"), "policy": ("price", "policy"),
             "all": ("price", "all"), "boost": ("price", "boost"), "auto": ("price", "auto")},
    optimised=True)
STUDIES = {"a": SUBWAY, "b": FACTORS}
VALIDATION = 24  # the automatic choice looks at this many latest months whose outcome was known
LEAST = 6


def change(x, t, k):
    return np.log(x[:, t] / x[:, t - k])


def same_station_growth(panel, t, width):
    """Log growth against the same months a year before, over the stations that have both: openings do not count."""
    if t - 12 - width + 1 < 0:
        return np.full(len(panel.regions), np.nan)
    now = panel.riders[:, t - width + 1:t + 1]
    before = panel.riders[:, t - 12 - width + 1:t - 11]
    both = ~np.isnan(now).any(axis=1) & ~np.isnan(before).any(axis=1)
    a = panel.member[:, both] @ now[both].sum(axis=1)
    b = panel.member[:, both] @ before[both].sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(b > 0, np.log(a / b), np.nan)


def features(panel, t):
    """array[region, feature] for forecasts made at month index t >= 24."""
    v = panel.values
    sale, jeonse, trades = v["sale_index"], v["jeonse_index"], v["trades"]
    market3, market12 = change(sale, t, 3), change(sale, t, 12)
    with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # a region without any trade figure stays nan
        ratio = v["jeonse_price_m2"][:, t] / v["sale_price_m2"][:, t]
        heat = np.log((np.nanmean(trades[:, t - 2:t + 1], axis=1) + 1) / (np.nanmean(trades[:, t - 23:t + 1], axis=1) + 1))
    r3, r12, earlier = same_station_growth(panel, t, 3), same_station_growth(panel, t, 12), same_station_growth(panel, t - 3, 3)
    columns = {
        "ret1": change(sale, t, 1), "ret3": market3, "ret12": market12,
        "jeonse3": change(jeonse, t, 3), "jeonse12": change(jeonse, t, 12), "jeonse_ratio": ratio, "trade_heat": heat,
        "market3": np.full(len(panel.regions), market3.mean()), "market12": np.full(len(panel.regions), market12.mean()),
        "riders_yoy3": r3, "riders_yoy12": r12,
        "riders_vs_market": r3 - np.nanmean(r3) if np.isfinite(r3).any() else r3,
        "riders_accel": r3 - earlier,
    }
    for name, value in zip(ECONOMY, macro.features(panel.macro, t)):
        columns[name] = np.full(len(panel.regions), value)  # the same for every region
    others = factors.features(panel.factors, panel.regions, t)
    for i, name in enumerate(factors.NAMES):
        columns[name] = others[:, i]
    return np.column_stack([columns[name] for name in ALL])


def fit(x, y, penalty=PENALTY):
    mean, scale = x.mean(axis=0), x.std(axis=0)
    scale[scale == 0] = 1.0
    z = (x - mean) / scale
    weights = np.linalg.solve(z.T @ z + penalty * np.eye(z.shape[1]), z.T @ (y - y.mean()))
    return mean, scale, weights, y.mean()


def predict(model, x):
    mean, scale, weights, level = model
    return (x - mean) / scale @ weights + level


class Cases:
    """Features and outcomes of every (origin, region) with all inputs of the study present, for one horizon."""

    def __init__(self, panel, h, study=SUBWAY):
        sale = panel.values["sale_index"]
        self.h, self.study, self.start = h, study, 27  # 12 months of growth + 12 months of sums + 3 for the acceleration
        needed = [ALL.index(i) for i in study.inputs]
        self.x = {t: features(panel, t) for t in range(self.start, len(panel.months))}
        self.usable = {t: np.isfinite(x[:, needed]).all(axis=1) for t, x in self.x.items()}
        self.y = {t: np.log(sale[:, t + h] / sale[:, t]) for t in self.x if t + h < len(panel.months)}
        self._made, self._candidates, self.picked, self.boost_made = {}, {}, {}, {}

    def training(self, t, columns):
        origins = [s for s in self.y if s + self.h <= t]
        if not origins:
            return None
        x = np.vstack([self.x[s][self.usable[s]][:, columns] for s in origins])
        return (x, np.concatenate([self.y[s][self.usable[s]] for s in origins])) if len(x) else None

    def fitted(self, t, inputs, penalty=PENALTY):
        columns = [ALL.index(i) for i in inputs]
        values = np.full(len(self.usable[t]), np.nan)
        known = self.training(t, columns)
        if known:
            values[self.usable[t]] = predict(fit(*known, penalty), self.x[t][self.usable[t]][:, columns])
        return values

    def boosted(self, t):
        if t in self.boost_made:  # fitted ahead by parallel.fit_boosted
            return self.boost_made[t]
        from sklearn.ensemble import HistGradientBoostingRegressor

        values = np.full(len(self.usable[t]), np.nan)
        known = self.training(t, list(range(len(ALL))))
        if known:
            learner = HistGradientBoostingRegressor(max_depth=3, max_iter=150, learning_rate=0.05, min_samples_leaf=200,
                                                    l2_regularization=1.0, early_stopping=False, random_state=0)
            values[self.usable[t]] = learner.fit(*known).predict(self.x[t][self.usable[t]])
        return values

    def candidates(self, t):
        """{(inputs, penalty): forecast} among which the automatic model chooses."""
        if t not in self._candidates:
            found = {("flat", 0): np.where(self.usable[t], 0.0, np.nan),
                     ("trend", 0): np.where(self.usable[t], self.x[t][:, PRICE.index("ret3")] * self.h / 3, np.nan),
                     ("boost", 0): self.forecast(t, auto=False)["boost"]}
            for name, inputs in self.study.fitted.items():
                for penalty in PENALTIES:
                    found[name, penalty] = self.fitted(t, inputs, penalty)
            self._candidates[t] = found
        return self._candidates[t]

    def choose(self, t):
        """The candidate with the smallest error over the latest months whose outcome was known at t."""
        past = [s for s in self.y if s + self.h <= t and self.training(s, [0])][-VALIDATION:]
        if len(past) < LEAST:
            return ("price", PENALTY)
        def error(key):
            return np.nanmean([np.nanmean(np.abs(percent(self.candidates(s)[key]) - percent(self.y[s]))) for s in past])
        scored = {key: error(key) for key in self.candidates(t)}
        return min((k for k in scored if np.isfinite(scored[k])), key=scored.get)

    def choose_by_region(self, t):
        """The same choice made for each region from its own errors alone: one candidate per region. Not used in the
        forecasts; shown to compare with the common choice."""
        past = [s for s in self.y if s + self.h <= t and self.training(s, [0])][-VALIDATION:]
        if len(past) < LEAST:
            return [("price", PENALTY)] * len(self.usable[t])
        keys = list(self.candidates(t))
        error = np.stack([np.stack([np.abs(percent(self.candidates(s)[key]) - percent(self.y[s])) for s in past]) for key in keys])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # a region without a case stays nan
            mean = np.nanmean(error, axis=1)
        mean[~np.isfinite(mean)] = np.inf
        return [keys[i] if np.isfinite(mean[i, r]) else ("price", PENALTY) for r, i in enumerate(mean.argmin(axis=0))]

    def forecast(self, t, auto=True):
        """{model: array over regions} made at month t; nan where a region lacks an input."""
        if t not in self._made:
            use = self.usable[t]
            out = {"flat": np.where(use, 0.0, np.nan), "trend": np.where(use, self.x[t][:, PRICE.index("ret3")] * self.h / 3, np.nan)}
            for name, inputs in self.study.fitted.items():
                out[name] = self.fitted(t, inputs)
            if self.study.optimised:
                out["boost"] = self.boosted(t)
            self._made[t] = out
        out = self._made[t]
        if auto and self.study.optimised and "auto" not in out:
            self.picked[t] = self.choose(t)
            out["auto"] = self.candidates(t)[self.picked[t]]
        return out


def backtest(panel, h, study=SUBWAY, cases=None):
    """Forecasts at every month from TEST_FROM whose outcome is known: (months, {model: [month, region]}, actual)."""
    cases = cases or Cases(panel, h, study)
    origins = [t for t in cases.y if panel.months[t] >= TEST_FROM]
    made = [cases.forecast(t) for t in origins]
    return ([panel.months[t] for t in origins], {m: np.array([f[m] for f in made]) for m in study.models},
            np.array([np.where(cases.usable[t], cases.y[t], np.nan) for t in origins]), cases)


def percent(log_change):
    return (np.exp(log_change) - 1) * 100


def scores(months, made, actual):
    """Per model: mean absolute error (percentage points), share of right directions, and the same per year."""
    out = {}
    truth = percent(actual)
    for name, values in made.items():
        error = np.abs(percent(values) - truth)
        moved = np.isfinite(error) & (actual != 0)
        right = np.sign(values) == np.sign(actual)
        direction, rose, fell = (None,) * 3 if name == "flat" else (
            float(np.mean(right[chosen]) * 100) for chosen in (moved, moved & (actual > 0), moved & (actual < 0)))
        years = {}
        for year in sorted({m[:4] for m in months}):
            rows = [i for i, m in enumerate(months) if m[:4] == year]
            years[year] = float(np.nanmean(error[rows]))
        out[name] = {"mae": float(np.nanmean(error)), "direction": direction, "rose": rose, "fell": fell, "years": years}
    return out


def region_scores(months, made, actual, inside):
    """The same test for each region alone: per region {cases, always_up, models: {name: scores with years}}.
    inside: {model: array[month, region] of 1 / 0 / nan}, whether the outcome fell within the 80% range known then."""
    truth = percent(actual)
    years = sorted({m[:4] for m in months})
    rows = {y: [i for i, m in enumerate(months) if m[:4] == y] for y in years}
    out = []
    for r in range(actual.shape[1]):
        known = np.isfinite(actual[:, r])
        if not known.any():
            out.append(None)
            continue
        moved = known & (actual[:, r] != 0)
        found = {"cases": int(known.sum()), "always_up": round(float(np.mean(actual[moved, r] > 0) * 100), 1), "models": {}}
        for name, values in made.items():
            error = np.where(known, np.abs(percent(values[:, r]) - truth[:, r]), np.nan)
            right = np.sign(values[:, r]) == np.sign(actual[:, r])
            share = lambda chosen: None if name == "flat" or not chosen.any() else round(float(np.mean(right[chosen]) * 100), 1)
            covered = inside[name][:, r]
            found["models"][name] = {
                "mae": round(float(np.nanmean(error)), 3), "direction": share(moved), "rose": share(moved & (actual[:, r] > 0)),
                "fell": share(moved & (actual[:, r] < 0)),
                "covered": round(float(np.nanmean(covered) * 100), 1) if np.isfinite(covered).any() else None,
                "years": {y: round(float(np.nanmean(error[i])), 2) for y, i in rows.items() if np.isfinite(error[i]).any()}}
        out.append(found)
    return out


def effect(months, made, actual, without, with_, draws=2000, seed=0):
    """How much the inputs that model with_ has beyond model without lower the error (percentage points, positive = better), with a 90% range from
    resampling whole years: neighbouring months and regions move together, so single cases are not independent."""
    truth = percent(actual)
    gain = np.abs(percent(made[without]) - truth) - np.abs(percent(made[with_]) - truth)
    years = sorted({m[:4] for m in months})
    blocks = [gain[[i for i, m in enumerate(months) if m[:4] == y]] for y in years]
    sums = np.array([[np.nansum(b), np.isfinite(b).sum()] for b in blocks])
    picks = np.random.default_rng(seed).integers(0, len(years), (draws, len(years)))
    means = sums[picks, 0].sum(axis=1) / sums[picks, 1].sum(axis=1)
    return {"gain": float(np.nanmean(gain)), "low": float(np.quantile(means, 0.05)), "high": float(np.quantile(means, 0.95)),
            "years_better": int(sum(s > 0 for s, _ in sums)), "years": len(years)}
