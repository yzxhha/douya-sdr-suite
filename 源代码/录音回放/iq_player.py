# -*- coding: utf-8 -*-
"""IQ 回放：读取 .cs16 录制文件，拖动时间轴、快进慢放，并重绘频谱。"""
import json
import os

import numpy as np


class IQPlayerError(RuntimeError):
    """IQ 文件不可用或元信息损坏。"""


class IQPlayer:
    """IQ 录制文件播放器（离线，不依赖硬件）。"""

    def __init__(self, dat_path=None, meta_path=None):
        self.dat_path = dat_path or ""
        self.meta = {}
        self.duration = 0.0
        self.sample_rate = 0.0
        self.center_freq = 0.0
        self.samples = 0
        self.position = 0          # 当前样本偏移
        self.speed = 1.0
        self._fh = None
        if dat_path:
            self.load(dat_path, meta_path)

    # ---------- 载入 ----------
    def load(self, dat_path, meta_path=None):
        if not dat_path or not os.path.exists(dat_path):
            raise IQPlayerError("IQ 数据文件不存在: %s" % dat_path)
        meta_path = meta_path or (os.path.splitext(dat_path)[0] + ".json")
        self.dat_path = dat_path
        self.meta = {}
        if os.path.exists(meta_path):
            try:
                with open(meta_path, "r", encoding="utf-8") as f:
                    self.meta = json.load(f)
            except (OSError, ValueError) as exc:
                raise IQPlayerError("元信息文件损坏: %s" % exc) from exc
        self.sample_rate = float(self.meta.get("sample_rate", 0) or 0)
        self.center_freq = float(self.meta.get("center_freq", 0) or 0)
        size = os.path.getsize(dat_path)
        self.samples = size // 4
        if self.sample_rate <= 0:
            # 元信息缺失时给出保守估计，避免除零
            self.sample_rate = 1.0
        self.duration = self.samples / self.sample_rate
        self.position = 0
        self._open()
        return True

    def _open(self):
        if self._fh is not None:
            try:
                self._fh.close()
            except OSError:
                pass
        try:
            self._fh = open(self.dat_path, "rb")
        except OSError as exc:
            raise IQPlayerError("无法打开 IQ 文件: %s" % exc) from exc

    def close(self):
        if self._fh is not None:
            try:
                self._fh.close()
            except OSError:
                pass
            self._fh = None

    # ---------- 播放控制 ----------
    def seek(self, seconds):
        """跳转到指定秒，返回实际位置（秒）。"""
        target = int(max(0.0, min(float(seconds or 0), self.duration)) * self.sample_rate)
        self.seek_sample(target)
        return self.position_seconds

    def seek_sample(self, index):
        index = int(max(0, min(index, self.samples)))
        self.position = index
        return self.position

    def skip(self, seconds):
        return self.seek(self.position_seconds + float(seconds or 0))

    def set_speed(self, speed):
        try:
            speed = float(speed)
        except (TypeError, ValueError):
            return self.speed
        self.speed = min(8.0, max(0.1, speed))
        return self.speed

    @property
    def position_seconds(self):
        return self.position / self.sample_rate if self.sample_rate else 0.0

    @property
    def progress(self):
        return (self.position / self.samples) if self.samples else 0.0

    # ---------- 数据读取 ----------
    def read(self, count):
        """从当前位置读取 count 个复样本。"""
        if self._fh is None:
            raise IQPlayerError("文件尚未打开")
        count = int(count)
        if count <= 0:
            return np.zeros(0, dtype=np.complex64)
        remain = max(0, self.samples - self.position)
        count = min(count, remain)
        if count == 0:
            return np.zeros(0, dtype=np.complex64)
        try:
            self._fh.seek(self.position * 4)
            raw = self._fh.read(count * 4)
        except OSError as exc:
            raise IQPlayerError("读取 IQ 失败: %s" % exc) from exc
        arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32767.0
        complex_arr = arr[0::2] + 1j * arr[1::2]
        self.position += complex_arr.size
        return complex_arr.astype(np.complex64)

    def read_at(self, seconds, count):
        """读取指定时间点的一段数据（不移动当前位置）。"""
        saved = self.position
        self.seek(seconds)
        data = self.read(count)
        self.position = saved
        return data

    def spectrum_at(self, engine, seconds=None, fft_size=None):
        """在指定时间点重绘一帧频谱。"""
        if engine is None:
            raise IQPlayerError("需要传入频谱引擎")
        if fft_size:
            engine.set_fft_size(fft_size)
        saved = self.position
        if seconds is not None:
            self.seek(seconds)
        data = self.read(engine.fft_size)
        self.position = saved
        return engine.process(data)
