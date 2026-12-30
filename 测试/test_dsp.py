# -*- coding: utf-8 -*-
"""DSP 单元测试：FFT、滤波、AGC、解调、降噪、C 核心一致性。"""

import os
import sys
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from dsp处理 import c_bridge, filters  # noqa: E402
from dsp处理.agc import AGC, SignalMeter, power_dbm  # noqa: E402
from dsp处理.demodulator import Demodulator, measure_tone_frequency  # noqa: E402
from dsp处理.fft_engine import SpectrumEngine, SpectrumFrame, SpectrumSnapshot  # noqa: E402
from dsp处理.noise_reduction import NoiseReducer, snr_estimate  # noqa: E402


def tone(freq, sample_rate, n, amp=1.0, phase=0.0):
    """生成复基带单音信号。"""
    t = np.arange(n) / float(sample_rate)
    return amp * np.exp(2j * np.pi * freq * t + 1j * phase)


class FFTCase(unittest.TestCase):
    def setUp(self):
        self.sr = 240000.0
        self.n = 2048
        self.engine = SpectrumEngine(fft_size=self.n, sample_rate=self.sr, center_freq=100e6)

    def test_peak_frequency(self):
        """输入 20kHz 单音，频谱峰值频率必须与输入一致（容差 1 个 RBW）。"""
        frame = self.engine.process(tone(20000, self.sr, self.n))
        freq, _ = frame.peak()[0]
        self.assertAlmostEqual(freq - 100e6, 20000, delta=frame.rbw)

    def test_amplitude_normalization(self):
        """单位幅度单音的峰值应在 0dB 附近（允许窗函数扇贝损失）。"""
        frame = self.engine.process(tone(10000, self.sr, self.n))
        peak_db = float(np.max(frame.power_db))
        self.assertLess(abs(peak_db), 1.5)

    def test_rbw(self):
        frame = self.engine.process(tone(10000, self.sr, self.n))
        self.assertAlmostEqual(frame.rbw, self.sr / self.n, places=3)

    def test_averaging_modes(self):
        for mode in ("off", "linear", "exponential", "peak"):
            self.engine.set_averaging(mode)
            frame = self.engine.process(tone(5000, self.sr, self.n))
            self.assertEqual(len(frame), self.n)

    def test_snapshot_compare(self):
        """快照对比要能识别新增与消失的信号。"""
        a = self.engine.process(tone(5000, self.sr, self.n))
        snap = SpectrumSnapshot(a)
        b = self.engine.process(tone(15000, self.sr, self.n))
        diff = snap.compare(b, threshold_db=6.0)
        self.assertTrue(diff["added_mask"].any())
        self.assertTrue(diff["removed_mask"].any())

    def test_csv_export(self):
        frame = self.engine.process(tone(5000, self.sr, self.n))
        path = os.path.join(os.path.dirname(__file__), "_tmp_spectrum.csv")
        frame.save_csv(path)
        with open(path, "r", encoding="utf-8") as fh:
            lines = fh.read().strip().splitlines()
        self.assertGreater(len(lines), self.n)
        os.remove(path)

    def test_fft_size_bounds(self):
        engine = SpectrumEngine(fft_size=100)
        engine.set_fft_size(8192)
        self.assertTrue(512 <= engine.fft_size <= 65536)


class FilterCase(unittest.TestCase):
    def test_lowpass_keeps_tone(self):
        b = filters.design_lowpass(48000, 1000)
        x = np.sin(2 * np.pi * 300 * np.arange(4800) / 48000)
        y, _ = filters.apply_fir(x, b)
        self.assertGreater(np.std(y[1000:]), 0.2)

    def test_decimate_preserves_frequency(self):
        sr = 96000.0
        x = np.exp(2j * np.pi * 1000 * np.arange(9600) / sr)
        y = filters.decimate(x, 4)
        self.assertAlmostEqual(y.size, 2400, delta=2)
        spec = np.abs(np.fft.fft(y))
        peak = int(np.argmax(spec))
        expect = int(round(1000 / (sr / 4) * y.size))
        self.assertLessEqual(abs(peak - expect), 2)

    def test_notch(self):
        sr = 48000.0
        t = np.arange(4800) / sr
        x = np.sin(2 * np.pi * 1000 * t) + 0.6 * np.sin(2 * np.pi * 2000 * t)
        y = filters.notch(x, sr, 2000)
        # 2kHz 分量应被压掉，1kHz 分量应保留
        self.assertLess(abs(np.fft.rfft(y)[200]), abs(np.fft.rfft(x)[200]) * 0.3)
        self.assertGreater(abs(np.fft.rfft(y)[100]), abs(np.fft.rfft(x)[100]) * 0.5)

    def test_deemphasis_roundtrip(self):
        sr = 48000.0
        x = np.sin(2 * np.pi * 1000 * np.arange(4800) / sr)
        y = filters.preemphasis(x, 75.0, sr)
        z = filters.deemphasis(y, 75.0, sr)
        self.assertGreater(np.corrcoef(x[200:], z[200:])[0, 1], 0.95)


class AGCCase(unittest.TestCase):
    def test_power_dbm(self):
        x = np.ones(64) + 1j * np.ones(64)
        self.assertAlmostEqual(power_dbm(x), 3.01, delta=0.5)

    def test_agc_bounds(self):
        agc = AGC("fast")
        x = np.ones(4096) * 0.01
        y = agc.process(x)
        self.assertTrue(np.all(np.abs(y) <= 1.5))

    def test_meter_peak(self):
        meter = SignalMeter()
        meter.update(np.ones(1024))
        self.assertTrue(meter.peak <= 0.0)
        meter.reset_peak()
        self.assertAlmostEqual(meter.peak, meter.level_db)


class DemodCase(unittest.TestCase):
    sr = 240000.0
    audio = 48000.0

    def _fm(self, audio_freq=1000.0, dev=5000.0):
        t = np.arange(int(self.sr * 0.1)) / self.sr
        phase = 2 * np.pi * dev * np.cumsum(np.sin(2 * np.pi * audio_freq * t)) / self.sr
        return np.exp(1j * phase)

    def test_wfm_tone(self):
        d = Demodulator("WFM", self.sr, self.audio)
        audio = d.demodulate(self._fm())
        self.assertAlmostEqual(measure_tone_frequency(audio, self.audio), 1000, delta=60)

    def test_nfm_tone(self):
        d = Demodulator("NFM", self.sr, self.audio)
        audio = d.demodulate(self._fm(1000, 3000))
        self.assertAlmostEqual(measure_tone_frequency(audio, self.audio), 1000, delta=80)

    def test_am_tone(self):
        t = np.arange(int(self.sr * 0.1)) / self.sr
        iq = (1 + 0.6 * np.sin(2 * np.pi * 1000 * t)) * np.exp(1j * 0)
        d = Demodulator("AM", self.sr, self.audio)
        audio = d.demodulate(iq)
        self.assertAlmostEqual(measure_tone_frequency(audio, self.audio), 1000, delta=60)

    def test_usb_tone(self):
        d = Demodulator("USB", self.sr, self.audio)
        audio = d.demodulate(tone(1000, self.sr, int(self.sr * 0.1)))
        self.assertAlmostEqual(measure_tone_frequency(audio, self.audio), 1000, delta=120)

    def test_squelch_closed_silence(self):
        d = Demodulator("NFM", self.sr, self.audio, squelch_enabled=True, squelch_db=-40)
        audio, info = d.demodulate(1e-6 * tone(1000, self.sr, int(self.sr * 0.05)), return_info=True)
        self.assertFalse(info["open"])
        # 静噪关闭时除尾音外应全部被裁剪
        head = audio[:max(1, audio.size // 2)]
        self.assertLess(float(np.sqrt(np.mean(head ** 2))), 1e-3)

    def test_bandwidth_clamped(self):
        d = Demodulator("NFM", self.sr, self.audio)
        self.assertTrue(d.set_bandwidth(10e6))
        self.assertLessEqual(d.bandwidth, self.sr * 0.95)


class NoiseCase(unittest.TestCase):
    def test_spectral_reduction_improves_snr(self):
        sr = 48000.0
        n_total = int(sr * 0.5)
        t = np.arange(n_total) / sr
        # 前 20% 只有噪声，用于噪声谱估计；之后才是信号，模拟真实守听场景
        clean = np.zeros(n_total)
        start = int(n_total * 0.2)
        clean[start:] = np.sin(2 * np.pi * 1000 * t[start:])
        noisy = clean + 0.3 * np.random.randn(n_total)
        out = NoiseReducer("spectral").process(noisy)
        n = min(clean.size, out.size)
        self.assertAlmostEqual(out.size, noisy.size, delta=8)
        # 降噪后与干净信号的相关性应明显高于降噪前
        cor_before = float(np.corrcoef(clean[start:n], noisy[start:n])[0, 1])
        cor_after = float(np.corrcoef(clean[start:n], out[start:n])[0, 1])
        snr_before = snr_estimate(clean[start:n], noisy[start:n])
        snr_after = snr_estimate(clean[start:n], out[start:n])
        self.assertGreater(cor_after, cor_before)
        self.assertGreater(cor_after, 0.9)
        self.assertGreater(snr_after, snr_before + 2.0)

    def test_off_mode_passthrough(self):
        x = np.random.randn(512)
        self.assertTrue(np.allclose(NoiseReducer("off").process(x), x))


class CBridgeCase(unittest.TestCase):
    def test_bridge_matches_numpy(self):
        """C 核心可用时必须与 numpy 结果一致；不可用时桥接层应给出明确原因。"""
        if not c_bridge.available():
            self.assertTrue(isinstance(c_bridge.load_error(), str))
            self.assertGreater(len(c_bridge.load_error()), 0)
            return
        n, sr = 1024, 240000.0
        iq = tone(20000, sr, n)
        db = c_bridge.spectrum_db(iq.real, iq.imag)
        engine = SpectrumEngine(fft_size=n, sample_rate=sr, center_freq=0)
        frame = engine.process(iq)
        self.assertLess(abs(int(np.argmax(db)) - int(np.argmax(frame.power_db))), 2)


if __name__ == "__main__":
    unittest.main()
