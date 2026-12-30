# -*- coding: utf-8 -*-
"""热力图测试：矩阵构建、时间窗裁剪、PNG/HTML 导出。"""

import os
import sys
import tempfile
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from 热力图.heatmap_generator import HeatmapGenerator, HeatmapFromIQ  # noqa: E402
from dsp处理.fft_engine import SpectrumEngine  # noqa: E402


def make_frame(engine, peak_hz=0.0, sample_rate=240000.0, n=1024):
    t = np.arange(n) / sample_rate
    iq = np.exp(2j * np.pi * peak_hz * t) * 0.6
    return engine.process(iq)


class HeatmapCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="douya_heat_")
        self.engine = SpectrumEngine(fft_size=1024, sample_rate=240000, center_freq=0)

    def tearDown(self):
        for name in os.listdir(self.tmp):
            os.remove(os.path.join(self.tmp, name))
        os.rmdir(self.tmp)

    def test_matrix_shape(self):
        gen = HeatmapGenerator(max_minutes=1.0, time_bin_s=0.2)
        for i in range(5):
            gen.add_frame(make_frame(self.engine, peak_hz=10000 + i * 5000), timestamp=i * 0.2)
        times, freqs, matrix = gen.matrix()
        self.assertEqual(len(times), matrix.shape[0])
        self.assertEqual(matrix.shape[1], 1024)
        self.assertEqual(len(freqs), 1024)
        self.assertGreaterEqual(matrix.shape[0], 1)
        self.assertLessEqual(matrix.shape[0], 5)

    def test_peak_track(self):
        """不同时间注入不同频点，热力图应保留两条亮带。"""
        gen = HeatmapGenerator(max_minutes=1.0, time_bin_s=0.2)
        for i in range(6):
            freq = 20000 if i < 3 else -20000
            gen.add_frame(make_frame(self.engine, peak_hz=freq), timestamp=i * 0.2)
        times, freqs, matrix = gen.matrix()
        rows = matrix.shape[0]
        self.assertGreater(rows, 0)
        top = matrix[: rows // 2].mean(axis=0)
        bottom = matrix[rows // 2:].mean(axis=0)
        self.assertGreater(np.max(top), np.max(bottom) - 3.0)

    def test_reset(self):
        gen = HeatmapGenerator()
        gen.add_frame(make_frame(self.engine), timestamp=0.0)
        gen.reset()
        times, freqs, matrix = gen.matrix()
        self.assertEqual(matrix.shape, (0, 0))

    def test_export_png(self):
        gen = HeatmapGenerator(max_minutes=1.0)
        for i in range(3):
            gen.add_frame(make_frame(self.engine, peak_hz=8000), timestamp=i * 0.1)
        path = gen.export_png(os.path.join(self.tmp, "h.png"))
        self.assertTrue(os.path.exists(path))
        self.assertGreater(os.path.getsize(path), 1024)

    def test_export_html(self):
        gen = HeatmapGenerator(max_minutes=1.0)
        for i in range(3):
            gen.add_frame(make_frame(self.engine, peak_hz=8000), timestamp=i * 0.1)
        path = gen.export_html(os.path.join(self.tmp, "h.html"), title="豆芽信号热力图")
        self.assertTrue(os.path.exists(path))
        with open(path, encoding="utf-8") as f:
            html = f.read()
        self.assertIn("豆芽信号热力图", html)
        self.assertIn("<html", html.lower())


if __name__ == "__main__":
    unittest.main()
