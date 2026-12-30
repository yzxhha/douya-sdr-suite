# -*- coding: utf-8 -*-
"""国际化（i18n）核心：四级语言切换机制的语言层实现。

- 语言文件只有简体中文（zh_CN）与英文（en_US）两套。
- 运行时切换立即生效：所有通过 t() 取词并注册了刷新回调的控件会被通知重绘。
- 键缺失时返回键名本身，并在日志中记录，绝不抛出异常。
"""
import json
import os
import threading

from 通用 import logger

LOCALES = ("zh_CN", "en_US")
DEFAULT_LANG = "zh_CN"
_LOCALE_DIR = os.path.dirname(os.path.abspath(__file__))
_log = logger.get("i18n")


class LanguageManager:
    """语言管理器，单实例全程序共享。"""

    def __init__(self, locale_dir=None):
        self._dir = locale_dir or _LOCALE_DIR
        self._lock = threading.RLock()
        self._lang = DEFAULT_LANG
        self._dict = {}
        self._fallback = {}
        self._listeners = []
        self._missing = set()
        self._load(DEFAULT_LANG)
        self._fallback = dict(self._dict)

    # ---------- 内部 ----------
    def _path(self, lang):
        return os.path.join(self._dir, "%s.json" % lang)

    def _load(self, lang):
        path = self._path(lang)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("语言文件格式错误")
            self._dict = {str(k): str(v) for k, v in data.items()}
            return True
        except (OSError, ValueError) as exc:
            _log.error("加载语言文件失败 %s: %s", path, exc)
            self._dict = {}
            return False

    def _notify(self):
        for cb in list(self._listeners):
            try:
                cb(self._lang)
            except Exception as exc:  # 回调异常不能影响切换流程
                _log.warning("语言刷新回调异常: %s", exc)

    # ---------- 对外 ----------
    @property
    def language(self):
        with self._lock:
            return self._lang

    def available(self):
        return list(LOCALES)

    def set_language(self, lang, notify=True):
        """切换语言；未知语言返回 False 且不改变现状。"""
        if lang not in LOCALES:
            return False
        with self._lock:
            if lang == self._lang and self._dict:
                return True
            if not self._load(lang):
                return False
            self._lang = lang
        if notify:
            self._notify()
        return True

    def t(self, key, **kwargs):
        """取词；支持 {name} 形式的格式化占位。"""
        if not isinstance(key, str):
            return ""
        with self._lock:
            text = self._dict.get(key)
            if text is None:
                text = self._fallback.get(key, key)
                if key not in self._missing:
                    self._missing.add(key)
                    _log.debug("缺少翻译键: %s", key)
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, IndexError, ValueError):
                return text
        return text

    def register_listener(self, callback):
        """注册语言切换回调，返回注销函数。"""
        if not callable(callback):
            raise TypeError("回调必须是可调用对象")
        with self._lock:
            self._listeners.append(callback)

        def _off():
            with self._lock:
                if callback in self._listeners:
                    self._listeners.remove(callback)
        return _off

    def keys(self):
        with self._lock:
            return set(self._dict.keys())

    def missing_keys(self):
        return sorted(self._missing)


_MANAGER = LanguageManager()


def t(key, **kwargs):
    return _MANAGER.t(key, **kwargs)


def set_language(lang, notify=True):
    return _MANAGER.set_language(lang, notify=notify)


def current_language():
    return _MANAGER.language


def manager():
    return _MANAGER


def locale_keys(lang):
    """读取指定语言文件的键集合，供完整性测试使用。"""
    if lang not in LOCALES:
        return set()
    try:
        with open(os.path.join(_LOCALE_DIR, "%s.json" % lang), "r", encoding="utf-8") as f:
            data = json.load(f)
        return set(data.keys()) if isinstance(data, dict) else set()
    except (OSError, ValueError):
        return set()
