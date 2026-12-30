# -*- coding: utf-8 -*-
"""信号热力图面板。

X 轴频率、Y 轴时间、颜色表示信号强度；可以导出 PNG 图片或交互式 HTML。
"""

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import numpy as np
from matplotlib.figure import Figure

from 主程序.plot_canvas import embed_canvas

from locales.language import t
from 热力图.heatmap_generator import HeatmapGenerator
from 通用 import paths


class HeatmapPanel(ttk.Frame):
    """热力图面板。"""

    def __init__(self, master, controller=None, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.generator = HeatmapGenerator(max_minutes=60.0)
        self._build()

    def _build(self):
        ttk.Label(self, text=t("heatmap.title"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        bar = ttk.Frame(self, style="TPanel.TFrame")
        bar.pack(fill="x", padx=6)
        ttk.Label(bar, text=t("heatmap.window"), style="Panel.TLabel").pack(side="left")
        self.minutes_var = tk.StringVar(value="60")
        ttk.Spinbox(bar, from_=5, to=1440, textvariable=self.minutes_var, width=5).pack(side="left", padx=3)
        ttk.Button(bar, text=t("common.loading"), command=self.rebuild, width=6).pack(side="left")
        ttk.Button(bar, text=t("heatmap.export_png"), command=self.export_png, width=11).pack(side="right")
        ttk.Button(bar, text=t("heatmap.export_html"), command=self.export_html,
                   width=11).pack(side="right", padx=3)

        self.figure = Figure(figsize=(5.6, 3.4), dpi=96)
        self.figure.patch.set_facecolor("#1e1f22")
        self.ax = self.figure.add_subplot(111)
        self.ax.set_facecolor("#232428")
        self.ax.set_xlabel(t("label.frequency_mhz"))
        self.ax.set_ylabel(t("label.time"))
        self.canvas = embed_canvas(self.figure, self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=6, pady=3)
        self.status = ttk.Label(self, text=t("heatmap.hint"), style="Panel.TLabel", wraplength=420)
        self.status.pack(anchor="w", padx=6, pady=3)

    def add_frame(self, frame, timestamp=None):
        """供控制器在收到频谱帧时调用，累积热力图数据。"""
        try:
            self.generator.add_frame(frame, timestamp)
        except Exception:
            pass
        self.status.configure(text=t("heatmap.hint") + " (%d)" % len(self.generator.frames)
                              if hasattr(self.generator, "frames") else t("heatmap.hint"))

    def rebuild(self):
        """按设定窗口重绘热力图。"""
        try:
            minutes = float(self.minutes_var.get() or 60)
        except ValueError:
            minutes = 60.0
        self.generator.max_minutes = minutes
        times, freqs, matrix = self.generator.matrix()
        self.ax.clear()
        self.ax.set_facecolor("#232428")
        if matrix.size == 0:
            self.status.configure(text=t("common.empty"))
            self.canvas.draw_idle()
            return None
        extent = [freqs[0] / 1e6, freqs[-1] / 1e6, 0, len(times)]
        self.ax.imshow(matrix, aspect="auto", origin="lower", cmap="inferno", extent=extent)
        self.ax.set_xlabel(t("label.frequency_mhz"))
        self.ax.set_ylabel(t("label.time"))
        self.status.configure(text="%d x %d" % matrix.shape)
        self.canvas.draw_idle()
        return matrix

    def export_png(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".png",
                                                filetypes=[("PNG", "*.png")],
                                                initialdir=paths.data_dir("heatmap"))
            if not path:
                return None
        try:
            return self.generator.export_png(path)
        except Exception as exc:
            messagebox.showerror(t("error.file"), str(exc))
        return None

    def export_html(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".html",
                                                filetypes=[("HTML", "*.html")],
                                                initialdir=paths.data_dir("heatmap"))
            if not path:
                return None
        try:
            return self.generator.export_html(path)
        except Exception as exc:
            messagebox.showerror(t("error.file"), str(exc))
        return None
