# -*- coding: utf-8 -*-
"""全模式解调器：WFM/NFM/AM/DSB/USB/LSB/CW/NFMCW，附静噪与稳定性过滤。"""
import numpy as np

from dsp处理 import agc as agc_mod
from dsp处理 import filters

MODES = ("WFM", "NFM", "AM", "DSB", "USB", "LSB", "CW", "NFMCW")
# 各模式的默认带宽（Hz）
DEFAULT_BANDWIDTH = {
    "WFM": 200000.0, "NFM": 15000.0, "AM": 10000.0, "DSB": 10000.0,
    "USB": 3000.0, "LSB": 3000.0, "CW": 500.0, "NFMCW": 1000.0,
}


def _complex_lowpass(x, sample_rate, cutoff, taps=129):
    """对复数据进行对称低通（保留 ±cutoff）。"""
    if cutoff >= sample_rate / 2.0 * 0.98:
        return np.asarray(x)
    coef = filters.design_lowpass(sample_rate, cutoff, taps)
    return filters.apply_fir(x, coef)[0]


def _sideband(x, sample_rate, bandwidth, upper=True, taper=0.1):
    """在频域做单边掩膜，用于 SSB 的上/下边带分离。"""
    x = np.asarray(x, dtype=np.complex128)
    n = x.size
    if n == 0:
        return x
    spec = np.fft.fft(x)
    freqs = np.fft.fftfreq(n, d=1.0 / float(sample_rate))
    half = max(1.0, float(bandwidth) / 2.0)
    edge = max(half * float(taper), 1.0)
    mask = np.zeros(n, dtype=np.float64)
    target = (freqs >= 0) if upper else (freqs < 0)
    dist = np.abs(freqs)
    weight = np.clip((half - dist) / edge, 0.0, 1.0)
    mask[target] = weight[target]
    return np.fft.ifft(spec * mask)


class Squelch:
    """智能静噪：门限 + 最小开启时间 + 关闭宽限 + 尾音消除。"""

    def __init__(self, threshold_db=-80.0, enabled=True, min_open_ms=40,
                 grace_ms=150, sample_rate=48000, tail_ms=20):
        self.threshold_db = float(threshold_db)
        self.enabled = bool(enabled)
        self.sample_rate = float(sample_rate) if sample_rate else 48000.0
        self.min_open = int(float(min_open_ms) * self.sample_rate / 1000.0)
        self.grace = int(float(grace_ms) * self.sample_rate / 1000.0)
        self.tail = int(float(tail_ms) * self.sample_rate / 1000.0)
        self.is_open = False
        self._open_count = 0
        self._close_count = 0
        self._tail_left = 0

    def reset(self):
        self.is_open = False
        self._open_count = 0
        self._close_count = 0
        self._tail_left = 0

    def update(self, level_db, block_size):
        """根据当前电平更新开关状态，返回是否开启。"""
        if not self.enabled:
            self.is_open = True
            return True
        if level_db >= self.threshold_db:
            self._open_count += 1
            self._close_count = 0
            if self._open_count >= max(1, self.min_open):
                self.is_open = True
            self._tail_left = self.tail
        else:
            self._close_count += 1
            self._open_count = 0
            if self._close_count >= max(1, self.grace):
                self.is_open = False
        return self.is_open

    def apply(self, audio):
        """按开关状态裁剪音频，关闭时淡出以避免爆音。"""
        audio = np.asarray(audio, dtype=np.float64)
        if not self.enabled or self.is_open:
            return audio
        if audio.size == 0:
            return audio
        out = audio.copy()
        fade = min(out.size, max(1, self.tail))
        if fade > 1:
            out[-fade:] *= np.linspace(1.0, 0.0, fade)
        head = out.size - fade
        if head > 0:
            out[:head] = 0.0
        return out


class StabilityGate:
    """信号稳定性过滤器：Min Open + Grace timing，防止短暂脉冲误触发。"""

    def __init__(self, min_open_ms=50, grace_ms=200, sample_rate=48000):
        self.sample_rate = float(sample_rate) if sample_rate else 48000.0
        self.min_open_samples = int(min_open_ms * self.sample_rate / 1000.0)
        self.grace_samples = int(grace_ms * self.sample_rate / 1000.0)
        self._stable_on = 0
        self._stable_off = 0
        self.active = False

    def feed(self, level_db, threshold_db, block_size):
        if level_db >= threshold_db:
            self._stable_on += block_size
            self._stable_off = 0
        else:
            self._stable_off += block_size
            self._stable_on = 0
        if not self.active and self._stable_on >= max(1, self.min_open_samples):
            self.active = True
        elif self.active and self._stable_off >= max(1, self.grace_samples):
            self.active = False
        return self.active


class Demodulator:
    """解调器实例。sample_rate 为 IQ 采样率，audio_rate 为输出音频采样率。"""

    def __init__(self, mode="WFM", sample_rate=2.4e6, audio_rate=48000,
                 bandwidth=None, audio_low_pass=15000.0, audio_high_pass=80.0,
                 gain=1.0, deemphasis_us=75.0, agc_mode="medium",
                 squelch_enabled=True, squelch_db=-80.0, notch_freq=None,
                 auto_notch=False):
        self.mode = mode if mode in MODES else "WFM"
        self.sample_rate = float(sample_rate) if sample_rate else 2.4e6
        self.audio_rate = float(audio_rate) if audio_rate else 48000.0
        self.bandwidth = float(bandwidth) if bandwidth else DEFAULT_BANDWIDTH[self.mode]
        self.audio_low_pass = float(audio_low_pass) if audio_low_pass else 15000.0
        self.audio_high_pass = float(audio_high_pass) if audio_high_pass else 80.0
        self.gain = float(gain) if gain else 1.0
        self.deemphasis_us = float(deemphasis_us or 75.0)
        self.notch_freq = float(notch_freq) if notch_freq else None
        self.auto_notch = bool(auto_notch)
        self.agc = agc_mod.AGC(agc_mode, target=0.4, sample_rate=self.audio_rate)
        self.squelch = Squelch(squelch_db, squelch_enabled, sample_rate=self.audio_rate)
        self.meter = agc_mod.SignalMeter()
        self._bfo_phase = 0.0
        self.bfo_hz = 700.0

    # ---------- 参数设置 ----------
    def set_mode(self, mode):
        if mode not in MODES:
            return False
        self.mode = mode
        self.bandwidth = DEFAULT_BANDWIDTH[mode]
        return True

    def set_bandwidth(self, bw):
        try:
            bw = float(bw)
        except (TypeError, ValueError):
            return False
        if bw <= 0:
            return False
        self.bandwidth = min(bw, self.sample_rate * 0.95)
        return True

    def set_audio_filters(self, low_pass=None, high_pass=None):
        if low_pass and float(low_pass) > 0:
            self.audio_low_pass = min(float(low_pass), self.audio_rate / 2.0 * 0.95)
        if high_pass and float(high_pass) > 0:
            self.audio_high_pass = float(high_pass)

    def set_squelch(self, enabled=None, threshold_db=None):
        if enabled is not None:
            self.squelch.enabled = bool(enabled)
        if threshold_db is not None:
            self.squelch.threshold_db = float(threshold_db)

    # ---------- 主流程 ----------
    def demodulate(self, iq, return_info=False):
        """输入复基带数据，输出音频数组。return_info=True 时附带电平信息。"""
        iq = np.asarray(iq, dtype=np.complex128).ravel()
        level_db = agc_mod.power_dbm(iq, self.meter.ref_offset)
        self.meter.update(iq)
        if iq.size == 0:
            empty = np.zeros(0, dtype=np.float64)
            return (empty, {"level_db": level_db}) if return_info else empty
        audio = self._demod_core(iq)
        audio = self._to_audio_rate(audio)
        audio = self._audio_chain(audio)
        self.squelch.update(level_db, audio.size)
        audio = self.squelch.apply(audio)
        if return_info:
            return audio, {"level_db": level_db, "open": self.squelch.is_open}
        return audio

    def _demod_core(self, iq):
        sr = self.sample_rate
        mode = self.mode
        half_bw = max(self.bandwidth / 2.0, 100.0)
        if mode in ("WFM", "NFM", "NFMCW"):
            x = _complex_lowpass(iq, sr, half_bw)
            audio = np.zeros(x.size, dtype=np.float64)
            if x.size > 1:
                prod = x[1:] * np.conj(x[:-1])
                # 相位差 -> 频率偏移，归一化到 ±1
                audio[1:] = np.angle(prod) / np.pi
            return audio
        if mode == "AM":
            x = _complex_lowpass(iq, sr, half_bw)
            env = np.abs(x)
            return env - float(np.mean(env))
        if mode == "DSB":
            x = _complex_lowpass(iq, sr, half_bw)
            return np.real(x) - float(np.mean(np.real(x)))
        if mode == "USB":
            x = _sideband(iq, sr, self.bandwidth, upper=True)
            return np.real(x)
        if mode == "LSB":
            x = _sideband(iq, sr, self.bandwidth, upper=False)
            return np.real(x)
        if mode == "CW":
            # 窄带取出载波后与本地拍频混频，得到可听的等幅报音调
            x = _complex_lowpass(iq, sr, max(self.bandwidth / 2.0, 60.0))
            n = np.arange(x.size)
            self._bfo_phase = (self._bfo_phase + 2.0 * np.pi * self.bfo_hz * x.size / sr) % (2 * np.pi)
            lo = np.exp(1j * (2.0 * np.pi * self.bfo_hz * n / sr + self._bfo_phase))
            return np.real(x * lo)
        return np.real(iq)

    def _to_audio_rate(self, audio):
        sr = self.sample_rate
        factor = int(round(sr / self.audio_rate))
        if factor <= 1:
            return np.asarray(audio, dtype=np.float64)
        y = filters.decimate(audio, factor)
        actual = sr / factor
        if abs(actual - self.audio_rate) > 1.0:
            y = filters.resample_to(y, actual, self.audio_rate)
        return np.asarray(y, dtype=np.float64)

    def _audio_chain(self, audio):
        audio = np.asarray(audio, dtype=np.float64)
        if audio.size == 0:
            return audio
        ar = self.audio_rate
        if self.audio_high_pass > 0 and self.audio_high_pass < ar / 2.0 * 0.9:
            audio = filters.highpass(ar, self.audio_high_pass, audio, taps=63)
        if self.audio_low_pass > 0 and self.audio_low_pass < ar / 2.0 * 0.95:
            audio = filters.lowpass(ar, self.audio_low_pass, audio, taps=63)
        if self.mode in ("WFM", "NFM", "NFMCW"):
            audio = filters.deemphasis(audio, ar, self.deemphasis_us)
        if self.auto_notch and self.notch_freq:
            try:
                audio = filters.notch(audio, ar, min(self.notch_freq, ar / 2.0 * 0.9))
            except ValueError:
                pass
        audio = self.agc.process(audio)
        return np.clip(audio * self.gain, -1.0, 1.0)


def measure_tone_frequency(audio, sample_rate):
    """测出音频主频（Hz），用于自检与自动陷波。无声时返回 0。"""
    audio = np.asarray(audio, dtype=np.float64)
    if audio.size < 16:
        return 0.0
    spec = np.abs(np.fft.rfft(audio * np.hanning(audio.size)))
    idx = int(np.argmax(spec[1:]) + 1)
    return float(idx) * float(sample_rate) / float(audio.size)
