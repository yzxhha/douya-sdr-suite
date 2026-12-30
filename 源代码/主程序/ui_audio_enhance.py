# -*- coding: utf-8 -*-
"""音频降噪增强面板。

包含：十段图形均衡器、压缩器、限幅器、实时降噪（谱减 / 维纳 / RNNoise）。
面板只改参数，真正的音频处理在控制器与音频线程中完成。
"""

import tkinter as tk
from tkinter import ttk

from 音频增强.audio_eq import EQ_BANDS
from locales.language import t


class AudioEnhancePanel(ttk.Frame):
    """音频增强面板。"""

    def __init__(self, master, controller=None, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.gain_vars = []
        self._build()

    def _build(self):
        ttk.Label(self, text=t("eq.title"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        self.enable_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(self, text=t("eq.eq"), variable=self.enable_var,
                        command=self._apply_enable).pack(anchor="w", padx=6)

        eq_frame = ttk.Frame(self, style="TPanel.TFrame")
        eq_frame.pack(fill="x", padx=6, pady=3)
        for i, freq in enumerate(EQ_BANDS):
            column = ttk.Frame(eq_frame, style="TPanel.TFrame")
            column.pack(side="left", expand=True)
            var = tk.DoubleVar(value=0.0)
            ttk.Scale(column, from_=-18, to=18, variable=var, orient="vertical",
                      length=90, command=lambda v, idx=i: self._apply_gain(idx, float(v))).pack()
            label = ("%g" % freq) if freq >= 1000 else ("%g" % freq)
            if freq >= 1000:
                label = "%.0fk" % (freq / 1000.0)
            ttk.Label(column, text=label, style="Panel.TLabel").pack()
            self.gain_vars.append(var)

        comp = ttk.LabelFrame(self, text=t("eq.compressor"), padding=4)
        comp.pack(fill="x", padx=6, pady=3)
        self.comp_on = tk.BooleanVar(value=False)
        ttk.Checkbutton(comp, text=t("eq.compressor"), variable=self.comp_on,
                        command=self._apply_comp).pack(anchor="w")
        row = ttk.Frame(comp)
        row.pack(fill="x")
        ttk.Label(row, text=t("eq.threshold"), style="Panel.TLabel").pack(side="left")
        self.th_var = tk.DoubleVar(value=-18.0)
        ttk.Scale(row, from_=-60, to=0, variable=self.th_var, orient="horizontal", length=110,
                  command=lambda v: self._apply_comp()).pack(side="left", padx=3)
        ttk.Label(row, text=t("eq.ratio"), style="Panel.TLabel").pack(side="left", padx=(8, 0))
        self.ratio_var = tk.DoubleVar(value=3.0)
        ttk.Scale(row, from_=1, to=12, variable=self.ratio_var, orient="horizontal", length=90,
                  command=lambda v: self._apply_comp()).pack(side="left", padx=3)

        lim = ttk.LabelFrame(self, text=t("eq.limiter"), padding=4)
        lim.pack(fill="x", padx=6, pady=3)
        self.lim_on = tk.BooleanVar(value=True)
        ttk.Checkbutton(lim, text=t("eq.limiter"), variable=self.lim_on,
                        command=self._apply_limiter).pack(anchor="w")
        row2 = ttk.Frame(lim)
        row2.pack(fill="x")
        ttk.Label(row2, text=t("label.level"), style="Panel.TLabel").pack(side="left")
        self.ceil_var = tk.DoubleVar(value=-1.0)
        ttk.Scale(row2, from_=-12, to=0, variable=self.ceil_var, orient="horizontal", length=140,
                  command=lambda v: self._apply_limiter()).pack(side="left", padx=3)

        nr = ttk.LabelFrame(self, text=t("eq.nr_mode"), padding=4)
        nr.pack(fill="x", padx=6, pady=3)
        self.nr_var = tk.StringVar(value="off")
        for key, label in (("off", "eq.off"), ("spectral", "eq.nr_spectral"),
                           ("wiener", "eq.nr_wiener"), ("rnnoise", "eq.nr_rnnoise")):
            ttk.Radiobutton(nr, text=t(label), value=key, variable=self.nr_var,
                            command=self._apply_nr).pack(side="left", padx=2)
        self.status = ttk.Label(self, text="", style="Panel.TLabel")
        self.status.pack(anchor="w", padx=6, pady=3)

    # ------------------------------------------------------------ 回调
    def _apply_enable(self):
        if self.controller is not None:
            self.controller.set_audio_enhance(bool(self.enable_var.get()))

    def _apply_gain(self, index, value):
        if self.controller is not None:
            self.controller.set_eq_gain(index, value)
        self.status.configure(text="%.1f dB" % value)

    def _apply_comp(self):
        if self.controller is not None:
            self.controller.set_compressor(bool(self.comp_on.get()),
                                           float(self.th_var.get()), float(self.ratio_var.get()))

    def _apply_limiter(self):
        if self.controller is not None:
            self.controller.set_limiter(bool(self.lim_on.get()), float(self.ceil_var.get()))

    def _apply_nr(self):
        if self.controller is not None:
            self.controller.set_noise_reduction(self.nr_var.get())
