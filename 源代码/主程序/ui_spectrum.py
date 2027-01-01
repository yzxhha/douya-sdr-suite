# -*- coding: utf-8 -*-
"""频谱视图：全频段实时频谱、频段分段着色、标记、快照对比与交互。

交互约定（与 README 保持一致）：
- 鼠标左键拖动：平移频谱（频率轴跟随鼠标移动）；
- Ctrl 加左键拖动：框选区间后放大到该区间；
- 滚轮：以光标位置为中心缩放，向前放大、向后缩小；
- 双击：复位到全频段视图；
- 左键单击：调谐到该频率并放置标记；
- 右键：弹出标记菜单（调谐 / 删除 / 设为调谐中心）。

所有绘图都在主线程内完成，数据由控制器通过 set_frame() 投递，
因此不存在子线程直接操作控件的问题。
"""

import json
import math
import os
import tkinter as tk
from tkinter import messagebox, ttk

import numpy as np
from matplotlib.figure import Figure

from 主程序.plot_canvas import embed_canvas

from locales.language import t
from 主程序.ui_theme import palette

MAX_SPAN_HZ = 1e6 * 6000.0   # 缩放上限：6000 MHz
MIN_SPAN_HZ = 1e3            # 缩放极限：1 kHz


def format_hz(value, digits=3):
    """把频率格式化成 MHz 字符串，便于坐标轴与状态栏复用。"""
    try:
        return ("%%.%df" % digits) % (float(value) / 1e6)
    except (TypeError, ValueError):
        return "0.000"


def format_marker_text(marker):
    """生成标记显示文本：频率 + 电平 + 名称。"""
    text = "%s MHz  %.1f dBm" % (format_hz(marker["freq"]), marker["db"])
    if marker.get("name"):
        text = "%s\n%s" % (marker["name"], text)
    return text


class SpectrumView(ttk.Frame):
    """频谱图控件。"""

    def __init__(self, master, controller, config=None, **kw):
        ttk.Frame.__init__(self, master, **kw)
        self.controller = controller
        self.config_store = config
        self.colors = palette("dark")
        self.frame = None
        self.bands = []
        self.markers = []
        self.snapshot = None
        self.span = [0.0, 1.0]
        self._display_mode = "line"
        self.full_span = [0.0, 1.0]
        self._drag_start = None
        self._drag_mode = None
        self._rect = None
        self._suspend = False
        self._build()
        if config is not None:
            self.load_markers(config.get("markers", []) or [])

    # ---------------------------------------------------------------- 构建
    def _build(self):
        try:
            # constrained 布局：坐标轴标签自动让位，窗口再小也不会把轴标签裁掉
            self.figure = Figure(figsize=(6.0, 3.6), dpi=96, layout="constrained")
        except TypeError:  # 老版本 matplotlib 没有 layout 参数
            self.figure = Figure(figsize=(6.0, 3.6), dpi=96)
        self.ax = self.figure.add_subplot(111)
        self.ax.set_facecolor(self.colors["panel_alt"])
        self.figure.patch.set_facecolor(self.colors["bg"])
        self.line, = self.ax.plot([], [], color=self.colors["spectrum"], linewidth=1.0, label="")
        self.fill = None
        self._hint = None
        self.ax.grid(True, color=self.colors["grid"], linewidth=0.4, alpha=0.6)
        self.ax.set_xlabel(t("label.frequency_mhz"))
        self.ax.set_ylabel(t("label.level_dbm"))
        self.canvas = embed_canvas(self.figure, self)
        widget = self.canvas.get_tk_widget()
        widget.pack(fill="both", expand=True)
        widget.configure(highlightthickness=0)
        # 画布底色跟随主题，窗口缩放后立刻重绘，避免露出白色矩形
        try:
            self.canvas.set_background(self.colors["bg"])
        except Exception:
            pass
        self.canvas.mpl_connect("button_press_event", self._on_press)
        self.canvas.mpl_connect("button_release_event", self._on_release)
        self.canvas.mpl_connect("motion_notify_event", self._on_motion)
        self.canvas.mpl_connect("scroll_event", self._on_scroll)
        self._resize_job = None
        widget.bind("<Configure>", self._on_resize, "+")
        # 首屏就画出"等待信号"的空频谱底图，而不是一块刺眼的白板
        self.span = [0.0, 6000e6]
        self.full_span = [0.0, 6000e6]
        self.show_idle()

    def _on_resize(self, _event=None):
        """窗口尺寸变化后合并重绘一次，短时间内的连续 Configure 不会打爆 CPU。"""
        if self._resize_job is not None:
            try:
                self.after_cancel(self._resize_job)
            except Exception:
                pass
        self._resize_job = self.after(120, self._do_resize)

    def _do_resize(self):
        self._resize_job = None
        self._sync_figure_size()
        if getattr(self, "_hint", None) is not None and self.frame is None:
            self.show_idle()
        else:
            self.canvas.draw_idle()

    def _sync_figure_size(self):
        """图幅按控件像素重算，窗口缩放后频谱始终铺满整个区域。"""
        try:
            widget = self.canvas.get_tk_widget()
            w = max(120, widget.winfo_width())
            h = max(60, widget.winfo_height())
            dpi = float(self.figure.get_dpi() or 96)
            self.figure.set_size_inches(w / dpi, h / dpi, forward=False)
        except Exception:
            pass

    def show_idle(self, text=None):
        """没有数据时画一条噪底 + 操作提示，明确告诉用户下一步该点什么。"""
        try:
            if self._hint is not None:
                self._hint.remove()
        except Exception:
            pass
        self.ax.set_xlim(0.0, 6000.0)
        self.ax.set_ylim(-125.0, -25.0)
        self.line.set_data([0.0, 6000.0], [-105.0, -105.0])
        self.line.set_alpha(0.35)
        self._hint = self.ax.text(
            0.5, 0.5, text or t("spectrum.idle_hint"),
            transform=self.ax.transAxes, ha="center", va="center",
            fontsize=10, color=self.colors["fg_dim"], zorder=5, linespacing=1.6,
        )
        self.canvas.draw_idle()

    # ------------------------------------------------------------ 主题切换
    def apply_colors(self, colors):
        """重新着色，用于运行时切换主题。"""
        self.colors = colors
        self.ax.set_facecolor(colors["panel_alt"])
        self.figure.patch.set_facecolor(colors["bg"])
        self.line.set_color(colors["spectrum"])
        self.ax.grid(True, color=colors["grid"], linewidth=0.4, alpha=0.6)
        if self._hint is not None:
            try:
                self._hint.set_color(colors["fg_dim"])
            except Exception:
                pass
        self._redraw()

    # ------------------------------------------------------------ 数据接口
    def set_full_span(self, start, stop):
        """设置设备可用全频段，用于双击复位。"""
        if stop > start:
            self.full_span = [float(start), float(stop)]
            if self.span[1] <= self.span[0]:
                self.span = list(self.full_span)

    def set_bands(self, bands):
        """设置频段分段着色表。"""
        self.bands = list(bands or [])

    def set_frame(self, frame, span=None):
        """接收一帧频谱数据并重绘。"""
        self.frame = frame
        # 有真实数据了就撤掉"等待信号"提示，恢复正常亮度曲线
        if self._hint is not None:
            try:
                self._hint.remove()
            except Exception:
                pass
            self._hint = None
            self.line.set_alpha(1.0)
        if span is not None and span[1] > span[0]:
            self.span = [float(span[0]), float(span[1])]
        self._redraw()

    def current_span(self):
        """返回当前显示跨度（Hz）。"""
        return self.span[1] - self.span[0]

    def set_span(self, start, stop):
        """直接设置显示区间，自动做上下限约束。"""
        start, stop = float(start), float(stop)
        if stop <= start:
            return
        width = min(max(stop - start, MIN_SPAN_HZ), MAX_SPAN_HZ)
        center = (start + stop) / 2.0
        self.span = [center - width / 2.0, center + width / 2.0]
        self._redraw()

    def reset_view(self):
        """复位到设备全频段视图。"""
        self.span = list(self.full_span)
        self._redraw()

    def zoom(self, factor, center=None):
        """按比例缩放，center 为缩放中心频率。"""
        if center is None:
            center = (self.span[0] + self.span[1]) / 2.0
        width = self.current_span() / float(factor)
        width = min(max(width, MIN_SPAN_HZ), MAX_SPAN_HZ)
        ratio = (center - self.span[0]) / max(self.current_span(), 1e-9)
        self.span = [center - width * ratio, center + width * (1.0 - ratio)]
        self._redraw()

    def pan(self, delta_hz):
        """按给定频率偏移平移显示窗口。"""
        self.span = [self.span[0] + delta_hz, self.span[1] + delta_hz]
        self._redraw()

    def step_pan(self, direction):
        """键盘左右方向键平移，步进等于当前 RBW。"""
        rbw = self.frame.rbw if self.frame is not None else self.current_span() / 512.0
        self.pan(direction * max(rbw, 1.0))

    # ------------------------------------------------------------ 标记
    def add_marker(self, freq, db, name=None, color=None, locked=False):
        """新增一个标记；频率相同则更新电平。"""
        for mk in self.markers:
            if abs(mk["freq"] - float(freq)) < 1.0:
                mk["db"] = float(db)
                if name:
                    mk["name"] = name
                self._redraw()
                return mk
        marker = {
            "freq": float(freq),
            "db": float(db),
            "name": name or "",
            "color": color or self.colors["accent"],
            "locked": bool(locked),
        }
        self.markers.append(marker)
        self._redraw()
        return marker

    def remove_marker(self, marker):
        """删除指定标记对象。"""
        if marker in self.markers:
            self.markers.remove(marker)
            self._redraw()

    def clear_markers(self):
        """清空全部标记。"""
        self.markers = []
        self._redraw()

    def nearest_marker(self, freq, tolerance_hz=0.0):
        """查找离给定频率最近的标记，tolerance 为 0 表示不限。"""
        best = None
        best_delta = None
        for mk in self.markers:
            delta = abs(mk["freq"] - float(freq))
            if tolerance_hz and delta > tolerance_hz:
                continue
            if best_delta is None or delta < best_delta:
                best, best_delta = mk, delta
        return best

    def delta_text(self, a, b):
        """计算两个标记的频率差，用于差值显示。"""
        diff = abs(float(b["freq"]) - float(a["freq"]))
        return "%s %s" % (format_hz(diff, 4), t("unit.mhz"))

    def auto_peak_markers(self, count=3):
        """在谱峰处自动放置标记，最多 count 个。"""
        if self.frame is None or not len(self.frame.power_db):
            return []
        created = []
        for freq, value in self.frame.peak(count=count):
            created.append(self.add_marker(freq, value))
        return created

    def markers_json(self):
        """导出标记列表为 JSON 字符串。"""
        return json.dumps(self.markers, ensure_ascii=False, indent=2)

    def save_markers(self, path):
        """把标记写入文件。"""
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(self.markers_json())
        return path

    def load_markers(self, data):
        """从列表或 JSON 字符串载入标记。"""
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except ValueError:
                return []
        if not isinstance(data, list):
            return []
        self.markers = []
        for item in data:
            if not isinstance(item, dict) or "freq" not in item:
                continue
            self.add_marker(item.get("freq"), item.get("db", -100.0),
                            item.get("name"), item.get("color"), item.get("locked", False))
        return self.markers

    # ------------------------------------------------------------ 快照对比
    def set_snapshot(self, snapshot):
        """设置用于对比的频谱快照，None 表示关闭对比。"""
        self.snapshot = snapshot
        self._redraw()

    def take_snapshot(self):
        """把当前频谱保存为快照对象。"""
        from dsp处理.fft_engine import SpectrumSnapshot
        if self.frame is None:
            return None
        snap = SpectrumSnapshot(self.frame)
        self.snapshot = snap
        self._redraw()
        return snap

    # ------------------------------------------------------------ 绘图
    def _redraw(self):
        """统一重绘入口，负责频谱线、频段色块、标记与快照差异。"""
        if self._suspend:
            return
        colors = self.colors
        start, stop = self.span
        if stop <= start:
            stop = start + 1.0
        self.ax.set_xlim(start / 1e6, stop / 1e6)
        # 清除旧的频段色块
        for patch in list(self.ax.patches):
            patch.remove()
        for band in self.bands:
            try:
                lo, hi = float(band["start"]), float(band["stop"])
            except (KeyError, TypeError, ValueError):
                continue
            if hi < start or lo > stop:
                continue
            self.ax.axvspan(lo / 1e6, hi / 1e6, color=band.get("color", "#888888"),
                            alpha=0.12, linewidth=0, zorder=0)
            center = (max(lo, start) + min(hi, stop)) / 2.0
            if (min(hi, stop) - max(lo, start)) / max(stop - start, 1e-9) > 0.12:
                self.ax.text(center / 1e6, 0.995, band.get("name", ""),
                             transform=self.ax.get_xaxis_transform(),
                             ha="center", va="top", fontsize=7,
                             color=colors["fg_dim"], clip_on=True)
        if self.frame is not None and len(self.frame.power_db):
            freqs = self.frame.freqs / 1e6
            db = self.frame.power_db
            self.line.set_data(freqs, db)
            if self.fill is not None:
                self.fill.remove()
                self.fill = None
            if str(self._display_mode) == "fill":
                self.fill = self.ax.fill_between(freqs, db, db.min(),
                                                 color=colors["spectrum_fill"], alpha=0.7, zorder=1)
                self.line.set_zorder(2)
            lo = float(np.min(db)) - 5.0
            hi = float(np.max(db)) + 5.0
            if hi - lo < 20.0:
                hi = lo + 20.0
            self.ax.set_ylim(lo, hi)
        # 快照差异
        if self.snapshot is not None and self.frame is not None:
            diff = self.snapshot.compare(self.frame)
            for freq in diff["added_freqs"][:200]:
                self.ax.axvline(freq / 1e6, color=colors["bad"], alpha=0.35, linewidth=0.6, zorder=3)
            for freq in diff["removed_freqs"][:200]:
                self.ax.axvline(freq / 1e6, color=colors["good"], alpha=0.35, linewidth=0.6, zorder=4)
        # 标记
        for mk in self.markers:
            if mk["freq"] < start or mk["freq"] > stop:
                continue
            self.ax.annotate(format_marker_text(mk), xy=(mk["freq"] / 1e6, mk["db"]),
                             xytext=(4, 6), textcoords="offset points", fontsize=7,
                             color=mk.get("color") or colors["accent"],
                             arrowprops=dict(arrowstyle="-", color=mk.get("color") or colors["accent"],
                                             linewidth=0.8))
            self.ax.plot([mk["freq"] / 1e6], [mk["db"]], marker="v", markersize=4,
                         color=mk.get("color") or colors["accent"], zorder=5)
        self.canvas.draw_idle()

    # ------------------------------------------------------------ 坐标换算
    def _freq_at(self, x_pixel):
        """把画布 x 像素换算成频率（Hz）。"""
        try:
            inv = self.ax.transData.inverted()
            x_data, _ = inv.transform((x_pixel, 0))
        except Exception:
            return self.span[0]
        return float(x_data) * 1e6

    # ------------------------------------------------------------ 事件
    def _on_press(self, event):
        if event.inaxes is not self.ax or event.xdata is None:
            return
        if event.button == 3:
            self._context_menu(event)
            return
        if event.button == 2:
            self.reset_view()
            return
        self._drag_start = (event.x, event.y, self.span[0], self.span[1])
        self._drag_mode = "select" if event.key == "control" else "pan"

    def _on_motion(self, event):
        if self._drag_start is None or event.inaxes is not self.ax:
            return
        x0, y0, s0, s1 = self._drag_start
        if self._drag_mode == "pan":
            width = s1 - s0
            scale = width / max(self.ax.bbox.width, 1)
            shift = (x0 - event.x) * scale
            self.span = [s0 + shift, s1 + shift]
            self._redraw()
        else:
            if self._rect is not None:
                self._rect.remove()
                self._rect = None
            lo, hi = sorted((x0, event.x))
            self._rect = self.ax.axvspan(lo, event.x, color=self.colors["accent"], alpha=0.18)

    def _on_release(self, event):
        if self._drag_start is None:
            return
        x0, y0, s0, s1 = self._drag_start
        moving = abs(event.x - x0) > 2
        if self._drag_mode == "select" and moving and self.ax.bbox.width:
            lo_px, hi_px = sorted((x0, event.x))
            lo = self._freq_at(lo_px)
            hi = self._freq_at(hi_px)
            self._drag_start = None
            self._drag_mode = None
            if self._rect is not None:
                self._rect.remove()
                self._rect = None
            if hi - lo > MIN_SPAN_HZ:
                self.set_span(lo, hi)
            self._redraw()
            return
        if not moving and event.button == 1:
            freq = self._freq_at(event.x)
            db = float(self.frame.value_at(freq)) if self.frame is not None else -100.0
            self.add_marker(freq, db)
            self._notify_tune(freq)
        self._drag_start = None
        self._drag_mode = None
        self._redraw()

    def _on_scroll(self, event):
        if event.inaxes is not self.ax or event.xdata is None:
            return
        center = float(event.xdata) * 1e6
        self.zoom(1.25 if event.button == "up" else 0.8, center)

    def _context_menu(self, event):
        freq = self._freq_at(event.x)
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label=t("label.tune_to_here"), command=lambda: self._notify_tune(freq))
        mk = self.nearest_marker(freq)
        if mk is not None:
            menu.add_command(label=t("btn.delete_marker"),
                             command=lambda: self.remove_marker(mk))
            menu.add_command(label=t("label.marker_as_center"),
                             command=lambda: self._notify_tune(mk["freq"]))
        menu.add_separator()
        menu.add_command(label=t("btn.auto_peak_marker"), command=lambda: self.auto_peak_markers(3))
        menu.add_command(label=t("btn.reset_view"), command=self.reset_view)
        try:
            menu.tk_popup(event.guiEvent.x_root, event.guiEvent.y_root)
        finally:
            menu.grab_release()

    def _notify_tune(self, freq):
        """把调谐请求交给控制器，由控制器统一下发到设备。"""
        if self.controller is not None and hasattr(self.controller, "tune"):
            self.controller.tune(freq)
