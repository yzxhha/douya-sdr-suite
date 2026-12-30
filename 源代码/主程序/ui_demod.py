# -*- coding: utf-8 -*-
"""解调控制面板与 S 表。

- 八种解调模式（WFM / NFM / AM / DSB / USB / LSB / CW / NFMCW）；
- 每种模式独立带宽、音频低通 / 高通、解调增益；
- 智能静噪、AGC 模式、降噪、陷波等开关；
- 右侧 S 表支持条形与弧形两种样式、峰值锁定、门限线。
"""

import tkinter as tk
from tkinter import ttk

from dsp处理.demodulator import DEFAULT_BANDWIDTH, MODES
from dsp处理.agc import AGC_MODES
from dsp处理.noise_reduction import NR_MODES
from locales.language import t
from 通用.timeutil import smeter_from_dbm
from 主程序.ui_theme import palette

MODE_LABELS = {
    "WFM": "WFM", "NFM": "NFM", "AM": "AM", "DSB": "DSB",
    "USB": "USB", "LSB": "LSB", "CW": "CW", "NFMCW": "NFMCW",
}
BW_CHOICES = ("5000", "10000", "15000", "25000", "50000", "100000", "150000", "200000", "250000", "300000")
AGC_LABELS = {"off": "demod.agc_off", "slow": "agc.slow", "medium": "agc.medium", "fast": "agc.fast"}


class SMeter(tk.Canvas):
    """信号强度表：条形或弧形，显示 dBm 与 S 点数双值。"""

    def __init__(self, master, width=120, height=220, style_name="bar", **kw):
        tk.Canvas.__init__(self, master, width=width, height=height,
                           highlightthickness=0, bg=kw.pop("bg", "#2b2d31"))
        self.style_name = style_name
        self.level = -140.0
        self.peak = -140.0
        self.freq_hz = 100e6
        self.threshold = None
        self._colors = palette("dark")
        self.redraw()

    def set_colors(self, colors):
        self._colors = colors
        self.configure(bg=colors["panel"])
        self.redraw()

    def set_style(self, style_name):
        """在 bar（条形）与 arc（弧形）之间切换。"""
        self.style_name = "arc" if str(style_name) == "arc" else "bar"
        self.redraw()

    def set_frequency(self, freq_hz):
        """更新用于 S 点换算的频率（30MHz 以上 S9 为 -93dBm）。"""
        try:
            self.freq_hz = float(freq_hz)
        except (TypeError, ValueError):
            self.freq_hz = 0.0
        self.redraw()

    def set_level(self, dbm):
        """更新当前电平并维护峰值锁定。"""
        try:
            value = float(dbm)
        except (TypeError, ValueError):
            return
        self.level = max(-140.0, min(0.0, value))
        if self.level > self.peak:
            self.peak = self.level
        self.redraw()

    def reset_peak(self):
        self.peak = self.level
        self.redraw()

    def set_threshold(self, dbm):
        """设置门限线，None 表示取消。"""
        self.threshold = None if dbm is None else float(dbm)
        self.redraw()

    def level_text(self):
        """返回 "‑87.3 dBm / S7+10dB" 形式的文本。"""
        return "%.1f dBm / %s" % (self.level, smeter_from_dbm(self.level, self.freq_hz))

    def redraw(self):
        self.delete("all")
        c = self._colors
        width = int(self.cget("width"))
        height = int(self.cget("height"))
        if self.style_name == "arc":
            self._draw_arc(width, height, c)
        else:
            self._draw_bar(width, height, c)
        self.create_text(width / 2, height - 8, text="%.0f dBm  %s" % (self.level, smeter_from_dbm(self.level, self.freq_hz)),
                         fill=c["fg"], font=("TkDefaultFont", 7))

    def _ratio(self, dbm):
        return max(0.0, min(1.0, (float(dbm) + 140.0) / 140.0))

    def _draw_bar(self, width, height, c):
        top, bottom = 14, height - 24
        bar_w = 18
        x0 = width / 2 - bar_w / 2
        self.create_rectangle(x0 - 1, top - 1, x0 + bar_w + 1, bottom + 1, outline=c["grid"])
        segments = 14
        for i in range(segments):
            frac0 = i / segments
            frac1 = (i + 1) / segments
            color = c["bad"] if frac1 > 0.85 else (c["warn"] if frac1 > 0.6 else c["good"])
            y1 = bottom - frac0 * (bottom - top)
            y0 = bottom - frac1 * (bottom - top)
            self.create_rectangle(x0, y0, x0 + bar_w, y1, fill=color, outline="")
        # 当前电平
        y = bottom - self._ratio(self.level) * (bottom - top)
        self.create_line(x0 - 6, y, x0 + bar_w + 6, y, fill=c["accent"], width=2)
        # 峰值
        yp = bottom - self._ratio(self.peak) * (bottom - top)
        self.create_line(x0 + bar_w + 8, yp - 3, x0 + bar_w + 14, yp, x0 + bar_w + 8, yp + 3,
                         fill=c["fg_dim"])
        if self.threshold is not None:
            yt = bottom - self._ratio(self.threshold) * (bottom - top)
            self.create_line(x0 - 4, yt, x0 + bar_w + 4, yt, fill=c["warn"], dash=(3, 2))
        for db, label in ((-140, "S0"), (-73, "S9"), (-13, "+60")):
            y = bottom - self._ratio(db) * (bottom - top)
            self.create_text(width - 6, y, text=label, anchor="e", fill=c["fg_dim"],
                             font=("TkDefaultFont", 7))

    def _draw_arc(self, width, height, c):
        cx, cy, r = width / 2, height - 34, min(width / 2 - 6, height - 60)
        start, extent = 200, -220
        for i in range(20):
            a0 = start + extent * i / 20
            a1 = start + extent * (i + 1) / 20
            frac = (i + 1) / 20
            color = c["bad"] if frac > 0.85 else (c["warn"] if frac > 0.6 else c["good"])
            self.create_arc(cx - r, cy - r, cx + r, cy + r, start=a0, extent=a1 - a0,
                            style="arc", outline=color, width=6)
        angle = start + extent * self._ratio(self.level)
        import math
        x = cx + (r - 2) * math.cos(math.radians(angle))
        y = cy - (r - 2) * math.sin(math.radians(angle)) * -1
        self.create_line(cx, cy, x, y, fill=c["accent"], width=2)
        if self.threshold is not None:
            ta = start + extent * self._ratio(self.threshold)
            self.create_line(cx + (r - 10) * math.cos(math.radians(ta)),
                             cy - (r - 10) * math.sin(math.radians(ta)) * -1,
                             cx + r * math.cos(math.radians(ta)),
                             cy - r * math.sin(math.radians(ta)) * -1,
                             fill=c["warn"], width=2)
        self.create_text(cx, cy - 8, text=smeter_from_dbm(self.level, self.freq_hz), fill=c["fg"],
                         font=("TkDefaultFont", 8, "bold"))


class DemodPanel(ttk.Frame):
    """解调控制面板。"""

    def __init__(self, master, controller, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.colors = palette("dark")
        self._vars = {}
        self._build()

    def _build(self):
        pad = {"padx": 6, "pady": 2}
        ttk.Label(self, text=t("panel.demod"), style="Title.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", **pad)
        self._row_mode(1)
        self._row_bandwidth(2)
        self._row_audio(3)
        self._row_squelch(4)
        self._row_agc(5)
        self._row_dsp(6)
        self._row_gain(7)
        self.meter = SMeter(self, width=118, height=200, bg=self.colors["panel"])
        self.meter.grid(row=0, column=2, rowspan=8, padx=6, pady=4, sticky="n")
        meter_row = ttk.Frame(self, style="TPanel.TFrame")
        meter_row.grid(row=8, column=0, columnspan=3, sticky="ew", **pad)
        ttk.Button(meter_row, text=t("btn.peak_reset"), command=self.meter.reset_peak, width=10).pack(side="left")
        self.meter_style = tk.StringVar(value="bar")
        ttk.Combobox(meter_row, textvariable=self.meter_style, values=("bar", "arc"),
                     width=5, state="readonly").pack(side="left", padx=4)
        self.meter_style.trace_add("write", lambda *a: self.meter.set_style(self.meter_style.get()))
        ttk.Label(meter_row, text=t("label.threshold"), style="Panel.TLabel").pack(side="left", padx=(6, 2))
        self.threshold_var = tk.StringVar(value="")
        entry = ttk.Entry(meter_row, textvariable=self.threshold_var, width=7)
        entry.pack(side="left")
        entry.bind("<Return>", lambda e: self._apply_threshold())
        ttk.Button(meter_row, text=t("btn.apply"), command=self._apply_threshold, width=6).pack(side="left", padx=4)

    # ------------------------------------------------------------ 各行
    def _label(self, row, key):
        ttk.Label(self, text=t(key), style="Panel.TLabel").grid(row=row, column=0, sticky="w", padx=6, pady=2)

    def _row_mode(self, row):
        self._label(row, "label.mode")
        var = tk.StringVar(value="WFM")
        box = ttk.Combobox(self, textvariable=var, values=tuple(MODES), width=10, state="readonly")
        box.grid(row=row, column=1, sticky="w")
        box.bind("<<ComboboxSelected>>", lambda e: self._on_mode(var.get()))
        self._vars["mode"] = var

    def _row_bandwidth(self, row):
        self._label(row, "label.bandwidth")
        var = tk.StringVar(value=str(int(DEFAULT_BANDWIDTH.get("WFM", 200000))))
        box = ttk.Combobox(self, textvariable=var, values=BW_CHOICES, width=10)
        box.grid(row=row, column=1, sticky="w")
        box.bind("<<ComboboxSelected>>", lambda e: self._apply_bandwidth())
        box.bind("<Return>", lambda e: self._apply_bandwidth())
        self._vars["bandwidth"] = var

    def _row_audio(self, row):
        frame = ttk.Frame(self, style="TPanel.TFrame")
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=6)
        ttk.Label(frame, text=t("label.audio_lowpass"), style="Panel.TLabel").pack(side="left")
        self._vars["lowpass"] = tk.StringVar(value="15000")
        e1 = ttk.Entry(frame, textvariable=self._vars["lowpass"], width=7)
        e1.pack(side="left", padx=(2, 8))
        ttk.Label(frame, text=t("label.audio_highpass"), style="Panel.TLabel").pack(side="left")
        self._vars["highpass"] = tk.StringVar(value="80")
        e2 = ttk.Entry(frame, textvariable=self._vars["highpass"], width=6)
        e2.pack(side="left", padx=2)
        for e in (e1, e2):
            e.bind("<Return>", lambda ev: self._apply_audio())

    def _row_squelch(self, row):
        frame = ttk.Frame(self, style="TPanel.TFrame")
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        self._vars["squelch_on"] = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text=t("label.squelch"), variable=self._vars["squelch_on"],
                        command=self._apply_squelch).pack(side="left")
        self._vars["squelch_db"] = tk.DoubleVar(value=-80.0)
        scale = ttk.Scale(frame, from_=-120, to=0, variable=self._vars["squelch_db"],
                          orient="horizontal", length=110, command=lambda v: self._apply_squelch())
        scale.pack(side="left", padx=4)
        self.squelch_text = ttk.Label(frame, text="-80 dB", style="Panel.TLabel")
        self.squelch_text.pack(side="left")

    def _row_agc(self, row):
        frame = ttk.Frame(self, style="TPanel.TFrame")
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(frame, text="AGC", style="Panel.TLabel").pack(side="left")
        self._vars["agc"] = tk.StringVar(value="medium")
        box = ttk.Combobox(frame, textvariable=self._vars["agc"], values=tuple(AGC_MODES),
                           width=7, state="readonly")
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._apply_agc())

    def _row_dsp(self, row):
        frame = ttk.Frame(self, style="TPanel.TFrame")
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(frame, text=t("label.noise_reduction"), style="Panel.TLabel").pack(side="left")
        self._vars["nr"] = tk.StringVar(value="off")
        box = ttk.Combobox(frame, textvariable=self._vars["nr"], values=tuple(NR_MODES),
                           width=8, state="readonly")
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda e: self._apply_nr())
        self._vars["notch"] = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text=t("label.auto_notch"), variable=self._vars["notch"],
                        command=self._apply_notch).pack(side="left", padx=4)

    def _row_gain(self, row):
        frame = ttk.Frame(self, style="TPanel.TFrame")
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", padx=6, pady=2)
        ttk.Label(frame, text=t("label.demod_gain"), style="Panel.TLabel").pack(side="left")
        self._vars["gain"] = tk.DoubleVar(value=1.0)
        ttk.Scale(frame, from_=0.1, to=4.0, variable=self._vars["gain"], orient="horizontal",
                  length=120, command=lambda v: self._apply_gain()).pack(side="left", padx=4)

    # ------------------------------------------------------------ 回调
    def _on_mode(self, mode):
        """切换模式时同步带宽默认值。"""
        if mode in DEFAULT_BANDWIDTH:
            self._vars["bandwidth"].set(str(int(DEFAULT_BANDWIDTH[mode])))
        if self.controller is not None:
            self.controller.set_mode(mode, float(self._vars["bandwidth"].get() or 0))
        self._apply_audio()

    def _apply_bandwidth(self):
        try:
            bw = float(self._vars["bandwidth"].get())
        except (TypeError, ValueError):
            return
        if self.controller is not None:
            self.controller.set_bandwidth(bw)

    def _apply_audio(self):
        try:
            lp = float(self._vars["lowpass"].get())
            hp = float(self._vars["highpass"].get())
        except (TypeError, ValueError):
            return
        if hp >= lp:
            return
        if self.controller is not None:
            self.controller.set_audio_filters(lp, hp)

    def _apply_squelch(self):
        enabled = bool(self._vars["squelch_on"].get())
        db = float(self._vars["squelch_db"].get())
        self.squelch_text.configure(text="%.0f dB" % db)
        if self.controller is not None:
            self.controller.set_squelch(enabled, db)

    def _apply_agc(self):
        if self.controller is not None:
            self.controller.set_agc(self._vars["agc"].get())

    def _apply_nr(self):
        if self.controller is not None:
            self.controller.set_noise_reduction(self._vars["nr"].get())

    def _apply_notch(self):
        if self.controller is not None:
            self.controller.set_notch(bool(self._vars["notch"].get()))

    def _apply_gain(self):
        if self.controller is not None:
            self.controller.set_demod_gain(float(self._vars["gain"].get()))

    def _apply_threshold(self):
        """解析门限输入，空字符串表示取消门限。"""
        text = (self.threshold_var.get() or "").strip()
        if not text:
            self.meter.set_threshold(None)
            if self.controller is not None:
                self.controller.set_threshold(None)
            return
        try:
            value = float(text)
        except ValueError:
            self.meter.set_threshold(None)
            return
        self.meter.set_threshold(value)
        if self.controller is not None:
            self.controller.set_threshold(value)

    # ------------------------------------------------------------ 外部更新
    def update_meter(self, dbm):
        self.meter.set_level(dbm)

    def apply_colors(self, colors):
        self.colors = colors
        self.meter.set_colors(colors)
