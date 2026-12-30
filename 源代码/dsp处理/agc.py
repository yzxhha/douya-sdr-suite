# -*- coding: utf-8 -*-
"""自动增益控制（AGC）与信号电平测量。"""
import numpy as np

AGC_MODES = ("slow", "medium", "fast", "manual")
# 模式 -> (起音系数, 释放系数)
_MODE_PARAMS = {
    "slow": (0.005, 0.08),
    "medium": (0.02, 0.25),
    "fast": (0.08, 0.60),
    "manual": (0.0, 0.0),
}


def rms(data):
    """均方根幅度。"""
    if data is None or len(data) == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.abs(np.asarray(data, dtype=np.complex128)) ** 2)))


def power_dbm(data, ref_offset=0.0):
    """把一个 IQ 数据块的功率换算成 dBm（相对满量程 + 参考偏置）。"""
    if data is None or len(data) == 0:
        return -200.0
    amp = rms(data)
    if amp < 1e-12:
        return -200.0
    return 20.0 * float(np.log10(amp)) + float(ref_offset)


class AGC:
    """块处理式 AGC，带滞回延迟（hang time），避免弱信号时增益被拉爆。"""

    def __init__(self, mode="medium", target=0.5, sample_rate=48000,
                 delay_ms=200, manual_gain=1.0):
        self.target = float(target) if target > 0 else 0.5
        self.sample_rate = float(sample_rate) if sample_rate else 48000.0
        self.delay_ms = max(0.0, float(delay_ms or 0))
        self.manual_gain = float(manual_gain) if manual_gain else 1.0
        self.mode = mode if mode in AGC_MODES else "medium"
        self.gain = 1.0
        self._attack, self._decay = _MODE_PARAMS[self.mode]
        self._hang = 0  # 剩余保持样本数

    def set_mode(self, mode):
        if mode in AGC_MODES:
            self.mode = mode
            self._attack, self._decay = _MODE_PARAMS[mode]
        return self.mode

    def set_target(self, target):
        if target and target > 0:
            self.target = float(target)

    def set_delay_ms(self, ms):
        self.delay_ms = max(0.0, float(ms or 0))

    def reset(self):
        self.gain = 1.0
        self._hang = 0

    @property
    def hang_samples(self):
        return int(self.delay_ms * self.sample_rate / 1000.0)

    def process(self, data):
        """对数据块做增益归一化，返回同长度数组。"""
        if data is None or len(data) == 0:
            return np.asarray(data)
        x = np.asarray(data, dtype=np.complex128 if np.iscomplexobj(data) else np.float64)
        if self.mode == "manual":
            return x * self.manual_gain
        env = np.abs(x.astype(np.complex128)) if np.iscomplexobj(x) else np.abs(x)
        env = np.maximum(env, 1e-9)
        out = np.empty_like(x)
        hang_max = self.hang_samples
        for i in range(x.size):
            e = env[i]
            err = self.target - e * self.gain
            if err < 0:  # 输入过大，快速压低（起音）
                self.gain += self._attack * err / max(e, 1e-6)
            else:        # 输入过小，缓慢恢复（释放）
                self.gain += self._decay * err / max(e, 1e-6)
            if self.gain > 1000.0:
                self.gain = 1000.0
            if self.gain < 0.0001:
                self.gain = 0.0001
            if err > 0 and hang_max > 0 and self._hang < hang_max:
                self._hang += 1
                self.gain = max(self.gain, 0.5)  # 保持期不下探
            elif err <= 0:
                self._hang = 0
            out[i] = x[i] * self.gain
        return out


class SignalMeter:
    """信号电平表：平滑、峰值保持与 dBm/S 点换算。"""

    def __init__(self, ref_offset=0.0, smooth=0.3):
        self.ref_offset = float(ref_offset or 0.0)
        self.smooth = float(smooth) if 0 < float(smooth) <= 1 else 0.3
        self.level_db = -200.0
        self.peak_db = -200.0

    def update(self, iq_block):
        val = power_dbm(iq_block, self.ref_offset)
        self.level_db = self.smooth * val + (1.0 - self.smooth) * self.level_db
        if self.level_db > self.peak_db:
            self.peak_db = self.level_db
        return self.level_db

    def reset_peak(self):
        self.peak_db = self.level_db

    @property
    def peak(self):
        return self.peak_db
