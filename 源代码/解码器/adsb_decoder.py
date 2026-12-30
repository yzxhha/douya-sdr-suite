# -*- coding: utf-8 -*-
"""ADS-B（1090MHz Mode-S 扩展电文）解码：CRC24 校验、DF17 字段解析、CPR 定位。"""
import math

import numpy as np

CRC24_POLY = 0xFFF409
_CHARSET = "#ABCDEFGHIJKLMNOPQRSTUVWXYZ#####_###############0123456789######"
NZ = 15
EARTH_RADIUS_M = 6371000.0


def hex_to_int(hexstr):
    return int(str(hexstr).replace(" ", ""), 16)


def int_to_bits(value, nbits):
    return [(value >> (nbits - 1 - i)) & 1 for i in range(nbits)]


def crc24_remainder(msg112):
    """对 112 位电文做 CRC24 余数计算，合法 DF17 电文余数为 0。"""
    reg = int(msg112) & ((1 << 112) - 1)
    for i in range(111, 23, -1):
        if reg & (1 << i):
            reg ^= CRC24_POLY << (i - 24)
    return reg & 0xFFFFFF


def parity_ok(msg112):
    return crc24_remainder(msg112) == 0


def append_crc(payload88):
    """给 88 位载荷补上 CRC24，返回完整 112 位整数（供测试与模拟）。"""
    reg = (int(payload88) & ((1 << 88) - 1)) << 24
    for i in range(111, 23, -1):
        if reg & (1 << i):
            reg ^= CRC24_POLY << (i - 24)
    return (int(payload88) << 24) | (reg & 0xFFFFFF)


def cpr_nl(lat):
    """CPR 纬度分区数 NL。"""
    lat = abs(float(lat))
    if lat >= 87.0:
        return 2
    if lat < 1e-9:
        return 59
    nz = 15
    a = 1.0 - math.cos(math.pi / (2.0 * nz))
    b = math.cos(math.pi / 180.0 * lat) ** 2
    v = 1.0 - a / b
    v = min(1.0, max(-1.0, v))
    return int(math.floor(2.0 * math.pi / math.acos(v)))


def encode_cpr(lat, lon, odd=False):
    """空中目标的 CPR 编码，返回 (lat_cpr, lon_cpr)，各 17 位。"""
    lat = float(lat)
    lon = float(lon)
    dlat = 360.0 / (4 * NZ - (1 if odd else 0))
    yz = int(math.floor((2 ** 17) * (lat % dlat) / dlat + 0.5)) & 0x1FFFF
    rlat = dlat * (yz / (2 ** 17) + math.floor(lat / dlat))
    nl = cpr_nl(rlat)
    dlon = 360.0 / max(nl - (1 if odd else 0), 1)
    xz = int(math.floor((2 ** 17) * (lon % dlon) / dlon + 0.5)) & 0x1FFFF
    return yz, xz


def decode_cpr_global(lat_even, lon_even, lat_odd, lon_odd, latest_odd):
    """由一对偶/奇帧解出经纬度。"""
    j = int(math.floor(59.0 * lat_even / 131072.0 - 60.0 * lat_odd / 131072.0 + 0.5))
    lat_e = 6.0 * ((j % 60) + lat_even / 131072.0)
    lat_o = (360.0 / 59.0) * ((j % 59) + lat_odd / 131072.0)
    if lat_e >= 270.0:
        lat_e -= 360.0
    if lat_o >= 270.0:
        lat_o -= 360.0
    lat = lat_o if latest_odd else lat_e
    if not -90.0 <= lat <= 90.0:
        return None
    nl = cpr_nl(lat)
    ni = max(nl - (1 if latest_odd else 0), 1)
    dlon = 360.0 / ni
    m = int(math.floor(lon_even * (nl - 1) / 131072.0 - lon_odd * nl / 131072.0 + 0.5))
    lon = dlon * ((m % ni) + (lon_odd if latest_odd else lon_even) / 131072.0)
    if lon >= 180.0:
        lon -= 360.0
    return lat, lon


def decode_callsign(me_bits, start):
    """从 ME 字段的指定位置解析 8 个 6 位字符的呼号。"""
    chars = []
    for i in range(8):
        idx = 0
        for b in me_bits[start + i * 6:start + i * 6 + 6]:
            idx = (idx << 1) | b
        chars.append(_CHARSET[idx] if 0 <= idx < len(_CHARSET) else "#")
    return "".join(chars).replace("#", "").replace("_", "").strip()


class ADSBDecoder:
    """逐条电文解码，并按 ICAO 地址维护飞机列表。"""

    def __init__(self):
        self.aircraft = {}
        self.messages = 0
        self.crc_errors = 0
        self._last_even = {}
        self._last_odd = {}

    def feed_hex(self, hexmsg):
        try:
            value = hex_to_int(hexmsg)
        except (TypeError, ValueError):
            return None
        return self.feed_int(value)

    def feed_int(self, value):
        value = int(value) & ((1 << 112) - 1)
        if not parity_ok(value):
            self.crc_errors += 1
            return None
        bits = int_to_bits(value, 112)
        df = value >> 107
        if df != 17 and df != 18:
            return None
        icao = (value >> 80) & 0xFFFFFF
        me_bits = bits[32:88]
        rec = self.aircraft.setdefault(icao, {
            "icao": "%06X" % icao, "callsign": "", "altitude_ft": None,
            "lat": None, "lon": None, "speed_kt": None, "track_deg": None,
            "vert_rate_fpm": None, "last_seen": 0.0, "messages": 0})
        return self._parse_me(me_bits, rec)

    def _parse_me(self, me_bits, rec):
        self.messages += 1
        rec["messages"] += 1
        tc = 0
        for b in me_bits[:5]:
            tc = (tc << 1) | b
        if 1 <= tc <= 4:
            rec["callsign"] = decode_callsign(me_bits, 8)
            return {"type": "identification", "icao": rec["icao"],
                    "callsign": rec["callsign"]}
        if 9 <= tc <= 18:
            alt = self._decode_altitude(me_bits[8:20])
            odd = me_bits[21] & 1
            lat_cpr = self._bits_to_int(me_bits[22:39])
            lon_cpr = self._bits_to_int(me_bits[39:56])
            rec["altitude_ft"] = alt
            key = rec["icao"]
            if odd:
                self._last_odd[key] = (lat_cpr, lon_cpr, alt)
            else:
                self._last_even[key] = (lat_cpr, lon_cpr, alt)
            pos = None
            if key in self._last_even and key in self._last_odd:
                ev = self._last_even[key]
                od = self._last_odd[key]
                alt_ok = (ev[2] is None or od[2] is None or abs(ev[2] - od[2]) < 1000)
                if alt_ok:
                    pos = decode_cpr_global(ev[0], ev[1], od[0], od[1], bool(odd))
            if pos:
                rec["lat"], rec["lon"] = pos
            out = {"type": "position", "icao": rec["icao"], "altitude_ft": alt,
                   "lat": rec["lat"], "lon": rec["lon"], "odd": bool(odd)}
            return out
        if tc == 19:
            return self._parse_velocity(me_bits, rec)
        return {"type": "other", "icao": rec["icao"], "tc": tc}

    @staticmethod
    def _bits_to_int(bits):
        v = 0
        for b in bits:
            v = (v << 1) | b
        return v

    @staticmethod
    def _decode_altitude(alt_bits):
        """12 位高度字段，Q=1 时按 25ft 递增。"""
        if len(alt_bits) != 12:
            return None
        q = alt_bits[7]
        if not q:
            return None  # Gillham 编码本实现不支持
        value = ADSBDecoder._bits_to_int(alt_bits[:7] + alt_bits[8:])
        return value * 25 - 1000

    def _parse_velocity(self, me_bits, rec):
        subtype = self._bits_to_int(me_bits[5:8])
        if subtype not in (1, 2):
            return {"type": "velocity", "icao": rec["icao"], "subtype": subtype}
        ew_sign = me_bits[13]
        ew = self._bits_to_int(me_bits[14:24])
        ns_sign = me_bits[24]
        ns = self._bits_to_int(me_bits[25:35])
        vew = (ew - 1) * (4 if subtype == 2 else 1) * (-1 if ew_sign else 1)
        vns = (ns - 1) * (4 if subtype == 2 else 1) * (-1 if ns_sign else 1)
        speed = int(round(math.hypot(vew, vns)))
        track = int(round(math.degrees(math.atan2(vew, vns)))) % 360
        vr_sign = me_bits[36]
        vr = self._bits_to_int(me_bits[37:46])
        rate = None
        if vr:
            rate = (vr - 1) * 64 * (-1 if vr_sign else 1)
        rec["speed_kt"] = speed
        rec["track_deg"] = track
        rec["vert_rate_fpm"] = rate
        return {"type": "velocity", "icao": rec["icao"], "speed_kt": speed,
                "track_deg": track, "vert_rate_fpm": rate}

    def snapshot(self):
        """返回当前飞机列表（按 ICAO 排序）。"""
        return [self.aircraft[k] for k in sorted(self.aircraft.keys())]


def build_df17(icao, tc, me_payload_bits):
    """构造一条合法的 DF17 电文（供测试与模拟）。me_payload_bits 为 51 位。"""
    me = ((int(tc) & 0x1F) << 51) | int(me_payload_bits)
    payload88 = (17 << 83) | (5 << 80) | ((int(icao) & 0xFFFFFF) << 56) | (me & ((1 << 56) - 1))
    return append_crc(payload88)
