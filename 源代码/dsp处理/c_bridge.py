# -*- coding: utf-8 -*-
"""C 核心库的 ctypes 桥接层。

说明：
- 优先加载 c核心 目录下的 libdspcore.so / dsp_core.dll；
- 加载失败时 available() 返回 False，上层自动回落到 numpy 实现；
- 所有函数均显式声明 argtypes/restype，避免 ctypes 默认把浮点参数当成 int 报错。
"""

import ctypes
import os
import sys

import numpy as np

from 通用 import paths

_WINDOW_IDS = {
    "rect": 0,
    "hann": 1,
    "hanning": 1,
    "hamming": 2,
    "blackman": 3,
    "blackman-harris": 4,
    "kaiser": 5,
    "flat": 0,
}

_lib = None
_load_error = None


def _candidate_paths():
    """列出所有可能的核心库路径，按平台返回不同后缀。"""
    names = ["libdspcore.so", "dsp_core.dll", "libdspcore.dylib"]
    result = []
    core_dir = os.path.join(paths.source_dir(), "c核心")
    for root in (core_dir, paths.resource_dir()):
        for name in names:
            result.append(os.path.join(root, name))
    return result


def _load():
    """惰性加载核心库，返回 (lib, error)。"""
    global _lib, _load_error
    if _lib is not None:
        return _lib, None
    if _load_error is not None:
        return None, _load_error
    for path in _candidate_paths():
        if not os.path.isfile(path):
            continue
        try:
            lib = ctypes.CDLL(path)
        except OSError as exc:  # 架构不匹配或依赖缺失
            _load_error = "加载失败: %s (%s)" % (path, exc)
            continue
        try:
            lib.douya_version.restype = ctypes.c_char_p
            lib.douya_version.argtypes = []
            dp = ctypes.POINTER(ctypes.c_double)
            lib.douya_spectrum_db.argtypes = [dp, dp, dp, ctypes.c_int, ctypes.c_int, ctypes.c_double]
            lib.douya_spectrum_db.restype = None
            lib.douya_quadrature_demod.argtypes = [dp, dp, dp, ctypes.c_int]
            lib.douya_quadrature_demod.restype = None
            lib.douya_envelope.argtypes = [dp, dp, dp, ctypes.c_int]
            lib.douya_envelope.restype = None
            lib.douya_mag_db.argtypes = [dp, dp, dp, ctypes.c_int]
            lib.douya_mag_db.restype = None
            _lib = lib
            return _lib, None
        except AttributeError as exc:
            _load_error = "符号缺失: %s" % exc
            continue
    if _load_error is None:
        _load_error = "未找到已编译的核心库，可用 make 生成"
    return None, _load_error


def available():
    """核心库是否可用。"""
    lib, _ = _load()
    return lib is not None


def load_error():
    """返回核心库不可用的原因（可用时返回 None）。"""
    lib, err = _load()
    return None if lib is not None else err


def version():
    """读取核心库自报版本号。"""
    lib, _ = _load()
    if lib is None:
        return None
    try:
        return lib.douya_version().decode("utf-8")
    except Exception:
        return None


def _ptr(arr):
    return arr.ctypes.data_as(ctypes.POINTER(ctypes.c_double))


def spectrum_db(i_data, q_data, window="hann", ref_db=0.0):
    """调用 C 实现计算单边频谱 dB，长度等于输入点数。"""
    lib, err = _load()
    if lib is None:
        raise RuntimeError(err)
    i_data = np.ascontiguousarray(np.asarray(i_data, dtype=np.float64).ravel())
    q_data = np.ascontiguousarray(np.asarray(q_data, dtype=np.float64).ravel())
    if i_data.size != q_data.size:
        raise ValueError("I/Q 长度必须一致")
    n = int(i_data.size)
    out = np.zeros(n, dtype=np.float64)
    wid = _WINDOW_IDS.get(str(window).lower(), 1)
    lib.douya_spectrum_db(_ptr(i_data), _ptr(q_data), _ptr(out), n, wid, float(ref_db))
    return out


def quadrature_demod(i_data, q_data):
    """调用 C 实现正交解调，返回瞬时频率序列。"""
    lib, err = _load()
    if lib is None:
        raise RuntimeError(err)
    i_data = np.ascontiguousarray(np.asarray(i_data, dtype=np.float64).ravel())
    q_data = np.ascontiguousarray(np.asarray(q_data, dtype=np.float64).ravel())
    n = int(i_data.size)
    out = np.zeros(n, dtype=np.float64)
    lib.douya_quadrature_demod(_ptr(i_data), _ptr(q_data), _ptr(out), n)
    return out


def envelope(i_data, q_data):
    """调用 C 实现包络检波（AM）。"""
    lib, err = _load()
    if lib is None:
        raise RuntimeError(err)
    i_data = np.ascontiguousarray(np.asarray(i_data, dtype=np.float64).ravel())
    q_data = np.ascontiguousarray(np.asarray(q_data, dtype=np.float64).ravel())
    n = int(i_data.size)
    out = np.zeros(n, dtype=np.float64)
    lib.douya_envelope(_ptr(i_data), _ptr(q_data), _ptr(out), n)
    return out


def summary():
    """返回一帧诊断信息，供设置页与日志使用。"""
    lib, err = _load()
    return {
        "available": lib is not None,
        "version": version(),
        "error": err,
        "python": sys.version.split()[0],
        "platform": sys.platform,
    }
