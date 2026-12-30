# -*- coding: utf-8 -*-
"""日志：同时输出到控制台与滚动文件，供解码面板与日志输出区使用。"""
import logging
import logging.handlers
import os
import threading

from 通用 import paths

_LOCK = threading.Lock()
_CONFIGURED = False


def setup(level=logging.INFO, filename="douya_sdr.log"):
    """初始化根日志；重复调用无副作用。返回日志文件绝对路径。"""
    global _CONFIGURED
    with _LOCK:
        logfile = os.path.join(paths.log_dir(), filename)
        root = logging.getLogger("douya")
        if _CONFIGURED:
            return logfile
        root.setLevel(level)
        fmt = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
        try:
            fh = logging.handlers.RotatingFileHandler(
                logfile, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
            fh.setFormatter(fmt)
            root.addHandler(fh)
        except OSError:
            pass
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
        root.propagate = False
        _CONFIGURED = True
        return logfile


def get(name="douya"):
    """获取子日志器，自动补齐前缀。"""
    if not name.startswith("douya"):
        name = "douya." + name
    return logging.getLogger(name)
