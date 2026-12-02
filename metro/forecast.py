"""Make the forecasts and keep them in this project: data/predictions/<origin>.csv, data/summary.json."""

import csv
import datetime as dt
import json
import subprocess

import numpy as np

from . import DATA, ROOT, model, panel as panels

PREDICTIONS = DATA / "predictions"
COLUMNS = ["origin", "target", "horizon", "region", "model", "chosen", "change_pct", "low_pct", "high_pct",
           "index_now", "index_forecast", "price_m2_now", "price_m2_forecast"]


def ahead(month, h):
    year, number = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + h, 12)
    return f"{year}-{number + 1:02d}-01"


def commit():
    done = subprocess.run(["git", "-C", str(ROOT), "describe", "--always", "--dirty"], capture_output=True, text=True)
    return done.stdout.strip()


def make(data):
    """(prediction rows, per horizon test results) for the newest month of the panel."""
    last = len(data.months) - 1
    origin = data.months[last]
    rows, tests = [], {}
    for h in model.HORIZONS:
        months, made, actual, cases = model.backtest(data, h)
        score = model.scores(months, made, actual)
        chosen = min(score, key=lambda name: score[name]["mae"])
        now = cases.forecast(last)
        for name in model.MODELS:
            miss = actual - made[name]
            low, high = np.nanquantile(miss, [0.1, 0.9])  # 80% of past misses fell inside
            inside = []
            for i, t in enumerate(months):  # the same range built only from misses known at the time
                known = miss[:max(i - h + 1, 0)]
                if np.isfinite(known).sum() > 500:
                    a, b = np.nanquantile(known, [0.1, 0.9])
                    ok = np.isfinite(miss[i])
                    inside += list((miss[i][ok] >= a) & (miss[i][ok] <= b))
            score[name]["covered"] = float(np.mean(inside) * 100) if inside else None
            for r, region in enumerate(data.regions):
                value = now[name][r]
                if not np.isfinite(value):
                    continue
                index, price = data.values["sale_index"][r, last], data.values["sale_price_m2"][r, last]
                rows.append(dict(zip(COLUMNS, [
                    origin, ahead(origin, h), h, region, name, int(name == chosen),
                    round(float(model.percent(value)), 3), round(float(model.percent(value + low)), 3), round(float(model.percent(value + high)), 3),
                    round(float(index), 3), round(float(index * np.exp(value)), 3),
                    "" if not np.isfinite(price) else round(float(price), 1), "" if not np.isfinite(price) else round(float(price * np.exp(value)), 1)])))
        tests[h] = {"chosen": chosen, "from": months[0], "to": months[-1], "cases": int(np.isfinite(actual).sum()),
                    "scores": score, "subway_effect": model.subway_effect(months, made, actual)}
    return rows, tests


def settle(data):
    """Compare every stored forecast whose target month has arrived with what happened (data/outcomes.csv)."""
    where = {r: i for i, r in enumerate(data.regions)}
    at = {m: i for i, m in enumerate(data.months)}
    found = []
    for path in sorted(PREDICTIONS.glob("*.csv")):
        with open(path, encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if row["target"] in at and row["origin"] in at and row["region"] in where and row["chosen"] == "1":
                    sale = data.values["sale_index"][where[row["region"]]]
                    actual = (sale[at[row["target"]]] / sale[at[row["origin"]]] - 1) * 100
                    found.append([row["origin"], row["target"], row["horizon"], row["region"], row["model"], row["change_pct"],
                                  round(float(actual), 3), round(abs(float(row["change_pct"]) - float(actual)), 3)])
    write_csv(DATA / "outcomes.csv", ["origin", "target", "horizon", "region", "model", "forecast_pct", "actual_pct", "error_pp"], found)
    return found


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def run():
    data = panels.load()
    rows, tests = make(data)
    origin = data.months[-1]
    write_csv(PREDICTIONS / f"{origin[:7]}.csv", COLUMNS, [[r[c] for c in COLUMNS] for r in rows])
    outcomes = settle(data)
    riders = {}
    for r, region in enumerate(data.regions):
        # same-station ridership chained month to month a year apart, shown as growth against a year before
        riders[region] = [None] * len(data.months)
    for t in range(14, len(data.months)):
        growth = model.same_station_growth(data, t, 3)
        for r, region in enumerate(data.regions):
            if np.isfinite(growth[r]):
                riders[region][t] = round(float(model.percent(growth[r])), 2)
    summary = {
        "origin": origin, "generated": dt.datetime.now().astimezone().isoformat(timespec="minutes"), "commit": commit(),
        "months": data.months, "horizons": list(model.HORIZONS), "models": model.MODELS, "tests": tests,
        "regions": {region: {
            "index": [round(float(x), 2) for x in data.values["sale_index"][r]],
            "riders_yoy": riders[region], "stations": int(data.member[r].sum()),
        } for r, region in enumerate(data.regions)},
        "predictions": rows, "settled": len(outcomes),
    }
    (DATA / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for h, test in tests.items():
        effect = test["subway_effect"]
        print(f"{h}개월: 선택 {test['chosen']}, MAE " + ", ".join(f"{k} {v['mae']:.3f}" for k, v in test["scores"].items())
              + f" | 지하철 효과 {effect['gain']:+.3f}%p [{effect['low']:+.3f}, {effect['high']:+.3f}], {effect['years_better']}/{effect['years']}년 개선")
    print(f"기준월 {origin[:7]}, 지역 {len({r['region'] for r in rows})}곳 → data/predictions/{origin[:7]}.csv")
