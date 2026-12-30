# -*- coding: utf-8 -*-
"""APRS 解码：AX.25 帧（位填充、CRC16-X25）与位置/气象报文解析。"""
import numpy as np

FLAG = 0x7E


def crc16_x25(data):
    """AX.25 使用的 CRC-16/X-25（反射多项式 0x8408）。"""
    crc = 0xFFFF
    for b in data:
        crc ^= int(b)
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0x8408
            else:
                crc >>= 1
    return crc ^ 0xFFFF


def bit_stuff(data):
    """对字节流做 AX.25 位填充，返回比特列表（不含首尾标志）。"""
    bits = []
    ones = 0
    for b in data:
        for i in range(7, -1, -1):
            bit = (int(b) >> i) & 1
            bits.append(bit)
            if bit:
                ones += 1
                if ones == 5:
                    bits.append(0)
                    ones = 0
            else:
                ones = 0
    return bits


def bit_unstuff(bits):
    """撤销位填充，返回字节列表。"""
    out = []
    ones = 0
    current = 0
    count = 0
    for bit in bits:
        if ones == 5 and bit == 0:
            ones = 0
            continue
        current = (current << 1) | bit
        count += 1
        ones = ones + 1 if bit else 0
        if count == 8:
            out.append(current & 0xFF)
            current = 0
            count = 0
    return out


def _addr_field(call, ssid=0, last=False):
    call = (call or "").upper().ljust(6)[:6]
    ssid = int(ssid or 0) & 0x0F
    bits = 0
    for ch in call:
        bits = (bits << 8) | ord(ch)
    ssid_byte = 0x60 | (ssid << 1) | (1 if last else 0)
    return [((bits >> s) & 0xFF) << 1 for s in (40, 32, 24, 16, 8, 0)] + [ssid_byte]


def build_ax25(dest="APRS", src="N0CALL", payload="", digis=None, ssid=0):
    """构造完整 AX.25 UI 帧（字节），供测试与模拟发射。"""
    digis = digis or []
    # AX.25 规范：只有最后一个地址字段（源或最后一个中继）的尾位置 1
    parts = _addr_field(dest, 0, last=False)
    for d in digis:
        parts += _addr_field(d, 0, last=False)
    parts += _addr_field(src, ssid, last=True)
    body = parts + [0x03, 0xF0] + [ord(c) for c in (payload or "")]
    fcs = crc16_x25(body)
    body += [fcs & 0xFF, (fcs >> 8) & 0xFF]
    return body


class APRSDecoder:
    """从 AX.25 帧字节或比特流中解析 APRS 报文。"""

    def __init__(self):
        self.messages = []
        self.crc_errors = 0

    def feed_bits(self, bits):
        """输入带标志位的比特流，自动切帧并解析。"""
        arr = [int(b) for b in np.asarray(bits).ravel()]
        out = []
        start = None
        for i, bit in enumerate(arr):
            if bit == 1 and arr[i:i + 8] == [1, 1, 1, 1, 1, 1, 1, 0] and start is None:
                start = i + 8
        if start is None:
            return out
        body = bit_unstuff(arr[start:])
        msg = self.feed_bytes(body)
        if msg:
            out.append(msg)
        return out

    def feed_bytes(self, data):
        data = [int(b) & 0xFF for b in np.asarray(data).ravel()]
        if len(data) < 18:
            self.crc_errors += 1
            return None
        body, fcs = data[:-2], data[-2:]
        expect = crc16_x25(body)
        got = fcs[0] | (fcs[1] << 8)
        if expect != got:
            self.crc_errors += 1
            return None
        addrs = []
        i = 0
        while i + 7 <= len(body):
            call = "".join(chr(body[i + k] >> 1) for k in range(6)).strip()
            ssid_byte = body[i + 6]
            ssid = (ssid_byte >> 1) & 0x0F
            addrs.append({"call": call, "ssid": ssid, "last": bool(ssid_byte & 1)})
            i += 7
            if addrs[-1]["last"]:
                break
        if len(addrs) < 2 or i + 2 > len(body):
            return None
        src = addrs[-1]
        info = "".join(chr(b) for b in body[i + 2:])
        result = {"source": "%s-%d" % (src["call"], src["ssid"]) if src["ssid"] else src["call"],
                  "dest": addrs[0]["call"], "path": [a["call"] for a in addrs[1:-1]],
                  "info": info}
        result.update(self.parse_position(info))
        self.messages.append(result)
        return result

    @staticmethod
    def parse_position(info):
        """解析 APRS 报文中的经纬度与符号。"""
        info = info or ""
        res = {"lat": None, "lon": None, "symbol": "", "comment": ""}
        for prefix in "!=/@":
            idx = info.find(prefix)
            if idx >= 0 and len(info) >= idx + 19:
                body = info[idx + 1:]
                # 带时间戳的 / 与 @ 报文需要跳过 7 字符
                if prefix in "/@" and len(body) > 7:
                    body = body[7:]
                lat_s = body[0:8]
                lon_s = body[9:18]
                try:
                    lat = float(lat_s[0:2]) + float(lat_s[2:7]) / 60.0
                    if lat_s[7] == "S":
                        lat = -lat
                    lon = float(lon_s[0:3]) + float(lon_s[3:8]) / 60.0
                    if lon_s[8] == "W":
                        lon = -lon
                    if -90 <= lat <= 90 and -180 <= lon <= 180:
                        res["lat"] = round(lat, 5)
                        res["lon"] = round(lon, 5)
                        res["symbol"] = body[8]
                        res["comment"] = body[18:].strip()
                except (IndexError, ValueError):
                    pass
                return res
        return res

    @property
    def last(self):
        return self.messages[-1] if self.messages else None


def build_position_payload(lat, lon, comment="", symbol="/", ssid=0):
    """生成 APRS 非压缩位置报文。"""
    lat_hemi = "N" if lat >= 0 else "S"
    lon_hemi = "E" if lon >= 0 else "W"
    lat = abs(float(lat))
    lon = abs(float(lon))
    lat_s = "%02d%05.2f%s" % (int(lat), (lat - int(lat)) * 60.0, lat_hemi)
    lon_s = "%03d%05.2f%s" % (int(lon), (lon - int(lon)) * 60.0, lon_hemi)
    return "!%s%s%s%s" % (lat_s, symbol, lon_s, comment)
