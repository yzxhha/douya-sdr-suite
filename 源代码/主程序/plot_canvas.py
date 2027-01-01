# -*- coding: utf-8 -*-
"""matplotlib 画布嵌入适配层。

正常环境使用 FigureCanvasTkAgg 把图形嵌入 tkinter；
当当前 Python 的 Tk 与 matplotlib 扩展不兼容时（部分精简发行版），
自动退化为一个显示提示文字的占位画布，保证界面仍能启动而不是直接崩溃。
"""

import tkinter as tk

from locales.language import t

_TKAGG_ERROR = None
try:
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg as _FigureCanvasTkAgg
except Exception as exc:  # pragma: no cover - 取决于运行环境
    _FigureCanvasTkAgg = None
    _TKAGG_ERROR = str(exc)


def tkagg_available():
    """当前环境是否可以使用 tkagg 后端。"""
    return _FigureCanvasTkAgg is not None


def tkagg_error():
    """返回 tkagg 不可用的原因。"""
    return _TKAGG_ERROR


class _TkAggCanvas:
    """FigureCanvasTkAgg 的轻包装，接口与占位画布保持一致。"""

    def __init__(self, figure, master):
        self.figure = figure
        self._canvas = _FigureCanvasTkAgg(figure, master=master)

    def get_tk_widget(self):
        return self._canvas.get_tk_widget()

    def set_background(self, color):
        """把 Tk 画布底色也刷成主题色：图形重绘前一瞬露出的底不再是白板。"""
        try:
            self._canvas.get_tk_widget().configure(background=color)
        except Exception:
            pass

    def draw_idle(self):
        try:
            self._canvas.draw_idle()
        except Exception:
            pass

    def draw(self):
        try:
            self._canvas.draw()
        except Exception:
            pass

    def mpl_connect(self, name, func):
        try:
            return self._canvas.mpl_connect(name, func)
        except Exception:
            return 0

    def savefig(self, path, **kw):
        return self.figure.savefig(path, **kw)


class _PlaceholderCanvas:
    """占位画布：tkagg 不可用时显示提示，不影响其它功能。"""

    def __init__(self, figure, master):
        self.figure = figure
        self._widget = tk.Canvas(master, bg="#232428", highlightthickness=0, height=160)
        self._widget.create_text(12, 12, anchor="nw", fill="#9aa0a6",
                                 text=t("error.graphic_unavailable"),
                                 font=("TkDefaultFont", 9))

    def get_tk_widget(self):
        return self._widget

    def set_background(self, color):
        try:
            self._widget.configure(bg=color)
        except Exception:
            pass

    def draw_idle(self):
        return None

    def draw(self):
        return None

    def mpl_connect(self, name, func):
        return 0

    def savefig(self, path, **kw):
        return self.figure.savefig(path, **kw)


def embed_canvas(figure, master):
    """把 Figure 嵌入到给定父控件，返回统一接口的画布对象。"""
    if _FigureCanvasTkAgg is not None:
        return _TkAggCanvas(figure, master)
    return _PlaceholderCanvas(figure, master)
