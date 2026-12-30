# -*- coding: utf-8 -*-
"""信号热力图：X 轴频率、Y 轴时间、颜色表示电平，可导出 PNG 与 HTML。"""
import base64
import io
import os
import time

import numpy as np

from 通用 import logger, paths

_log = logger.get("heatmap")


class HeatmapGenerator:
    """按时间累积频谱帧，生成二维热力矩阵。"""

    def __init__(self, max_minutes=60.0, time_bin_s=2.0):
        self.max_seconds = max(60.0, float(max_minutes or 60) * 60.0)
        self.time_bin_s = max(0.5, float(time_bin_s or 2.0))
        self.freqs = None
        self.rows = []          # [(时间戳, 功率数组)]
        self.created = time.time()

    def reset(self):
        self.freqs = None
        self.rows = []

    def add_frame(self, frame, timestamp=None):
        """加入一帧频谱；频率轴变化时自动重置，避免错位。"""
        if frame is None or getattr(frame, "power_db", None) is None:
            return False
        power = np.asarray(frame.power_db, dtype=np.float64)
        freqs = np.asarray(frame.freqs, dtype=np.float64)
        if self.freqs is None or self.freqs.size != freqs.size or \
                not np.allclose(self.freqs, freqs):
            self.freqs = freqs.copy()
            self.rows = []
        ts = float(timestamp if timestamp is not None else time.time())
        self.rows.append((ts, power.copy()))
        cutoff = ts - self.max_seconds
        self.rows = [r for r in self.rows if r[0] >= cutoff]
        return True

    def matrix(self):
        """返回 (时间轴秒, 频率轴Hz, 功率矩阵[时间, 频率])。"""
        if not self.rows or self.freqs is None:
            return np.zeros(0), np.zeros(0), np.zeros((0, 0))
        ts = np.array([r[0] for r in self.rows], dtype=np.float64)
        powers = np.vstack([r[1] for r in self.rows])
        # 按时间分箱取最大值，避免行数过多
        bins = np.floor((ts - ts[0]) / self.time_bin_s).astype(int)
        unique = sorted(set(bins.tolist()))
        out = np.full((len(unique), powers.shape[1]), -200.0)
        for i, b in enumerate(unique):
            idx = bins == b
            out[i] = np.max(powers[idx], axis=0)
        times = np.array([ts[0] + b * self.time_bin_s for b in unique])
        return times, self.freqs, out

    def export_png(self, path=None, cmap="inferno", dpi=110):
        """导出热力图 PNG，返回路径。"""
        times, freqs, mat = self.matrix()
        if mat.size == 0:
            raise ValueError("没有可用的频谱数据")
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError as exc:
            raise RuntimeError("导出热力图需要 matplotlib") from exc
        out = path or os.path.join(paths.data_dir("heatmap"),
                                   "heatmap_%s.png" % time.strftime("%Y%m%d_%H%M%S"))
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        fig, ax = plt.subplots(figsize=(9, 4.2), dpi=dpi)
        # 单行数据时时间轴为零长，给一个最小跨度避免 imshow 报奇异变换
        t_span = max((times[-1] - times[0]) / 60.0, 1.0 / 60.0)
        extent = [freqs[0] / 1e6, freqs[-1] / 1e6, 0, t_span]
        im = ax.imshow(mat, aspect="auto", origin="lower", extent=extent, cmap=cmap)
        ax.set_xlabel("Frequency (MHz)")
        ax.set_ylabel("Time (min)")
        ax.set_title("Douya SDR Heatmap")
        fig.colorbar(im, ax=ax, label="dB")
        fig.tight_layout()
        fig.savefig(out)
        plt.close(fig)
        return out

    def export_html(self, path=None, title="豆芽SDR信号热力图"):
        """导出带内嵌图片的 HTML，便于直接分享查看。"""
        png = self.export_png()
        with open(png, "rb") as f:
            data = base64.b64encode(f.read()).decode("ascii")
        times, freqs, mat = self.matrix()
        out = path or os.path.join(paths.data_dir("heatmap"),
                                   "heatmap_%s.html" % time.strftime("%Y%m%d_%H%M%S"))
        summary = {
            "时间范围(分钟)": round((times[-1] - times[0]) / 60.0, 1) if times.size else 0,
            "频率范围": "%s - %s" % (freqs[0], freqs[-1]) if freqs.size else "-",
            "最强电平(dB)": float(np.max(mat)) if mat.size else None,
        }
        doc = """<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>%s</title><style>
body{background:#0f141a;color:#dde3ea;font-family:"Microsoft YaHei",sans-serif;padding:20px}
img{max-width:100%%;border-radius:8px}
table{border-collapse:collapse;margin-top:12px}
td{padding:4px 12px;border-bottom:1px solid #26313c}
</style></head><body><h2>%s</h2>
<img src="data:image/png;base64,%s" alt="heatmap">
<table>%s</table>
<p style="opacity:.6">由豆芽SDR全功能套件生成</p></body></html>""" % (
            title, title, data,
            "".join("<tr><td>%s</td><td>%s</td></tr>" % (k, v) for k, v in summary.items()))
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            f.write(doc)
        return out


class HeatmapFromIQ:
    """从 IQ 录制文件离线生成热力图。"""

    @staticmethod
    def build(player, engine, step_seconds=0.5, max_frames=400):
        gen = HeatmapGenerator(max_minutes=player.duration / 60.0 + 1)
        t = 0.0
        frames = 0
        while t < player.duration and frames < max_frames:
            frame = player.spectrum_at(engine, seconds=t)
            gen.add_frame(frame, timestamp=t)
            t += step_seconds
            frames += 1
        return gen
