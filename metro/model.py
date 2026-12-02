"""Forecast of the sale index change h months ahead, and its walk-forward test.

Every figure used for a forecast made at month t is dated t or earlier, and a model tested at t is fitted only on
cases whose outcome was already known at t (origin + h <= t).
"""

import warnings

import numpy as np

HORIZONS = (3, 6, 12)
TEST_FROM = "2019-01-01"
PENALTY = 10.0  # ridge penalty on standardised features, fixed in advance (not tuned on the test)
PRICE = ("ret1", "ret3", "ret12", "jeonse3", "jeonse12", "jeonse_ratio", "trade_heat", "market3", "market12")
RIDERS = ("riders_yoy3", "riders_yoy12", "riders_vs_market", "riders_accel")
MODELS = {"flat": "변화 없음", "trend": "최근 3개월 추세 연장", "price": "가격·전세·거래량", "subway": "가격·전세·거래량 + 지하철"}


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
    return np.column_stack([columns[name] for name in PRICE + RIDERS])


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
    """Features and outcomes of every (origin, region) with all features present, for one horizon."""

    def __init__(self, panel, h):
        sale = panel.values["sale_index"]
        self.h, self.start = h, 27  # 12 months of growth + 12 months of sums + 3 for the acceleration
        self.x = {t: features(panel, t) for t in range(self.start, len(panel.months))}
        self.usable = {t: np.isfinite(x).all(axis=1) for t, x in self.x.items()}
        self.y = {t: np.log(sale[:, t + h] / sale[:, t]) for t in self.x if t + h < len(panel.months)}

    def training(self, t, columns):
        origins = [s for s in self.y if s + self.h <= t]
        return (np.vstack([self.x[s][self.usable[s]][:, columns] for s in origins]),
                np.concatenate([self.y[s][self.usable[s]] for s in origins]))

    def forecast(self, t):
        """{model: array over regions} made at month t; nan where a region lacks a feature."""
        use = self.usable[t]
        out = {"flat": np.where(use, 0.0, np.nan), "trend": np.where(use, self.x[t][:, PRICE.index("ret3")] * self.h / 3, np.nan)}
        for name, columns in (("price", slice(0, len(PRICE))), ("subway", slice(0, len(PRICE) + len(RIDERS)))):
            values = np.full(len(use), np.nan)
            values[use] = predict(fit(*self.training(t, columns)), self.x[t][use][:, columns])
            out[name] = values
        return out


def backtest(panel, h):
    """Forecasts at every month from TEST_FROM whose outcome is known: (months, {model: [month, region]}, actual)."""
    cases = Cases(panel, h)
    origins = [t for t in cases.y if panel.months[t] >= TEST_FROM]
    made = [cases.forecast(t) for t in origins]
    return ([panel.months[t] for t in origins], {m: np.array([f[m] for f in made]) for m in MODELS},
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
        direction = None if name == "flat" else float(np.mean(np.sign(values[moved]) == np.sign(actual[moved])) * 100)
        years = {}
        for year in sorted({m[:4] for m in months}):
            rows = [i for i, m in enumerate(months) if m[:4] == year]
            years[year] = float(np.nanmean(error[rows]))
        out[name] = {"mae": float(np.nanmean(error)), "direction": direction, "years": years}
    return out


def subway_effect(months, made, actual, draws=2000, seed=0):
    """How much the ridership features lower the error (percentage points, positive = better), with a 90% range from
    resampling whole years: neighbouring months and regions move together, so single cases are not independent."""
    truth = percent(actual)
    gain = np.abs(percent(made["price"]) - truth) - np.abs(percent(made["subway"]) - truth)
    years = sorted({m[:4] for m in months})
    blocks = [gain[[i for i, m in enumerate(months) if m[:4] == y]] for y in years]
    sums = np.array([[np.nansum(b), np.isfinite(b).sum()] for b in blocks])
    picks = np.random.default_rng(seed).integers(0, len(years), (draws, len(years)))
    means = sums[picks, 0].sum(axis=1) / sums[picks, 1].sum(axis=1)
    return {"gain": float(np.nanmean(gain)), "low": float(np.quantile(means, 0.05)), "high": float(np.quantile(means, 0.95)),
            "years_better": int(sum(s > 0 for s, _ in sums)), "years": len(years)}
