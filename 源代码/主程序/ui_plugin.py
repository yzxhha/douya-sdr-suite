# -*- coding: utf-8 -*-
"""插件管理面板。

- 列出插件目录中的全部插件（名称、版本、作者、是否启用）；
- 支持启用 / 停用 / 重新加载 / 安装（从插件市场或本地目录）；
- 加载失败时显示具体错误，而不是整体崩溃。
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from locales.language import t
from 插件 import plugin_loader
from 插件.plugin_manager import PluginManager
from 通用 import paths


class PluginPanel(ttk.Frame):
    """插件面板。"""

    def __init__(self, master, controller=None, online=None, **kw):
        ttk.Frame.__init__(self, master, style="TPanel.TFrame", **kw)
        self.controller = controller
        self.manager = PluginManager(online=online)
        self._build()
        self.refresh()

    def _build(self):
        ttk.Label(self, text=t("plugin.title"), style="Title.TLabel").pack(anchor="w", padx=6, pady=(4, 2))
        bar = ttk.Frame(self, style="TPanel.TFrame")
        bar.pack(fill="x", padx=6)
        ttk.Button(bar, text=t("plugin.reload"), command=self.reload, width=8).pack(side="left")
        ttk.Button(bar, text=t("plugin.market"), command=self.open_market, width=8).pack(side="left", padx=3)
        ttk.Button(bar, text=t("plugin.install"), command=self.install_local, width=8).pack(side="left")
        ttk.Button(bar, text=t("btn.browse"), command=self.open_folder, width=8).pack(side="right")

        self.tree = ttk.Treeview(self, columns=("name", "version", "author", "enabled", "status"),
                                 show="headings", height=9)
        for col, key, width in (("name", "label.name", 110), ("version", "plugin.version", 60),
                                ("author", "plugin.author", 80), ("enabled", "plugin.enabled", 55),
                                ("status", "label.status", 160)):
            self.tree.heading(col, text=t(key))
            self.tree.column(col, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=6, pady=3)
        ttk.Button(self, text=t("plugin.enabled"), command=self.toggle_enabled,
                   width=10).pack(anchor="w", padx=6)
        self.status = ttk.Label(self, text="", style="Panel.TLabel", wraplength=420)
        self.status.pack(anchor="w", padx=6, pady=3)

    def refresh(self):
        """重新枚举插件目录。"""
        for item in self.tree.get_children():
            self.tree.delete(item)
        items = self.manager.list_plugins()
        names = [it["dir"] for it in items]
        for it in items:
            status = it.get("error") or (t("plugin.loaded") if it.get("loaded") else "-")
            self.tree.insert("", "end", iid=it["dir"],
                             values=(it.get("name") or it["dir"],
                                     it.get("version") or "-",
                                     it.get("author") or "-",
                                     t("common.yes") if it.get("enabled") else t("common.no"),
                                     status))
        self.status.configure(text=(t("plugin.none") if not names else "%s: %d" % (t("plugin.loaded"), len(names))))
        return names

    def reload(self):
        """重新加载全部已启用插件。"""
        try:
            loaded = self.manager.load_all(only_enabled=True)
        except Exception as exc:
            messagebox.showerror(t("plugin.error"), str(exc))
            return []
        self.refresh()
        self.status.configure(text="%s: %d" % (t("plugin.loaded"), len(loaded)))
        if self.controller is not None:
            self.controller.reload_plugins()
        return loaded

    def toggle_enabled(self):
        sel = self.tree.selection()
        if not sel:
            return False
        name = sel[0]
        new_state = not self.manager.is_enabled(name)
        self.manager.set_enabled(name, new_state)
        if new_state:
            try:
                self.manager.load(name)
            except plugin_loader.PluginError as exc:
                messagebox.showerror(t("plugin.error"), str(exc))
        else:
            self.manager.unload(name)
        self.refresh()
        return True

    def install_local(self, path=None):
        """从本地插件目录安装（复制到插件目录并加载）。"""
        if path is None:
            path = filedialog.askdirectory(initialdir=paths.data_dir())
            if not path:
                return None
        try:
            manifest = plugin_loader.read_manifest(path)
        except plugin_loader.PluginError as exc:
            messagebox.showerror(t("plugin.invalid_manifest"), str(exc))
            return None
        try:
            result = self.manager.install_from_manifest(manifest)
        except Exception as exc:
            messagebox.showerror(t("plugin.error"), str(exc))
            return None
        self.refresh()
        return result

    def open_market(self):
        """从插件市场仓库拉取列表；离线时提示。"""
        try:
            items = self.manager.market()
        except Exception as exc:
            messagebox.showerror(t("error.network"), str(exc))
            return []
        self.status.configure(text="%s: %d" % (t("plugin.market"), len(items)))
        return items

    def open_folder(self):
        """打开插件目录，方便用户手工放置插件。"""
        folder = getattr(self.manager, "plugin_dir", None) or paths.data_dir("plugins")
        paths.ensure_dir(folder)
        try:
            if os.name == "nt":
                os.startfile(folder)  # noqa: 仅 Windows 有效
            else:
                import subprocess
                subprocess.Popen(["xdg-open", folder])
        except Exception:
            pass
        return folder
