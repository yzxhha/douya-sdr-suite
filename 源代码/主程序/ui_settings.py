# -*- coding: utf-8 -*-
"""设置面板。

分页：常规 / 频谱 / 音频 / 在线服务 / PPM 校准 / 快捷键 / 关于。
所有改动写入配置文件，语言与服务开关立即生效。
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox

from locales.language import manager as language_manager, t, LOCALES
from 在线服务.online_sources import OnlineServices
from 通用 import paths
from 通用.logger import get
from 主程序.ui_theme import theme_names


ONLINE_LABELS = (
    ("eibi", "online.eibi"), ("callook", "online.callook"), ("tle", "online.tle"),
    ("weather", "online.weather"), ("opensky", "online.opensky"), ("aprs", "online.aprs"),
    ("radioref", "online.radioref"), ("time", "online.time"), ("tile", "online.tile"),
    ("update", "online.update"), ("plugins", "online.plugins"), ("swx", "online.swx"),
    ("dmr", "online.dmr"),
)


class SettingsDialog(tk.Toplevel):
    """设置窗口（模态）。"""

    def __init__(self, master, config, app=None):
        tk.Toplevel.__init__(self, master)
        self.config_store = config
        self.app = app
        self.log = get("settings")
        self.title(t("settings.title"))
        self.geometry("620x460")
        self.transient(master)
        self.grab_set()
        self._build()

    def _build(self):
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self._tab_general(notebook)
        self._tab_spectrum(notebook)
        self._tab_audio(notebook)
        self._tab_online(notebook)
        self._tab_ppm(notebook)
        self._tab_paths(notebook)
        self._tab_about(notebook)
        bottom = ttk.Frame(self)
        bottom.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(bottom, text=t("btn.ok"), command=self.save_and_close, width=9).pack(side="right")
        ttk.Button(bottom, text=t("btn.cancel"), command=self.destroy, width=9).pack(side="right", padx=6)

    # ------------------------------------------------------------ 常规
    def _tab_general(self, notebook):
        frame = ttk.Frame(notebook, padding=10)
        notebook.add(frame, text=t("settings.general"))
        ttk.Label(frame, text=t("settings.language")).grid(row=0, column=0, sticky="w", pady=4)
        self.lang_var = tk.StringVar(value=self.config_store.get("language", "zh_CN"))
        box = ttk.Combobox(frame, textvariable=self.lang_var, values=list(LOCALES),
                           state="readonly", width=10)
        box.grid(row=0, column=1, sticky="w")
        box.bind("<<ComboboxSelected>>", lambda e: self._switch_language())
        ttk.Label(frame, text=t("settings.theme")).grid(row=1, column=0, sticky="w", pady=4)
        names = theme_names()
        self.theme_var = tk.StringVar(value=dict((v, k) for k, v in names).get(
            self.config_store.get("theme", "dark"), "dark"))
        ttk.Combobox(frame, textvariable=self.theme_var, values=[k for k, _ in names],
                     state="readonly", width=10).grid(row=1, column=1, sticky="w")
        ttk.Label(frame, text=t("settings.device")).grid(row=2, column=0, sticky="w", pady=4)
        self.device_label = ttk.Label(frame, text=self.config_store.get("device.current", "-"))
        self.device_label.grid(row=2, column=1, sticky="w")
        ttk.Button(frame, text=t("btn.rescan"), command=self._rescan,
                   width=9).grid(row=2, column=2, sticky="w", padx=6)

    def _switch_language(self):
        """切换语言：立即生效并写回配置。"""
        lang = self.lang_var.get()
        language_manager().set_language(lang)
        self.config_store.set("language", lang)
        if self.app is not None and hasattr(self.app, "apply_language"):
            self.app.apply_language()
        messagebox.showinfo(t("common.done"), t("lang.restart_hint"))

    def _rescan(self):
        if self.app is not None and hasattr(self.app, "rescan_devices"):
            self.app.rescan_devices()

    # ------------------------------------------------------------ 频谱
    def _tab_spectrum(self, notebook):
        frame = ttk.Frame(notebook, padding=10)
        notebook.add(frame, text=t("settings.spectrum"))
        row = 0
        self.fft_var = tk.StringVar(value=str(self.config_store.get("spectrum.fft_size", 2048)))
        ttk.Label(frame, text=t("label.fft")).grid(row=row, column=0, sticky="w", pady=3)
        ttk.Combobox(frame, textvariable=self.fft_var, values=("512", "1024", "2048", "4096",
                                                              "8192", "16384", "32768", "65536"),
                     width=8, state="readonly").grid(row=row, column=1, sticky="w")
        row += 1
        self.ref_var = tk.StringVar(value=str(self.config_store.get("spectrum.ref_offset", 0)))
        ttk.Label(frame, text=t("label.ref")).grid(row=row, column=0, sticky="w", pady=3)
        ttk.Entry(frame, textvariable=self.ref_var, width=8).grid(row=row, column=1, sticky="w")
        row += 1
        self.depth_var = tk.StringVar(value=str(self.config_store.get("spectrum.waterfall_depth", 256)))
        ttk.Label(frame, text=t("label.depth")).grid(row=row, column=0, sticky="w", pady=3)
        ttk.Entry(frame, textvariable=self.depth_var, width=8).grid(row=row, column=1, sticky="w")
        row += 1
        self.peak_var = tk.StringVar(value=str(self.config_store.get("spectrum.peak_markers", 3)))
        ttk.Label(frame, text=t("label.peak_marker")).grid(row=row, column=0, sticky="w", pady=3)
        ttk.Spinbox(frame, from_=1, to=10, textvariable=self.peak_var, width=5).grid(row=row, column=1, sticky="w")

    # ------------------------------------------------------------ 音频
    def _tab_audio(self, notebook):
        frame = ttk.Frame(notebook, padding=10)
        notebook.add(frame, text=t("settings.audio"))
        self.audio_device = tk.StringVar(value=self.config_store.get("audio.device", ""))
        ttk.Label(frame, text=t("settings.audio")).grid(row=0, column=0, sticky="w", pady=3)
        ttk.Entry(frame, textvariable=self.audio_device, width=32).grid(row=0, column=1, sticky="w")
        self.audio_rate = tk.StringVar(value=str(self.config_store.get("audio.sample_rate", 48000)))
        ttk.Label(frame, text=t("label.unit")).grid(row=1, column=0, sticky="w", pady=3)
        ttk.Combobox(frame, textvariable=self.audio_rate,
                     values=("22050", "44100", "48000", "96000"), width=10).grid(row=1, column=1, sticky="w")
        ttk.Label(frame, text=t("settings.audio") + " VB-Cable / USB",
                  style="Dim.TLabel").grid(row=2, column=0, columnspan=2, sticky="w", pady=6)

    # ------------------------------------------------------------ 在线
    def _tab_online(self, notebook):
        frame = ttk.Frame(notebook, padding=10)
        notebook.add(frame, text=t("online.title"))
        self.master_online = tk.BooleanVar(value=bool(self.config_store.get("online.enabled", False)))
        ttk.Checkbutton(frame, text=t("online.enable"), variable=self.master_online,
                        command=self._toggle_all).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(frame, text=t("online.offline_hint"), style="Dim.TLabel",
                  wraplength=520).grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 6))
        self.online_vars = {}
        row = 2
        col = 0
        for key, label_key in ONLINE_LABELS:
            var = tk.BooleanVar(value=bool(self.config_store.get("online.%s" % key, False)))
            self.online_vars[key] = var
            ttk.Checkbutton(frame, text=t(label_key), variable=var).grid(row=row, column=col,
                                                                        sticky="w", padx=4)
            col += 1
            if col > 1:
                col = 0
                row += 1
        self.apikey_var = tk.StringVar(value=self.config_store.get("online.aprskey", ""))
        ttk.Label(frame, text=t("online.apikey")).grid(row=row + 1, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(frame, textvariable=self.apikey_var, width=36).grid(row=row + 1, column=1,
                                                                     columnspan=2, sticky="w", pady=(8, 0))

    def _toggle_all(self):
        state = bool(self.master_online.get())
        for var in self.online_vars.values():
            var.set(state)

    # ------------------------------------------------------------ PPM
    def _tab_ppm(self, notebook):
        frame = ttk.Frame(notebook, padding=10)
        notebook.add(frame, text=t("ppm.title"))
        self.ppm_var = tk.StringVar(value=str(self.config_store.get("ppm.value", 0)))
        ttk.Label(frame, text=t("ppm.value")).grid(row=0, column=0, sticky="w", pady=3)
        ttk.Spinbox(frame, from_=-200, to=200, textvariable=self.ppm_var, width=6).grid(row=0, column=1, sticky="w")
        ttk.Label(frame, text=t("ppm.standard")).grid(row=1, column=0, sticky="w", pady=3)
        self.ppm_std = tk.StringVar(value="162.400M")
        ttk.Entry(frame, textvariable=self.ppm_std, width=12).grid(row=1, column=1, sticky="w")
        ttk.Button(frame, text=t("btn.calibrate"), command=self._calibrate,
                   width=10).grid(row=2, column=0, sticky="w", pady=8)
        ttk.Label(frame, text=t("ppm.hint"), style="Dim.TLabel", wraplength=500).grid(
            row=3, column=0, columnspan=3, sticky="w")

    def _calibrate(self):
        """启动自动频偏校准向导（由主窗口实现）。"""
        if self.app is not None and hasattr(self.app, "calibrate_ppm"):
            result = self.app.calibrate_ppm(self.ppm_std.get())
            if result is not None:
                self.ppm_var.set(str(result))
                messagebox.showinfo(t("common.done"), t("ppm.applied") % result)

    # ------------------------------------------------------------ 路径
    def _tab_paths(self, notebook):
        frame = ttk.Frame(notebook, padding=10)
        notebook.add(frame, text=t("settings.paths"))
        rows = (("settings.general", paths.data_dir()),
                ("settings.paths", paths.config_path()),
                ("settings.paths", paths.log_dir()))
        for i, (_, value) in enumerate(rows):
            ttk.Label(frame, text=value, style="Dim.TLabel", wraplength=520).grid(
                row=i, column=0, sticky="w", pady=2)

    # ------------------------------------------------------------ 关于
    def _tab_about(self, notebook):
        frame = ttk.Frame(notebook, padding=10)
        notebook.add(frame, text=t("settings.about"))
        ttk.Label(frame, text=t("app.title"), font=("Microsoft YaHei UI", 12, "bold")).pack(anchor="w")
        ttk.Label(frame, text="%s %s" % (t("app.version"), "1.0.0")).pack(anchor="w", pady=2)
        ttk.Label(frame, text="%s MIT" % t("app.license")).pack(anchor="w")
        ttk.Label(frame, text="https://github.com/yzxhha/douya-sdr-suite").pack(anchor="w", pady=2)
        info = self._env_summary()
        ttk.Label(frame, text=info, style="Dim.TLabel", wraplength=520).pack(anchor="w", pady=8)

    def _env_summary(self):
        try:
            from dsp处理 import c_bridge
            return "DSP: %s" % c_bridge.summary()
        except Exception:
            return "DSP: numpy"

    # ------------------------------------------------------------ 保存
    def save_and_close(self):
        try:
            cfg = self.config_store
            cfg.set("theme", self.theme_var.get())
            cfg.update({
                "spectrum": {"fft_size": int(self.fft_var.get() or 2048),
                             "ref_offset": float(self.ref_var.get() or 0),
                             "waterfall_depth": int(self.depth_var.get() or 256),
                             "peak_markers": int(self.peak_var.get() or 3)},
                "audio": {"device": self.audio_device.get(),
                          "sample_rate": int(self.audio_rate.get() or 48000)},
                "ppm": {"value": float(self.ppm_var.get() or 0)},
                "online": dict({"enabled": bool(self.master_online.get()),
                                "aprskey": self.apikey_var.get()},
                               **{k: bool(v.get()) for k, v in self.online_vars.items()}),
            })
            cfg.save()
            if self.app is not None:
                self.app.apply_config(cfg)
        except Exception as exc:
            self.log.error("保存设置失败: %s", exc)
            messagebox.showerror(t("common.save_failed"), str(exc))
            return False
        self.destroy()
        return True
