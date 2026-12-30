# -*- coding: utf-8 -*-
"""音频增强：十段图形均衡器、压缩器与限幅器。"""
import numpy as np
from scipy.signal import lfilter

EQ_BANDS = (31.5, 63.0, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)


def _peaking_biquad(sample_rate, f0, gain_db, q=1.2):
    """RBJ 峰值均衡二阶系数。"""
    f0 = min(max(float(f0), 20.0), sample_rate * 0.45)
    A = 10.0 ** (float(gain_db) / 40.0)
    w0 = 2.0 * np.pi * f0 / sample_rate
    alpha = np.sin(w0) / (2.0 * max(float(q), 0.1))
    b0 = 1.0 + alpha * A
    b1 = -2.0 * np.cos(w0)
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * np.cos(w0)
    a2 = 1.0 - alpha / A
    return np.array([b0, b1, b2]) / a0, np.array([a0, a1, a2]) / a0


class GraphicEQ:
    """十段图形均衡器，按频段增益逐个串接二阶滤波器。"""

    def __init__(self, sample_rate=48000, gains=None):
        self.sample_rate = float(sample_rate or 48000)
        self.bands = list(EQ_BANDS)
        self.gains = list(gains) if gains and len(gains) == len(self.bands) else [0.0] * len(self.bands)
        self.enabled = False
        self._coefs = []
        self._rebuild()

    def _rebuild(self):
        self._coefs = [_peaking_biquad(self.sample_rate, f, g) for f, g in zip(self.bands, self.gains)]

    def set_gain(self, index, gain_db):
        if not 0 <= index < len(self.bands):
            return False
        self.gains[index] = float(np.clip(gain_db, -24.0, 24.0))
        self._rebuild()
        return True

    def set_gains(self, gains):
        if not gains or len(gains) != len(self.bands):
            return False
        self.gains = [float(np.clip(g, -24.0, 24.0)) for g in gains]
        self._rebuild()
        return True

    def process(self, audio):
        if not self.enabled:
            return np.asarray(audio, dtype=np.float64)
        y = np.asarray(audio, dtype=np.float64).copy()
        for b, a in self._coefs:
            y = lfilter(b, a, y)
        return np.clip(y, -1.0, 1.0)


class Compressor:
    """动态范围压缩器：超过阈值后按压缩比衰减，带起音/释放。"""

    def __init__(self, sample_rate=48000, threshold_db=-18.0, ratio=3.0,
                 attack_ms=10.0, release_ms=120.0, makeup_db=0.0):
        self.sample_rate = float(sample_rate or 48000)
        self.threshold_db = float(threshold_db)
        self.ratio = max(1.0, float(ratio))
        self.attack = self._coef(attack_ms)
        self.release = self._coef(release_ms)
        self.makeup = 10.0 ** (float(makeup_db) / 20.0)
        self.enabled = True
        self._env = 0.0

    def _coef(self, ms):
        ms = max(0.0, float(ms))
        if ms <= 0:
            return 1.0
        return float(np.exp(-1.0 / (self.sample_rate * ms / 1000.0)))

    def process(self, audio):
        x = np.asarray(audio, dtype=np.float64)
        if not self.enabled or x.size == 0:
            return x * self.makeup
        thr = 10.0 ** (self.threshold_db / 20.0)
        out = np.empty_like(x)
        for i in range(x.size):
            a = abs(x[i])
            self._env = (self.attack * self._env + (1.0 - self.attack) * a) if a > self._env \
                else (self.release * self._env + (1.0 - self.release) * a)
            if self._env > thr and thr > 0:
                over_db = 20.0 * np.log10(self._env / thr)
                reduce_db = over_db * (1.0 - 1.0 / self.ratio)
                g = 10.0 ** (-reduce_db / 20.0)
            else:
                g = 1.0
            out[i] = x[i] * g
        return out * self.makeup


class Limiter:
    """限幅器：硬上限 + 短前瞻平滑，防止突发大音量削波失真。"""

    def __init__(self, sample_rate=48000, ceiling_db=-1.0, lookahead_ms=5.0):
        self.sample_rate = float(sample_rate or 48000)
        self.ceiling = 10.0 ** (float(ceiling_db) / 20.0)
        self.lookahead = max(1, int(self.sample_rate * float(lookahead_ms) / 1000.0))
        self.enabled = True

    def process(self, audio):
        x = np.asarray(audio, dtype=np.float64)
        if not self.enabled or x.size == 0:
            return x
        # 前瞻窗口内的峰值包络
        k = self.lookahead
        pad = np.concatenate([np.abs(x), np.zeros(k)])
        kernel = np.ones(k) / float(k)
        env = np.convolve(pad, kernel, mode="same")[:x.size]
        gain = np.where(env > self.ceiling, self.ceiling / np.maximum(env, 1e-9), 1.0)
        return np.clip(x * gain, -self.ceiling, self.ceiling)


class AudioEnhancer:
    """音频增强链路：均衡 -> 压缩 -> 限幅。"""

    def __init__(self, sample_rate=48000):
        self.eq = GraphicEQ(sample_rate)
        self.compressor = Compressor(sample_rate)
        self.limiter = Limiter(sample_rate)
        self.enabled = False

    def process(self, audio):
        if not self.enabled:
            return np.asarray(audio, dtype=np.float64)
        y = self.eq.process(audio)
        y = self.compressor.process(y)
        return self.limiter.process(y)
