# -*- coding: utf-8 -*-
"""离线地图：OSM 瓦片缓存、墨卡托投影与图层数据装配。"""
import math
import os

import numpy as np

from 通用 import logger, paths

_log = logger.get("map")
TILE_SIZE = 256
DEFAULT_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"


def lonlat_to_tile(lat, lon, zoom):
    """经纬度 -> 瓦片编号（Web 墨卡托）。"""
    zoom = int(zoom)
    n = 2 ** zoom
    lat = max(-85.0511, min(85.0511, float(lat)))
    x = int((float(lon) + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.log(math.tan(lat_rad) + 1.0 / math.cos(lat_rad)) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))


def tile_to_lonlat(x, y, zoom):
    """瓦片编号 -> 该瓦片左上角经纬度。"""
    zoom = int(zoom)
    n = 2 ** zoom
    lon = float(x) / n * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * float(y) / n)))
    return math.degrees(lat_rad), lon


class TileCache:
    """磁盘瓦片缓存；在线开关关闭时只读本地缓存，实现完全离线。"""

    def __init__(self, cache_dir=None, url_template=None, online_enabled=True, timeout=8.0):
        self.cache_dir = cache_dir or paths.data_dir("map", "tiles")
        self.url_template = url_template or DEFAULT_TILE_URL
        self.online_enabled = bool(online_enabled)
        self.timeout = float(timeout)

    def tile_path(self, zoom, x, y):
        return os.path.join(self.cache_dir, str(int(zoom)), str(int(x)), "%d.png" % int(y))

    def has_tile(self, zoom, x, y):
        return os.path.exists(self.tile_path(zoom, x, y))

    def get_tile(self, zoom, x, y, fetch=True):
        """返回瓦片本地路径；离线且无缓存时返回 None。"""
        path = self.tile_path(zoom, x, y)
        if os.path.exists(path):
            return path
        if not (fetch and self.online_enabled):
            return None
        url = self.url_template.format(z=int(zoom), x=int(x), y=int(y))
        try:
            import requests
            headers = {"User-Agent": "DouyaSDRSuite/1.0 (offline map cache)"}
            resp = requests.get(url, timeout=self.timeout, headers=headers)
            if resp.status_code != 200 or not resp.content:
                _log.debug("瓦片获取失败 %s: %s", url, resp.status_code)
                return None
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(resp.content)
            return path
        except Exception as exc:  # 网络异常不得影响主界面
            _log.debug("瓦片下载异常: %s", exc)
            return None

    def warm_area(self, lat, lon, zoom, radius=2):
        """预取某个区域附近的瓦片，便于出行前离线准备。"""
        cx, cy = lonlat_to_tile(lat, lon, zoom)
        count = 0
        for dx in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                if self.get_tile(zoom, cx + dx, cy + dy):
                    count += 1
        return count

    def cached_tile_count(self):
        total = 0
        for root, _dirs, files in os.walk(self.cache_dir):
            total += sum(1 for f in files if f.endswith(".png"))
        return total


class MapProjection:
    """把经纬度映射到画布像素，供 tkinter/Compose 画图层使用。"""

    def __init__(self, center_lat, center_lon, zoom, width=800, height=600):
        self.center_lat = float(center_lat)
        self.center_lon = float(center_lon)
        self.zoom = float(zoom)
        self.width = int(width)
        self.height = int(height)
        self._lat_k = math.cos(math.radians(self.center_lat)) or 1.0

    @property
    def meters_per_pixel(self):
        """当前缩放下的地面分辨率（米/像素）。"""
        return 156543.03392 * math.cos(math.radians(self.center_lat)) / (2 ** self.zoom)

    def to_pixel(self, lat, lon):
        dx = (float(lon) - self.center_lon) * self._lat_k
        dy = (self.center_lat - float(lat))
        scale = self.width / 4.0 * (2 ** (self.zoom - 10))
        return (self.width / 2.0 + dx * scale, self.height / 2.0 + dy * scale)

    def to_latlon(self, px, py):
        scale = self.width / 4.0 * (2 ** (self.zoom - 10))
        dx = (float(px) - self.width / 2.0) / scale
        dy = (float(py) - self.height / 2.0) / scale
        return self.center_lat - dy, self.center_lon + dx / self._lat_k

    def visible_bounds(self):
        lat1, lon1 = self.to_latlon(0, 0)
        lat2, lon2 = self.to_latlon(self.width, self.height)
        return (min(lat1, lat2), min(lon1, lon2), max(lat1, lat2), max(lon1, lon2))


OVERLAY_LAYERS = ("adsb", "ais", "aprs", "beacon", "balloon", "satellite", "vor")


class MapLayers:
    """图层开关状态与要素集合，供地图面板统一渲染。"""

    def __init__(self, enabled=None):
        self.enabled = {k: False for k in OVERLAY_LAYERS}
        if enabled:
            for k, v in enabled.items():
                if k in self.enabled:
                    self.enabled[k] = bool(v)
        self.features = {k: [] for k in OVERLAY_LAYERS}

    def set_enabled(self, layer, value):
        if layer not in self.enabled:
            return False
        self.enabled[layer] = bool(value)
        return True

    def set_features(self, layer, items):
        if layer not in self.features:
            return False
        self.features[layer] = list(items or [])
        return True

    def visible_features(self):
        return {k: v for k, v in self.features.items() if self.enabled.get(k)}

    def to_geojson(self):
        feats = []
        for layer, items in self.visible_features().items():
            for it in items:
                if not isinstance(it, dict):
                    continue
                lat, lon = it.get("lat"), it.get("lon")
                if lat is None or lon is None:
                    continue
                props = {k: v for k, v in it.items() if k not in ("lat", "lon")}
                props["layer"] = layer
                feats.append({"type": "Feature",
                              "properties": props,
                              "geometry": {"type": "Point", "coordinates": [lon, lat]}})
        return {"type": "FeatureCollection", "features": feats}


def offline_status(cache=None):
    """返回离线地图概况，供设置页显示。"""
    cache = cache or TileCache()
    return {"cache_dir": cache.cache_dir, "tiles": cache.cached_tile_count(),
            "online": cache.online_enabled}
