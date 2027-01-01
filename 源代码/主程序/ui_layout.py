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
from sdr驱动 import device_scanner as device_catalog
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


class _ScrollHost(ttk.Frame):
    """面板滚动容器。

    右侧栏只有 400 多像素宽，而部分面板（解码器、卫星、热力图）内容本身就宽，
    直接塞进固定宽度里必然右侧被裁掉。这里统一套一层可滚动画布：
    内容超出就自动出现滚动条，不超出时滚动条自动隐藏，任何面板都不会被遮挡。
    """

    def __init__(self, master, **kw):
        ttk.Frame.__init__(self, master, **kw)
        try:
            bg = ttk.Style().lookup("TPanel.TFrame", "background") or "#1e1f22"
        except Exception:
            bg = "#1e1f22"
        self._canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self._vs = ttk.Scrollbar(self, orient="vertical", command=self._canvas.yview)
        self._hs = ttk.Scrollbar(self, orient="horizontal", command=self._canvas.xview)
        self._canvas.configure(yscrollcommand=self._vs.set, xscrollcommand=self._hs.set)
        self._canvas.grid(row=0, column=0, sticky="nsew")
        self._vs.grid(row=0, column=1, sticky="ns")
        self._hs.grid(row=1, column=0, sticky="ew")
        self._vs.grid_remove()
        self._hs.grid_remove()
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._win = None
        self._canvas.bind("<Configure>", self._update_bars)
        self._bind_wheel(self._canvas)

    def attach(self, widget):
        """把面板挂进画布（面板的父控件必须是画布本身，Tk 不支持跨父级挂载）。"""
        self._win = self._canvas.create_window((0, 0), window=widget, anchor="nw")
        widget.bind("<Configure>", self._on_inner, "+")
        self._bind_wheel(widget)
        self.after(60, self._update_bars)

    def _bind_wheel(self, widget):
        widget.bind("<MouseWheel>", self._on_wheel, "+")
        for child in widget.winfo_children():
            try:
                self._bind_wheel(child)
            except Exception:
                pass

    def _on_wheel(self, event):
        delta = -1 if getattr(event, "delta", 0) > 0 else 1
        if getattr(event, "state", 0) & 0x0001:  # Shift 按下时横向滚动
            self._canvas.xview_scroll(delta, "units")
        else:
            self._canvas.yview_scroll(delta, "units")
        return "break"

    def _on_inner(self, _event=None):
        self._canvas.configure(scrollregion=self._canvas.bbox("all"))

    def _update_bars(self, _event=None):
        """按内容与可视区大小决定滚动条显隐，内容装得下时保持干净无滚动条。"""
        try:
            bbox = self._canvas.bbox("all")
            if not bbox:
                return
            vw, vh = self._canvas.winfo_width(), self._canvas.winfo_height()
            need_v = (bbox[3] - bbox[1]) > vh + 2
            need_h = (bbox[2] - bbox[0]) > vw + 2
            if need_v:
                self._vs.grid()
            else:
                self._vs.grid_remove()
                self._canvas.yview_moveto(0)
            if need_h:
                self._hs.grid()
            else:
                self._hs.grid_remove()
                self._canvas.xview_moveto(0)
            self._canvas.configure(scrollregion=self._canvas.bbox("all"))
        except Exception:
            pass


class PanelStack(ttk.Frame):
    """叠层页面容器：只显示当前页，用下拉框/箭头切换。

    为什么不用 ttk.Notebook：11 个标签在 430px 宽的侧栏里必然被压成一条缝，
    后面几个标签根本点不到。这里只用 grid 叠放 + tkraise，接口保持
    add / select / index / tabs / tab / bind 的子集，替换成本极低。
    每个页面外面再套一层 _ScrollHost，宽/高超出侧栏时可滚动，不会被裁切。
    """

    def __init__(self, master, **kw):
        ttk.Frame.__init__(self, master, **kw)
        self._frames = []
        self._labels = []
        self._current = 0
        self._callbacks = []
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

    def page(self, text, builder):
        """新建一个可滚动的功能页：builder(父控件) 返回面板实例。"""
        host = _ScrollHost(self, style="TPanel.TFrame")
        host.grid(row=0, column=0, sticky="nsew")
        panel = builder(host._canvas)
        host.attach(panel)
        self._frames.append(host)
        self._labels.append(text)
        # grid 会把新控件压到最上层，这里始终把当前页顶回来，避免看到空白页
        self._frames[self._current].tkraise()
        return panel

    def select(self, index=None):
        if index is None:
            return self._current
        try:
            index = int(index)
        except (TypeError, ValueError):
            return self._current
        if 0 <= index < len(self._frames):
            self._frames[index].tkraise()
            if index != self._current:
                self._current = index
                for cb in list(self._callbacks):
                    try:
                        cb(None)
                    except Exception:
                        pass
            return self._current

    def index(self, _widget=None):
        return self._current

    def tabs(self):
        return list(self._frames)

    def tab(self, index, text=None):
        try:
            index = int(index)
        except (TypeError, ValueError):
            return ""
        if text is None:
            return self._labels[index] if 0 <= index < len(self._labels) else ""
        if 0 <= index < len(self._labels):
            self._labels[index] = text
        return ""

    def bind(self, sequence, func):
        if sequence == "<<NotebookTabChanged>>":
            self._callbacks.append(func)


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
        self.root.title(t("app.title") + " 1.0.2")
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
        # 底部状态栏先占位：窗口再矮也不会被上方的 body 挤掉
        self.bottom = BottomBar(self.root, self.controller)
        self.bottom.pack(fill="x", side="bottom")
        self.bottom.on_snapshot = self.save_snapshot
        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True)
        self._build_left(body)
        self._build_center(body)
        self._build_right(body)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._fit_window()

    def _fit_window(self):
        """初始窗口取"内容需要的尺寸"和"屏幕可用尺寸"的折中，保证整窗都在屏幕内。

        Tk 报告的屏幕尺寸已经是当前 DPI 下的逻辑像素，和 geometry 单位一致，
        因此这里只做上下限约束，不再二次缩放。
        """
        try:
            self.root.update_idletasks()
            req_w = int(self.root.winfo_reqwidth())
            req_h = int(self.root.winfo_reqheight())
            sw = int(self.root.winfo_screenwidth())
            sh = int(self.root.winfo_screenheight())
        except Exception:
            req_w, req_h, sw, sh = 1280, 760, 1440, 900
        # 尽量用满屏幕（三栏都能看全），但不超过内容需求的上限，且必须留出边距
        width = int(max(req_w, sw * 0.86))
        height = int(max(req_h, sh * 0.84))
        width = max(1040, min(sw - 16, width))
        height = max(680, min(sh - 64, height))
        x = max(0, (sw - width) // 2)
        y = max(0, int((sh - height) / 3))
        try:
            self.root.geometry("%dx%d+%d+%d" % (width, height, x, y))
            self.root.minsize(1024, 660)
        except Exception as exc:
            self.log.debug("设置窗口尺寸失败: %s", exc)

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
        bar.pack(fill="x", padx=8, pady=(6, 3))
        self.toolbar = bar
        # 主控按钮统一加高加宽：22px 行高的窄按钮在小屏上很难点中
        self.start_btn = self._reg(ttk.Button(bar, text=t("toolbar.start"), command=self.start_stream,
                                              width=8, padding=(14, 7), style="Accent.TButton"),
                                   "toolbar.start")
        self.start_btn.pack(side="left")
        self.stop_btn = self._reg(ttk.Button(bar, text=t("toolbar.stop"), command=self.stop_stream,
                                             width=8, padding=(14, 7)),
                                  "toolbar.stop")
        self.stop_btn.pack(side="left", padx=4)
        self.scan_btn = self._reg(ttk.Button(bar, text=t("toolbar.scan"), command=self.toggle_scan,
                                             width=8, padding=(14, 7)),
                                   "toolbar.scan")
        self.scan_btn.pack(side="left", padx=(4, 8))
        # 设备按钮常驻工具栏，不用先进菜单找设备
        self.device_btn = self._reg(ttk.Button(bar, text=t("btn.device"), command=self.choose_device,
                                               width=10, padding=(12, 7)),
                                     "btn.device")
        self.device_btn.pack(side="left", padx=(0, 10))
        # 频率输入
        self.freq_var = tk.StringVar(value="100.000M")
        ttk.Label(bar, text=t("label.freq"), style="Dim.TLabel").pack(side="left", padx=(4, 2))
        entry = ttk.Entry(bar, textvariable=self.freq_var, width=13)
        entry.pack(side="left", ipady=4)
        entry.bind("<Return>", lambda e: self.apply_frequency())
        ttk.Button(bar, text=t("btn.tune"), command=self.apply_frequency,
                   width=6, padding=(10, 7)).pack(side="left", padx=4)
        # 步进
        ttk.Label(bar, text=t("panel.step"), style="Dim.TLabel").pack(side="left", padx=(8, 2))
        self.step_var = tk.StringVar(value="25k")
        ttk.Combobox(bar, textvariable=self.step_var, values=STEPS, width=6).pack(side="left")
        self.zoom_label = ttk.Label(bar, text="", style="Dim.TLabel")
        self.zoom_label.pack(side="right")

    # ------------------------------------------------------------ 左栏
    def _build_left(self, parent):
        """左侧控制栏：可竖向滚动，窗口再矮也不会被窗口边缘切掉。"""
        shell = ttk.Frame(parent, width=252, style="TPanel.TFrame")
        shell.pack(side="left", fill="y", padx=(8, 4), pady=4)
        shell.pack_propagate(False)
        self.left_shell = shell
        canvas = tk.Canvas(shell, bg=self.colors["panel"], highlightthickness=0, bd=0, width=234)
        scroll = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        left = ttk.Frame(canvas, style="TPanel.TFrame")
        window = canvas.create_window((0, 0), window=left, anchor="nw", width=234)
        self.left_canvas = canvas

        def _sync(_=None):
            canvas.configure(scrollregion=canvas.bbox("all"))
            canvas.itemconfigure(window, width=max(200, canvas.winfo_width() - 2))

        left.bind("<Configure>", _sync)
        canvas.bind("<Configure>", _sync)
        self._wheel_target = canvas

        self._reg(ttk.Label(left, text=t("panel.device"), style="Title.TLabel"), "panel.device").pack(anchor="w", padx=6, pady=(6, 2))
        self.device_label = ttk.Label(left, text=t("device.none"), style="Panel.TLabel", wraplength=212)
        self.device_label.pack(anchor="w", padx=6)
        # 让用户先知道"能接什么"，再决定点哪个按钮
        self.coverage_label = ttk.Label(
            left, text=t("device.coverage") % device_catalog.supported_summary()["total"],
            style="Panel.TLabel", wraplength=212)
        self.coverage_label.pack(anchor="w", padx=6)
        self.rescan_btn = self._reg(ttk.Button(left, text=t("btn.rescan"), command=self.rescan_devices,
                                               width=10, padding=(10, 5)),
                                    "btn.rescan")
        self.rescan_btn.pack(anchor="w", padx=6, pady=4)

        self._reg(ttk.Label(left, text=t("panel.gain"), style="Title.TLabel"), "panel.gain").pack(anchor="w", padx=6, pady=(6, 2))
        self.gain_var = tk.DoubleVar(value=20.0)
        self.gain_scale = ttk.Scale(left, from_=0, to=49, variable=self.gain_var,
                                    orient="horizontal", command=lambda v: self.apply_gain())
        self.gain_scale.pack(fill="x", padx=6)
        self.gain_text = ttk.Label(left, text="20 dB", style="Panel.TLabel")
        self.gain_text.pack(anchor="w", padx=6)

        self._reg(ttk.Label(left, text=t("panel.bookmarks"), style="Title.TLabel"), "panel.bookmarks").pack(anchor="w", padx=6, pady=(6, 2))
        self.bookmark_list = tk.Listbox(left, height=6, bg=self.colors["entry_bg"], fg=self.colors["fg"],
                                        selectbackground=self.colors["select_bg"], activestyle="none",
                                        highlightthickness=0, bd=0)
        self.bookmark_list.pack(fill="x", padx=6)
        self.bookmark_list.bind("<Double-1>", lambda e: self.goto_bookmark())
        bm_bar = ttk.Frame(left, style="TPanel.TFrame")
        bm_bar.pack(fill="x", padx=6, pady=3)
        ttk.Button(bm_bar, text=t("btn.add"), command=self.add_bookmark, width=5,
                   padding=(8, 5)).pack(side="left")
        ttk.Button(bm_bar, text=t("btn.delete"), command=self.remove_bookmark, width=5,
                   padding=(8, 5)).pack(side="left", padx=3)

        self._reg(ttk.Label(left, text=t("panel.scan"), style="Title.TLabel"), "panel.scan").pack(anchor="w", padx=6, pady=(6, 2))
        scan_cfg = ttk.Frame(left, style="TPanel.TFrame")
        scan_cfg.pack(fill="x", padx=6)
        self.scan_f0 = tk.StringVar(value="144.000M")
        self.scan_f1 = tk.StringVar(value="146.000M")
        ttk.Label(scan_cfg, text=t("label.start_freq"), style="Panel.TLabel").pack(anchor="w")
        ttk.Entry(scan_cfg, textvariable=self.scan_f0, width=12).pack(anchor="w", pady=(0, 3))
        ttk.Label(scan_cfg, text=t("label.stop_freq"), style="Panel.TLabel").pack(anchor="w")
        ttk.Entry(scan_cfg, textvariable=self.scan_f1, width=12).pack(anchor="w")
        self.scan_pause = tk.BooleanVar(value=True)
        ttk.Checkbutton(left, text=t("scan.mode_pause"), variable=self.scan_pause,
                        style="Panel.TCheckbutton").pack(anchor="w", padx=6, pady=2)
        self.scan_skip = tk.BooleanVar(value=False)
        ttk.Checkbutton(left, text=t("scan.skip_silent"), variable=self.scan_skip,
                        style="Panel.TCheckbutton").pack(anchor="w", padx=6)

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
        self.auto_peak_btn = self._reg(ttk.Button(left, text=t("btn.auto_peak_marker"), command=self.auto_peaks,
                                                  width=16, padding=(10, 5)),
                                       "btn.auto_peak_marker")
        self.auto_peak_btn.pack(anchor="w", padx=6, pady=(4, 10))
        self._bind_wheel(left)

    def _bind_wheel(self, widget):
        """给左栏所有子控件挂滚轮：鼠标停在哪都能滚动左栏。"""
        widget.bind("<MouseWheel>", self._on_left_wheel)
        widget.bind("<Button-4>", lambda e: self._scroll_left(-1))
        widget.bind("<Button-5>", lambda e: self._scroll_left(1))
        for child in widget.winfo_children():
            try:
                self._bind_wheel(child)
            except Exception:
                pass

    def _on_left_wheel(self, event):
        self._scroll_left(-1 if getattr(event, "delta", 0) > 0 else 1)

    def _scroll_left(self, direction):
        try:
            self.left_canvas.yview_scroll(direction, "units")
        except Exception:
            pass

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
        """右侧功能区：顶部加"面板选择"下拉，11 个功能页一个都不会被挤出可视区。"""
        right = ttk.Frame(parent, width=430, style="TPanel.TFrame")
        right.pack(side="right", fill="y", padx=(4, 8), pady=4)
        right.pack_propagate(False)
        self.right_shell = right
        head = ttk.Frame(right, style="TPanel.TFrame")
        head.pack(fill="x", padx=6, pady=(6, 4))
        self._reg(ttk.Label(head, text=t("label.panel_select"), style="Panel.TLabel"), "label.panel_select").pack(side="left")
        self.next_panel_btn = ttk.Button(head, text="▶", width=3, command=lambda: self._step_panel(1),
                                         padding=(2, 3))
        self.next_panel_btn.pack(side="right")
        self.prev_panel_btn = ttk.Button(head, text="◀", width=3, command=lambda: self._step_panel(-1),
                                         padding=(2, 3))
        self.prev_panel_btn.pack(side="right", padx=(0, 2))
        self.panel_selector = ttk.Combobox(head, state="readonly", width=10)
        self.panel_selector.pack(side="left", padx=6, fill="x", expand=True)
        self.panel_selector.bind("<<ComboboxSelected>>", self._on_panel_selected)
        self.tabs = PanelStack(right, style="TPanel.TFrame")
        self.tabs.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.demod_panel = self.tabs.page(t("panel.demod"), lambda p: DemodPanel(p, self.controller))
        self.decoder_panel = self.tabs.page(t("panel.decoder"), lambda p: DecoderPanel(p, self.controller))
        self.qcode_panel = self.tabs.page(t("panel.qcode"), lambda p: QCodePanel(p))
        self.voice_panel = self.tabs.page(t("panel.voice"), lambda p: VoicePanel(p, self.controller))
        self.map_panel = self.tabs.page(t("panel.map"), lambda p: MapPanel(p, self.controller, self.config))
        self.sat_panel = self.tabs.page(t("sat.title"), lambda p: SatellitePanel(p, self.controller, self.online))
        self.sched_panel = self.tabs.page(t("sched.title"), lambda p: SchedulerPanel(p, self.controller))
        self.iq_panel = self.tabs.page(t("iq.title"), lambda p: IQPlayerPanel(p, self.controller))
        self.heatmap_panel = self.tabs.page(t("heatmap.title"), lambda p: HeatmapPanel(p, self.controller))
        self.audio_panel = self.tabs.page(t("panel.audio"), lambda p: AudioEnhancePanel(p, self.controller))
        self.plugin_panel = self.tabs.page(t("plugin.title"), lambda p: PluginPanel(p, self.controller, self.online))
        self.tab_keys = ["panel.demod", "panel.decoder", "panel.qcode", "panel.voice",
                         "panel.map", "sat.title", "sched.title", "iq.title",
                         "heatmap.title", "panel.audio", "plugin.title"]
        self.tabs.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        # 全部页面建完后明确把第一页顶到最上层，避免有页面用 grid/place 抢到上面
        self.tabs.select(0)
        self._refresh_panel_selector()

    def _refresh_panel_selector(self):
        """用当前语言刷新下拉项，保证"选面板"和标签页文案一致。"""
        try:
            self.panel_selector.configure(values=[t(k) for k in self.tab_keys])
            index = self.tabs.index(self.tabs.select()) if self.tabs.select() else 0
            self.panel_selector.current(int(index))
        except Exception:
            pass

    def _on_panel_selected(self, _event=None):
        index = self.panel_selector.current()
        if index >= 0:
            self.tabs.select(index)

    def _step_panel(self, delta):
        """左右箭头切换功能页，键盘/鼠标都好按。"""
        try:
            total = len(self.tabs.tabs())
            index = int(self.tabs.index(self.tabs.select()))
        except Exception:
            return
        self.tabs.select((index + delta) % max(total, 1))

    def _on_tab_changed(self, _event=None):
        try:
            self.panel_selector.current(int(self.tabs.index(self.tabs.select())))
        except Exception:
            pass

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
        self.root.title(t("app.title") + " 1.0.2")
        self.bottom.rec_btn.configure(text=t("toolbar.record"))
        self.bottom.iq_btn.configure(text=t("toolbar.iq_record"))
        self.device_label.configure(text=self.config.get("device.current", None) or t("device.none"))
        try:
            self.coverage_label.configure(
                text=t("device.coverage") % device_catalog.supported_summary()["total"])
        except Exception:
            pass
        if getattr(self.spectrum, "_hint", None) is not None:
            self.spectrum.show_idle()
        self._refresh_panel_selector()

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
        """设备管理器：列出所有识别到的硬件/网络设备，并支持手动接网络无线电。"""
        devices = []
        try:
            devices = self.controller.scan() or []
        except Exception as exc:
            self.log.warning("扫描设备失败: %s", exc)
        top = tk.Toplevel(self.root)
        top.title(t("device.select.title"))
        top.transient(self.root)
        top.geometry("720x430")
        top.minsize(620, 360)
        summary = device_catalog.supported_summary()
        ttk.Label(top, text="%s  （%s %d / %s %d）" % (
            t("device.select.hint"), t("device.detected"), len(devices),
            t("device.supported"), summary["total"]),
            wraplength=680).pack(anchor="w", padx=10, pady=(8, 4))
        columns = ("model", "driver", "iface", "band")
        tree = ttk.Treeview(top, columns=columns, show="headings", height=11)
        for col, title, width in (("model", t("device.model"), 320),
                                  ("driver", t("device.driver"), 110),
                                  ("iface", t("device.interface"), 90),
                                  ("band", t("device.band"), 170)):
            tree.heading(col, text=title)
            tree.column(col, width=width, anchor="w", stretch=(col == "model"))
        for info in devices:
            tree.insert("", "end", values=(info.label(), info.driver or "-",
                                           "TCP" if info.interface == "network" else
                                           ("模拟" if info.mock else "USB"),
                                           info.band_text()))
        tree.pack(fill="both", expand=True, padx=10, pady=4)
        if devices:
            tree.selection_set(tree.get_children()[0])
        chosen = {}

        def _connect():
            sel = tree.selection()
            if not sel:
                return
            index = tree.index(sel[0])
            chosen["info"] = devices[index]
            top.destroy()

        def _refresh():
            top.destroy()
            self.choose_device()

        def _network():
            info = self._network_device_dialog(top)
            if info is not None:
                chosen["info"] = info
                top.destroy()

        def _mock():
            chosen["info"] = device_catalog.mock_device()
            top.destroy()

        tree.bind("<Double-1>", lambda e: _connect())
        tree.bind("<Return>", lambda e: _connect())
        buttons = ttk.Frame(top)
        buttons.pack(fill="x", padx=10, pady=(0, 10))
        ttk.Button(buttons, text=t("btn.connect"), command=_connect,
                   padding=(16, 7), style="Accent.TButton").pack(side="left")
        ttk.Button(buttons, text=t("btn.rescan"), command=_refresh,
                   padding=(12, 7)).pack(side="left", padx=6)
        ttk.Button(buttons, text=t("btn.network"), command=_network,
                   padding=(12, 7)).pack(side="left")
        ttk.Button(buttons, text=t("btn.mock"), command=_mock,
                   padding=(12, 7)).pack(side="left", padx=6)
        ttk.Button(buttons, text=t("btn.cancel"), command=top.destroy,
                   padding=(12, 7)).pack(side="right")
        top.grab_set()
        self.root.wait_window(top)
        info = chosen.get("info")
        if info is None:
            return None
        self.open_device(info)
        return info

    def _network_device_dialog(self, parent):
        """手动添加一台 rtl_tcp 网络设备：把任意远端无线电接进本软件。"""
        top = tk.Toplevel(parent)
        top.title(t("device.network.title"))
        top.transient(parent)
        top.resizable(False, False)
        last_host = self.config.get("device.network_host", "127.0.0.1") or "127.0.0.1"
        last_port = str(self.config.get("device.network_port", 1234) or 1234)
        host_var = tk.StringVar(value=last_host)
        port_var = tk.StringVar(value=last_port)
        ttk.Label(top, text=t("device.network.hint"), wraplength=380).pack(anchor="w", padx=12, pady=(10, 6))
        form = ttk.Frame(top)
        form.pack(fill="x", padx=12)
        ttk.Label(form, text=t("device.network.host")).grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(form, textvariable=host_var, width=24).grid(row=0, column=1, sticky="w", padx=6, ipady=3)
        ttk.Label(form, text=t("device.network.port")).grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(form, textvariable=port_var, width=10).grid(row=1, column=1, sticky="w", padx=6, ipady=3)
        result = {}

        def _ok():
            host = (host_var.get() or "").strip()
            if not host:
                messagebox.showwarning(t("common.error"), t("device.network.host_required"), parent=top)
                return
            try:
                port = int(port_var.get())
            except ValueError:
                messagebox.showwarning(t("common.error"), t("device.network.port_invalid"), parent=top)
                return
            result["info"] = device_catalog.network_device(host, port)
            self.config.update({"device.network_host": host, "device.network_port": port})
            self.config.save()
            top.destroy()

        bar = ttk.Frame(top)
        bar.pack(fill="x", padx=12, pady=10)
        ttk.Button(bar, text=t("btn.connect"), command=_ok, padding=(16, 7),
                   style="Accent.TButton").pack(side="left")
        ttk.Button(bar, text=t("btn.cancel"), command=top.destroy, padding=(12, 7)).pack(side="right")
        top.grab_set()
        top.wait_window(top)
        return result.get("info")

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
