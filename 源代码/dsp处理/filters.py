# -*- coding: utf-8 -*-
"""数字滤波器：FIR 设计/执行、抽抽滤波、IIR 陷波、去加重与直流阻断。"""
import math

import numpy as np
from scipy import signal


def _norm_cutoff(sample_rate, cutoff):
    if not sample_rate or sample_rate <= 0:
        raise ValueError("采样率必须为正")
    fc = float(cutoff) / float(sample_rate)
    return max(1e-6, min(0.499999, fc))


def design_lowpass(sample_rate, cutoff, taps=101, window="hamming"):
    """设计线性相位低通 FIR。"""
    taps = int(taps)
    if taps < 3:
        taps = 3
    if taps % 2 == 0:
        taps += 1
    return signal.firwin(taps, _norm_cutoff(sample_rate, cutoff), window=window)


def design_highpass(sample_rate, cutoff, taps=101, window="hamming"):
    taps = int(taps)
    if taps < 3:
        taps = 3
    if taps % 2 == 0:
        taps += 1
    return signal.firwin(taps, _norm_cutoff(sample_rate, cutoff),
                         pass_zero=False, window=window)


def design_bandpass(sample_rate, low, high, taps=201, window="hamming"):
    """设计带通 FIR，参数非法时抛 ValueError。"""
    if low <= 0 or high <= low:
        raise ValueError("带通边界非法")
    if high >= sample_rate / 2.0:
        high = sample_rate / 2.0 * 0.99
    taps = int(taps)
    if taps < 5:
        taps = 5
    if taps % 2 == 0:
        taps += 1
    return signal.firwin(taps, [_norm_cutoff(sample_rate, low),
                                _norm_cutoff(sample_rate, high)],
                         pass_zero=False, window=window)


def apply_fir(data, coef, state=None):
    """零相位无关的因果滤波；返回 (输出, 末状态)。"""
    if data is None or len(data) == 0:
        return np.zeros(0, dtype=np.complex128 if np.iscomplexobj(data) else np.float64), state
    coef = np.asarray(coef, dtype=np.float64).ravel()
    if coef.size == 0:
        return np.asarray(data), state
    if state is None:
        state = np.zeros(coef.size - 1, dtype=np.complex128 if np.iscomplexobj(data) else np.float64)
    out, zf = signal.lfilter(coef, [1.0], data, zi=state)
    return out, zf


class FIRFilter:
    """有状态的 FIR 滤波器，适合流式处理。"""

    def __init__(self, coef):
        self.coef = np.asarray(coef, dtype=np.float64).ravel()
        self._zi = None

    def reset(self):
        self._zi = None

    def process(self, data):
        out, self._zi = apply_fir(data, self.coef, self._zi)
        return out


def lowpass(sample_rate, cutoff, data, taps=101):
    coef = design_lowpass(sample_rate, cutoff, taps)
    return apply_fir(data, coef)[0]


def highpass(sample_rate, cutoff, data, taps=101):
    coef = design_highpass(sample_rate, cutoff, taps)
    return apply_fir(data, coef)[0]


def bandpass(sample_rate, low, high, data, taps=201):
    coef = design_bandpass(sample_rate, low, high, taps)
    return apply_fir(data, coef)[0]


def decimate(data, factor, taps=None):
    """先低通再抽抽，避免混叠。factor 非法时原样返回。"""
    factor = int(factor or 1)
    if factor <= 1:
        return np.asarray(data)
    if taps is None:
        taps = max(31, 12 * factor + 1)
    if taps % 2 == 0:
        taps += 1
    cutoff = 0.45 / float(factor)
    coef = signal.firwin(taps, cutoff, window=("kaiser", 8.0), scale=True)
    filtered, _ = apply_fir(data, coef)
    return filtered[::factor]


def notch(data, sample_rate, freq, q=30.0):
    """零相位 IIR 陷波（单频点）。"""
    if not sample_rate or sample_rate <= 0:
        raise ValueError("采样率必须为正")
    nyq = sample_rate / 2.0
    f = float(freq)
    if f <= 0 or f >= nyq:
        return np.asarray(data)
    b, a = signal.iirnotch(f / nyq, max(1.0, float(q)), fs=2.0)
    return signal.filtfilt(b, a, np.asarray(data))


def dc_block(data, alpha=0.01):
    """一阶直流阻断（高通）。"""
    alpha = float(alpha)
    if not 0 < alpha <= 1:
        alpha = 0.01
    out = np.empty_like(np.asarray(data), dtype=np.complex128 if np.iscomplexobj(data) else np.float64)
    prev_in = 0
    prev_out = 0
    for i, x in enumerate(np.asarray(data)):
        prev_out = alpha * (prev_out + x - prev_in)
        prev_in = x
        out[i] = prev_out
    return out


def preemphasis(data, sample_rate=48000.0, tau_us=75.0):
    """预加重（一阶高通），用于抑制高频衰减。"""
    sr = float(sample_rate) or 48000.0
    tau = max(1e-9, float(tau_us) * 1e-6)
    a = math.exp(-1.0 / (sr * tau))
    x = np.asarray(data, dtype=np.float64)
    y = np.empty_like(x)
    prev = 0.0
    for i in range(x.size):
        y[i] = x[i] - a * prev
        prev = x[i]
    return y


def deemphasis(data, sample_rate=48000.0, tau_us=75.0):
    """去加重（一阶低通），与 preemphasis 互逆。"""
    sr = float(sample_rate) or 48000.0
    tau = max(1e-9, float(tau_us) * 1e-6)
    a = math.exp(-1.0 / (sr * tau))
    x = np.asarray(data, dtype=np.float64)
    y = np.empty_like(x)
    prev = 0.0
    for i in range(x.size):
        prev = (1.0 - a) * x[i] + a * prev
        y[i] = prev
    return y


def resample_to(data, src_rate, dst_rate):
    """按比例重采样，比例非法时原样返回。"""
    if not src_rate or not dst_rate or src_rate <= 0 or dst_rate <= 0:
        return np.asarray(data)
    ratio = float(dst_rate) / float(src_rate)
    if abs(ratio - 1.0) < 1e-6:
        return np.asarray(data)
    n_out = max(1, int(round(len(data) * ratio)))
    return signal.resample(np.asarray(data), n_out)
