# -*- coding: utf-8 -*-
"""时间、单位与 S 表换算工具。"""
import datetime as _dt
import math

UTC = _dt.timezone.utc


def utc_now():
    return _dt.datetime.now(UTC)


def local_now():
    return _dt.datetime.now()


def to_iso(dt=None):
    dt = dt or utc_now()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def from_iso(text):
    """解析 ISO 时间字符串，失败返回 None。"""
    if not text or not isinstance(text, str):
        return None
    s = text.strip().replace("Z", "+00:00")
    try:
        dt = _dt.datetime.fromisoformat(s)
    except ValueError:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
            try:
                dt = _dt.datetime.strptime(s[:len(fmt) + 2].strip(), fmt)
                break
            except ValueError:
                continue
        else:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt


def stamp():
    """用于文件名的时间戳：20261230_101500"""
    return local_now().strftime("%Y%m%d_%H%M%S")


def format_frequency(hz):
    """把 Hz 数值格式化为易读字符串。"""
    try:
        hz = float(hz)
    except (TypeError, ValueError):
        return "0 Hz"
    if hz >= 1e9:
        return "%.6f GHz" % (hz / 1e9)
    if hz >= 1e6:
        return "%.6f MHz" % (hz / 1e6)
    if hz >= 1e3:
        return "%.3f kHz" % (hz / 1e3)
    return "%d Hz" % int(round(hz))


def format_span(hz):
    """频率跨度格式化，用于状态栏缩放显示。"""
    try:
        hz = abs(float(hz))
    except (TypeError, ValueError):
        return "0 Hz"
    if hz >= 1e6:
        return "%.3f MHz" % (hz / 1e6)
    if hz >= 1e3:
        return "%.1f kHz" % (hz / 1e3)
    return "%d Hz" % int(round(hz))


def format_distance(meters):
    """小于 1 公里用米，大于等于 1 公里用公里。"""
    try:
        m = float(meters)
    except (TypeError, ValueError):
        return "0 m"
    if m < 0:
        m = 0.0
    if m < 1000.0:
        return "%.0f m" % m
    return "%.1f km" % (m / 1000.0)


def smeter_from_dbm(dbm, freq_hz):
    """dBm 转 S 点文本，如 S7+10dB。

    依据 IARU 惯例：S9 在 30MHz 以下为 -73dBm，30MHz 以上为 -93dBm，
    每增加一个 S 单位对应 6dB。
    """
    try:
        dbm = float(dbm)
    except (TypeError, ValueError):
        return "S0"
    try:
        f = float(freq_hz)
    except (TypeError, ValueError):
        f = 0.0
    s9 = -73.0 if f < 30e6 else -93.0
    if dbm >= s9:
        over = dbm - s9
        if over < 1.0:
            return "S9"
        return "S9+%ddB" % int(round(over))
    level = 9.0 + (dbm - s9) / 6.0
    if level < 0:
        return "S0"
    return "S%d" % int(math.floor(level))


def parse_frequency(text):
    """把用户输入解析为 Hz 整数，支持 145.5M / 145500k / 145500000 等写法。"""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        val = float(text)
        return int(round(val)) if val > 0 else None
    s = str(text).strip().lower().replace(",", "").replace(" ", "")
    if not s:
        return None
    mult = 1.0
    if s.endswith("ghz"):
        mult, s = 1e9, s[:-3]
    elif s.endswith("mhz") or s.endswith("m"):
        mult, s = 1e6, s[:-1] if s.endswith("m") else s[:-3]
    elif s.endswith("khz") or s.endswith("k"):
        mult, s = 1e3, s[:-1] if s.endswith("k") else s[:-3]
    elif s.endswith("hz"):
        s = s[:-2]
    try:
        val = float(s) * mult
    except ValueError:
        return None
    if val <= 0 or val > 6e9:
        return None
    return int(round(val))
