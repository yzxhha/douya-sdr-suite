# -*- coding: utf-8 -*-
"""解码结果面板。

统一汇总 RDS / POCSAG / ADS-B / ACARS / APRS / DMR / P25 / D-STAR / 气象传真 / DCF77
的解码结果，支持按类型筛选、关键字搜索、导出 CSV。
解码线程只负责调用 push_result()，控件更新由主线程完成。
"""

import csv
import os
import time
import tkinter as tk
from tkinter import ttk, filedialog

from locales.language import t

DECODER_KINDS = ("RDS", "POCSAG", "ADSB", "ACARS", "APRS", "DMR", "P25", "DSTAR", "FAX", "DCF77")
MAX_ROWS = 5000


class DecoderPanel(ttk.Frame):
    """解码结果面板。"""

    def __init__(self, master, controller, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.rows = []
        self.enabled = {kind: tk.BooleanVar(value=(kind in ("RDS", "POCSAG", "ADSB", "ACARS", "APRS")))
                        for kind in DECODER_KINDS}
        self._build()

    def _build(self):
        ttk.Label(self, text=t("panel.decoder"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        enable_frame = ttk.Frame(self, style="TPanel.TFrame")
        enable_frame.pack(fill="x", padx=6)
        for kind in DECODER_KINDS:
            ttk.Checkbutton(enable_frame, text=kind, variable=self.enabled[kind],
                            command=lambda k=kind: self._toggle(k)).pack(side="left", padx=1)
        bar = ttk.Frame(self, style="TPanel.TFrame")
        bar.pack(fill="x", padx=6, pady=2)
        ttk.Label(bar, text=t("label.filter"), style="Panel.TLabel").pack(side="left")
        self.filter_var = tk.StringVar(value="ALL")
        box = ttk.Combobox(bar, textvariable=self.filter_var, values=("ALL",) + DECODER_KINDS,
                           width=8, state="readonly")
        box.pack(side="left", padx=2)
        box.bind("<<ComboboxSelected>>", lambda e: self.refresh())
        ttk.Label(bar, text=t("label.search"), style="Panel.TLabel").pack(side="left", padx=(6, 0))
        self.search_var = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.search_var, width=12)
        entry.pack(side="left", padx=2)
        entry.bind("<Return>", lambda e: self.refresh())
        ttk.Button(bar, text=t("btn.export_csv"), command=self.export_csv, width=9).pack(side="right")
        ttk.Button(bar, text=t("btn.clear"), command=self.clear, width=6).pack(side="right", padx=2)
        columns = ("time", "kind", "freq", "summary")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=10)
        for col, key, width in (("time", "label.time", 70), ("kind", "label.type", 60),
                                ("freq", "label.frequency_mhz", 80), ("summary", "label.content", 320)):
            self.tree.heading(col, text=t(key))
            self.tree.column(col, width=width, anchor="w")
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True, padx=(6, 0), pady=2)
        scroll.pack(side="right", fill="y", padx=(0, 6), pady=2)
        self.status = ttk.Label(self, text=t("status.decoder_idle"), style="Panel.TLabel")
        self.status.pack(anchor="w", padx=6, pady=2)

    def _toggle(self, kind):
        if self.controller is not None:
            self.controller.set_decoder_enabled(kind, bool(self.enabled[kind].get()))

    def is_enabled(self, kind):
        return bool(self.enabled.get(kind, tk.BooleanVar(value=False)).get())

    # ------------------------------------------------------------ 数据入口
    def push_result(self, kind, summary, freq=None, timestamp=None):
        """追加一条解码结果，供控制器在后台线程调用（内部转主线程）。"""
        row = {
            "time": time.strftime("%H:%M:%S", time.localtime(timestamp or time.time())),
            "kind": kind,
            "freq": "" if freq is None else ("%.3f" % (float(freq) / 1e6)),
            "summary": str(summary),
        }
        self.rows.append(row)
        if len(self.rows) > MAX_ROWS:
            self.rows = self.rows[-MAX_ROWS:]
        self.after(0, lambda r=row: self._insert(r))

    def _insert(self, row):
        if not self._passes_filter(row):
            return
        self.tree.insert("", 0, values=(row["time"], row["kind"], row["freq"], row["summary"]))
        children = self.tree.get_children()
        if len(children) > 200:
            self.tree.delete(children[-1])

    def _passes_filter(self, row):
        kind_filter = self.filter_var.get()
        if kind_filter not in (None, "", "ALL") and row["kind"] != kind_filter:
            return False
        text = (self.search_var.get() or "").strip().lower()
        if text and text not in row["summary"].lower():
            return False
        return True

    def refresh(self):
        """按当前筛选条件重建列表。"""
        for item in self.tree.get_children():
            self.tree.delete(item)
        count = 0
        for row in reversed(self.rows):
            if self._passes_filter(row):
                self.tree.insert("", 0, values=(row["time"], row["kind"], row["freq"], row["summary"]))
                count += 1
                if count >= 200:
                    break
        self.status.configure(text=t("status.decoder_count") % len(self.rows))

    def clear(self):
        self.rows = []
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.status.configure(text=t("status.decoder_idle"))

    def export_csv(self, path=None):
        """导出全部解码记录为 CSV，返回写入路径。"""
        if not self.rows:
            return None
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".csv",
                                                filetypes=[("CSV", "*.csv")])
            if not path:
                return None
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow([t("label.time"), t("label.type"), t("label.frequency_mhz"), t("label.content")])
            for row in self.rows:
                writer.writerow([row["time"], row["kind"], row["freq"], row["summary"]])
        return path

    def summary_text(self):
        """给测试与状态栏用的简短统计。"""
        kinds = {}
        for row in self.rows:
            kinds[row["kind"]] = kinds.get(row["kind"], 0) + 1
        return kinds
