# -*- coding: utf-8 -*-
"""气象传真（WEFAX/FAX）解码：行扫描合成灰度图像，支持 576/1200 LPM。"""
import math
import os

import numpy as np

SUPPORTED_LPM = (60, 90, 120, 576, 1200)


def measure_tone_level(audio, sample_rate, freq, width=5.0):
    """测量音频中某频率成分的相对强度，用于起始/停止音检测。"""
    x = np.asarray(audio, dtype=np.float64)
    if x.size < 64:
        return 0.0
    spec = np.abs(np.fft.rfft(x * np.hanning(x.size)))
    peak = int(np.argmax(spec))
    f_of_peak = peak * float(sample_rate) / float(x.size)
    if abs(f_of_peak - float(freq)) > float(width):
        return 0.0
    return float(spec[peak])


class FAXDecoder:
    """把传真音频转成灰度图。brightness 越高越白，与 WEFAX 习惯一致。"""

    def __init__(self, sample_rate=22050, lpm=1200, auto_trim=True):
        self.sample_rate = float(sample_rate or 22050)
        lpm = int(lpm if lpm in SUPPORTED_LPM else 1200)
        self.lpm = lpm
        self.line_period = 60.0 / float(lpm)
        self.pixels_per_line = max(16, int(round(self.sample_rate * self.line_period)))
        self.auto_trim = bool(auto_trim)
        self.rows = []
        self._buf = np.zeros(0, dtype=np.float64)
        self.lines = 0

    def reset(self):
        self.rows = []
        self._buf = np.zeros(0, dtype=np.float64)
        self.lines = 0

    def feed(self, audio):
        """输入音频块，返回本次新完成的行（每行是 0~255 的列表）。"""
        x = np.asarray(audio, dtype=np.float64).ravel()
        if x.size == 0:
            return []
        self._buf = np.concatenate([self._buf, x])
        new_rows = []
        while self._buf.size >= self.pixels_per_line:
            line = self._buf[:self.pixels_per_line]
            self._buf = self._buf[self.pixels_per_line:]
            row = self._line_to_row(line)
            self.rows.append(row)
            new_rows.append(row)
            self.lines += 1
        return new_rows

    def _line_to_row(self, line):
        if self.auto_trim:
            lo, hi = np.percentile(line, 5), np.percentile(line, 95)
            if hi - lo < 1e-6:
                value = 255 if line.mean() > 0.5 else 0
                return [value] * line.size
            norm = (line - lo) / (hi - lo)
        else:
            norm = line
        return [int(v) for v in np.clip(norm * 255.0, 0, 255)]

    def decode(self, audio):
        """一次性解码整段音频，返回二维数组（行 × 像素）。"""
        self.reset()
        self.feed(audio)
        if not self.rows:
            return np.zeros((0, self.pixels_per_line), dtype=np.uint8)
        return np.array(self.rows, dtype=np.uint8)

    def save_png(self, path, image=None):
        """保存图像；matplotlib 缺失时抛 RuntimeError。"""
        from 通用 import paths as path_util
        img = image if image is not None else np.array(self.rows, dtype=np.uint8)
        if img.size == 0:
            raise ValueError("没有可保存的传真图像")
        out = os.path.join(path_util.data_dir("fax"), path) if not os.path.isabs(path) else path
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig = plt.figure(figsize=(8, max(2, img.shape[0] / 100.0)), dpi=120)
            ax = fig.add_subplot(111)
            ax.imshow(img, cmap="gray", aspect="auto", vmin=0, vmax=255)
            ax.set_axis_off()
            fig.savefig(out, bbox_inches="tight", pad_inches=0.05)
            plt.close(fig)
        except ImportError as exc:
            raise RuntimeError("需要 matplotlib 才能导出 FAX 图像") from exc
        return out

    def expected_lines(self, seconds):
        """给定秒数预估行数。"""
        return int(math.floor(float(seconds) / self.line_period))


def build_test_signal(sample_rate=22050, lpm=1200, lines=10, pattern="gray"):
    """生成测试用传真音频（供自测与演示）。"""
    dec = FAXDecoder(sample_rate, lpm)
    ppl = dec.pixels_per_line
    total = ppl * int(lines)
    t = np.arange(total, dtype=np.float64) / float(sample_rate)
    if pattern == "white":
        return np.full(total, 0.9) + 0.01 * np.sin(2 * np.pi * 300 * t)
    if pattern == "black":
        return np.full(total, 0.1) + 0.01 * np.sin(2 * np.pi * 300 * t)
    # 灰色渐变：模拟一幅从左到右由黑到白的图
    ramp = np.tile(np.linspace(0.1, 0.9, ppl), int(lines))
    return ramp + 0.01 * np.sin(2 * np.pi * 300 * t)
