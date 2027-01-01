# -*- coding: utf-8 -*-
"""主题与外观管理。

提供暗色 / 亮色两套配色，以及把配色应用到 ttk 控件的样式函数。
所有颜色集中在此，方便后续统一调整，也便于插件读取当前主题。
"""

import tkinter as tk
from tkinter import ttk

from locales.language import t

THEMES = ("dark", "light")

PALETTES = {
    "dark": {
        "bg": "#1e1f22",
        "panel": "#2b2d31",
        "panel_alt": "#232428",
        "fg": "#e6e6e6",
        "fg_dim": "#9aa0a6",
        "accent": "#4da3ff",
        "good": "#2ecc71",
        "warn": "#f1c40f",
        "bad": "#e74c3c",
        "grid": "#3a3d42",
        "spectrum": "#4da3ff",
        "spectrum_fill": "#1b3a57",
        "waterfall_cmap": "viridis",
        "entry_bg": "#1b1c20",
        "select_bg": "#3a6ea5",
    },
    "light": {
        "bg": "#f4f5f7",
        "panel": "#ffffff",
        "panel_alt": "#e9ebef",
        "fg": "#1f2328",
        "fg_dim": "#61676e",
        "accent": "#1a73e8",
        "good": "#1e8e3e",
        "warn": "#c58b00",
        "bad": "#c5221f",
        "grid": "#cdd3da",
        "spectrum": "#1a73e8",
        "spectrum_fill": "#cfe2fb",
        "waterfall_cmap": "plasma",
        "entry_bg": "#ffffff",
        "select_bg": "#b9d3f2",
    },
}


def palette(name):
    """按名称取配色字典，非法名称回落到暗色。"""
    return PALETTES.get(str(name).lower(), PALETTES["dark"])


def apply_theme(root, name):
    """把主题应用到 ttk 样式与 tk 默认颜色，返回配色字典。

    只做样式设置，不创建任何控件，可以在窗口构建前后任意时刻调用。
    """
    colors = palette(name)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    root.configure(bg=colors["bg"])
    style.configure(".", background=colors["bg"], foreground=colors["fg"],
                    fieldbackground=colors["entry_bg"], bordercolor=colors["grid"],
                    font=("Microsoft YaHei UI", 9) if _has_yahei(root) else ("TkDefaultFont", 9))
    style.configure("TFrame", background=colors["bg"])
    style.configure("TPanel.TFrame", background=colors["panel"])
    style.configure("TLabel", background=colors["bg"], foreground=colors["fg"])
    style.configure("Panel.TLabel", background=colors["panel"], foreground=colors["fg"])
    style.configure("Dim.TLabel", background=colors["bg"], foreground=colors["fg_dim"])
    style.configure("Title.TLabel", background=colors["panel"], foreground=colors["accent"],
                    font=("Microsoft YaHei UI", 10, "bold") if _has_yahei(root) else ("TkDefaultFont", 10, "bold"))
    style.configure("TButton", background=colors["panel_alt"], foreground=colors["fg"])
    style.map("TButton",
              background=[("active", colors["select_bg"])],
              foreground=[("disabled", colors["fg_dim"])])
    # 主操作按钮（启动 / 连接）：高对比底色，肉眼一眼能找到，点击区域也更大
    style.configure("Accent.TButton", background=colors["accent"], foreground="#10151c",
                    padding=(14, 7))
    style.map("Accent.TButton",
              background=[("active", colors["select_bg"]), ("pressed", colors["panel_alt"])],
              foreground=[("active", "#ffffff"), ("pressed", colors["fg"])])
    # 左栏面板底色统一，避免控件白底在深色面板上戳出一块"补丁"
    style.configure("Panel.TCheckbutton", background=colors["panel"], foreground=colors["fg"])
    style.map("Panel.TCheckbutton", background=[("active", colors["panel"])])
    style.configure("TSpinbox", fieldbackground=colors["entry_bg"], foreground=colors["fg"])
    style.configure("TNotebook", background=colors["bg"], borderwidth=0)
    style.configure("TNotebook.Tab", background=colors["panel_alt"], foreground=colors["fg"],
                    padding=(8, 4))
    style.map("TNotebook.Tab", background=[("selected", colors["panel"])])
    style.map("TCombobox",
              fieldbackground=[("readonly", colors["entry_bg"])],
              foreground=[("readonly", colors["fg"])],
              selectbackground=[("readonly", colors["entry_bg"])],
              selectforeground=[("readonly", colors["fg"])])
    style.configure("TEntry", fieldbackground=colors["entry_bg"], foreground=colors["fg"])
    style.configure("TCombobox", fieldbackground=colors["entry_bg"], foreground=colors["fg"])
    style.configure("TScale", background=colors["bg"])
    style.configure("TCheckbutton", background=colors["bg"], foreground=colors["fg"])
    style.configure("Treeview", background=colors["panel"], fieldbackground=colors["panel"],
                    foreground=colors["fg"], rowheight=20)
    style.configure("Treeview.Heading", background=colors["panel_alt"], foreground=colors["fg"])
    style.configure("Status.TLabel", background=colors["panel_alt"], foreground=colors["fg"])
    return colors


def _has_yahei(root):
    """检测系统是否装有微软雅黑，避免在非 Windows 平台报错。"""
    try:
        families = set(root.tk.call("font", "families"))
    except Exception:
        return False
    return "Microsoft YaHei UI" in families or "Microsoft YaHei" in families


def theme_names():
    """返回 (内部名, 显示名) 列表，显示名走多语言。"""
    return [("dark", t("theme.dark")), ("light", t("theme.light"))]
