# -*- coding: utf-8 -*-
"""界面逻辑测试：不创建真实窗口，只校验可无头运行的纯逻辑部分。

说明：本机 Tk 栈在构建复杂控件时会异常退出，因此这里不实例化 ttk 控件，
只测试主题色板、频段表、扫描器状态机与画布适配层等可独立验证的逻辑。
"""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from 主程序 import ui_theme  # noqa: E402
from 主程序 import ui_layout  # noqa: E402
from 主程序 import plot_canvas  # noqa: E402


class ThemeCase(unittest.TestCase):
    def test_palettes_complete(self):
        for name in ("dark", "light"):
            palette = ui_theme.palette(name)
            self.assertIn("bg", palette)
            self.assertIn("fg", palette)
            self.assertIn("accent", palette)
            self.assertIn("grid", palette)

    def test_unknown_theme_falls_back(self):
        self.assertEqual(ui_theme.palette("不存在的主题"), ui_theme.palette("dark"))

    def test_theme_names(self):
        names = [item[0] if isinstance(item, (tuple, list)) else item
                 for item in ui_theme.theme_names()]
        self.assertIn("dark", names)
        self.assertIn("light", names)

    def test_colors_are_hex(self):
        for name in ("dark", "light"):
            for key, value in ui_theme.palette(name).items():
                if isinstance(value, str) and key.endswith(("_bg", "_fg", "bg", "fg",
                                                            "grid", "accent", "cursor",
                                                            "select_bg", "select_fg")):
                    self.assertTrue(value.startswith("#"), "%s.%s 不是十六进制颜色" % (name, key))


class BandsCase(unittest.TestCase):
    def test_bands_positive_ranges(self):
        for key, start, stop, color in ui_layout.BANDS:
            self.assertGreater(stop, start, "%s 频段范围非法" % key)
            self.assertTrue(color.startswith("#"))

    def test_band_keys_translated(self):
        from locales.language import t
        for key, _, _, _ in ui_layout.BANDS:
            text = t(key)
            self.assertNotEqual(text, key, "频段键 %s 缺少翻译" % key)

    def test_steps(self):
        self.assertIn("25k", ui_layout.STEPS)


class ScanEngineCase(unittest.TestCase):
    def test_setup(self):
        engine = ui_layout.ScanEngine(lambda f: None, lambda: -100.0)
        count = engine.setup(100e6, 101e6, 25e3)
        self.assertEqual(count, 41)
        self.assertAlmostEqual(engine.current(), 100e6)

    def test_invalid_setup(self):
        engine = ui_layout.ScanEngine(lambda f: None, lambda: -100.0)
        self.assertEqual(engine.setup(101e6, 100e6, 25e3), 0)
        self.assertEqual(engine.setup(100e6, 101e6, 0), 0)

    def test_pause_on_strong_signal(self):
        engine = ui_layout.ScanEngine(lambda f: None, lambda: -40.0)
        engine.setup(100e6, 101e6, 25e3)
        engine.threshold = -70.0
        engine.pause_on_signal = True
        self.assertEqual(engine.next_freq(), 100e6)

    def test_advance_on_weak_signal(self):
        levels = [-110.0]
        engine = ui_layout.ScanEngine(lambda f: None, lambda: levels[0])
        engine.setup(100e6, 101e6, 25e3)
        engine.threshold = -70.0
        self.assertAlmostEqual(engine.next_freq(), 100e6 + 25e3)

    def test_wrap_around(self):
        engine = ui_layout.ScanEngine(lambda f: None, lambda: -110.0)
        engine.setup(100e6, 100.05e6, 25e3)
        n = len(engine.freqs)
        for _ in range(n):
            engine.next_freq()
        self.assertAlmostEqual(engine.current(), 100e6)


class PlotCanvasCase(unittest.TestCase):
    def test_backend_flag(self):
        self.assertIsInstance(plot_canvas.tkagg_available(), bool)

    def test_error_text(self):
        err = plot_canvas.tkagg_error()
        self.assertTrue(err is None or isinstance(err, str))
        if not plot_canvas.tkagg_available():
            self.assertTrue(err, "不可用时必须给出可读原因")


if __name__ == "__main__":
    unittest.main()
