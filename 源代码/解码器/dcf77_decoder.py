# -*- coding: utf-8 -*-
"""DCF77 长波时间信号解码：59 位分钟帧 -> 日期时间。"""
import datetime as _dt

import numpy as np

# 各字段权重（BCD 低位在前）
_MINUTE_W = (1, 2, 4, 8, 10, 20, 40)
_HOUR_W = (1, 2, 4, 8, 10, 20)
_DAY_W = (1, 2, 4, 8, 10, 20)
_MONTH_W = (1, 2, 4, 8, 10)
_YEAR_W = (1, 2, 4, 8, 10, 20, 40, 80)
_WEEKDAY_W = (1, 2, 4)


def _bcd(bits, weights):
    total = 0
    for bit, weight in zip(bits, weights):
        if int(bit) & 1:
            total += weight
    return total


class DCF77Decoder:
    """位级解码器。射频侧的秒脉冲检测由外部（解调器门限）完成。"""

    def __init__(self):
        self.last = None
        self.frames = 0
        self.errors = 0

    def decode_minute(self, bits):
        """输入 59 位（0/1），返回 {minute,hour,day,weekday,month,year,parity_ok}。"""
        arr = [int(b) & 1 for b in np.asarray(bits).ravel()]
        if len(arr) != 59:
            raise ValueError("DCF77 分钟帧必须是 59 位")
        if arr[0] == 1:
            self.errors += 1
            raise ValueError("分钟起始位应为 0")
        # 0 基索引：秒 21-27 为分，28 为校验；29-34 为时，35 为校验；
        # 36-41 为日，42-44 为星期，45-49 为月，50 为日期校验；51-58 为年
        minute = _bcd(arr[21:28], _MINUTE_W)
        hour = _bcd(arr[29:35], _HOUR_W)
        day = _bcd(arr[36:42], _DAY_W)
        weekday = _bcd(arr[42:45], _WEEKDAY_W)
        month = _bcd(arr[45:50], _MONTH_W)
        year = _bcd(arr[51:59], _YEAR_W)
        parity_min = sum(arr[21:28]) % 2 == arr[28]
        parity_hour = sum(arr[29:35]) % 2 == arr[35]
        parity_date = sum(arr[36:50]) % 2 == arr[50]
        valid = all((minute < 60, hour < 24, 1 <= day <= 31, 1 <= month <= 12))
        result = {"minute": minute, "hour": hour, "day": day, "weekday": weekday,
                  "month": month, "year": 2000 + year,
                  "parity_ok": bool(parity_min and parity_hour and parity_date),
                  "valid": bool(valid)}
        if valid and result["parity_ok"]:
            try:
                result["datetime"] = _dt.datetime(result["year"], month, day, hour, minute)
            except ValueError:
                result["valid"] = False
        self.frames += 1
        self.last = result
        return result

    def decode_from_samples(self, samples, sample_rate=1000.0, carrier_hz=77500.0):
        """从 1 秒/位的幅度序列解码（高电平=1，低电平=0）。

        samples 应按 1 秒一段切分后取平均幅度；此接口便于对接解调后的门限输出。
        """
        arr = np.asarray(samples, dtype=np.float64)
        if arr.size < 59:
            raise ValueError("样本不足 59 秒")
        bits = [1 if float(np.mean(arr[i * max(1, arr.size // 59):(i + 1) * max(1, arr.size // 59)])) > 0.5 else 0
                for i in range(59)]
        return self.decode_minute(bits)



def _encode_bcd(value, weights):
    """把十进制数按 BCD 权重表编码成比特列表（个位与十位分开处理）。"""
    value = int(value) % 100
    units = value % 10
    tens = value // 10
    out = []
    for w in weights:
        if w < 10:
            out.append(1 if units & w else 0)
        else:
            out.append(1 if tens & (w // 10) else 0)
    return out


def encode_minute(dt):
    """把日期时间编码成 59 位分钟帧（供测试与模拟发射）。"""
    bits = [0] * 59
    minute = int(dt.minute)
    hour = int(dt.hour)
    day = int(dt.day)
    month = int(dt.month)
    year = int(dt.year) - 2000
    bits[20] = 1  # 时间编码起始位
    bits[21:28] = _encode_bcd(minute, _MINUTE_W)
    bits[28] = sum(bits[21:28]) % 2
    bits[29:35] = _encode_bcd(hour, _HOUR_W)
    bits[35] = sum(bits[29:35]) % 2
    bits[36:42] = _encode_bcd(day, _DAY_W)
    wd = int(dt.isoweekday())
    for i, w in enumerate(_WEEKDAY_W):
        bits[42 + i] = 1 if wd & w else 0
    bits[45:50] = _encode_bcd(month, _MONTH_W)
    bits[50] = sum(bits[36:50]) % 2
    bits[51:59] = _encode_bcd(year, _YEAR_W)
    bits[58] = sum(bits[:58]) % 2
    return bits
