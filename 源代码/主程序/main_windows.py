# -*- coding: utf-8 -*-
"""Windows 桌面版入口。

启动顺序：
1. 初始化日志与配置；
2. 首次运行弹出语言选择（选择后写入配置，之后不再弹）；
3. 构建主窗口并进入事件循环。
"""

import os
import sys
import tkinter as tk
from tkinter import ttk, messagebox

# 让"源代码"目录下的中文包名可直接导入（打包后同样适用）
_HERE = os.path.dirname(os.path.abspath(__file__))
_SOURCE = os.path.dirname(_HERE)
if _SOURCE not in sys.path:
    sys.path.insert(0, _SOURCE)

from locales.language import manager as language_manager, t, LOCALES  # noqa: E402
from 主程序.ui_layout import MainWindow  # noqa: E402
from 通用 import paths
from 通用 import mplfont  # noqa: E402
from 通用.config_store import ConfigStore  # noqa: E402
from 通用.logger import setup as setup_logger, get  # noqa: E402


def choose_language_if_first_run(config):
    """首次运行时强制选择语言，返回是否弹出过。"""
    if bool(config.get("first_run", True)):
        return _language_dialog(config)
    return False


def _language_dialog(config):
    """语言选择对话框（模态）。"""
    root = tk.Tk()
    root.title(t("lang.select.title"))
    root.resizable(False, False)
    root.geometry("420x180")
    ttk.Label(root, text=t("lang.select.title"), font=("Microsoft YaHei UI", 12, "bold")).pack(pady=(14, 4))
    ttk.Label(root, text=t("lang.select.hint"), wraplength=380).pack(pady=2)
    result = {"lang": None}
    frame = ttk.Frame(root)
    frame.pack(pady=12)

    def _pick(lang):
        result["lang"] = lang
        root.destroy()

    ttk.Button(frame, text=t("lang.zh"), command=lambda: _pick("zh_CN"), width=14).pack(side="left", padx=8)
    ttk.Button(frame, text=t("lang.en"), command=lambda: _pick("en_US"), width=14).pack(side="left", padx=8)
    root.protocol("WM_DELETE_WINDOW", lambda: _pick(config.get("language", "zh_CN")))
    root.mainloop()
    lang = result["lang"] or "zh_CN"
    config.update({"language": lang, "first_run": False})
    config.save()
    language_manager().set_language(lang)
    return True


def main(argv=None):
    """程序入口。"""
    argv = list(argv if argv is not None else sys.argv[1:])
    paths.ensure_dir(paths.data_dir())
    setup_logger()
    log = get("main")
    # 图内中文依赖系统中文字体，启动时统一配置一次
    mplfont.configure()
    config = ConfigStore()
    config.load()

    lang = os.environ.get("DOUYA_SDR_LANG") or config.get("language", "zh_CN")
    if lang not in LOCALES:
        lang = "zh_CN"
    language_manager().set_language(lang)

    # 打包时通过参数强制语言（zh_CN / en_US 两个安装包）
    forced = None
    if "--lang=zh_CN" in argv:
        forced = "zh_CN"
    elif "--lang=en_US" in argv:
        forced = "en_US"
    if forced:
        # 命令行已明确指定语言：直接生效并跳过首次运行的语言选择对话框
        config.update({"language": forced, "first_run": False})
        config.save()
        language_manager().set_language(forced, notify=False)

    try:
        choose_language_if_first_run(config)
        window = MainWindow(config)
        window.refresh_bookmarks()
        window.root.mainloop()
    except Exception as exc:  # 兜底：任何启动异常都要让用户看到原因
        log.exception("启动失败: %s", exc)
        try:
            messagebox.showerror(t("common.error"), "%s\n\n%s" % (t("error.generic"), exc))
        except Exception:
            pass
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
