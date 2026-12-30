# -*- coding: utf-8 -*-
"""统一定位各类路径，兼容 Windows 反斜杠与安卓沙箱路径。

所有模块都必须通过本文件获取路径，禁止硬编码分隔符。
"""
import os
import sys
import tempfile

APP_DIR_NAME = "DouyaSDRSuite"


def project_root():
    """返回项目根目录（即包含 源代码/ 文档/ 测试/ 资源 的那一层）。"""
    here = os.path.abspath(os.path.dirname(__file__))
    # 本文件位于 源代码/通用/ 下，向上两级即项目根
    return os.path.dirname(os.path.dirname(here))


def source_dir():
    return os.path.join(project_root(), "源代码")


def resource_dir():
    return os.path.join(project_root(), "资源")


def doc_dir():
    return os.path.join(project_root(), "文档")


def app_data_dir():
    """用户级数据目录：Windows 用 %APPDATA%，其他系统用 ~/.douya_sdr_suite。"""
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(base, APP_DIR_NAME)


def ensure_dir(path):
    """确保目录存在并返回该路径；path 为空时抛 ValueError。"""
    if not path:
        raise ValueError("目录路径不能为空")
    os.makedirs(path, exist_ok=True)
    return path


def data_dir(*parts):
    """在用户数据目录下取子目录（自动创建）。"""
    return ensure_dir(os.path.join(app_data_dir(), *[str(p) for p in parts]))


def log_dir():
    return data_dir("logs")


def config_path(filename="config.json"):
    return os.path.join(data_dir("config"), filename)


def temp_path(prefix="douya_", suffix=".tmp"):
    fd, p = tempfile.mkstemp(prefix=prefix, suffix=suffix)
    os.close(fd)
    return p


def safe_join(base, *parts):
    """拼接路径并阻止 ../ 越界，越界时抛 ValueError。"""
    if not base:
        raise ValueError("基准路径不能为空")
    result = os.path.abspath(os.path.join(base, *[str(p) for p in parts]))
    base_abs = os.path.abspath(base)
    if not (result == base_abs or result.startswith(base_abs + os.sep)):
        raise ValueError("路径越界：%s" % result)
    return result


def exists(path):
    try:
        return bool(path) and os.path.exists(path)
    except (OSError, TypeError):
        return False
