# -*- coding: utf-8 -*-
"""地理定位与覆盖圈测试：坐标校验、球面距离、自由空间损耗、覆盖半径与导出。"""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from 地图 import user_location  # noqa: E402
from 地图 import coverage_circle as cov  # noqa: E402


class LocationCase(unittest.TestCase):
    def test_validate(self):
        self.assertTrue(user_location.validate(39.9, 116.4))
        self.assertFalse(user_location.validate(91.0, 0.0))
        self.assertFalse(user_location.validate(0.0, 181.0))
        self.assertFalse(user_location.validate("abc", 116.0))

    def test_haversine_beijing_tianjin(self):
        meters = user_location.haversine(39.9042, 116.4074, 39.0842, 117.2009)
        # 北京天安门 → 天津市区 直线距离约 113.8 km
        self.assertAlmostEqual(meters / 1000.0, 113.8, delta=3.0)

    def test_haversine_same_point(self):
        self.assertAlmostEqual(user_location.haversine(39.9, 116.4, 39.9, 116.4), 0.0, places=3)

    def test_distance_text(self):
        self.assertEqual(user_location.distance_text(500), "500 m")
        self.assertEqual(user_location.distance_text(1067.0), "1.1 km")
        self.assertEqual(user_location.distance_text(None), "-")

    def test_search_places(self):
        rows = user_location.search_places("北京")
        self.assertTrue(rows)
        self.assertLessEqual(len(rows), 8)
        self.assertTrue(all("lat" in r and "lon" in r for r in rows))

    def test_receiver_set_invalid(self):
        loc = user_location.ReceiverLocation()
        with self.assertRaises(ValueError):
            loc.set(120.0, 116.0)
        self.assertTrue(loc.is_valid())

    def test_receiver_distance(self):
        loc = user_location.ReceiverLocation(39.9042, 116.4074)
        meters = loc.distance_to(39.0842, 117.2009)
        self.assertGreater(meters, 1e5)

    def test_receiver_roundtrip(self):
        tmp = tempfile.mkdtemp(prefix="douya_loc_")
        loc = user_location.ReceiverLocation(39.9, 116.4)
        loc.path = os.path.join(tmp, "receiver.json")
        self.assertTrue(loc.save())
        other = user_location.ReceiverLocation()
        other.path = loc.path
        self.assertTrue(other.load())
        self.assertAlmostEqual(other.lat, 39.9)
        os.remove(loc.path)
        os.rmdir(tmp)

    def test_probe_system_location_env(self):
        os.environ["DOUYA_RECEIVER_LAT"] = "39.9"
        os.environ["DOUYA_RECEIVER_LON"] = "116.4"
        try:
            res = user_location.ReceiverLocation.probe_system_location()
            self.assertEqual(res, (39.9, 116.4))
        finally:
            os.environ.pop("DOUYA_RECEIVER_LAT", None)
            os.environ.pop("DOUYA_RECEIVER_LON", None)


class CoverageCase(unittest.TestCase):
    def test_free_space_path_loss(self):
        # 1 km @ 100 MHz 的理论自由空间损耗约 72.5 dB
        loss = cov.free_space_path_loss(1000.0, 100e6)
        self.assertAlmostEqual(loss, 72.5, delta=1.5)

    def test_estimate_radius_monotonic(self):
        strong = cov.estimate_radius(-70, 433e6)
        weak = cov.estimate_radius(-110, 433e6)
        self.assertGreater(strong, weak)
        self.assertGreater(weak, 0.0)

    def test_color_thresholds(self):
        """五档色阶按半径收敛：>50km 红、>10km 橙、>3km 黄、>1km 绿、其余蓝。"""
        cases = [(80000.0, "#e74c3c"), (50000.0, "#e67e22"), (20000.0, "#e67e22"),
                 (10000.0, "#f1c40f"), (3000.0, "#2ecc71"), (100.0, "#3498db")]
        for radius, color in cases:
            got = cov.color_for_radius(radius)
            got_color = got[0] if isinstance(got, (tuple, list)) else got
            self.assertEqual(got_color, color, "半径 %.0f m 颜色不符" % radius)

    def test_radius_text(self):
        self.assertEqual(cov.radius_text(300.0), "300 m")
        self.assertIn("km", cov.radius_text(3000.0))

    def test_from_signal(self):
        circle = cov.CoverageCircle.from_signal(39.9, 116.4, -80, 433e6,
                                                antenna="dipole", label="测试台")
        self.assertAlmostEqual(circle.lat, 39.9)
        self.assertGreater(circle.radius_m, 0.0)
        self.assertEqual(circle.label, "测试台")

    def test_polygon(self):
        circle = cov.CoverageCircle(39.9, 116.4, 3000.0)
        pts = circle.polygon(points=36)
        # 返回闭合环：首点重复一次
        self.assertEqual(len(pts), 37)
        self.assertEqual(pts[0], pts[-1])
        self.assertTrue(all(len(p) == 2 for p in pts))

    def test_geojson_kml(self):
        circle = cov.CoverageCircle.from_signal(39.9, 116.4, -70, 145e6)
        geo = circle.to_geojson()
        self.assertEqual(geo["type"], "Feature")
        kml = circle.to_kml(name="豆芽覆盖圈")
        self.assertIn("Placemark", kml)
        self.assertIn("豆芽覆盖圈", kml)
        self.assertIn("coordinates", kml)

    def test_export_files(self):
        tmp = tempfile.mkdtemp(prefix="douya_cov_")
        circles = [cov.CoverageCircle.from_signal(39.9, 116.4, -70, 145e6),
                   cov.CoverageCircle.from_signal(39.91, 116.41, -90, 145e6)]
        gj = cov.export_geojson(os.path.join(tmp, "cov.geojson"), circles)
        kml = cov.export_kml(os.path.join(tmp, "cov.kml"), circles)
        for path in (gj, kml):
            self.assertTrue(os.path.exists(path))
            self.assertGreater(os.path.getsize(path), 100)
        with open(gj, encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["type"], "FeatureCollection")
        self.assertEqual(len(data["features"]), 2)

    def test_history(self):
        tmp = tempfile.mkdtemp(prefix="douya_covh_")
        path = os.path.join(tmp, "history.json")
        history = cov.CoverageHistory(path=path)
        history.add(cov.CoverageCircle.from_signal(39.9, 116.4, -70, 145e6))
        self.assertTrue(os.path.exists(path))
        self.assertEqual(len(history.latest(5)), 1)
        os.remove(path)
        os.rmdir(tmp)


if __name__ == "__main__":
    unittest.main()
