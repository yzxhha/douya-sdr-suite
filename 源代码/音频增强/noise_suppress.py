# -*- coding: utf-8 -*-
"""音频降噪增强面板的后端：统一封装谱减法/维纳/RNNoise 三种降噪。"""
import numpy as np

from dsp处理 import noise_reduction

MODE_LABELS = ("off", "spectral", "wiener", "rnnoise")


class NoiseSuppressor:
    """降噪处理器，供 UI 面板直接调用；任何异常都回落为直通。"""

    def __init__(self, mode="off", strength=0.8, sample_rate=48000):
        self.inner = noise_reduction.NoiseReducer(mode, strength, sample_rate)
        self.sample_rate = float(sample_rate or 48000)

    @property
    def mode(self):
        return self.inner.mode

    def set_mode(self, mode):
        return self.inner.set_mode(mode)

    def set_strength(self, strength):
        try:
            value = float(strength)
        except (TypeError, ValueError):
            return False
        self.inner.strength = float(np.clip(value, 0.0, 1.0))
        return True

    def rnnoise_available(self):
        return bool(self.inner.available_rnnoise())

    def process(self, audio):
        return self.inner.process(audio)
