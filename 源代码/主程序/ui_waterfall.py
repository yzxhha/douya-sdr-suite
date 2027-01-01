# -*- coding: utf-8 -*-
"""瀑布图控件。

- 新数据从顶部压入，历史向下滚动；
- 速度 1~100 控制每秒刷新次数；
- 支持热度 / 彩虹 / 铁红 / viridis / 等离子五种配色；
- 历史深度可调（64~2048 行）；
- 点击瀑布图直接调谐，缩放平移与频谱图共用同一频率窗口。
"""

import tkinter as tk
from collections import deque
from tkinter import ttk

import numpy as np
from matplotlib.figure import Figure

from 主程序.plot_canvas import embed_canvas

from locales.language import t
from 主程序.ui_spectrum import format_hz

PALETTES = {
    "hot": "hot",
    "rainbow": "turbo",
    "iron": "afmhot",
    "viridis": "viridis",
    "plasma": "plasma",
}

PALETTE_ORDER = ("hot", "rainbow", "iron", "viridis", "plasma")


class WaterfallView(ttk.Frame):
    """瀑布图控件。"""

    def __init__(self, master, controller, **kw):
        ttk.Frame.__init__(self, master, **kw)
        self.controller = controller
        self.depth = 256
        self.speed = 50
        self.palette_name = "viridis"
        self._rows = deque(maxlen=self.depth)
        self._bins = 0
        self._span = None
        self._image = None
        self._colorbar = None
        self._build()

    def _build(self):
        self.figure = Figure(figsize=(6.0, 2.6), dpi=96)
        self.figure.patch.set_facecolor("#1e1f22")
        self.ax = self.figure.add_subplot(111)
        self.ax.set_facecolor("#111111")
        self.ax.set_yticks([])
        self.ax.set_xlabel(t("label.frequency_mhz"))
        self.canvas = embed_canvas(self.figure, self)
        widget = self.canvas.get_tk_widget()
        widget.pack(fill="both", expand=True)
        widget.configure(highlightthickness=0)
        try:
            self.canvas.set_background("#1e1f22")
        except Exception:
            pass
        self.canvas.mpl_connect("button_press_event", self._on_click)
        self._resize_job = None
        widget.bind("<Configure>", self._on_resize, "+")
        self._blank()

    def _on_resize(self, _event=None):
        """尺寸变化后补一次重绘，防止画布边缘留白。"""
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except Exception:
                pass
        self._resize_job = self.after(120, self._do_resize)

    def _do_resize(self):
        self._resize_job = None
        self._sync_figure_size()
        self.canvas.draw_idle()

    def _sync_figure_size(self):
        """把图幅按控件真实像素重算，保证瀑布图铺满、不出现小方块或边缘留白。"""
        widget = self.canvas.get_tk_widget()
        w = max(120, widget.winfo_width())
        h = max(80, widget.winfo_height())
        dpi = float(self.figure.get_dpi() or 96)
        try:
            self.figure.set_size_inches(w / dpi, h / dpi, forward=False)
            self.figure.subplots_adjust(left=0.055, right=0.93, top=0.98, bottom=0.16)
        except Exception:
            pass

    def _blank(self):
        """绘制初始终占位图，避免空白区域没有色标。"""
        data = np.zeros((self.depth, 512), dtype=np.float32) - 120.0
        self._image = self.ax.imshow(data, aspect="auto", origin="upper",
                                     cmap=PALETTES[self.palette_name], vmin=-120, vmax=-20)
        self.figure.colorbar(self._image, ax=self.ax, pad=0.01, fraction=0.03)
        self.canvas.draw_idle()

    # ------------------------------------------------------------ 参数
    def set_speed(self, value):
        """1~100 的刷新速度，数值越大越"瀑布流"。"""
        self.speed = int(max(1, min(100, int(value))))

    def set_palette(self, name):
        """切换配色方案。"""
        if name not in PALETTES:
            return
        self.palette_name = name
        if self._image is not None:
            self._image.set_cmap(PALETTES[name])
            self.canvas.draw_idle()

    def set_depth(self, value):
        """设置历史深度。"""
        self.depth = int(max(64, min(2048, int(value))))
        rows = list(self._rows)[-self.depth:]
        self._rows = deque(rows, maxlen=self.depth)

    def set_span(self, start, stop):
        """与频谱图联动设置频率窗口。"""
        self._span = (float(start), float(stop))
        if self.ax.get_xlim() != (start / 1e6, stop / 1e6):
            self.ax.set_xlim(start / 1e6, stop / 1e6)

    def clear(self):
        """清空历史。"""
        self._rows.clear()
        self.canvas.draw_idle()

    # ------------------------------------------------------------ 数据
    def set_frame(self, frame, span=None):
        """压入一帧频谱数据。"""
        db = np.asarray(frame.power_db, dtype=np.float32)
        if db.size != self._bins:
            self._bins = int(db.size)
        self._rows.append(db)
        if span is not None and span[1] > span[0]:
            self.set_span(span[0], span[1])
        data = np.array(self._rows, dtype=np.float32)
        if data.shape[0] == 0:
            return
        # 顶部补空白，保持画面高度稳定
        if data.shape[0] < self.depth:
            pad = np.full((self.depth - data.shape[0], data.shape[1]), np.nan, dtype=np.float32)
            data = np.vstack([pad, data])
        data = np.nan_to_num(data, nan=-140.0)
        lo = float(np.percentile(data, 5)) - 3.0
        hi = float(np.percentile(data, 99.5)) + 3.0
        if hi - lo < 10.0:
            hi = lo + 10.0
        extent = [self.ax.get_xlim()[0], self.ax.get_xlim()[1], self.depth, 0]
        if self._image is None or self._image.get_array().shape != data.shape:
            self._image = self.ax.imshow(data, aspect="auto", origin="upper",
                                         cmap=PALETTES[self.palette_name],
                                         interpolation="nearest")
            self._colorbar = self.figure.colorbar(self._image, ax=self.ax, pad=0.01, fraction=0.03)
            self._image.set_extent(extent)
        else:
            self._image.set_data(data)
            self._image.set_extent(extent)
        self._image.set_clim(lo, hi)
        self.ax.set_title("%.0f~%.0f dBm" % (lo, hi), fontsize=7, color="#9aa0a6")
        self.canvas.draw_idle()

    # ------------------------------------------------------------ 交互
    def _on_click(self, event):
        """点击瀑布图即调谐到对应频率。"""
        if event.inaxes is not self.ax or event.xdata is None:
            return
        freq = float(event.xdata) * 1e6
        if self.controller is not None and hasattr(self.controller, "tune"):
            self.controller.tune(freq)
        self.ax.set_title("%s MHz" % format_hz(freq), fontsize=7, color="#4da3ff")
        self.canvas.draw_idle()
