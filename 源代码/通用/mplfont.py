# -*- coding: utf-8 -*-
"""matplotlib 中文字体配置。

打包与精简运行环境下 matplotlib 默认字体不含汉字，图内中文会显示成方框。
本模块在首次导入时挑选系统可用的中文字体写入 rcParams，Windows/Linux 都适用。
"""

_FONT_CANDIDATES = ("Microsoft YaHei", "微软雅黑", "SimHei", "黑体",
                    "Noto Sans CJK SC", "Source Han Sans SC", "WenQuanYi Zen Hei",
                    "PingFang SC", "DejaVu Sans")

_configured = False


def configure():
    """把可用中文字体设为 matplotlib 默认字体，返回是否配置成功。"""
    global _configured
    if _configured:
        return True
    try:
        import matplotlib
        from matplotlib import font_manager
    except ImportError:
        return False
    available = {item.name for item in font_manager.fontManager.ttflist}
    picked = [name for name in _FONT_CANDIDATES if name in available]
    if not picked:
        picked = ["DejaVu Sans"]
    matplotlib.rcParams["font.sans-serif"] = picked + ["DejaVu Sans"]
    matplotlib.rcParams["font.family"] = "sans-serif"
    matplotlib.rcParams["axes.unicode_minus"] = False
    _configured = True
    return True
