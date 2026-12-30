# -*- coding: utf-8 -*-
"""IQ 录制与回放测试：.cs16 落盘、元信息、定位、频谱重绘。"""

import os
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from 录音回放.iq_recorder import IQRecorder  # noqa: E402
from 录音回放.iq_player import IQPlayer, IQPlayerError  # noqa: E402
from dsp处理.fft_engine import SpectrumEngine  # noqa: E402


class IQCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="douya_iq_")

    def tearDown(self):
        for name in os.listdir(self.tmp):
            os.remove(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)

    def test_record_and_load(self):
        rec = IQRecorder(sample_rate=240000, center_freq=50000, directory=self.tmp, name="t1")
        rec.start()
        self.assertTrue(rec.recording)
        t = np.arange(48000) / 240000.0
        iq = np.exp(2j * np.pi * 50000 * t) * 0.5
        rec.write(iq.astype(np.complex64))
        rec.stop()
        self.assertTrue(os.path.exists(rec.dat_path))
        self.assertEqual(os.path.getsize(rec.dat_path), 48000 * 4)

        player = IQPlayer(rec.dat_path, rec.meta_path)
        self.assertEqual(player.samples, 48000)
        self.assertAlmostEqual(player.sample_rate, 240000)
        self.assertAlmostEqual(player.duration, 0.2)

    def test_seek_and_read(self):
        rec = IQRecorder(sample_rate=240000, center_freq=50000, directory=self.tmp, name="t2")
        rec.start()
        t = np.arange(48000) / 240000.0
        rec.write((np.exp(2j * np.pi * 50000 * t)).astype(np.complex64))
        rec.stop()
        player = IQPlayer(rec.dat_path)
        player.seek(0.1)
        self.assertAlmostEqual(player.position_seconds, 0.1, delta=0.01)
        block = player.read(1024)
        self.assertEqual(block.size, 1024)
        player.seek_sample(0)
        self.assertAlmostEqual(player.progress, 0.0, delta=0.01)

    def test_spectrum_peak(self):
        rec = IQRecorder(sample_rate=240000, center_freq=50000, directory=self.tmp, name="t3")
        rec.start()
        t = np.arange(96000) / 240000.0
        rec.write((np.exp(2j * np.pi * 50000 * t)).astype(np.complex64))
        rec.stop()
        player = IQPlayer(rec.dat_path)
        engine = SpectrumEngine(fft_size=1024)
        engine.set_center_freq(0)
        engine.set_sample_rate(240000)
        frame = player.spectrum_at(engine, seconds=0.1)
        peaks = frame.peak(count=1)
        self.assertTrue(peaks)
        first = peaks[0]
        freq = first[0] if isinstance(first, (tuple, list)) else first
        # 引擎中心频率置 0，峰值即基带偏移，应接近 50 kHz 的注入信号
        self.assertLess(abs(freq - 50000), 2000)

    def test_missing_file_raises(self):
        with self.assertRaises(IQPlayerError):
            IQPlayer(os.path.join(self.tmp, "not_exist.cs16"))

    def test_speed(self):
        rec = IQRecorder(sample_rate=240000, directory=self.tmp, name="t4")
        rec.start()
        rec.write(np.zeros(24000, dtype=np.complex64))
        rec.stop()
        player = IQPlayer(rec.dat_path)
        player.set_speed(2.0)
        self.assertAlmostEqual(player.speed, 2.0)

    def test_meta_json(self):
        import json
        rec = IQRecorder(sample_rate=1024000, center_freq=433e6, directory=self.tmp, name="t5")
        rec.start()
        rec.write(np.zeros(1024, dtype=np.complex64))
        rec.stop()
        with open(rec.meta_path, encoding="utf-8") as f:
            meta = json.load(f)
        self.assertAlmostEqual(meta["center_freq"], 433e6)
        self.assertAlmostEqual(meta["sample_rate"], 1024000)


if __name__ == "__main__":
    unittest.main()
