# -*- coding: utf-8 -*-
"""SDR 数据源基类与统一异常。所有具体驱动都必须实现同一接口。"""
import numpy as np


class SdrError(Exception):
    """SDR 操作错误，带错误码便于界面提示。"""

    CODES = {
        "driver_missing": "驱动未安装",
        "open_failed": "设备打开失败",
        "busy": "设备被占用",
        "param": "参数非法",
        "io": "读写失败",
        "closed": "设备已关闭",
    }

    def __init__(self, code, message=""):
        self.code = code if code in self.CODES else "io"
        super().__init__(message or self.CODES[self.code])


class BaseSource:
    """数据源接口：open/close/read_samples 与频率、增益控制。"""

    driver = "base"

    def __init__(self, sample_rate=2.4e6, center_freq=100e6):
        self._sample_rate = float(sample_rate) if sample_rate else 2.4e6
        self._center_freq = float(center_freq) if center_freq else 100e6
        self._opened = False
        self.name = "未命名设备"
        self.serial = ""

    # ---------- 生命周期 ----------
    def open(self):
        raise NotImplementedError

    def close(self):
        self._opened = False

    @property
    def is_open(self):
        return bool(self._opened)

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    # ---------- 数据 ----------
    def read_samples(self, count):
        raise NotImplementedError

    # ---------- 参数 ----------
    @property
    def sample_rate(self):
        return self._sample_rate

    @property
    def center_freq(self):
        return self._center_freq

    def set_sample_rate(self, rate):
        try:
            rate = float(rate)
        except (TypeError, ValueError):
            raise SdrError("param", "采样率必须是数字")
        if rate <= 0:
            raise SdrError("param", "采样率必须大于 0")
        self._sample_rate = rate
        return rate

    def set_center_freq(self, freq):
        try:
            freq = float(freq)
        except (TypeError, ValueError):
            raise SdrError("param", "频率必须是数字")
        if freq < 0:
            raise SdrError("param", "频率不能为负")
        self._center_freq = freq
        return freq

    def set_gain(self, gain):
        return 0.0

    def gain_range(self):
        return (0.0, 0.0, 0.0)

    @property
    def frequency_range(self):
        return (0.0, 0.0)

    def info(self):
        return {"name": self.name, "driver": self.driver, "serial": self.serial,
                "sample_rate": self._sample_rate, "center_freq": self._center_freq,
                "open": self._opened}
