# -*- coding: utf-8 -*-
"""频谱计算引擎：FFT、窗函数、平均、噪声基底、峰值搜索与快照对比。"""
import math
import os

import numpy as np

from 通用 import logger

_log = logger.get("dsp.fft")

WINDOWS = ("rect", "hann", "hamming", "blackman", "flat_top")
AVERAGING_MODES = ("off", "linear", "exponential", "peak")
_MIN_FFT = 512
_MAX_FFT = 65536


def window_coeffs(size, name="hann"):
    """生成窗函数系数，未知名称回落到 hann。"""
    if size <= 0:
        raise ValueError("窗长度必须为正")
    if name == "hann":
        return np.hanning(size)
    if name == "hamming":
        return np.hamming(size)
    if name == "blackman":
        return np.blackman(size)
    if name == "flat_top":
        return np.blackmanharris(size)
    return np.ones(size)


def next_pow2(n):
    """返回不小于 n 的 2 的幂，并限制在 512~65536。"""
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = 2048
    n = max(_MIN_FFT, min(_MAX_FFT, n))
    p = 1
    while p < n:
        p <<= 1
    return min(p, _MAX_FFT)


class SpectrumFrame:
    """一帧频谱数据（频率轴 + 功率）。"""

    __slots__ = ("freqs", "power_db", "noise_floor_db", "rbw", "timestamp")

    def __init__(self, freqs, power_db, rbw=0.0, timestamp=None):
        self.freqs = np.asarray(freqs, dtype=np.float64)
        self.power_db = np.asarray(power_db, dtype=np.float64)
        self.rbw = float(rbw)
        self.timestamp = timestamp or 0.0
        self.noise_floor_db = float(np.median(self.power_db)) if self.power_db.size else -200.0

    def __len__(self):
        return int(self.power_db.size)

    def peak(self, min_separation_hz=None, count=1):
        """返回 [(频率, 功率dB), ...]，按功率降序。"""
        if self.power_db.size < 3:
            return []
        sep = int(max(1, (min_separation_hz or self.rbw * 6) // max(self.rbw, 1e-9)))
        idx = _local_maxima(self.power_db, sep)
        idx = sorted(idx, key=lambda i: self.power_db[i], reverse=True)[:max(1, int(count))]
        return [(float(self.freqs[i]), float(self.power_db[i])) for i in idx]

    def value_at(self, freq_hz):
        """取最接近给定频率的功率值，无数据返回 None。"""
        if self.freqs.size == 0:
            return None
        i = int(np.argmin(np.abs(self.freqs - float(freq_hz))))
        return float(self.power_db[i])

    def to_csv_rows(self):
        return [("freq_hz", "power_db")] + [
            ("%.1f" % f, "%.3f" % p) for f, p in zip(self.freqs, self.power_db)]

    def save_csv(self, path):
        """导出频谱 CSV，返回写入的路径。"""
        if not path:
            raise ValueError("导出路径不能为空")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("freq_hz,power_db\n")
            for fr, p in zip(self.freqs, self.power_db):
                f.write("%.1f,%.3f\n" % (fr, p))
        return path


def _local_maxima(data, min_sep):
    """简单的局部极大值搜索，带最小间隔约束。"""
    n = len(data)
    out = []
    last = -min_sep
    order = np.argsort(data)[::-1]
    for i in order:
        # 只保留严格的局部极大值
        if (i > 0 and data[i] < data[i - 1]) or (i < n - 1 and data[i] < data[i + 1]):
            continue
        if i - last < min_sep:
            continue
        out.append(int(i))
        last = int(i)
    return out


class SpectrumEngine:
    """把 IQ 采样流转换为频谱帧。线程安全：process 内部加锁。"""

    def __init__(self, fft_size=2048, sample_rate=2.4e6, center_freq=100e6,
                 window="hann", averaging="exponential", avg_alpha=0.25,
                 ref_offset=0.0, unit="dbm"):
        import threading
        self._lock = threading.RLock()
        self.fft_size = next_pow2(fft_size)
        self.sample_rate = float(sample_rate) if sample_rate else 2.4e6
        self.center_freq = float(center_freq) if center_freq else 0.0
        self.window = window if window in WINDOWS else "hann"
        self.averaging = averaging if averaging in AVERAGING_MODES else "exponential"
        self.avg_alpha = float(avg_alpha) if 0 < float(avg_alpha) <= 1 else 0.25
        self.ref_offset = float(ref_offset or 0.0)
        self.unit = unit or "dbm"
        self._win = window_coeffs(self.fft_size, self.window)
        self._win_sum = float(self._win.sum()) or 1.0
        self._avg_power = None
        self._vbw_hz = 0.0
        self._update_rbw()

    # ---------- 参数 ----------
    def _update_rbw(self):
        self.rbw = float(self.sample_rate) / float(self.fft_size)
        if self._vbw_hz <= 0:
            self.vbw = self.rbw

    def set_fft_size(self, size):
        with self._lock:
            self.fft_size = next_pow2(size)
            self._win = window_coeffs(self.fft_size, self.window)
            self._win_sum = float(self._win.sum()) or 1.0
            self._avg_power = None
            self._update_rbw()

    def set_sample_rate(self, rate):
        if rate and float(rate) > 0:
            with self._lock:
                self.sample_rate = float(rate)
                self._avg_power = None
                self._update_rbw()

    def set_center_freq(self, freq):
        with self._lock:
            self.center_freq = float(freq or 0.0)

    def set_window(self, name):
        if name in WINDOWS:
            with self._lock:
                self.window = name
                self._win = window_coeffs(self.fft_size, name)
                self._win_sum = float(self._win.sum()) or 1.0
                self._avg_power = None

    def set_averaging(self, mode):
        if mode in AVERAGING_MODES:
            with self._lock:
                self.averaging = mode
                if mode == "off":
                    self._avg_power = None

    def set_vbw(self, vbw_hz):
        """VBW 通过平滑系数实现，值越小越平滑。"""
        self._vbw_hz = max(0.0, float(vbw_hz or 0.0))
        self.vbw = self._vbw_hz if self._vbw_hz > 0 else self.rbw

    def set_ref_offset(self, db):
        self.ref_offset = float(db or 0.0)

    def reset_average(self):
        with self._lock:
            self._avg_power = None

    # ---------- 计算 ----------
    def process(self, iq):
        """输入一维复数数组，输出 SpectrumFrame。数据不足时返回全 -200dB 帧。"""
        iq = np.asarray(iq, dtype=np.complex128).ravel()
        n = self.fft_size
        with self._lock:
            if iq.size < n:
                iq = np.concatenate([np.zeros(n - iq.size, dtype=np.complex128), iq])
            block = iq[:n]
            spec = np.fft.fftshift(np.fft.fft(block * self._win))
            # 复基带正弦幅度 1.0 对应 0dB：相干增益就是窗和本身，直接归一化
            mag = np.abs(spec) / self._win_sum
            power = 20.0 * np.log10(np.maximum(mag, 1e-12)) + self.ref_offset
            self._apply_average(power)
            freqs = (self.center_freq + (np.arange(n, dtype=np.float64) - n / 2.0)
                     * (self.sample_rate / n))
            frame = SpectrumFrame(freqs.copy(), self._last_power.copy(),
                                  rbw=self.rbw, timestamp=0.0)
            if self._vbw_hz > 0 and self._vbw_hz < self.rbw * 4:
                frame.power_db = _smooth(frame.power_db, max(1, int(self.rbw / max(self._vbw_hz, 1e-9))))
            frame.noise_floor_db = self._estimate_noise(frame.power_db)
            return frame

    def _apply_average(self, power):
        if self.averaging == "off" or self._avg_power is None:
            self._avg_power = power.copy()
        elif self.averaging == "linear" or self.averaging == "exponential":
            alpha = 1.0 if self.averaging == "linear" else self.avg_alpha
            self._avg_power = alpha * power + (1.0 - alpha) * self._avg_power
        elif self.averaging == "peak":
            self._avg_power = np.maximum(self._avg_power, power)
        self._last_power = self._avg_power

    @staticmethod
    def _estimate_noise(power_db):
        """噪声基底：取 20 分位再加 1.5dB 修正，抗单频干扰。"""
        if power_db.size == 0:
            return -200.0
        return float(np.percentile(power_db, 20) + 1.5)


def _smooth(data, k):
    if k <= 1:
        return data
    kernel = np.ones(k) / float(k)
    return np.convolve(data, kernel, mode="same")


class SpectrumSnapshot:
    """频谱快照，用于"频谱差异对比"。"""

    def __init__(self, frame, label=""):
        self.freqs = np.array(frame.freqs, copy=True)
        self.power_db = np.array(frame.power_db, copy=True)
        self.label = label
        self.rbw = frame.rbw

    def save(self, path):
        if not path:
            raise ValueError("快照路径不能为空")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        np.savez_compressed(path, freqs=self.freqs, power=self.power_db,
                            rbw=self.rbw, label=self.label)
        return path

    @classmethod
    def load(cls, path):
        data = np.load(path, allow_pickle=False)
        obj = cls.__new__(cls)
        obj.freqs = np.asarray(data["freqs"], dtype=np.float64)
        obj.power_db = np.asarray(data["power"], dtype=np.float64)
        obj.rbw = float(data["rbw"]) if "rbw" in data else 0.0
        obj.label = str(data["label"]) if "label" in data else ""
        return obj

    def compare(self, frame, threshold_db=3.0):
        """返回差异结果：新增信号与消失信号的掩码与频点。"""
        cur = np.asarray(frame.power_db, dtype=np.float64)
        if cur.size != self.power_db.size:
            raise ValueError("频谱长度不一致，无法对比")
        diff = cur - self.power_db
        added = diff > abs(float(threshold_db))
        removed = diff < -abs(float(threshold_db))
        return {
            "added_mask": added,
            "removed_mask": removed,
            "added_freqs": frame.freqs[added].tolist(),
            "removed_freqs": frame.freqs[removed].tolist(),
            "diff_db": diff,
        }
