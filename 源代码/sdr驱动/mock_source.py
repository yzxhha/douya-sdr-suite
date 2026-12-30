# -*- coding: utf-8 -*-
"""模拟 SDR 数据源：没有真实硬件时提供可控的 IQ 数据流。

它同时是自动化测试的主力数据源，可注入已知正弦波、噪声与 FM 信号。
"""
import threading

import numpy as np

from sdr驱动.source_base import BaseSource, SdrError


class MockSource(BaseSource):
    """可编程信号发生器，read_samples 返回连续相位推演的复基带数据。"""

    driver = "mock"

    def __init__(self, sample_rate=2.4e6, center_freq=100e6, tones=None,
                 noise_level=0.02, fm_stations=None, seed=12345):
        super().__init__(sample_rate, center_freq)
        self.name = "模拟SDR设备（用于演示与自测）"
        self.serial = "MOCK-0001"
        self.tones = list(tones or [])
        self.fm_stations = list(fm_stations or [])
        self.noise_level = float(noise_level)
        self._rng = np.random.default_rng(seed)
        self._n = np.arange(0, dtype=np.float64)
        self._lock = threading.Lock()
        self._offset = 0
        self.gain_value = 1.0

    def open(self):
        self._opened = True
        self._offset = 0
        return True

    def close(self):
        self._opened = False

    def read_samples(self, count):
        try:
            count = int(count)
        except (TypeError, ValueError):
            raise SdrError("param", "采样点数必须是整数")
        if count <= 0:
            raise SdrError("param", "采样点数必须大于 0")
        if not self._opened:
            raise SdrError("closed", "模拟设备尚未打开")
        with self._lock:
            n = np.arange(self._offset, self._offset + count, dtype=np.float64)
            self._offset += count
        sr = self.sample_rate
        sig = np.zeros(count, dtype=np.complex128)
        for tone in self.tones:
            try:
                freq = float(tone.get("freq", 0.0))
                amp = float(tone.get("amp", 1.0))
            except (AttributeError, TypeError, ValueError):
                continue
            sig += amp * np.exp(1j * (2.0 * np.pi * freq * n / sr + float(tone.get("phase", 0))))
        for st in self.fm_stations:
            f_off = float(st.get("offset", 0.0))
            dev = float(st.get("deviation", 75e3))
            audio_hz = float(st.get("audio", 1000.0))
            amp = float(st.get("amp", 0.3))
            mod = np.sin(2.0 * np.pi * audio_hz * n / sr) * dev
            phase = 2.0 * np.pi * (f_off * n / sr) + 2.0 * np.pi * np.cumsum(mod) / sr
            sig += amp * np.exp(1j * phase)
        if self.noise_level > 0:
            noise = (self._rng.standard_normal(count) +
                     1j * self._rng.standard_normal(count)) * self.noise_level / np.sqrt(2.0)
            sig += noise
        return (sig * self.gain_value).astype(np.complex64)

    def set_gain(self, gain):
        self.gain_value = 1.0
        try:
            self.gain_value = float(gain)
        except (TypeError, ValueError):
            self.gain_value = 1.0
        return self.gain_value

    def gain_range(self):
        return (0.0, 50.0, 1.0)

    @property
    def frequency_range(self):
        return (0.0, 1766e6)


def default_mock(center_freq=100e6, sample_rate=2.4e6):
    """默认演示信号：一个 FM 广播风格的宽带信号 + 两个 CW 信标。"""
    src = MockSource(sample_rate=sample_rate, center_freq=center_freq,
                     fm_stations=[{"offset": 0, "deviation": 75e3, "audio": 1000.0,
                                   "amp": 0.6},
                                  {"offset": 400e3, "deviation": 75e3,
                                   "audio": 440.0, "amp": 0.5}],
                     tones=[{"freq": -300e3, "amp": 0.5},
                            {"freq": 250e3, "amp": 0.3}])
    return src
