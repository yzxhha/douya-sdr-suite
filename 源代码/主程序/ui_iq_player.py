# -*- coding: utf-8 -*-
"""IQ 录制与回放面板。

- 录制：把原始 IQ 以 .cs16 + 同名 .json 元数据保存；
- 回放：可快进 / 慢放 / 拖动时间轴，频谱图按原始采样重新绘制；
- 回放窗口内的频谱由 SpectrumEngine 计算，与实时频谱使用同一套代码。
"""

import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from dsp处理.fft_engine import SpectrumEngine
from locales.language import t
from 录音回放.iq_player import IQPlayer, IQPlayerError
from 主程序.ui_spectrum import format_hz
from 通用 import paths


class IQPlayerPanel(ttk.Frame):
    """IQ 回放面板。"""

    def __init__(self, master, controller=None, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.player = None
        self.engine = SpectrumEngine(fft_size=2048, sample_rate=2.4e6, center_freq=100e6)
        self.playing = False
        self.speed = 1.0
        self._after_id = None
        self._build()

    def _build(self):
        ttk.Label(self, text=t("iq.title"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        bar = ttk.Frame(self, style="TPanel.TFrame")
        bar.pack(fill="x", padx=6)
        ttk.Button(bar, text=t("btn.load"), command=self.open_file, width=7).pack(side="left")
        ttk.Button(bar, text=t("iq.play"), command=self.play, width=6).pack(side="left", padx=2)
        ttk.Button(bar, text=t("iq.pause"), command=self.pause, width=6).pack(side="left")
        ttk.Label(bar, text=t("iq.speed"), style="Panel.TLabel").pack(side="left", padx=(8, 2))
        self.speed_var = tk.StringVar(value="1.0")
        ttk.Combobox(bar, textvariable=self.speed_var, values=("0.25", "0.5", "1.0", "2.0", "4.0"),
                     width=5, state="readonly").pack(side="left")
        ttk.Button(bar, text=t("btn.apply"), command=self.apply_speed, width=6).pack(side="left", padx=3)

        self.pos = tk.DoubleVar(value=0.0)
        self.scale = ttk.Scale(self, from_=0.0, to=100.0, variable=self.pos,
                               orient="horizontal", command=lambda v: self.seek_percent(float(v)))
        self.scale.pack(fill="x", padx=6, pady=4)
        info = ttk.Frame(self, style="TPanel.TFrame")
        info.pack(fill="x", padx=6)
        self.info = ttk.Label(info, text=t("iq.file") + ": -", style="Panel.TLabel")
        self.info.pack(side="left")
        self.time_label = ttk.Label(info, text="0.0 / 0.0 s", style="Panel.TLabel")
        self.time_label.pack(side="right")

        self.text = tk.Text(self, height=5, wrap="none", bg="#232428", fg="#e6e6e6",
                            relief="flat", font=("Consolas", 9))
        self.text.pack(fill="both", expand=True, padx=6, pady=3)

    # ------------------------------------------------------------ 打开
    def open_file(self, path=None):
        """载入一个 IQ 录制文件。"""
        if path is None:
            path = filedialog.askopenfilename(initialdir=paths.data_dir("iq"),
                                              filetypes=[("IQ", "*.cs16 *.bin *.raw"), ("All", "*.*")])
            if not path:
                return None
        try:
            self.player = IQPlayer(path)
            meta = getattr(self.player, "meta", {}) or {}
            self.engine.set_sample_rate(float(meta.get("sample_rate", 2.4e6)))
            self.engine.set_center_freq(float(meta.get("center_freq", 100e6)))
            self.info.configure(text="%s: %s" % (t("iq.file"), os.path.basename(path)))
            self._log("%s %.2f MHz  %.2f s" % (os.path.basename(path),
                                              float(meta.get("center_freq", 0)) / 1e6,
                                              self.player.duration))
            self.draw_spectrum(0.0)
            return path
        except Exception as exc:
            messagebox.showerror(t("error.file"), str(exc))
            self.player = None
            return None

    # ------------------------------------------------------------ 播放
    def play(self):
        if self.player is None:
            return False
        self.playing = True
        self._tick()
        return True

    def pause(self):
        self.playing = False
        if self._after_id is not None:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        return True

    def apply_speed(self):
        try:
            self.speed = float(self.speed_var.get())
        except ValueError:
            self.speed = 1.0
        if self.player is not None:
            self.player.set_speed(self.speed)

    def seek_percent(self, percent):
        if self.player is None:
            return
        self.player.seek(self.player.duration * percent / 100.0)
        self.draw_spectrum(self.player.position_seconds())

    def _tick(self):
        """播放循环：按 50ms 间隔推进播放头。"""
        if not self.playing or self.player is None:
            return
        try:
            self.player.skip(0.05 * self.speed)
            if self.player.progress >= 1.0:
                self.playing = False
                return
            self.pos.set(self.player.progress * 100.0)
            self.time_label.configure(text="%.1f / %.1f s" % (self.player.position_seconds(),
                                                             self.player.duration))
            self.draw_spectrum(self.player.position_seconds())
        except Exception as exc:
            self._log("回放异常: %s" % exc)
            self.playing = False
            return
        self._after_id = self.after(50, self._tick)

    # ------------------------------------------------------------ 频谱重绘
    def draw_spectrum(self, seconds):
        """把指定时刻的 IQ 数据重新计算频谱并交给控制器显示。"""
        if self.player is None:
            return None
        try:
            frame = self.player.spectrum_at(self.engine, seconds=seconds)
        except Exception as exc:
            self._log("频谱重绘失败: %s" % exc)
            return None
        if frame is not None and self.controller is not None:
            self.controller.show_frame(frame, source="iq")
        return frame

    def _log(self, text):
        self.text.insert("end", text + "\n")
        self.text.see("end")

    # ------------------------------------------------------------ 录制
    def toggle_record(self):
        """开始 / 停止 IQ 录制。"""
        if self.controller is None:
            return False
        state = self.controller.iq_recording()
        if state:
            path = self.controller.stop_iq_recording()
            self._log("%s: %s" % (t("iq.record_stop"), path))
        else:
            path = self.controller.start_iq_recording()
            self._log("%s: %s" % (t("iq.record_start"), path))
        return True
