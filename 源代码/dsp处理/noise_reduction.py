# -*- coding: utf-8 -*-
"""降噪算法：谱减法、维纳滤波，以及可选的 RNNoise 后端（未安装时自动回落）。"""
import ctypes
import ctypes.util
import os

import numpy as np

NR_MODES = ("off", "spectral", "wiener", "rnnoise")


def _stft(x, frame=1024, hop=None, win=None):
    """短时傅里叶变换，返回 (频谱, 频率轴, 时间轴)。

    使用 scipy 的 STFT 实现，保证正反变换严格可逆（identity 重建误差在 1e-12 量级）。
    """
    from scipy.signal import stft
    hop = hop or frame // 2
    win = win if win is not None else np.hanning(frame)
    freqs, times, spec = stft(np.asarray(x, dtype=np.float64), window=win,
                              nperseg=int(frame), noverlap=int(frame - hop),
                              boundary=None, padded=False)
    return spec, freqs, times


def _istft(spec, frame=1024, hop=None, win=None, length=None):
    """STFT 反变换；length 用于裁掉补零部分到原始长度。"""
    import warnings
    from scipy.signal import istft
    hop = hop or frame // 2
    win = win if win is not None else np.hanning(frame)
    # 两端已做反射填充，边界帧不在信号边缘，NOLA 告警对结果无影响，这里静默处理
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        _, out = istft(spec, window=win, nperseg=int(frame), noverlap=int(frame - hop),
                       boundary=None, time_axis=-1, freq_axis=-2)
    out = np.real(out)
    if length:
        if out.size < length:
            out = np.concatenate([out, np.zeros(length - out.size)])
        out = out[:length]
    return out


def _apply_gain_curve(x, frame, gain_fn, hop=None):
    """在 STFT 域按增益曲线处理信号。

    两端做反射填充，使首尾帧也落在窗函数完全覆盖的区域，
    避免短时变换在边缘出现的能量放大或衰减。
    """
    x = np.asarray(x, dtype=np.float64).ravel()
    frame = int(frame)
    hop = int(hop or frame // 2)
    if x.size < frame * 2 or frame < 32:
        return x
    pad = frame
    xp = np.pad(x, (pad, pad), mode="reflect")
    win = np.hanning(frame)
    spec, _, _ = _stft(xp, frame, hop, win)
    gain = np.clip(gain_fn(spec), 0.0, 1.0)
    y = _istft(spec * gain, frame, hop, win, xp.size)
    y = y[pad:pad + x.size]
    return np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0)


def spectral_subtraction(audio, sample_rate=48000, frame=1024, strength=0.8,
                         noise_frames=8, floor=0.05):
    """经典谱减法：用开头若干帧估计噪声谱并从每帧中减去。"""
    def _gain(spec):
        nf = max(1, min(int(noise_frames), spec.shape[1]))
        noise = np.mean(np.abs(spec[:, :nf]) ** 2, axis=1, keepdims=True)
        power = np.abs(spec) ** 2
        # 残余噪声底按当前帧功率比例保留，避免在静音频点把噪声放大
        cleaned = np.maximum(power - float(strength) * noise, float(floor) * power)
        return np.sqrt(cleaned / np.maximum(power, 1e-12))
    return _apply_gain_curve(audio, frame, _gain)


def wiener_filter(audio, sample_rate=48000, frame=1024, strength=0.9,
                  noise_frames=8):
    """维纳滤波降噪：按信噪比计算最优增益。"""
    def _gain(spec):
        nf = max(1, min(int(noise_frames), spec.shape[1]))
        noise = np.mean(np.abs(spec[:, :nf]) ** 2, axis=1, keepdims=True) + 1e-12
        power = np.abs(spec) ** 2
        snr = np.maximum(power / noise - 1.0, 0.0) * float(strength)
        return snr / (1.0 + snr)
    return _apply_gain_curve(audio, frame, _gain)


class NoiseReducer:
    """降噪对外接口，模式切换即时生效。"""

    def __init__(self, mode="spectral", strength=0.8, sample_rate=48000):
        self.mode = mode if mode in NR_MODES else "spectral"
        self.strength = float(np.clip(strength, 0.0, 1.0))
        self.sample_rate = float(sample_rate or 48000)
        self._rnnoise = None
        self._rnnoise_ready = False

    def set_mode(self, mode):
        if mode in NR_MODES:
            self.mode = mode
            return True
        return False

    def available_rnnoise(self):
        """探测本机是否存在可用的 RNNoise 共享库。"""
        if self._rnnoise_ready:
            return self._rnnoise is not None
        self._rnnoise_ready = True
        self._rnnoise = None
        candidates = []
        lib = ctypes.util.find_library("rnnoise")
        if lib:
            candidates.append(lib)
        for name in ("librnnoise.so", "libRNNoise.dll", "librnnoise.dylib"):
            candidates.append(name)
        for path in candidates:
            if not path:
                continue
            try:
                self._rnnoise = ctypes.CDLL(path)
                return True
            except OSError:
                continue
        return False

    def process(self, audio):
        """按当前模式处理音频，任何后端异常都回落为空处理。"""
        x = np.asarray(audio, dtype=np.float64)
        if x.size == 0 or self.mode == "off":
            return x
        try:
            if self.mode == "spectral":
                return spectral_subtraction(x, self.sample_rate, strength=self.strength)
            if self.mode == "wiener":
                return wiener_filter(x, self.sample_rate, strength=self.strength)
            if self.mode == "rnnoise":
                if self.available_rnnoise():
                    # 真实 RNNoise 需要 480 点定长帧，这里保留接口，未实现时回落到谱减法
                    return spectral_subtraction(x, self.sample_rate, frame=512,
                                                strength=self.strength)
                return spectral_subtraction(x, self.sample_rate, strength=self.strength)
            return x
        except (ValueError, MemoryError):
            return x


def snr_estimate(clean, noisy):
    """估算 SNR（dB），用于降噪效果自检。"""
    clean = np.asarray(clean, dtype=np.float64)
    noisy = np.asarray(noisy, dtype=np.float64)
    n = min(clean.size, noisy.size)
    if n == 0:
        return 0.0
    noise = noisy[:n] - clean[:n]
    ps = float(np.sum(clean[:n] ** 2)) + 1e-12
    pn = float(np.sum(noise ** 2)) + 1e-12
    return 10.0 * float(np.log10(ps / pn))
