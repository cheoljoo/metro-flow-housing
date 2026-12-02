"""Make the forecasts and keep them in this project: data/predictions/<origin>.csv, data/summary.json."""

import csv
import datetime as dt
import json

import numpy as np

from . import DATA, analysis, factors, macro, model, panel as panels, parallel, policy, repos

FOLDERS = {"a": DATA / "predictions", "b": DATA / "predictions_factors"}
COLUMNS = ["origin", "target", "horizon", "region", "model", "chosen", "change_pct", "low_pct", "high_pct",
           "index_now", "index_forecast", "price_m2_now", "price_m2_forecast"]


def ahead(month, h):
    year, number = divmod(int(month[:4]) * 12 + int(month[5:7]) - 1 + h, 12)
    return f"{year}-{number + 1:02d}-01"


def picks(cases, data, tested, last):
    """What the monthly automatic choice took, now and over the tested months: the common one that is used in the
    forecasts, and for comparison the one made for each region from its own past errors."""
    def words(key):
        name, penalty = key
        return {"inputs": name, "penalty": penalty}

    def tally(keys):
        counts = {}
        for key in keys:
            counts[key[0]] = counts.get(key[0], 0) + 1
        return counts

    origins = [t for t in cases.picked if data.months[t] in tested]
    own = {t: cases.choose_by_region(t) for t in origins + [last]}
    errors = []
    for t in origins:
        made = np.array([cases.candidates(t)[own[t][r]][r] for r in range(len(data.regions))])
        errors.append(np.where(cases.usable[t], np.abs(model.percent(made) - model.percent(cases.y[t])), np.nan))
    errors = np.array(errors)
    regions = {}
    for r, region in enumerate(data.regions):
        known = np.isfinite(errors[:, r])
        if known.any():
            regions[region] = {"now": words(own[last][r]), "counts": tally(own[t][r] for t in origins if cases.usable[t][r]),
                               "mae": round(float(errors[known, r].mean()), 3)}
    now = tally(own[last][r] for r, region in enumerate(data.regions) if region in regions)
    return {"now": words(cases.picked[last]), "counts": tally(cases.picked[t] for t in origins),
            "own": {"regions": regions, "mae": round(float(np.nanmean(errors)), 3), "now": now}}


def history(cases, data, study, first):
    """What each model forecast at every past month from `first`, also where the outcome is not yet known:
    {"first": index of that month, "values": {model: {region: [change % or None per month]}}}."""
    start = data.months.index(first)
    made = [cases.forecast(t) for t in range(start, len(data.months))]
    values = {name: {region: [None if not np.isfinite(f[name][r]) else round(float(model.percent(f[name][r])), 2) for f in made]
                     for r, region in enumerate(data.regions) if cases.usable[len(data.months) - 1][r]} for name in study.models}
    return {"first": start, "values": values}


def inputs_of(study):
    """{model: names of the inputs it learns from}, for the page that explains the models."""
    fitted = {**study.fitted, **({"boost": model.ALL} if study.optimised else {})}
    return {name: [analysis.LABELS[i] for i in inputs] for name, inputs in fitted.items()}


def make(data, study):
    """(prediction rows, per horizon test results, cases and past forecasts per horizon) for the newest month of the panel."""
    last = len(data.months) - 1
    origin = data.months[last]
    rows, tests, kept, past = [], {}, {}, {}
    prepared = {h: model.Cases(data, h, study) for h in model.HORIZONS}
    if study.optimised:
        parallel.fit_boosted(prepared)
    for h in model.HORIZONS:
        months, made, actual, cases = model.backtest(data, h, study, prepared[h])
        score = model.scores(months, made, actual)
        moved = np.isfinite(actual) & (actual != 0)
        always_up = float(np.mean(actual[moved] > 0) * 100)  # the share of right directions of always saying "up"
        chosen = min(score, key=lambda name: score[name]["mae"])
        if not cases.usable[last].any():
            late = ", ".join(f"{name} {month[:7]}" for name, month in sorted(data.macro_newest.items()))
            raise SystemExit(f"{origin[:7]}: no region has every input; stored ECOS months: {late} (other projects collect these)")
        now = cases.forecast(last)
        within = {}
        for name in study.models:
            miss = actual - made[name]
            low, high = np.nanquantile(miss, [0.1, 0.9])  # 80% of past misses fell inside
            inside = []
            within[name] = np.full(actual.shape, np.nan)
            for i, t in enumerate(months):  # the same range built only from misses known at the time
                known = miss[:max(i - h + 1, 0)]
                if np.isfinite(known).sum() > 500:
                    a, b = np.nanquantile(known, [0.1, 0.9])
                    ok = np.isfinite(miss[i])
                    hit = (miss[i][ok] >= a) & (miss[i][ok] <= b)
                    inside += list(hit)
                    within[name][i, ok] = hit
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
        tests[h] = {"always_up": always_up, "chosen": chosen, "from": months[0], "to": months[-1], "cases": int(np.isfinite(actual).sum()),
                    "scores": score, "effects": {name: model.effect(months, made, actual, *pair) for name, pair in study.effects.items()}}
        past[h] = history(cases, data, study, months[0])
        each = model.region_scores(months, made, actual, within)
        tests[h]["regions"] = {region: found for region, found in zip(data.regions, each) if found}
        # is the winner really better than guessing "no change"? (chosen after seeing these very months: optimistic)
        tests[h]["against_flat"] = {name: model.effect(months, made, actual, "flat", name) for name in study.models if name != "flat"}
        if study.optimised:
            tests[h]["picks"] = picks(cases, data, months, last)
        kept[h] = cases
    return rows, tests, kept, past


def settle(data):
    """Compare every stored forecast whose target month has arrived with what happened (data/outcomes.csv)."""
    where = {r: i for i, r in enumerate(data.regions)}
    at = {m: i for i, m in enumerate(data.months)}
    found = []
    for study, folder in FOLDERS.items():
        for path in sorted(folder.glob("*.csv")):
            with open(path, encoding="utf-8") as handle:
                for row in csv.DictReader(handle):
                    if row["target"] in at and row["origin"] in at and row["region"] in where and row["chosen"] == "1":
                        sale = data.values["sale_index"][where[row["region"]]]
                        actual = (sale[at[row["target"]]] / sale[at[row["origin"]]] - 1) * 100
                        found.append([study, row["origin"], row["target"], row["horizon"], row["region"], row["model"], row["change_pct"],
                                      round(float(actual), 3), round(abs(float(row["change_pct"]) - float(actual)), 3)])
    write_csv(DATA / "outcomes.csv", ["study", "origin", "target", "horizon", "region", "model", "forecast_pct", "actual_pct", "error_pp"], found)
    return found


def circumstances(data):
    """Per region: the supply and rule figures behind the newest forecast, and its rule history."""
    last = len(data.months) - 1
    values = factors.features(data.factors, data.regions, last)
    zones = policy.read("zones")
    out = {}
    for r, region in enumerate(data.regions):
        figure = {name: (None if not np.isfinite(values[r, i]) else round(float(values[r, i]), 4)) for i, name in enumerate(factors.NAMES)}
        unsold = data.factors["unsold"][r][macro.PAD + last - factors.SUPPLY_LAG]
        out[region] = {"figures": figure, "unsold": None if not np.isfinite(unsold) else int(unsold),
                       "history": [{k: z[k] for k in ("effective_date", "zone_type", "action", "source_url", "verified")}
                                   for z in zones if z["region"] == region]}
    return out


def write_csv(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def run():
    data = panels.load()
    origin = data.months[-1]
    studies, kept, past = {}, {}, {}
    for key, study in model.STUDIES.items():
        rows, tests, kept[key], past[key] = make(data, study)
        write_csv(FOLDERS[key] / f"{origin[:7]}.csv", COLUMNS, [[r[c] for c in COLUMNS] for r in rows])
        studies[key] = {"models": study.models, "tests": tests, "predictions": rows, "inputs": inputs_of(study)}
    studies["b"]["correlations"] = parallel.correlations(data, kept["b"])
    studies["b"]["zone_events"] = analysis.zone_events(data)
    studies["b"]["regions"] = circumstances(data)
    outcomes = settle(data)
    riders = {region: [None] * len(data.months) for region in data.regions}
    for t in range(14, len(data.months)):
        # same-station ridership, as growth against the same months a year before
        growth = model.same_station_growth(data, t, 3)
        for r, region in enumerate(data.regions):
            if np.isfinite(growth[r]):
                riders[region][t] = round(float(model.percent(growth[r])), 2)
    economy = [{"name": label, "key": f"ECOS {key}", "lag": lag, "newest": data.macro_newest[name]} for name, (key, lag, label) in macro.SERIES.items()]
    economy += [{"name": name, "key": "hub", "lag": 2, "newest": newest} for name, newest in sorted(data.factors_newest.items())]
    summary = {
        "origin": origin, "generated": dt.datetime.now().astimezone().isoformat(timespec="minutes"), "repos": repos.read(),
        "months": data.months, "horizons": list(model.HORIZONS), "studies": studies,
        "regions": {region: {"index": [round(float(x), 2) for x in data.values["sale_index"][r]], "riders_yoy": riders[region],
                             "stations": int(data.member[r].sum())} for r, region in enumerate(data.regions)},
        "settled": len(outcomes), "economy": economy,
        "policy": {name: policy.read(name) for name in ("national",)},
    }
    (DATA / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (DATA / "history.json").write_text(json.dumps(past, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for key, study in studies.items():
        for h, test in study["tests"].items():
            print(f"[{key}] {h}개월: 선택 {test['chosen']}, MAE " + ", ".join(f"{k} {v['mae']:.3f}" for k, v in test["scores"].items()))
            for name, e in test["effects"].items():
                print(f"      효과 {name}: {e['gain']:+.3f}%p [{e['low']:+.3f}, {e['high']:+.3f}], {e['years_better']}/{e['years']}년 개선")
            if "picks" in test:
                print("      자동 선택:", test["picks"]["now"], test["picks"]["counts"], "| 지역별 선택 오차", test["picks"]["own"]["mae"])
    counted = {r["region"] for r in studies["b"]["predictions"]}
    print(f"기준월 {origin[:7]}, 지역 {len(counted)}곳 → data/predictions*/{origin[:7]}.csv")
