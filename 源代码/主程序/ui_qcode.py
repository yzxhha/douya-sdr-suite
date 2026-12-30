# -*- coding: utf-8 -*-
"""Q 简语查询面板。

- 输入 Q 简语（如 QTH）显示中文含义与英文原文；
- 输入中文描述推荐对应 Q 简语；
- 按分类浏览、收藏常用条目；
- 导出 HTML / PDF 速查表。
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from locales.language import t
from q语言 import qcode_db, qcode_matcher


class QCodePanel(ttk.Frame):
    """Q 简语面板。"""

    def __init__(self, master, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.favorites = set()
        self._results = []
        self._build()
        self.refresh()

    def _build(self):
        ttk.Label(self, text=t("panel.qcode"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        top = ttk.Frame(self, style="TPanel.TFrame")
        top.pack(fill="x", padx=6)
        ttk.Label(top, text=t("label.search"), style="Panel.TLabel").pack(side="left")
        self.query_var = tk.StringVar()
        entry = ttk.Entry(top, textvariable=self.query_var, width=18)
        entry.pack(side="left", padx=4)
        entry.bind("<Return>", lambda e: self.do_search())
        ttk.Button(top, text=t("btn.search"), command=self.do_search, width=7).pack(side="left")
        ttk.Button(top, text=t("btn.favorite"), command=self.toggle_favorite, width=7).pack(side="left", padx=3)
        self.category_var = tk.StringVar(value="ALL")
        cat_box = ttk.Combobox(top, textvariable=self.category_var,
                               values=("ALL",) + tuple(qcode_db.CATEGORIES.keys()),
                               width=9, state="readonly")
        cat_box.pack(side="left", padx=3)
        cat_box.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        middle = ttk.Frame(self, style="TPanel.TFrame")
        middle.pack(fill="both", expand=True, padx=6, pady=4)
        self.listbox = tk.Listbox(middle, height=12, exportselection=False,
                                  bg="#1b1c20", fg="#e6e6e6", selectbackground="#3a6ea5",
                                  activestyle="none", font=("Consolas", 9))
        scroll = ttk.Scrollbar(middle, orient="vertical", command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.listbox.bind("<<ListboxSelect>>", lambda e: self._show_selected())

        self.detail = tk.Text(self, height=6, wrap="word", bg="#232428", fg="#e6e6e6",
                             relief="flat", font=("Microsoft YaHei UI", 9))
        self.detail.pack(fill="x", padx=6)
        self.detail.configure(state="disabled")
        bottom = ttk.Frame(self, style="TPanel.TFrame")
        bottom.pack(fill="x", padx=6, pady=4)
        ttk.Button(bottom, text=t("btn.export_html"), command=self.export_html, width=11).pack(side="left")
        ttk.Button(bottom, text=t("btn.export_pdf"), command=self.export_pdf, width=11).pack(side="left", padx=3)
        self.count_label = ttk.Label(bottom, text=t("qcode.total") % qcode_db.total(), style="Panel.TLabel")
        self.count_label.pack(side="right")

    # ------------------------------------------------------------ 查询
    def refresh(self):
        """按分类重新填充列表。"""
        cat = self.category_var.get()
        if cat in ("", "ALL", None):
            self._results = list(qcode_db.QCODES)
        else:
            self._results = qcode_db.by_category(cat)
        self._fill_list()

    def _fill_list(self):
        self.listbox.delete(0, "end")
        for item in self._results:
            star = "★ " if item["code"] in self.favorites else "  "
            self.listbox.insert("end", "%s%s  %s" % (star, item["code"], item["zh"]))

    def do_search(self):
        """同时支持正向（Q 简语）与反向（中文描述）查询。"""
        text = (self.query_var.get() or "").strip()
        if not text:
            self.refresh()
            return
        upper = text.upper()
        exact = qcode_db.get(upper)
        if exact:
            self._results = [exact]
        else:
            found = qcode_db.search(text)
            if not found:
                found = [x for x in qcode_matcher.recommend(text)]
            self._results = found or []
        self._fill_list()
        if self._results:
            self.listbox.selection_set(0)
            self._show_selected()
        self.count_label.configure(text=t("qcode.total") % len(self._results))

    def _show_selected(self):
        idx = self.listbox.curselection()
        if not idx or idx[0] >= len(self._results):
            return
        item = self._results[idx[0]]
        text = "%s\n%s\n%s\n%s" % (item["code"], t("qcode.meaning_zh") + ": " + item["zh"],
                                   t("qcode.meaning_en") + ": " + item["en"],
                                   t("qcode.category") + ": " + qcode_db.CATEGORIES.get(item["cat"], ""))
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    def toggle_favorite(self):
        idx = self.listbox.curselection()
        if not idx or idx[0] >= len(self._results):
            return
        code = self._results[idx[0]]["code"]
        if code in self.favorites:
            self.favorites.discard(code)
        else:
            self.favorites.add(code)
        self._fill_list()
        self.listbox.selection_set(idx[0])

    def explain_text(self, text):
        """对一段守听文本做 Q 简语解释，返回可读字符串。"""
        return qcode_matcher.explain_text(text)

    # ------------------------------------------------------------ 导出
    def export_html(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".html",
                                                filetypes=[("HTML", "*.html")])
            if not path:
                return None
        try:
            return qcode_db.export_html(path)
        except Exception as exc:
            messagebox.showerror(t("common.error"), str(exc))
        return None

    def export_pdf(self, path=None):
        if path is None:
            path = filedialog.asksaveasfilename(defaultextension=".pdf",
                                                filetypes=[("PDF", "*.pdf")])
            if not path:
                return None
        try:
            return qcode_db.export_pdf(path)
        except Exception as exc:
            messagebox.showerror(t("common.error"), str(exc))
        return None
