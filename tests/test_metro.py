import os
import unittest

import numpy as np

from metro import extra, factors, forecast, macro, model, panel, parallel, policy, repos, stations


def synthetic(months=80, regions=4):
    rng = np.random.default_rng(1)
    names = panel.month_range("2015-01-01", f"{2015 + (months - 1) // 12}-{(months - 1) % 12 + 1:02d}-01")
    walk = lambda: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (regions, months)), axis=1))
    values = {"sale_index": walk(), "jeonse_index": walk(), "sale_price_m2": walk(), "jeonse_price_m2": walk(), "trades": walk()}
    economy = {name: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, macro.PAD + months))) for name in macro.SERIES}
    series = lambda: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, macro.PAD + months)))
    other = {f"{kind}:{area}": series() for area in extra.AREAS for kind in ("completions", "starts", "permits_ytd", "unsold", "loans", "land")}
    other["unsold"] = np.array([series() for _ in range(regions)])
    for zone in policy.ZONES:
        other[zone] = rng.integers(0, 2, (regions, macro.PAD + months)).astype(float)
    for name in policy.LEVELS + policy.EVENTS:
        other[name] = rng.integers(0, 3, macro.PAD + months).astype(float)
    return panel.Panel(names, [f"서울/{i}" for i in range(regions)], values, walk(), np.eye(regions, dtype=bool), economy, {}, other, {})


class ModelTests(unittest.TestCase):
    def test_the_automatic_choice_does_not_see_the_future(self):
        data = synthetic()
        study = model.Study(model.ALL, {"price": model.PRICE}, {"flat": "", "trend": "", "price": "", "boost": "", "auto": ""}, {}, True)
        cases = model.Cases(data, 3, study)
        before, chosen, own = cases.forecast(60)["auto"], cases.picked[60], cases.choose_by_region(60)
        for array in (*data.values.values(), data.riders):
            array[:, 61:] *= 3
        again = model.Cases(data, 3, study)
        np.testing.assert_allclose(again.forecast(60)["auto"], before)
        self.assertEqual(again.picked[60], chosen)
        self.assertEqual(again.choose_by_region(60), own)
        self.assertEqual(len(own), len(data.regions))

    def test_a_forecast_does_not_see_the_future(self):
        data = synthetic()
        before = model.Cases(data, 6, model.FACTORS).forecast(50, auto=False)
        for array in (*data.values.values(), data.riders):
            array[:, 51:] *= 3
        for name, array in data.macro.items():  # nor figures not yet published at month 50
            array[macro.PAD + 50 - macro.SERIES[name][1] + 1:] *= 3
        for name, array in data.factors.items():
            array[..., macro.PAD + 51:] += 5
        after = model.Cases(data, 6, model.FACTORS).forecast(50, auto=False)
        for name in after:
            np.testing.assert_allclose(after[name], before[name])

    def test_growth_ignores_a_station_that_opened_meanwhile(self):
        data = synthetic(regions=1)
        data.riders = np.full((2, len(data.months)), 1000.0)
        data.riders[1, :30] = np.nan
        data.member = np.ones((1, 2), dtype=bool)
        self.assertAlmostEqual(model.same_station_growth(data, 35, 3)[0], 0.0)

    def test_target_month(self):
        self.assertEqual(forecast.ahead("2026-10-01", 3), "2027-01-01")
        self.assertEqual(panel.days_in("2024-02-01"), 29)
        self.assertEqual(panel.days_in("2026-12-01"), 31)


class MacroTests(unittest.TestCase):
    def test_year_to_date_permits_become_monthly(self):
        figures = {"2025-12-01": 100.0, "2026-01-01": 5.0, "2026-02-01": 12.0, "2026-04-01": 30.0}
        self.assertEqual(macro.monthly_flow(figures), {"2026-01-01": 5.0, "2026-02-01": 7.0})

    def test_a_late_series_is_filled_only_briefly(self):
        out = macro.aligned({"2026-01-01": 2.0}, panel.month_range("2026-01-01", "2026-06-01"))[macro.PAD:]
        np.testing.assert_array_equal(np.isnan(out), [False, False, False, False, True, True])


class RepoTests(unittest.TestCase):
    def test_remotes_become_web_addresses_without_credentials(self):
        self.assertEqual(repos.page_address("git@github.com:me/x.git"), "https://github.com/me/x")
        self.assertEqual(repos.page_address("https://me:token@github.com/me/x.git"), "https://github.com/me/x")
        self.assertEqual(repos.page_address("/some/folder"), "")


class ForecastTests(unittest.TestCase):
    def test_a_study_gives_everything_the_pages_read(self):
        data = synthetic()
        rows, tests, _, past = forecast.make(data, model.SUBWAY)
        self.assertEqual({r["model"] for r in rows}, set(model.SUBWAY.models))
        for h in model.HORIZONS:
            self.assertLessEqual({"chosen", "scores", "effects", "against_flat", "always_up"}, set(tests[h]))
            self.assertEqual(set(tests[h]["against_flat"]), set(model.SUBWAY.models) - {"flat"})
            one = tests[h]["regions"]["서울/0"]["models"]
            # the whole result is the mean of the regions where every region has every month
            self.assertAlmostEqual(np.mean([r["models"]["subway"]["mae"] for r in tests[h]["regions"].values()]), tests[h]["scores"]["subway"]["mae"], places=2)
            self.assertAlmostEqual(np.mean(list(one["subway"]["years"].values())) > 0, True)
            series = past[h]["values"]["subway"]["서울/0"]
            # one past forecast per month from the first tested one to the newest, the unsettled months included
            self.assertEqual(len(series), len(data.months) - past[h]["first"])
            self.assertAlmostEqual(series[-1], [r for r in rows if r["horizon"] == h and r["model"] == "subway" and r["region"] == "서울/0"][0]["change_pct"], places=2)


class ParallelTests(unittest.TestCase):
    def test_fits_made_in_processes_equal_the_ones_made_here(self):
        data = synthetic()
        here, ahead = model.Cases(data, 3, model.FACTORS), model.Cases(data, 3, model.FACTORS)
        saved = os.environ.get("WORKERS")
        os.environ["WORKERS"] = "2"
        try:
            parallel.fit_boosted({3: ahead})
        finally:
            os.environ.pop("WORKERS") if saved is None else os.environ.update(WORKERS=saved)
        for t in (40, 60, 75):
            np.testing.assert_allclose(ahead.boost_made[t], here.boosted(t))


class NameTests(unittest.TestCase):
    def test_every_input_has_its_own_name(self):
        self.assertEqual(len(set(model.ALL)), len(model.ALL))


class PolicyTests(unittest.TestCase):
    def test_partial_designations_count_half_and_partial_releases_not(self):
        rows = [{"effective_date": "2020-02-10", "region": "서울/a", "zone_type": "adjusted", "action": "designate", "verified": "partial (x)"},
                {"effective_date": "2020-04-01", "region": "서울/a", "zone_type": "adjusted", "action": "designate", "verified": "yes"},
                {"effective_date": "2020-05-01", "region": "서울/a", "zone_type": "adjusted", "action": "release", "verified": "partial"},
                {"effective_date": "2020-06-30", "region": "서울/a", "zone_type": "adjusted", "action": "release", "verified": "yes"}]
        out = policy.zone_figures(rows, "서울/a", "2020-07-01")
        self.assertEqual([out[f"2020-0{m}-01"]["adjusted"] for m in range(1, 8)], [0, 0.5, 0.5, 1, 1, 0, 0])

    def test_the_history_tells_how_a_limit_changed(self):
        zones, national = policy.read("zones"), policy.read("national")
        events = policy.event_rows(zones, national)
        self.assertEqual(len(events), len(zones) + len(national))
        self.assertEqual(len({e[:4] for e in events}), len(events))  # the hub's key: nothing overwrites another
        self.assertTrue(any("70 → 40" in e[5] for e in events if e[2] == "ltv_regulated"))
        described = {row[0]: row[-1] for row in policy.indicator_rows(zones, national)}
        self.assertEqual(set(described), set(policy.MEANING))
        self.assertIn("2017-08-03 40", described["ltv_regulated"])

    def test_nothing_is_stored_for_years_that_were_not_looked_up(self):
        self.assertEqual(min(policy.national_figures(policy.read("national"), "2015-03-01")), "2015-01-01")
        self.assertEqual(min(policy.zone_figures(policy.read("zones"), "서울/강남구", "2015-03-01")), "2015-01-01")

    def test_events_count_in_their_month_and_levels_hold(self):
        rows = [{"effective_date": "2020-02-10", "variable": "ltv_regulated", "value": "40"}, {"effective_date": "2020-02-11", "variable": "tax", "value": "1"}]
        out = policy.national_figures(rows, "2020-03-01")
        self.assertEqual((out["2020-02-01"]["tax"], out["2020-03-01"]["tax"], out["2020-03-01"]["ltv_regulated"]), (1, 0, 40))


class StationTests(unittest.TestCase):
    def test_region_names_follow_the_housing_keys(self):
        self.assertEqual(stations.region_key("경기", "성남시분당구"), "경기/성남시/분당구")
        self.assertEqual(stations.region_key("인천", "남구"), "인천/미추홀구")
        self.assertEqual(stations.region_key("경기", "부천시"), "경기/부천시")

    def test_stations_sharing_a_name_are_told_apart_by_line(self):
        listed = {"양평": [("5호선", 126.88, 37.52), ("경의중앙선", 127.49, 37.49)]}
        self.assertEqual(stations.choose("5호선", "양평", listed), (126.88, 37.52))
        self.assertEqual(stations.choose("중앙선", "양평", listed), (127.49, 37.49))

    def test_point_in_polygon(self):
        square = [[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]
        self.assertTrue(stations.inside(1, 1, square))
        self.assertFalse(stations.inside(3, 1, square))


if __name__ == "__main__":
    unittest.main()
