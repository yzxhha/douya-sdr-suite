# -*- coding: utf-8 -*-
"""配置存储：JSON 原子写入 + 线程锁 + 点号路径访问 + 设备独立配置。

配置文件损坏时自动备份并回落到默认值，绝不让程序因配置问题崩溃。
"""
import json
import os
import shutil
import threading
import time

from 通用 import paths

DEFAULT_CONFIG = {
    "language": "zh_CN",          # 首次启动为空字符串，由语言选择窗口写入
    "theme": "dark",
    "first_run": True,
    "online": {
        "enabled": True,          # 总开关，关闭后完全离线
        "eibi": True,
        "callook": True,
        "tle": True,
        "weather": True,
        "opensky": True,
        "aprs": False,
        "radioref": False,
        "time": True,
        "tile": True,
        "update": True,
        "plugin_market": True,
        "swx": True,
        "dmr": True,
        "aprs_api_key": "",
        "radioref_api_key": "",
        "tile_url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    },
    "audio": {
        "output_device": "",
        "sample_rate": 48000,
        "volume": 0.7,
        "deemphasis_us": 75,
        "eq_enabled": False,
        "nr_mode": "off",
    },
    "spectrum": {
        "fft_size": 2048,
        "window": "hann",
        "averaging": "exponential",
        "avg_alpha": 0.25,
        "ref_offset": 0.0,
        "unit": "dbm",
        "waterfall_speed": 50,
        "waterfall_palette": "viridis",
        "waterfall_depth": 200,
    },
    "demod": {
        "mode": "WFM",
        "bandwidth": 200000,
        "audio_low_pass": 15000,
        "audio_high_pass": 80,
        "demod_gain": 1.0,
        "squelch_enabled": True,
        "squelch_db": -80.0,
        "agc_mode": "medium",
    },
    "markers": [],
    "bands": [],
    "bookmarks": [],
    "receiver": {
        "lat": 39.9042,
        "lon": 116.4074,
        "source": "manual",
    },
    "coverage": {
        "tx_power_dbm": 30.0,
        "rx_gain_dbi": 2.0,
        "antenna": "dipole",
        "manual_radius_m": None,
    },
    "devices": {},          # 序列号 -> 该设备独立配置
    "ppm": 0,
    "shortcuts": {},
    "last_frequency": 100000000,
    "recent_frequencies": [],
    "iq": {"speed": 1.0},
    "voice": {"model": "base", "threads": 4, "language": "auto", "binary": ""},
}


def deep_merge(base, patch):
    """递归合并字典，patch 覆盖 base 的同名键，返回新字典。"""
    if not isinstance(base, dict):
        return patch if patch is not None else base
    out = dict(base)
    if not isinstance(patch, dict):
        return out
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


class ConfigStore:
    """线程安全的配置对象。"""

    def __init__(self, path=None, defaults=None):
        self._path = path or paths.config_path()
        self._defaults = defaults or DEFAULT_CONFIG
        self._lock = threading.RLock()
        self._data = json.loads(json.dumps(self._defaults))
        self.last_error = None

    # ---------- 读写 ----------
    def load(self):
        with self._lock:
            if not os.path.exists(self._path):
                return False
            try:
                with open(self._path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if not isinstance(loaded, dict):
                    raise ValueError("配置文件根节点必须是对象")
                self._data = deep_merge(self._defaults, loaded)
                return True
            except (OSError, ValueError) as exc:
                self.last_error = str(exc)
                try:
                    shutil.copy2(self._path, self._path + ".bad.%d" % int(time.time()))
                except OSError:
                    pass
                self._data = json.loads(json.dumps(self._defaults))
                return False

    def save(self):
        with self._lock:
            try:
                paths.ensure_dir(os.path.dirname(self._path))
            except ValueError:
                return False
            tmp = self._path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self._data, f, ensure_ascii=False, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self._path)
                return True
            except OSError as exc:
                self.last_error = str(exc)
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except OSError:
                    pass
                return False

    # ---------- 点号路径访问 ----------
    def get(self, key, default=None):
        with self._lock:
            node = self._data
            for part in str(key).split("."):
                if not isinstance(node, dict) or part not in node:
                    return default
                node = node[part]
            return node

    def set(self, key, value):
        with self._lock:
            parts = str(key).split(".")
            node = self._data
            for part in parts[:-1]:
                if not isinstance(node.get(part), dict):
                    node[part] = {}
                node = node[part]
            node[parts[-1]] = value
        return True

    def update(self, patch):
        with self._lock:
            self._data = deep_merge(self._data, patch)
        return True

    def as_dict(self):
        with self._lock:
            return json.loads(json.dumps(self._data))

    # ---------- 设备独立配置 ----------
    def device_section(self, serial):
        """取某设备的独立配置，不存在时用默认值初始化。"""
        if not serial:
            return {}
        with self._lock:
            devices = self._data.setdefault("devices", {})
            if serial not in devices:
                devices[serial] = {
                    "gain": "auto",
                    "ppm": self._data.get("ppm", 0),
                    "sample_rate": 2400000,
                    "offset_tuning": True,
                    "antenna": "",
                    "last_frequency": self._data.get("last_frequency", 100000000),
                }
            return devices[serial]

    def set_device_value(self, serial, key, value):
        sec = self.device_section(serial)
        sec[key] = value
        return True

    # ---------- 最近频率 ----------
    def push_recent_frequency(self, freq, limit=30):
        try:
            freq = int(freq)
        except (TypeError, ValueError):
            return
        with self._lock:
            recent = self._data.setdefault("recent_frequencies", [])
            if freq in recent:
                recent.remove(freq)
            recent.insert(0, freq)
            del recent[limit:]
            self._data["last_frequency"] = freq
