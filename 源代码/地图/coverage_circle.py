# -*- coding: utf-8 -*-
"""信号覆盖圈：由电平估算发射源覆盖半径，并支持 KML/GeoJSON 导出与历史记录。

计算依据：以自由空间路径损耗为骨架，叠加频率与天线类型的经验修正。
该结果为工程估算，界面上必须注明"仅供参考"。
"""
import json
import math
import os

from 通用 import paths, timeutil

EARTH_RADIUS_M = 6371000.0

# 颜色分级（半径阈值，单位米）
COLOR_LEVELS = [
    (50000.0, "#e74c3c", "coverage.very_strong"),
    (10000.0, "#e67e22", "coverage.strong"),
    (3000.0, "#f1c40f", "coverage.medium"),
    (1000.0, "#2ecc71", "coverage.weak"),
    (0.0, "#3498db", "coverage.very_weak"),
]

ANTENNA_GAIN = {
    "dipole": 1.0,
    "vertical": 1.15,
    "yagi": 1.60,
    "discone": 1.05,
    "longwire": 1.10,
    "gp": 1.20,
}

# 参考点：-90 dBm 对应 3 km（与 S 表分级习惯一致）
_REF_DBM = -90.0
_REF_RADIUS_M = 3000.0


def free_space_path_loss(distance_m, freq_hz):
    """自由空间路径损耗（dB），参数非法返回 None。"""
    try:
        d = float(distance_m)
        f = float(freq_hz)
    except (TypeError, ValueError):
        return None
    if d <= 0 or f <= 0:
        return None
    return 20.0 * math.log10(d) + 20.0 * math.log10(f) - 147.55


def estimate_radius(dbm, freq_hz, antenna="dipole", extra_correction_db=0.0):
    """由电平估算覆盖半径（米）。

    电平每上升 6dB，半径约放大一倍（对应 S 表一格），再按频率与天线修正。
    """
    try:
        dbm = float(dbm)
        freq = float(freq_hz)
    except (TypeError, ValueError):
        return 0.0
    if freq <= 0:
        freq = 100e6
    base = _REF_RADIUS_M * (10.0 ** ((dbm - _REF_DBM) / 20.0))
    freq_factor = (freq / 100e6) ** -0.35
    gain = ANTENNA_GAIN.get(str(antenna), 1.0)
    corr = 10.0 ** (float(extra_correction_db) / 20.0)
    radius = base * freq_factor * gain * corr
    if not math.isfinite(radius):
        return 0.0
    return max(0.0, min(radius, EARTH_RADIUS_M))


def color_for_radius(radius_m):
    """按半径返回 (颜色, 语言键)。"""
    try:
        r = float(radius_m)
    except (TypeError, ValueError):
        r = 0.0
    for threshold, color, key in COLOR_LEVELS:
        if r > threshold:
            return color, key
    return COLOR_LEVELS[-1][1], COLOR_LEVELS[-1][2]


def radius_text(radius_m):
    """半径文本：小于 1 公里用米。"""
    try:
        r = float(radius_m)
    except (TypeError, ValueError):
        r = 0.0
    if r < 1000.0:
        return "%.0f m" % r
    return "%.1f km" % (r / 1000.0)


class CoverageCircle:
    """一个信号覆盖圈实例。"""

    def __init__(self, lat, lon, radius_m, dbm=None, freq_hz=None,
                 label="", manual=False, antenna="dipole"):
        self.lat = float(lat)
        self.lon = float(lon)
        self.radius_m = max(0.0, float(radius_m or 0))
        self.dbm = dbm
        self.freq_hz = freq_hz
        self.label = label
        self.manual = bool(manual)
        self.antenna = antenna
        self.color, self.color_key = color_for_radius(self.radius_m)
        self.created = timeutil.to_iso()

    @classmethod
    def from_signal(cls, lat, lon, dbm, freq_hz, antenna="dipole", label=""):
        radius = estimate_radius(dbm, freq_hz, antenna)
        return cls(lat, lon, radius, dbm, freq_hz, label, manual=False, antenna=antenna)

    def set_radius(self, radius_m):
        """手动覆盖自动计算值。"""
        self.radius_m = max(0.0, min(float(radius_m or 0), EARTH_RADIUS_M))
        self.manual = True
        self.color, self.color_key = color_for_radius(self.radius_m)
        return self.radius_m

    def radius_text(self):
        return radius_text(self.radius_m)

    def polygon(self, points=72):
        """把圆离散成经纬度多边形（球面近似）。"""
        out = []
        if self.radius_m <= 0:
            return [(self.lat, self.lon)]
        d_lat = math.degrees(self.radius_m / EARTH_RADIUS_M)
        for i in range(points):
            angle = 2.0 * math.pi * i / points
            lat = self.lat + d_lat * math.cos(angle)
            if abs(lat) > 89.0:
                lat = 89.0 if lat > 0 else -89.0
            cos_lat = math.cos(math.radians(lat))
            d_lon = math.degrees(self.radius_m / (EARTH_RADIUS_M * max(cos_lat, 1e-6)))
            lon = self.lon + d_lon * math.sin(angle)
            lon = ((lon + 180.0) % 360.0) - 180.0
            out.append((round(lat, 6), round(lon, 6)))
        out.append(out[0])
        return out

    def to_geojson(self):
        return {
            "type": "Feature",
            "properties": {"label": self.label, "radius_m": round(self.radius_m, 1),
                           "dbm": self.dbm, "freq_hz": self.freq_hz,
                           "color": self.color, "manual": self.manual,
                           "created": self.created},
            "geometry": {"type": "Polygon",
                         "coordinates": [[[p[1], p[0]] for p in self.polygon()]]},
        }

    def to_kml(self, name=None):
        coords = " ".join("%.6f,%.6f,0" % (p[1], p[0]) for p in self.polygon())
        return ("""<Placemark><name>%s</name>
<description>半径 %s，电平 %s dBm</description>
<styleUrl>#coverage</styleUrl>
<Polygon><outerBoundaryIs><LinearRing><coordinates>%s</coordinates></LinearRing></outerBoundaryIs></Polygon>
</Placemark>""" % (name or self.label or "coverage", self.radius_text(),
                 self.dbm if self.dbm is not None else "-", coords))


class CoverageHistory:
    """覆盖圈历史记录：每次快照都落盘，可回看不同时段。"""

    def __init__(self, path=None):
        self.path = path or os.path.join(paths.data_dir("coverage"), "history.json")
        self.items = []
        self.load()

    def load(self):
        if not os.path.exists(self.path):
            return False
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.items = data if isinstance(data, list) else []
            return True
        except (OSError, ValueError):
            self.items = []
            return False

    def add(self, circle):
        self.items.append({"lat": circle.lat, "lon": circle.lon,
                           "radius_m": circle.radius_m, "dbm": circle.dbm,
                           "freq_hz": circle.freq_hz, "label": circle.label,
                           "created": circle.created})
        del self.items[:-500]
        self.save()
        return self.items[-1]

    def save(self):
        try:
            paths.ensure_dir(os.path.dirname(self.path))
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.items, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def latest(self, count=10):
        return self.items[-count:]


def export_geojson(path, circles):
    """把若干覆盖圈导出为 GeoJSON FeatureCollection。"""
    if not path:
        raise ValueError("导出路径不能为空")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = {"type": "FeatureCollection",
            "features": [c.to_geojson() for c in (circles or [])]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path


def export_kml(path, circles, doc_name="豆芽SDR覆盖圈"):
    """把若干覆盖圈导出为 KML。"""
    if not path:
        raise ValueError("导出路径不能为空")
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    marks = "\n".join(c.to_kml() for c in (circles or []))
    doc = """<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document><name>%s</name>
<Style id="coverage"><LineStyle><color>ff00a5ff</color><width>2</width></LineStyle>
<PolyStyle><color>6600a5ff</color></PolyStyle></Style>
%s</Document></kml>""" % (doc_name, marks)
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path
