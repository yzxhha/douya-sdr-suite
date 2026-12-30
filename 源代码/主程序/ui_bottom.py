# -*- coding: utf-8 -*-
"""底部状态栏：录音控制、日志输出、频率与电平状态。"""

import tkinter as tk
from tkinter import ttk

from locales.language import t
from 主程序.ui_spectrum import format_hz
from 通用.timeutil import smeter_from_dbm


class BottomBar(ttk.Frame):
    """底部栏控件。"""

    def __init__(self, master, controller=None, **kw):
        ttk.Frame.__init__(self, master, style="TFrame", **kw)
        self.controller = controller
        self._build()

    def _build(self):
        buttons = ttk.Frame(self)
        buttons.pack(side="top", fill="x", padx=6, pady=(2, 0))
        self.rec_btn = ttk.Button(buttons, text=t("toolbar.record"), command=self.toggle_audio, width=10)
        self.rec_btn.pack(side="left")
        self.iq_btn = ttk.Button(buttons, text=t("toolbar.iq_record"), command=self.toggle_iq, width=10)
        self.iq_btn.pack(side="left", padx=4)
        ttk.Button(buttons, text=t("toolbar.snapshot"), command=self.take_snapshot, width=10).pack(side="left")
        ttk.Button(buttons, text=t("btn.clear"), command=self.clear_log, width=6).pack(side="left", padx=4)
        self.status = ttk.Label(buttons, text=t("status.ready"), style="Status.TLabel")
        self.status.pack(side="right")
        self.freq_label = ttk.Label(buttons, text="-", style="Status.TLabel")
        self.freq_label.pack(side="right", padx=8)
        self.level_label = ttk.Label(buttons, text="-", style="Status.TLabel")
        self.level_label.pack(side="right", padx=8)
        self.span_label = ttk.Label(buttons, text="-", style="Status.TLabel")
        self.span_label.pack(side="right", padx=8)

        self.log = tk.Text(self, height=4, wrap="none", bg="#16171a", fg="#c8ccd2",
                           relief="flat", font=("Consolas", 9))
        self.log.pack(fill="x", padx=6, pady=2)
        self.log.configure(state="disabled")
        self.on_snapshot = None

    # ------------------------------------------------------------ 状态
    def set_frequency(self, freq):
        self.freq_hz = float(freq)
        self.freq_label.configure(text="%s MHz" % format_hz(freq))

    def set_level(self, dbm):
        try:
            self.level_label.configure(text="%.1f dBm  %s" % (
                float(dbm), smeter_from_dbm(float(dbm), getattr(self, "freq_hz", 0.0))))
        except (TypeError, ValueError):
            pass

    def set_span(self, span_hz):
        """显示当前跨度与缩放级别。"""
        if span_hz <= 0:
            return
        if span_hz >= 1e6:
            text = "%.2f MHz" % (span_hz / 1e6)
        else:
            text = "%.1f kHz" % (span_hz / 1e3)
        zoom = max(1.0, 6e9 / span_hz) if span_hz else 1.0
        self.span_label.configure(text="%s  x%.0f" % (text, zoom))

    def set_status(self, text):
        self.status.configure(text=str(text))

    def write_log(self, text):
        """追加一行日志（仅主线程调用）。"""
        self.log.configure(state="normal")
        self.log.insert("end", str(text) + "\n")
        lines = int(self.log.index("end-1c").split(".")[0])
        if lines > 200:
            self.log.delete("1.0", "%d.0" % (lines - 200))
        self.log.see("end")
        self.log.configure(state="disabled")

    def clear_log(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    # ------------------------------------------------------------ 录音
    def toggle_audio(self):
        if self.controller is None:
            return
        if self.controller.audio_recording():
            path = self.controller.stop_audio_recording()
            self.rec_btn.configure(text=t("toolbar.record"))
            self.write_log("%s: %s" % (t("status.recording"), path))
            self.set_status(t("status.idle"))
        else:
            path = self.controller.start_audio_recording()
            self.rec_btn.configure(text=t("status.recording"))
            self.write_log("%s: %s" % (t("status.recording"), path))
            self.set_status(t("status.recording"))

    def toggle_iq(self):
        if self.controller is None:
            return
        if self.controller.iq_recording():
            path = self.controller.stop_iq_recording()
            self.iq_btn.configure(text=t("toolbar.iq_record"))
            self.write_log("%s: %s" % (t("iq.record_stop"), path))
        else:
            path = self.controller.start_iq_recording()
            self.iq_btn.configure(text=t("iq.record_stop"))
            self.write_log("%s: %s" % (t("iq.record_start"), path))

    def take_snapshot(self):
        if self.on_snapshot is not None:
            self.on_snapshot()
