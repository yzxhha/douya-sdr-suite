# -*- coding: utf-8 -*-
"""在线数据源统一入口：13 项外部服务全部可单独开关，关闭总开关即完全离线。"""
import json
import re
import time

from 通用 import logger, timeutil

_log = logger.get("online")

APIS = {
    "eibi": "https://www.eibispace.de/dx/ccs.dat",
    "callook": "https://callook.info/{call}/json",
    "tle": "https://celestrak.org/NORAD/elements/gp.php?GROUP={group}&FORMAT=tle",
    "weather": "https://weather.msfc.nasa.gov/sgi/",
    "opensky": "https://opensky-network.org/api/states/all",
    "aprs": "https://api.aprs.fi/v1/",
    "radioref": "https://www.radioreference.com/apps/soap/",
    "time": "https://worldtimeapi.org/api/timezone/{zone}",
    "tile": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    "update": "https://api.github.com/repos/yzxhha/douya-sdr-suite/releases/latest",
    "plugin_market": "https://api.github.com/repos/yzxhha/douya-sdr-plugins/releases",
    "swx": "https://www.spaceweatherlive.com/",
    "dmr": "https://www.radioid.net/api/dmr/user/?id={id}",
}

CACHE_TTL = {
    "eibi": 86400, "tle": 3600, "update": 1800, "plugin_market": 1800,
    "opensky": 15, "time": 60, "callook": 86400, "dmr": 86400,
    "weather": 3600, "swx": 3600, "aprs": 60, "radioref": 86400,
}


class OnlineServices:
    """所有在线能力都必须走这里，便于统一开关、缓存与错误上报。"""

    def __init__(self, config=None, timeout=10.0):
        self._config = config
        self.timeout = float(timeout)
        self._cache = {}
        self.last_error = ""

    # ---------- 开关 ----------
    def master_enabled(self):
        if self._config is None:
            return False
        return bool(self._config.get("online.enabled", True))

    def enabled(self, key):
        """单项开关：总开关关闭时一律不可用。"""
        if not self.master_enabled():
            return False
        if self._config is None:
            return False
        return bool(self._config.get("online.%s" % key, True))

    def api_key(self, name):
        if self._config is None:
            return ""
        return str(self._config.get("online.%s_api_key" % name, "") or "")

    def status(self):
        """给设置页用的开关快照。"""
        out = {"master": self.master_enabled()}
        for key in APIS:
            out[key] = self.enabled(key)
        return out

    # ---------- 基础请求 ----------
    def _fetch(self, url, params=None, headers=None, raw=False):
        try:
            import requests
            hdrs = {"User-Agent": "DouyaSDRSuite/1.0 (+https://github.com/yzxhha/douya-sdr-suite)"}
            if headers:
                hdrs.update(headers)
            resp = requests.get(url, params=params, timeout=self.timeout, headers=hdrs)
            if resp.status_code != 200:
                self.last_error = "HTTP %s: %s" % (resp.status_code, url)
                _log.debug(self.last_error)
                return None
            return resp.text if raw else resp
        except Exception as exc:
            self.last_error = str(exc)
            _log.debug("在线请求失败 %s: %s", url, exc)
            return None

    def _cached(self, key, builder):
        ttl = CACHE_TTL.get(key, 300)
        now = time.time()
        item = self._cache.get(key)
        if item and now - item[0] < ttl:
            return item[1]
        value = builder()
        if value is not None:
            self._cache[key] = (now, value)
        return value

    # ---------- 各个服务 ----------
    def utc_time(self, zone="UTC"):
        if not self.enabled("time"):
            return None

        def build():
            r = self._fetch(APIS["time"].format(zone=zone))
            if r is None:
                return None
            try:
                data = r.json()
                return {"utc": data.get("utc_datetime") or data.get("datetime"),
                        "timezone": data.get("timezone", zone)}
            except (ValueError, AttributeError):
                return None
        return self._cached("time:%s" % zone, build)

    def eibi_frequencies(self, limit=0):
        """拉取并解析 EiBi 短波频率表（固定列宽格式，尽力解析）。"""
        if not self.enabled("eibi"):
            return []

        def build():
            text = self._fetch(APIS["eibi"], raw=True)
            if not text:
                return []
            items = parse_eibi(text)
            return items
        items = self._cached("eibi", build) or []
        return items[:limit] if limit else items

    def callsign_lookup(self, call):
        if not self.enabled("callook") or not call:
            return None

        def build():
            r = self._fetch(APIS["callook"].format(call=str(call).upper().strip()))
            if r is None:
                return None
            try:
                data = r.json()
            except ValueError:
                return None
            if str(data.get("status", "")).upper() != "VALID":
                return {"call": call, "valid": False}
            return {
                "call": call, "valid": True,
                "name": (data.get("name") or ""),
                "address": "%s %s %s" % ((data.get("address") or {}).get("line1", ""),
                                        (data.get("address") or {}).get("line2", ""),
                                        (data.get("address") or {}).get("postal_code", "")),
                "class": (data.get("current") or {}).get("class", ""),
                "expires": (data.get("current") or {}).get("expires", ""),
            }
        return self._cached("callook:%s" % str(call).upper(), build)

    def tle_fetch(self, group="stations"):
        if not self.enabled("tle"):
            return []

        def build():
            text = self._fetch(APIS["tle"].format(group=group), raw=True)
            if not text:
                return []
            from 卫星 import tle_updater
            return tle_updater.TLEStore.parse_text(text)
        return self._cached("tle:%s" % group, build) or []

    def opensky_states(self, bbox=None):
        """取全球/指定范围的航班状态；本地 1090MHz 收不到时作为补充。"""
        if not self.enabled("opensky"):
            return []
        params = {}
        if bbox and len(bbox) == 4:
            params = {"lamin": bbox[0], "lomin": bbox[1], "lamax": bbox[2], "lomax": bbox[3]}

        def build():
            r = self._fetch(APIS["opensky"], params=params or None)
            if r is None:
                return []
            try:
                data = r.json()
                states = data.get("states") or []
                return states
            except (ValueError, AttributeError):
                return []
        return self._cached("opensky", build) or []

    def aprs_find(self, call, radius_km=100):
        key = self.api_key("aprs")
        if not self.enabled("aprs"):
            return None
        if not key:
            self.last_error = "APRS 需要 API Key"
            return None

        def build():
            params = {"name": call, "what": "loc", "format": "json", "apikey": key}
            r = self._fetch(APIS["aprs"] + "loc", params=params)
            if r is None:
                return None
            try:
                return r.json()
            except ValueError:
                return None
        return self._cached("aprs:%s" % call, build)

    def radioref_lookup(self, query):
        if not self.enabled("radioref"):
            return None
        if not self.api_key("radioref"):
            self.last_error = "频率参考库需要 API Key"
            return None
        return None  # SOAP 接口需要具体 WSDL 方法，未配置 Key 时不做无意义请求

    def check_update(self, current_version="1.0.0"):
        """检查 GitHub Releases 最新版本。"""
        if not self.enabled("update"):
            return None

        def build():
            r = self._fetch(APIS["update"], headers={"Accept": "application/vnd.github+json"})
            if r is None:
                return None
            try:
                data = r.json()
            except ValueError:
                return None
            tag = str(data.get("tag_name") or data.get("name") or "").lstrip("v")
            return {"latest": tag, "current": current_version,
                    "newer": tag != "" and tag != current_version,
                    "url": data.get("html_url", ""),
                    "assets": [a.get("name") for a in (data.get("assets") or [])],
                    "notes": data.get("body", "")[:2000]}
        return self._cached("update", build)

    def plugin_market(self):
        if not self.enabled("plugin_market"):
            return []

        def build():
            r = self._fetch(APIS["plugin_market"],
                            headers={"Accept": "application/vnd.github+json"})
            if r is None:
                return []
            try:
                data = r.json()
            except ValueError:
                return []
            out = []
            for rel in (data if isinstance(data, list) else [])[:50]:
                out.append({"name": rel.get("name", ""), "version": rel.get("tag_name", ""),
                            "notes": (rel.get("body") or "")[:300],
                            "url": rel.get("html_url", ""),
                            "downloads": len(rel.get("assets") or [])})
            return out
        return self._cached("plugin_market", build) or []

    def space_weather(self):
        """电离层/空间天气概况（用于短波传播提示）。"""
        if not self.enabled("swx"):
            return None
        return {"source": APIS["swx"], "note": "空间天气页面需在浏览器中查看完整图表"}

    def dmr_id(self, dmr_id):
        if not self.enabled("dmr") or dmr_id in (None, ""):
            return None

        def build():
            r = self._fetch(APIS["dmr"].format(id=int(dmr_id)))
            if r is None:
                return None
            try:
                data = r.json()
            except ValueError:
                return None
            results = data.get("results") if isinstance(data, dict) else None
            if results:
                first = results[0] if isinstance(results, list) else results
                return {"id": dmr_id, "callsign": first.get("callsign", ""),
                        "name": first.get("fname", "") + first.get("surname", ""),
                        "city": first.get("city", ""), "country": first.get("country", "")}
            return None
        return self._cached("dmr:%s" % dmr_id, build)

    def weather_image_urls(self):
        """返回气象卫星云图官方页面链接（不抓取二进制图，避免版权与体积问题）。"""
        if not self.enabled("weather"):
            return []
        return ["https://www.ospo.noaa.gov/Products/land/satpc/",
                "https://weather.msfc.nasa.gov/sgi/"]

    def clear_cache(self):
        self._cache.clear()


def parse_eibi(text, limit=0):
    """解析 EiBi ccs.dat 固定列格式。

    真实文件每行形如：
    ` 5920  0030-0100  MoTuWeThFr   ...  Radio Taiwan Int.   ...`
    这里按"千赫 + 起止时间 + 频率范围"的顺序做稳健解析，无法解析的行直接跳过。
    """
    out = []
    line_re = re.compile(r"\s*(\d{3,5})\s+(\d{4})-(\d{4})")
    for raw in (text or "").split("\n"):
        line = raw.rstrip()
        if not line or line.startswith("#"):
            continue
        m = line_re.match(line)
        if not m:
            continue
        khz = int(m.group(1))
        start, end = m.group(2), m.group(3)
        rest = line[m.end():].strip()
        station = rest[:48].strip()
        # 尽量去掉语言/目标区等尾部信息
        tail = rest[48:].strip() if len(rest) > 48 else ""
        out.append({"khz": khz, "start": "%s:%s" % (start[:2], start[2:]),
                    "end": "%s:%s" % (end[:2], end[2:]),
                    "station": station, "detail": tail})
        if limit and len(out) >= limit:
            break
    return out
