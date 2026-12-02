import unittest

import numpy as np

from metro import forecast, model, panel, stations


def synthetic(months=80, regions=4):
    rng = np.random.default_rng(1)
    names = panel.month_range("2015-01-01", f"{2015 + (months - 1) // 12}-{(months - 1) % 12 + 1:02d}-01")
    walk = lambda: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, (regions, months)), axis=1))
    values = {"sale_index": walk(), "jeonse_index": walk(), "sale_price_m2": walk(), "jeonse_price_m2": walk(), "trades": walk()}
    return panel.Panel(names, [f"서울/{i}" for i in range(regions)], values, walk(), np.eye(regions, dtype=bool))


class ModelTests(unittest.TestCase):
    def test_a_forecast_does_not_see_the_future(self):
        data = synthetic()
        before = model.Cases(data, 6).forecast(50)
        for array in (*data.values.values(), data.riders):
            array[:, 51:] *= 3
        after = model.Cases(data, 6).forecast(50)
        for name in model.MODELS:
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
