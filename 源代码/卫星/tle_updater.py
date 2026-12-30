# -*- coding: utf-8 -*-
"""TLE 数据更新：从 CelesTrak 拉取分组数据、本地缓存与手动导入。"""
import json
import os
import time

from 通用 import logger, paths
from 卫星 import satellite_tracker

_log = logger.get("sat.tle")

CELESTRAK_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP={group}&FORMAT=tle"
GROUPS = ("stations", "weather", "amateur", "gps-ops", "noaa", "goes", "sarsat")


class TLEStore:
    """TLE 本地缓存与远端刷新。"""

    def __init__(self, directory=None, timeout=15.0):
        self.directory = directory or paths.data_dir("satellite")
        self.timeout = float(timeout)
        self.cache = {}

    def path_for(self, group):
        return os.path.join(self.directory, "%s.tle" % group)

    def load_local(self, group):
        path = self.path_for(group)
        if not os.path.exists(path):
            return []
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except OSError as exc:
            _log.warning("读取 TLE 缓存失败: %s", exc)
            return []
        return self.parse_text(text)

    @staticmethod
    def parse_text(text):
        """把多组三行 TLE 解析成列表，兼容缺少名称行的两行格式。"""
        lines = [ln.rstrip() for ln in (text or "").split("\n") if ln.strip()]
        out = []
        i = 0
        n = len(lines)
        while i < n:
            if lines[i].startswith("1 ") and i + 1 < n and lines[i + 1].startswith("2 "):
                tle = satellite_tracker.parse_tle(lines[i] + "\n" + lines[i + 1])
                if tle:
                    out.append(tle)
                i += 2
                continue
            if (i + 2 < n and not lines[i].startswith("1 ")
                    and lines[i + 1].startswith("1 ") and lines[i + 2].startswith("2 ")):
                tle = satellite_tracker.parse_tle("\n".join(lines[i:i + 3]))
                if tle:
                    out.append(tle)
                i += 3
                continue
            i += 1
        return out

    def fetch(self, group="stations", save=True):
        """从 CelesTrak 拉取分组 TLE，失败返回空列表并记录日志。"""
        url = CELESTRAK_URL.format(group=group)
        try:
            import requests
            resp = requests.get(url, timeout=self.timeout,
                               headers={"User-Agent": "DouyaSDRSuite/1.0"})
            if resp.status_code != 200 or not resp.text.strip():
                _log.warning("TLE 拉取失败 %s: HTTP %s", group, resp.status_code)
                return []
            text = resp.text
        except Exception as exc:
            _log.warning("TLE 拉取异常 %s: %s", group, exc)
            return []
        items = self.parse_text(text)
        if items and save:
            try:
                paths.ensure_dir(self.directory)
                with open(self.path_for(group), "w", encoding="utf-8") as f:
                    f.write(text)
                with open(os.path.join(self.directory, "%s.meta.json" % group), "w",
                          encoding="utf-8") as f:
                    json.dump({"group": group, "count": len(items),
                               "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
                              f, ensure_ascii=False, indent=2)
            except OSError as exc:
                _log.warning("写入 TLE 缓存失败: %s", exc)
        self.cache[group] = items
        return items

    def import_file(self, path):
        """从本地文件导入 TLE。"""
        if not path or not os.path.exists(path):
            raise ValueError("TLE 文件不存在: %s" % path)
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return self.parse_text(f.read())
        except OSError as exc:
            raise ValueError("读取 TLE 文件失败: %s" % exc) from exc

    def last_update(self, group):
        path = os.path.join(self.directory, "%s.meta.json" % group)
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f).get("updated", "")
        except (OSError, ValueError):
            return ""


def find_satellite(items, keyword):
    """在 TLE 列表里按名称/编号模糊查找。"""
    kw = (keyword or "").strip().upper()
    if not kw:
        return None
    for it in items or []:
        if kw in it.get("name", "").upper() or kw == it.get("norad", ""):
            return it
    return None
