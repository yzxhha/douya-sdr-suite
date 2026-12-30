# -*- coding: utf-8 -*-
"""主窗口布局与交互编排。

布局：顶部菜单栏 + 工具栏，左侧设备/频率/扫描面板，中间频谱与瀑布图，
右侧多标签功能面板，底部状态栏。所有后台数据通过队列进入主线程。
"""

import json
import os
import queue
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from dsp处理.demodulator import MODES
from locales.language import manager as language_manager, t
from 在线服务.online_sources import OnlineServices
from 卫星.satellite_tracker import SatelliteTracker
from 定时任务.scheduler import Scheduler
from 主程序.app_controller import AppController
from 主程序.ui_audio_enhance import AudioEnhancePanel
from 主程序.ui_bottom import BottomBar
from 主程序.ui_decoder import DecoderPanel
from 主程序.ui_demod import DemodPanel
from 主程序.ui_heatmap import HeatmapPanel
from 主程序.ui_iq_player import IQPlayerPanel
from 主程序.ui_map import MapPanel
from 主程序.ui_plugin import PluginPanel
from 主程序.ui_qcode import QCodePanel
from 主程序.ui_satellite import SatellitePanel
from 主程序.ui_scheduler import SchedulerPanel
from 主程序.ui_settings import SettingsDialog
from 主程序.ui_spectrum import SpectrumView, format_hz
from 主程序.ui_theme import apply_theme, palette
from 主程序.ui_voice import VoicePanel
from 主程序.ui_waterfall import WaterfallView
from 通用 import paths
from 通用.logger import get
from 通用.timeutil import parse_frequency

# 已知频段：名称、起止频率（Hz）、颜色
BANDS = (
    ("band.shortwave", 1.8e6, 30e6, "#f1c40f"),
    ("band.cb", 26.0e6, 27.99e6, "#e67e22"),
    ("band.broadcast_fm", 87.5e6, 108e6, "#e74c3c"),
    ("band.air", 118e6, 137e6, "#3498db"),
    ("band.marine", 156e6, 174e6, "#1f6fb2"),
    ("band.ham", 144e6, 148e6, "#2ecc71"),
    ("band.ham", 430e6, 440e6, "#2ecc71"),
    ("band.ism", 433.05e6, 434.79e6, "#95a5a6"),
    ("band.pmr", 446.0e6, 446.2e6, "#9b59b6"),
    ("band.ism", 868e6, 868.6e6, "#95a5a6"),
    ("band.ism", 902e6, 928e6, "#95a5a6"),
    ("band.weather_sat", 137e6, 138e6, "#00d1d1"),
    ("band.ham", 1240e6, 1300e6, "#2ecc71"),
)

STEPS = ("1k", "5k", "10k", "12.5k", "25k", "50k", "100k", "1M")


class ScanEngine:
    """简单扫描器：按步进遍历区间，信号高于门限时暂停。"""

    def __init__(self, on_tune, on_level, dwell_s=0.4):
        self.on_tune = on_tune
        self.on_level = on_level
        self.dwell_s = float(dwell_s)
        self.freqs = []
        self.index = 0
        self.running = False
        self.pause_on_signal = True
        self.skip_silent = False
        self.threshold = -70.0

    def setup(self, start, stop, step):
        if stop <= start or step <= 0:
            return 0
        count = int((stop - start) / step) + 1
        count = min(count, 20000)
        self.freqs = [start + i * step for i in range(count)]
        self.index = 0
        return len(self.freqs)

    def current(self):
        if not self.freqs:
            return None
        return self.freqs[self.index % len(self.freqs)]

    def next_freq(self):
        """返回下一个扫描频点，并按条件决定是否停在当前频点。"""
        if not self.freqs:
            return None
        level = self.on_level()
        if self.pause_on_signal and level is not None and level >= self.threshold:
            return self.current()
        if self.skip_silent and level is not None and level < self.threshold - 10:
            pass
        self.index = (self.index + 1) % len(self.freqs)
        return self.current()


class MainWindow:
    """主窗口。"""

    def __init__(self, config, root=None, argv=None):
        self.config = config
        self.log = get("ui")
        self.frame_queue = queue.Queue(maxsize=4)
        self.status_queue = queue.Queue(maxsize=128)
        self.decoder_queue = queue.Queue(maxsize=256)
        self.alert_queue = queue.Queue(maxsize=32)
        self.root = root or tk.Tk()
        self.root.title(t("app.title") + " 1.0.0")
        self.colors = palette(config.get("theme", "dark"))
        self.online = OnlineServices(config)
        self.controller = AppController(config, self.frame_queue, self.status_queue,
                                        self.decoder_queue, self.alert_queue)
        self.i18n = []
        self.widgets = {}
        self.bookmarks = list(config.get("bookmarks", []) or [])
        self.scan = ScanEngine(on_tune=self._scan_tune, on_level=self._scan_level)
        self._scan_after = None
        self._last_frame = None
        self._scheduler = Scheduler()
        self._satellite = SatelliteTracker(config.get("receiver.lat", 39.9042),
                                          config.get("receiver.lon", 116.4074))
        self._build()
        self._poll()

    # ------------------------------------------------------------ 构建
    def _build(self):
        apply_theme(self.root, self.config.get("theme", "dark"))
        self._build_menu()
        self._build_toolbar()
        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True)
        self._build_left(body)
        self._build_center(body)
        self._build_right(body)
        self.bottom = BottomBar(self.root, self.controller)
        self.bottom.pack(fill="x", side="bottom")
        self.bottom.on_snapshot = self.save_snapshot
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _reg(self, widget, key, attr="text"):
        """登记需要跟随语言切换的控件。"""
        self.i18n.append((widget, key, attr))
        return widget

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        self.root.configure(menu=menubar)
        self.menu_specs = []

        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=t("menu.file"), menu=file_menu)
        self.menu_file = file_menu
        self.menu_specs.append((file_menu, [
            ("menu.file.import", self.import_bookmarks),
            ("menu.file.export", self.export_bookmarks),
            ("menu.file.save_config", self.save_config),
            (None, None),
            ("menu.file.exit", self.on_close),
        ]))
        for key, cmd in self.menu_specs[-1][1]:
            if key is None:
                file_menu.add_separator()
            else:
                file_menu.add_command(label=t(key), command=cmd)

        device_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=t("menu.device"), menu=device_menu)
        self.menu_device = device_menu
        self.menu_specs.append((device_menu, [
            ("menu.device.select", self.choose_device),
            ("menu.device.rescan", self.rescan_devices),
            ("menu.device.disconnect", self.disconnect_device),
        ]))
        for key, cmd in self.menu_specs[-1][1]:
            device_menu.add_command(label=t(key), command=cmd)

        view_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=t("menu.view"), menu=view_menu)
        self.menu_view = view_menu
        self.menu_specs.append((view_menu, [
            ("menu.view.theme_dark", lambda: self.set_theme("dark")),
            ("menu.view.theme_light", lambda: self.set_theme("light")),
            ("menu.view.overlay", self.toggle_overlay),
        ]))
        for key, cmd in self.menu_specs[-1][1]:
            view_menu.add_command(label=t(key), command=cmd)

        tools_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=t("menu.tools"), menu=tools_menu)
        self.menu_tools = tools_menu
        self.menu_specs.append((tools_menu, [
            ("menu.tools.qcode", lambda: self.select_tab("qcode")),
            ("menu.tools.voice", lambda: self.select_tab("voice")),
            ("menu.tools.heatmap", lambda: self.select_tab("heatmap")),
            ("menu.tools.scheduler", lambda: self.select_tab("scheduler")),
            ("menu.tools.iq", lambda: self.select_tab("iq")),
            ("menu.tools.plugin", lambda: self.select_tab("plugin")),
            ("menu.tools.calibrate", self.calibrate_ppm_dialog),
            ("menu.tools.coverage", lambda: self.select_tab("map")),
            ("menu.tools.shortcut", self.show_shortcuts),
        ]))
        for key, cmd in self.menu_specs[-1][1]:
            tools_menu.add_command(label=t(key), command=cmd)

        lang_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=t("menu.language"), menu=lang_menu)
        self.menu_lang = lang_menu
        lang_menu.add_command(label="简体中文", command=lambda: self.switch_language("zh_CN"))
        lang_menu.add_command(label="English", command=lambda: self.switch_language("en_US"))

        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=t("menu.help"), menu=help_menu)
        self.menu_help = help_menu
        self.menu_specs.append((help_menu, [
            ("menu.help.docs", self.open_docs),
            ("menu.help.check_update", self.check_update),
            ("menu.help.about", self.show_about),
        ]))
        for key, cmd in self.menu_specs[-1][1]:
            help_menu.add_command(label=t(key), command=cmd)

    def _build_toolbar(self):
        bar = ttk.Frame(self.root)
        bar.pack(fill="x", padx=6, pady=3)
        self.toolbar = bar
        self.start_btn = self._reg(ttk.Button(bar, text=t("toolbar.start"), command=self.start_stream, width=9),
                                   "toolbar.start")
        self.start_btn.pack(side="left")
        self.stop_btn = self._reg(ttk.Button(bar, text=t("toolbar.stop"), command=self.stop_stream, width=8),
                                  "toolbar.stop")
        self.stop_btn.pack(side="left", padx=3)
        self.scan_btn = self._reg(ttk.Button(bar, text=t("toolbar.scan"), command=self.toggle_scan, width=8),
                                  "toolbar.scan")
        self.scan_btn.pack(side="left", padx=3)
        # 频率输入
        self.freq_var = tk.StringVar(value="100.000M")
        ttk.Label(bar, text=t("label.freq"), style="Dim.TLabel").pack(side="left", padx=(10, 2))
        entry = ttk.Entry(bar, textvariable=self.freq_var, width=12)
        entry.pack(side="left")
        entry.bind("<Return>", lambda e: self.apply_frequency())
        ttk.Button(bar, text=t("btn.tune"), command=self.apply_frequency, width=6).pack(side="left", padx=3)
        # 步进
        ttk.Label(bar, text=t("panel.step"), style="Dim.TLabel").pack(side="left", padx=(8, 2))
        self.step_var = tk.StringVar(value="25k")
        ttk.Combobox(bar, textvariable=self.step_var, values=STEPS, width=6).pack(side="left")
        self.zoom_label = ttk.Label(bar, text="", style="Dim.TLabel")
        self.zoom_label.pack(side="right")

    def _build_left(self, parent):
        left = ttk.Frame(parent, width=230, style="TPanel.TFrame")
        left.pack(side="left", fill="y", padx=(6, 3), pady=3)
        left.pack_propagate(False)
        self._reg(ttk.Label(left, text=t("panel.device"), style="Title.TLabel"), "panel.device").pack(anchor="w", padx=6, pady=(4, 2))
        self.device_label = ttk.Label(left, text=t("device.none"), style="Panel.TLabel", wraplength=210)
        self.device_label.pack(anchor="w", padx=6)
        ttk.Button(left, text=t("btn.rescan"), command=self.rescan_devices, width=10).pack(anchor="w", padx=6, pady=3)

        self._reg(ttk.Label(left, text=t("panel.gain"), style="Title.TLabel"), "panel.gain").pack(anchor="w", padx=6, pady=(6, 2))
        self.gain_var = tk.DoubleVar(value=20.0)
        self.gain_scale = ttk.Scale(left, from_=0, to=49, variable=self.gain_var,
                                    orient="horizontal", command=lambda v: self.apply_gain())
        self.gain_scale.pack(fill="x", padx=6)
        self.gain_text = ttk.Label(left, text="20 dB", style="Panel.TLabel")
        self.gain_text.pack(anchor="w", padx=6)

        self._reg(ttk.Label(left, text=t("panel.bookmarks"), style="Title.TLabel"), "panel.bookmarks").pack(anchor="w", padx=6, pady=(6, 2))
        self.bookmark_list = tk.Listbox(left, height=8, bg="#1b1c20", fg="#e6e6e6",
                                        selectbackground="#3a6ea5", activestyle="none")
        self.bookmark_list.pack(fill="x", padx=6)
        self.bookmark_list.bind("<Double-1>", lambda e: self.goto_bookmark())
        bm_bar = ttk.Frame(left, style="TPanel.TFrame")
        bm_bar.pack(fill="x", padx=6, pady=3)
        ttk.Button(bm_bar, text=t("btn.add"), command=self.add_bookmark, width=5).pack(side="left")
        ttk.Button(bm_bar, text=t("btn.delete"), command=self.remove_bookmark, width=5).pack(side="left", padx=3)

        self._reg(ttk.Label(left, text=t("panel.scan"), style="Title.TLabel"), "panel.scan").pack(anchor="w", padx=6, pady=(6, 2))
        scan_cfg = ttk.Frame(left, style="TPanel.TFrame")
        scan_cfg.pack(fill="x", padx=6)
        self.scan_f0 = tk.StringVar(value="144.000M")
        self.scan_f1 = tk.StringVar(value="146.000M")
        ttk.Label(scan_cfg, text=t("label.start_freq"), style="Panel.TLabel").pack(anchor="w")
        ttk.Entry(scan_cfg, textvariable=self.scan_f0, width=12).pack(anchor="w")
        ttk.Label(scan_cfg, text=t("label.stop_freq"), style="Panel.TLabel").pack(anchor="w", pady=(3, 0))
        ttk.Entry(scan_cfg, textvariable=self.scan_f1, width=12).pack(anchor="w")
        self.scan_pause = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text=t("scan.mode_pause"), variable=self.scan_pause).pack(anchor="w", padx=6, pady=2)
        self.scan_skip = tk.BooleanVar(value=False)
        ttk.Checkbutton(left, text=t("scan.skip_silent"), variable=self.scan_skip).pack(anchor="w", padx=6)

        self._reg(ttk.Label(left, text=t("panel.spectrum"), style="Title.TLabel"), "panel.spectrum").pack(anchor="w", padx=6, pady=(6, 2))
        spec_cfg = ttk.Frame(left, style="TPanel.TFrame")
        spec_cfg.pack(fill="x", padx=6)
        ttk.Label(spec_cfg, text=t("label.palette"), style="Panel.TLabel").pack(anchor="w")
        self.palette_var = tk.StringVar(value="viridis")
        box = ttk.Combobox(spec_cfg, textvariable=self.palette_var,
                           values=("hot", "rainbow", "iron", "viridis", "plasma"), width=10,
                           state="readonly")
        box.pack(anchor="w")
        box.bind("<<ComboboxSelected>>", lambda e: self.apply_waterfall_palette())
        ttk.Label(spec_cfg, text=t("label.speed"), style="Panel.TLabel").pack(anchor="w", pady=(3, 0))
        self.speed_var = tk.DoubleVar(value=50.0)
        ttk.Scale(spec_cfg, from_=1, to=100, variable=self.speed_var, orient="horizontal",
                  command=lambda v: self.apply_waterfall_speed()).pack(fill="x")
        self._reg(ttk.Label(left, text=t("label.peak_marker"), style="Panel.TLabel"), "label.peak_marker").pack(anchor="w", padx=6, pady=(4, 0))
        self.peak_var = tk.StringVar(value="3")
        ttk.Spinbox(left, from_=1, to=10, textvariable=self.peak_var, width=5).pack(anchor="w", padx=6)
        ttk.Button(left, text=t("btn.auto_peak_marker"), command=self.auto_peaks,
                   width=14).pack(anchor="w", padx=6, pady=3)

    def _build_center(self, parent):
        center = ttk.Frame(parent)
        center.pack(side="left", fill="both", expand=True, padx=3, pady=3)
        paned = ttk.Panedwindow(center, orient="vertical")
        paned.pack(fill="both", expand=True)
        self.spectrum = SpectrumView(paned, self.controller, self.config)
        self.spectrum.set_bands(self._bands())
        self.spectrum.set_full_span(0.0, 6e9)
        paned.add(self.spectrum, weight=3)
        self.waterfall = WaterfallView(paned, self.controller)
        paned.add(self.waterfall, weight=2)
        self.apply_waterfall_palette()
        self.apply_waterfall_speed()
        self.spectrum.canvas.mpl_connect("motion_notify_event", self._on_motion)
        # 快捷键
        self.root.bind("<Left>", lambda e: self.spectrum.step_pan(-1))
        self.root.bind("<Right>", lambda e: self.spectrum.step_pan(1))
        self.root.bind("<MouseWheel>", self._on_wheel)

    def _build_right(self, parent):
        right = ttk.Frame(parent, width=380, style="TPanel.TFrame")
        right.pack(side="right", fill="y", padx=(3, 6), pady=3)
        right.pack_propagate(False)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        self.demod_panel = DemodPanel(self.tabs, self.controller)
        self.tabs.add(self.demod_panel, text=t("panel.demod"))
        self.decoder_panel = DecoderPanel(self.tabs, self.controller)
        self.tabs.add(self.decoder_panel, text=t("panel.decoder"))
        self.qcode_panel = QCodePanel(self.tabs)
        self.tabs.add(self.qcode_panel, text=t("panel.qcode"))
        self.voice_panel = VoicePanel(self.tabs, self.controller)
        self.tabs.add(self.voice_panel, text=t("panel.voice"))
        self.map_panel = MapPanel(self.tabs, self.controller, self.config)
        self.tabs.add(self.map_panel, text=t("panel.map"))
        self.sat_panel = SatellitePanel(self.tabs, self.controller, self.online)
        self.tabs.add(self.sat_panel, text=t("sat.title"))
        self.sched_panel = SchedulerPanel(self.tabs, self.controller)
        self.tabs.add(self.sched_panel, text=t("sched.title"))
        self.iq_panel = IQPlayerPanel(self.tabs, self.controller)
        self.tabs.add(self.iq_panel, text=t("iq.title"))
        self.heatmap_panel = HeatmapPanel(self.tabs, self.controller)
        self.tabs.add(self.heatmap_panel, text=t("heatmap.title"))
        self.audio_panel = AudioEnhancePanel(self.tabs, self.controller)
        self.tabs.add(self.audio_panel, text=t("panel.audio"))
        self.plugin_panel = PluginPanel(self.tabs, self.controller, self.online)
        self.tabs.add(self.plugin_panel, text=t("plugin.title"))
        self.tab_keys = ["panel.demod", "panel.decoder", "panel.qcode", "panel.voice",
                         "panel.map", "sat.title", "sched.title", "iq.title",
                         "heatmap.title", "panel.audio", "plugin.title"]

    # ------------------------------------------------------------ 语言
    def apply_language(self):
        """运行时切换语言：控件文本、标签页、菜单全部重建。"""
        for widget, key, attr in self.i18n:
            try:
                widget.configure(**{attr: t(key)})
            except Exception:
                pass
        for idx, key in enumerate(self.tab_keys):
            try:
                self.tabs.tab(idx, text=t(key))
            except Exception:
                pass
        for menu, items in self.menu_specs:
            try:
                menu.delete(0, "end")
            except Exception:
                continue
            for key, cmd in items:
                if key is None:
                    menu.add_separator()
                else:
                    menu.add_command(label=t(key), command=cmd)
        self.root.title(t("app.title") + " 1.0.0")
        self.bottom.rec_btn.configure(text=t("toolbar.record"))
        self.bottom.iq_btn.configure(text=t("toolbar.iq_record"))
        self.device_label.configure(text=self.config.get("device.current", None) or t("device.none"))

    def switch_language(self, lang):
        """立即切换语言并写回配置。"""
        language_manager().set_language(lang)
        self.config.set("language", lang)
        self.config.save()
        self.apply_language()

    # ------------------------------------------------------------ 主题
    def set_theme(self, name):
        self.config.set("theme", name)
        self.config.save()
        self.colors = apply_theme(self.root, name)
        self.spectrum.apply_colors(self.colors)
        self.demod_panel.apply_colors(self.colors)
        self.map_panel.apply_colors(self.colors)

    def toggle_overlay(self):
        """频谱置顶半透明悬浮。"""
        try:
            current = bool(self.root.attributes("-topmost"))
            self.root.attributes("-topmost", not current)
            self.root.attributes("-alpha", 0.85 if not current else 1.0)
        except Exception as exc:
            self.log.debug("切换悬浮失败: %s", exc)

    # ------------------------------------------------------------ 设备
    def choose_device(self):
        devices = self.controller.scan()
        if not devices:
            messagebox.showinfo(t("device.none"), t("device.manual"))
            return None
        top = tk.Toplevel(self.root)
        top.title(t("device.select.title"))
        top.transient(self.root)
        ttk.Label(top, text=t("device.select.hint")).pack(anchor="w", padx=8, pady=4)
        listbox = tk.Listbox(top, width=52, height=10)
        listbox.pack(padx=8, pady=4)
        for info in devices:
            listbox.insert("end", info.label())
        chosen = {}

        def _ok():
            sel = listbox.curselection()
            if sel:
                chosen["info"] = devices[sel[0]]
            top.destroy()

        ttk.Button(top, text=t("btn.connect"), command=_ok, width=10).pack(pady=6)
        top.grab_set()
        self.root.wait_window(top)
        info = chosen.get("info")
        if info is None:
            return None
        self.open_device(info)
        return info

    def open_device(self, info):
        ok = self.controller.open_device(info)
        if ok:
            self.device_label.configure(text=info.label())
            self.config.set("device.current", info.label())
            self.config.save()
            lo, hi = self.controller.full_span()
            self.spectrum.set_full_span(lo, hi)
            self.bottom.write_log("%s: %s" % (t("device.select.title"), info.label()))
        else:
            self.bottom.write_log(t("error.device_open"))
        return ok

    def rescan_devices(self):
        devices = self.controller.scan()
        self.bottom.write_log("%s: %d" % (t("btn.rescan"), len(devices)))
        return devices

    def disconnect_device(self):
        self.controller.stop()
        self.bottom.write_log(t("status.stopped"))

    def start_stream(self):
        """启动采集（若尚未打开设备则先选择）。"""
        if self.controller.devices.current is None:
            if self.choose_device() is None:
                return False
        self.bottom.set_status(t("status.running"))
        return True

    def stop_stream(self):
        self.controller.stop()
        self.bottom.set_status(t("status.stopped"))

    # ------------------------------------------------------------ 频率
    def apply_frequency(self):
        try:
            freq = parse_frequency(self.freq_var.get())
        except Exception as exc:
            messagebox.showerror(t("common.error"), str(exc))
            return None
        self.controller.tune(freq)
        self.bottom.set_frequency(freq)
        return freq

    def apply_gain(self):
        value = float(self.gain_var.get())
        self.gain_text.configure(text="%.0f dB" % value)
        src = self.controller.devices.current
        if src is None:
            return
        try:
            src.set_gain(value)
        except Exception as exc:
            self.log.debug("设置增益失败: %s", exc)

    def _scan_tune(self, freq):
        self.controller.tune(freq)
        self.freq_var.set("%.4fM" % (freq / 1e6))
        self.bottom.set_frequency(freq)

    def _scan_level(self):
        return self.controller.level()

    def toggle_scan(self):
        """开始 / 停止扫描。"""
        if self._scan_after is not None:
            self.root.after_cancel(self._scan_after)
            self._scan_after = None
            self.bottom.set_status(t("status.idle"))
            return False
        try:
            start = parse_frequency(self.scan_f0.get())
            stop = parse_frequency(self.scan_f1.get())
            step = parse_frequency(self.step_var.get())
        except Exception as exc:
            messagebox.showerror(t("common.error"), str(exc))
            return False
        count = self.scan.setup(start, stop, step)
        if count == 0:
            return False
        self.scan.pause_on_signal = bool(self.scan_pause.get())
        self.scan.skip_silent = bool(self.scan_skip.get())
        self.bottom.set_status(t("scan.start"))
        self._scan_step()
        return True

    def _scan_step(self):
        freq = self.scan.next_freq()
        if freq is None:
            self._scan_after = None
            return
        self._scan_tune(freq)
        self._scan_after = self.root.after(int(max(self.scan.dwell_s, 0.1) * 1000), self._scan_step)

    # ------------------------------------------------------------ 书签
    def _bands(self):
        out = []
        for key, lo, hi, color in BANDS:
            out.append({"name": t(key), "start": lo, "stop": hi, "color": color})
        custom = self.config.get("bands", []) or []
        for item in custom:
            if isinstance(item, dict) and "start" in item and "stop" in item:
                out.append({"name": item.get("name", t("band.custom")),
                            "start": float(item["start"]), "stop": float(item["stop"]),
                            "color": item.get("color", "#888888")})
        return out

    def refresh_bookmarks(self):
        self.bookmark_list.delete(0, "end")
        for item in self.bookmarks:
            self.bookmark_list.insert("end", "%s  %.4f MHz" % (item.get("name", ""),
                                                             float(item.get("freq", 0)) / 1e6))

    def add_bookmark(self):
        freq = self.controller.spectrum.center_freq if hasattr(self.controller.spectrum, "center_freq") else 0
        try:
            freq = parse_frequency(self.freq_var.get())
        except Exception:
            pass
        self.bookmarks.append({"name": "%s %.3f" % (t("panel.bookmarks"), freq / 1e6), "freq": freq})
        self.config.set("bookmarks", self.bookmarks)
        self.config.save()
        self.refresh_bookmarks()

    def remove_bookmark(self):
        sel = self.bookmark_list.curselection()
        if not sel:
            return
        self.bookmarks.pop(sel[0])
        self.config.set("bookmarks", self.bookmarks)
        self.config.save()
        self.refresh_bookmarks()

    def goto_bookmark(self):
        sel = self.bookmark_list.curselection()
        if not sel:
            return
        freq = float(self.bookmarks[sel[0]].get("freq", 0))
        self.controller.tune(freq)
        self.freq_var.set("%.4fM" % (freq / 1e6))

    def import_bookmarks(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(filetypes=[("JSON", "*.json"), ("CSV", "*.csv")])
            if not path:
                return None
        try:
            if path.lower().endswith(".json"):
                with open(path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            else:
                import csv
                data = []
                with open(path, "r", encoding="utf-8-sig", newline="") as fh:
                    for row in csv.DictReader(fh):
                        data.append({"name": row.get("name", ""), "freq": float(row.get("freq", 0))})
            if isinstance(data, list):
                self.bookmarks.extend([d for d in data if isinstance(d, dict) and "freq" in d])
                self.config.set("bookmarks", self.bookmarks)
                self.config.save()
                self.refresh_bookmarks()
            return len(self.bookmarks)
        except Exception as exc:
            messagebox.showerror(t("error.file"), str(exc))
        return None

    def export_bookmarks(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".json",
                                                filetypes=[("JSON", "*.json")])
            if not path:
                return None
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.bookmarks, fh, ensure_ascii=False, indent=2)
        return path

    def save_config(self):
        self.config.save()
        self.bottom.write_log(t("common.save_success"))
        return True

    # ------------------------------------------------------------ 瀑布图参数
    def apply_waterfall_palette(self):
        self.waterfall.set_palette(self.palette_var.get())
        self.config.set("spectrum.waterfall_palette", self.palette_var.get())

    def apply_waterfall_speed(self):
        self.waterfall.set_speed(int(self.speed_var.get()))

    def auto_peaks(self):
        try:
            count = int(self.peak_var.get() or 3)
        except ValueError:
            count = 3
        return self.spectrum.auto_peak_markers(count)

    # ------------------------------------------------------------ 事件循环
    def _poll(self):
        """主线程定时器：把后台队列的数据搬进控件。"""
        try:
            self._drain_frames()
            self._drain_status()
            self._drain_decoders()
            self._drain_alerts()
            self._tick_scheduler()
        except Exception as exc:
            self.log.exception("界面刷新异常: %s", exc)
        self.root.after(120, self._poll)

    def _tick_scheduler(self):
        """每分钟让定时任务检查一次，避免每 120ms 重复触发。"""
        import time as _t
        stamp = _t.strftime("%Y%m%d%H%M")
        if stamp == getattr(self, "_sched_stamp", None):
            return
        self._sched_stamp = stamp
        if hasattr(self, "sched_panel"):
            self.sched_panel.tick()

    def _drain_frames(self):
        got = False
        while True:
            try:
                frame = self.frame_queue.get_nowait()
            except queue.Empty:
                break
            self._last_frame = frame
            span = (frame.freqs[0], frame.freqs[-1]) if len(frame) else None
            self.spectrum.set_frame(frame, span)
            self.waterfall.set_frame(frame, span)
            self.heatmap_panel.add_frame(frame)
            got = True
        if got:
            self.bottom.set_span(self.spectrum.current_span())

    def _drain_status(self):
        while True:
            try:
                item = self.status_queue.get_nowait()
            except queue.Empty:
                break
            kind = item.get("kind")
            if kind == "level":
                self.demod_panel.update_meter(item.get("text"))
                self.bottom.set_level(item.get("text"))
                self.controller.level()
            elif kind == "device":
                self.bottom.set_status(t("status.running"))
            elif kind == "device_error":
                self.bottom.write_log("%s %s" % (t("status.device_lost"), item.get("text")))
            else:
                self.bottom.write_log("%s %s" % (kind, item.get("text")))

    def _drain_decoders(self):
        while True:
            try:
                item = self.decoder_queue.get_nowait()
            except queue.Empty:
                break
            result = item.get("result") or {}
            self.decoder_panel.push_result(item.get("kind"), _summarize(result), item.get("freq"))

    def _drain_alerts(self):
        while True:
            try:
                item = self.alert_queue.get_nowait()
            except queue.Empty:
                break
            self.bottom.write_log("%s %.1f dBm @ %.3f MHz" % (t("alert.threshold"),
                                                            item.get("level", 0),
                                                            item.get("freq", 0) / 1e6))
            self.save_snapshot(auto=True)
            if not self.controller.audio_recording():
                self.controller.start_audio_recording()

    def _on_motion(self, event):
        if event.inaxes is not None and event.xdata is not None:
            self.zoom_label.configure(text="%s MHz" % format_hz(event.xdata * 1e6))

    def _on_wheel(self, event):
        pass

    def save_snapshot(self, auto=False):
        """把当前频谱存成 CSV + PNG，供门限告警与手动快照使用。"""
        if self._last_frame is None:
            return None
        folder = paths.data_dir("snapshots")
        paths.ensure_dir(folder)
        import time as _time
        base = _time.strftime("%Y%m%d_%H%M%S")
        csv_path = os.path.join(folder, "spectrum_%s.csv" % base)
        png_path = os.path.join(folder, "spectrum_%s.png" % base)
        try:
            self._last_frame.save_csv(csv_path)
            self.spectrum.figure.savefig(png_path, dpi=100)
        except Exception as exc:
            self.log.warning("保存快照失败: %s", exc)
            return None
        self.bottom.write_log("%s: %s" % (t("toolbar.snapshot"), png_path))
        return png_path

    # ------------------------------------------------------------ 工具项
    def select_tab(self, key):
        mapping = {"qcode": 2, "voice": 3, "map": 4, "satellite": 5, "scheduler": 6,
                   "iq": 7, "heatmap": 8, "audio": 9, "plugin": 10, "decoder": 1}
        idx = mapping.get(key)
        if idx is not None:
            self.tabs.select(idx)

    def calibrate_ppm_dialog(self):
        SettingsDialog(self.root, self.config, app=self)

    def calibrate_ppm(self, standard_freq):
        """以已知标准频率估算 PPM：读取当前中心频率偏差并换算。"""
        try:
            target = parse_frequency(standard_freq)
        except Exception:
            return None
        measured = float(self.controller.spectrum.center_freq)
        if target <= 0:
            return None
        ppm = ((measured - target) / target) * 1e6
        ppm = max(-200.0, min(200.0, ppm))
        self.controller.set_ppm(ppm)
        self.config.set("ppm.value", ppm)
        self.config.save()
        return round(ppm, 2)

    def show_shortcuts(self):
        top = tk.Toplevel(self.root)
        top.title(t("shortcut.title"))
        text = "%s: ← → 平移频谱（步进 = RBW）\n双击频谱：复位全频段\nCtrl+拖动：框选缩放\n右键频谱：标记菜单\n滚轮：以光标为中心缩放" % t("shortcut.title")
        ttk.Label(top, text=text, justify="left").pack(padx=10, pady=10)
        ttk.Button(top, text=t("btn.close"), command=top.destroy).pack(pady=6)
        return top

    def show_about(self):
        messagebox.showinfo(t("menu.help.about"),
                            "%s 1.0.0\n%s\nMIT" % (t("app.title"), t("app.homepage")))

    def open_docs(self):
        doc = os.path.join(paths.doc_dir(), "README.md")
        try:
            if os.name == "nt":
                os.startfile(doc)  # noqa
            else:
                import subprocess
                subprocess.Popen(["xdg-open", doc])
        except Exception:
            pass
        return doc

    def check_update(self):
        try:
            info = self.online.check_update()
        except Exception as exc:
            messagebox.showerror(t("error.network"), str(exc))
            return None
        if info:
            messagebox.showinfo(t("menu.help.check_update"), str(info))
        else:
            messagebox.showinfo(t("menu.help.check_update"), t("online.offline_hint"))
        return info

    def apply_config(self, cfg):
        """设置对话框保存后的热更新。"""
        self.config = cfg
        self.controller.apply_config(cfg)
        self.set_theme(cfg.get("theme", "dark"))
        self.bottom.write_log(t("common.save_success"))

    # ------------------------------------------------------------ 退出
    def on_close(self):
        try:
            self.controller.close()
        except Exception as exc:
            self.log.warning("关闭控制器异常: %s", exc)
        try:
            self.config.save()
        except Exception:
            pass
        self.root.destroy()


def _summarize(result):
    """把解码结果字典压成一行可读摘要。"""
    if isinstance(result, dict):
        parts = []
        for key in ("callsign", "source", "dest", "registration", "flight", "text",
                    "station_name", "address", "lat", "lon", "comment"):
            if key in result and result[key] not in (None, ""):
                parts.append("%s=%s" % (key, result[key]))
        return " ".join(parts) if parts else str(result)
    return str(result)
