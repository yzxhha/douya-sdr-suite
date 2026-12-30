# -*- coding: utf-8 -*-
"""卫星追踪与过境预报面板。

- 从 CelesTrak 拉取 TLE 或手动导入 TLE 文件；
- 按接收机坐标计算未来若干小时的过境列表（方位角、最大仰角、时长）；
- 到达过境起始时刻可自动调谐并自动开始 IQ 录制。
"""

import datetime as dt
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from locales.language import t
from 卫星 import tle_updater
from 卫星.satellite_tracker import SatelliteTracker
from 通用.logger import get


class SatellitePanel(ttk.Frame):
    """卫星面板。"""

    def __init__(self, master, controller=None, online=None, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.online = online
        self.store = tle_updater.TLEStore()
        self.tracker = SatelliteTracker(39.9042, 116.4074)
        self.log = get("satellite")
        self._build()
        self.reload_local()

    def _build(self):
        ttk.Label(self, text=t("sat.title"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        bar = ttk.Frame(self, style="TPanel.TFrame")
        bar.pack(fill="x", padx=6)
        ttk.Label(bar, text=t("sat.group"), style="Panel.TLabel").pack(side="left")
        self.group_var = tk.StringVar(value="stations")
        ttk.Combobox(bar, textvariable=self.group_var, values=tle_updater.GROUPS,
                     width=12, state="readonly").pack(side="left", padx=3)
        ttk.Button(bar, text=t("sat.tle_update"), command=self.update_tle, width=9).pack(side="left")
        ttk.Button(bar, text=t("sat.import_tle"), command=self.import_tle, width=9).pack(side="left", padx=3)
        ttk.Button(bar, text=t("btn.reset"), command=self.reload_local, width=6).pack(side="right")

        mid = ttk.Frame(self, style="TPanel.TFrame")
        mid.pack(fill="both", expand=True, padx=6, pady=3)
        self.tree = ttk.Treeview(mid, columns=("name", "aos", "los", "maxel", "dur"),
                                 show="headings", height=7)
        for col, key, width in (("name", "sat.title", 130), ("aos", "sat.aos", 60),
                                ("los", "sat.los", 60), ("maxel", "sat.maxel", 55),
                                ("dur", "sat.duration", 55)):
            self.tree.heading(col, text=t(key))
            self.tree.column(col, width=width, anchor="w")
        scroll = ttk.Scrollbar(mid, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")

        opts = ttk.Frame(self, style="TPanel.TFrame")
        opts.pack(fill="x", padx=6)
        self.auto_tune = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text=t("sat.auto_tune"), variable=self.auto_tune).pack(side="left")
        self.auto_record = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts, text=t("sat.auto_record"), variable=self.auto_record).pack(side="left", padx=6)
        ttk.Label(opts, text=t("sat.maxel"), style="Panel.TLabel").pack(side="left", padx=(10, 2))
        self.min_el = tk.StringVar(value="10")
        ttk.Spinbox(opts, from_=0, to=90, textvariable=self.min_el, width=4).pack(side="left")
        ttk.Button(opts, text=t("btn.apply"), command=self.predict, width=7).pack(side="left", padx=6)

        self.status = ttk.Label(self, text="", style="Panel.TLabel", wraplength=400)
        self.status.pack(anchor="w", padx=6, pady=3)

    # ------------------------------------------------------------ TLE
    def reload_local(self):
        """读取本地缓存的 TLE 并立即刷新预报。"""
        try:
            data = self.store.load_local()
        except Exception as exc:
            self.log.debug("读取本地 TLE 失败: %s", exc)
            data = {}
        if not data:
            self.status.configure(text=t("sat.no_pass"))
            return
        first = sorted(data.keys())[0]
        self.tracker.set_tle(data[first])
        self.predict()

    def update_tle(self):
        """联网更新 TLE；离线时给出明确提示。"""
        if self.online is None:
            messagebox.showinfo(t("common.warning"), t("online.offline_hint"))
            return None
        try:
            text = self.online.tle_fetch(self.group_var.get())
            count = self.store.parse_text(text or "")
            self.status.configure(text=t("sat.tle_update") + ": %d" % count)
            if count:
                self.reload_local()
            return count
        except Exception as exc:
            self.log.warning("更新 TLE 失败: %s", exc)
            messagebox.showerror(t("error.network"), str(exc))
        return None

    def import_tle(self, path=None):
        if path is None:
            path = filedialog.askopenfilename(filetypes=[("TLE", "*.tle *.txt"), ("All", "*.*")])
            if not path:
                return None
        try:
            data = self.store.import_file(path)
        except Exception as exc:
            messagebox.showerror(t("error.file"), str(exc))
            return None
        self.status.configure(text="%s: %d" % (os.path.basename(path), len(data)))
        self.reload_local()
        return data

    # ------------------------------------------------------------ 预报
    def predict(self, when=None, hours=24):
        """计算过境列表并填充表格。"""
        for item in self.tree.get_children():
            self.tree.delete(item)
        try:
            min_el = float(self.min_el.get() or 10)
        except ValueError:
            min_el = 10.0
        if self.controller is not None:
            try:
                lat, lon = self.controller.receiver_position()
                self.tracker.set_observer(lat, lon)
            except Exception:
                pass
        try:
            passes = self.tracker.predict_passes(when or dt.datetime.utcnow(), hours=hours,
                                                 min_elevation=min_el)
        except Exception as exc:
            self.log.error("过境预报失败: %s", exc)
            self.status.configure(text=str(exc))
            return []
        for p in passes[:40]:
            self.tree.insert("", "end", values=(p.get("name", ""),
                                                p["aos"].strftime("%H:%M:%S"),
                                                p["los"].strftime("%H:%M:%S"),
                                                "%.1f°" % p["max_el"],
                                                "%.0f s" % p["duration_s"]))
        self.status.configure(text="%d %s" % (len(passes), t("sat.pass")))
        self._passes = passes
        return passes

    def next_pass(self):
        if not getattr(self, "_passes", None):
            self.predict()
        return self._passes[0] if getattr(self, "_passes", None) else None

    def schedule_auto(self):
        """到达过境起始时刻后自动调谐 / 录制（由主窗口定时器轮询调用）。"""
        nxt = self.next_pass()
        if nxt is None or self.controller is None:
            return False
        now = dt.datetime.utcnow()
        if now < nxt["aos"] - dt.timedelta(seconds=30):
            return False
        if self.auto_tune.get():
            freq = self.tracker.auto_tune_frequency(nxt)
            if freq:
                self.controller.tune(freq)
        if self.auto_record.get():
            self.controller.start_iq_recording()
        return True
