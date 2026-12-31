# -*- coding: utf-8 -*-
"""用户（接收机）定位：经纬度校验、球面距离、坐标持久化与地址检索缓存。"""
import json
import math
import os

from 通用 import paths

EARTH_RADIUS_M = 6371000.0

# 内置离线地名库（离线模式下地址搜索用，可扩展为本地 JSON）
_PLACE_DB = [
    {"name": "北京", "lat": 39.9042, "lon": 116.4074},
    {"name": "天津", "lat": 39.0842, "lon": 117.2009},
    {"name": "上海", "lat": 31.2304, "lon": 121.4737},
    {"name": "广州", "lat": 23.1291, "lon": 113.2644},
    {"name": "深圳", "lat": 22.5431, "lon": 114.0579},
    {"name": "成都", "lat": 30.5728, "lon": 104.0668},
    {"name": "西安", "lat": 34.3416, "lon": 108.9398},
    {"name": "乌鲁木齐", "lat": 43.8256, "lon": 87.6168},
    {"name": "哈尔滨", "lat": 45.8038, "lon": 126.5349},
    {"name": "昆明", "lat": 25.0389, "lon": 102.7183},
    {"name": "香港", "lat": 22.3193, "lon": 114.1694},
    {"name": "台北", "lat": 25.0330, "lon": 121.5654},
    {"name": "东京", "lat": 35.6895, "lon": 139.6917},
    {"name": "首尔", "lat": 37.5665, "lon": 126.9780},
    {"name": "新加坡", "lat": 1.3521, "lon": 103.8198},
    {"name": "伦敦", "lat": 51.5074, "lon": -0.1278},
    {"name": "纽约", "lat": 40.7128, "lon": -74.0060},
    {"name": "悉尼", "lat": -33.8688, "lon": 151.2093},
]


def validate_lat(lat):
    """纬度校验：-90~90。"""
    try:
        v = float(lat)
    except (TypeError, ValueError):
        return False
    return -90.0 <= v <= 90.0 and math.isfinite(v)


def validate_lon(lon):
    """经度校验：-180~180。"""
    try:
        v = float(lon)
    except (TypeError, ValueError):
        return False
    return -180.0 <= v <= 180.0 and math.isfinite(v)


def validate(lat, lon):
    return validate_lat(lat) and validate_lon(lon)


def haversine(lat1, lon1, lat2, lon2):
    """两点球面距离（米），参数非法返回 None。"""
    if not validate(lat1, lon1) or not validate(lat2, lon2):
        return None
    p1, p2 = math.radians(float(lat1)), math.radians(float(lat2))
    dp = p2 - p1
    dl = math.radians(float(lon2) - float(lon1))
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def distance_text(meters):
    if meters is None:
        return "-"
    if meters < 1000.0:
        return "%.0f m" % meters
    return "%.1f km" % (meters / 1000.0)


def search_places(keyword, limit=8):
    """离线地名搜索（内置库 + 本地缓存文件）。"""
    kw = (keyword or "").strip()
    if not kw:
        return []
    pool = list(_PLACE_DB)
    try:
        cache = os.path.join(paths.data_dir("map"), "places.json")
        if os.path.exists(cache):
            with open(cache, "r", encoding="utf-8") as f:
                extra = json.load(f)
            if isinstance(extra, list):
                pool += [p for p in extra if isinstance(p, dict)]
    except (OSError, ValueError):
        pass
    out = []
    for p in pool:
        name = str(p.get("name", ""))
        if kw.lower() in name.lower():
            out.append(dict(p))
        if len(out) >= limit:
            break
    return out


class ReceiverLocation:
    """接收机坐标对象，负责校验、保存与距离计算。"""

    def __init__(self, lat=39.9042, lon=116.4074, source="manual", label=""):
        self.lat = float(lat)
        self.lon = float(lon)
        self.source = source
        self.label = label
        self.path = os.path.join(paths.data_dir("map"), "receiver.json")

    def is_valid(self):
        return validate(self.lat, self.lon)

    def set(self, lat, lon, source=None, save=True):
        """设置坐标，非法时抛 ValueError，绝不静默接受错误数据。

        save=True 时写入本地坐标文件，界面批量初始化可传 save=False 避免反复落盘。
        """
        if not validate(lat, lon):
            raise ValueError("经纬度超出有效范围（纬度 -90~90，经度 -180~180）")
        self.lat = float(lat)
        self.lon = float(lon)
        if source:
            self.source = source
        if save:
            ReceiverLocation.save(self)
        return True

    def distance_to(self, lat, lon):
        return haversine(self.lat, self.lon, lat, lon)

    def save(self):
        try:
            paths.ensure_dir(os.path.dirname(self.path))
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump({"lat": self.lat, "lon": self.lon, "source": self.source,
                           "label": self.label}, f, ensure_ascii=False, indent=2)
            return True
        except OSError:
            return False

    def load(self):
        if not os.path.exists(self.path):
            return False
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not validate(data.get("lat"), data.get("lon")):
                return False
            self.lat = float(data["lat"])
            self.lon = float(data["lon"])
            self.source = data.get("source", "manual")
            self.label = data.get("label", "")
            return True
        except (OSError, ValueError, TypeError):
            return False

    def to_dict(self):
        return {"lat": self.lat, "lon": self.lon, "source": self.source,
                "label": self.label}

    @staticmethod
    def probe_system_location():
        """尝试从系统定位服务取坐标；本机无定位服务时返回 None。"""
        env = os.environ.get("DOUYA_RECEIVER_LAT"), os.environ.get("DOUYA_RECEIVER_LON")
        try:
            if env[0] and env[1] and validate(env[0], env[1]):
                return float(env[0]), float(env[1])
        except (TypeError, ValueError):
            return None
        return None
