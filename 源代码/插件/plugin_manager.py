# -*- coding: utf-8 -*-
"""插件管理器：扫描插件目录、加载/卸载、启停状态与市场拉取入口。"""
import os
import threading

from 通用 import logger, paths
from 插件 import plugin_loader

_log = logger.get("plugin")


class PluginManager:
    """插件目录：<用户数据目录>/plugins，每个插件一个子目录含 plugin.json。"""

    def __init__(self, plugin_dir=None, config=None, online=None):
        self.plugin_dir = plugin_dir or paths.data_dir("plugins")
        self._config = config
        self._online = online
        self._lock = threading.RLock()
        self.plugins = {}      # 目录名 -> 加载结果
        self.errors = {}       # 目录名 -> 错误信息

    def discover(self):
        """返回插件目录下的候选子目录名列表。"""
        if not os.path.isdir(self.plugin_dir):
            return []
        return sorted(d for d in os.listdir(self.plugin_dir)
                      if os.path.isdir(os.path.join(self.plugin_dir, d)))

    def load_all(self, only_enabled=False):
        """加载全部插件，返回成功数量；失败信息记录在 errors 中。"""
        success = 0
        for name in self.discover():
            if only_enabled and not self.is_enabled(name):
                continue
            try:
                self.load(name)
                success += 1
            except plugin_loader.PluginError as exc:
                self.errors[name] = str(exc)
                _log.warning("插件 %s 加载失败: %s", name, exc)
        return success

    def load(self, name):
        """加载单个插件，非法插件抛 PluginError 并记录原因。"""
        path = os.path.join(self.plugin_dir, name)
        if not os.path.isdir(path):
            raise plugin_loader.PluginError("entry_missing", "插件目录不存在: %s" % path, path)
        result = plugin_loader.load_plugin(path, plugin_loader.PluginContext(name, self._config))
        with self._lock:
            self.plugins[name] = result
            self.errors.pop(name, None)
        _log.info("已加载插件: %s %s", name, result["manifest"].get("version"))
        return result

    def unload(self, name):
        with self._lock:
            return self.plugins.pop(name, None) is not None

    def unload_all(self):
        with self._lock:
            self.plugins.clear()

    def is_enabled(self, name):
        if not self._config:
            return True
        disabled = self._config.get("plugins.disabled", []) or []
        return name not in disabled

    def set_enabled(self, name, enabled):
        if not self._config:
            return False
        disabled = list(self._config.get("plugins.disabled", []) or [])
        if enabled and name in disabled:
            disabled.remove(name)
        elif not enabled and name not in disabled:
            disabled.append(name)
        self._config.set("plugins.disabled", disabled)
        return True

    def list_plugins(self):
        """返回界面展示用的插件列表。"""
        out = []
        for name in self.discover():
            data = self.plugins.get(name)
            manifest = data["manifest"] if data else {}
            out.append({
                "dir": name,
                "name": manifest.get("name", name),
                "version": manifest.get("version", ""),
                "author": manifest.get("author", ""),
                "loaded": data is not None,
                "enabled": self.is_enabled(name),
                "error": self.errors.get(name, ""),
            })
        return out

    def decoders(self):
        """汇总所有插件注册的解码器。"""
        out = {}
        for data in self.plugins.values():
            ctx = data.get("context")
            if ctx is not None:
                out.update(getattr(ctx, "decoders", {}) or {})
        return out

    def market(self):
        """从 GitHub 拉取社区插件列表；离线或失败返回空列表。"""
        if self._online is None:
            return []
        try:
            return self._online.plugin_market() or []
        except Exception as exc:
            _log.warning("插件市场拉取失败: %s", exc)
            return []

    def install_from_manifest(self, manifest):
        """按清单信息创建一个最小可加载插件（用于市场安装占位）。

        真实安装应由用户下载压缩包后解压到插件目录，本函数只做目录与清单落盘。
        """
        if not isinstance(manifest, dict) or not manifest.get("name"):
            raise plugin_loader.PluginError("manifest_invalid", "插件清单缺少名称")
        name = str(manifest["name"]).replace(" ", "_")
        target = os.path.join(self.plugin_dir, name)
        os.makedirs(target, exist_ok=True)
        entry = str(manifest.get("entry") or "plugin.py")
        manifest_out = {"name": manifest["name"], "version": manifest.get("version", "0.0.1"),
                        "author": manifest.get("author", "unknown"), "entry": entry,
                        "api_version": plugin_loader.API_VERSION,
                        "description": manifest.get("description", "")}
        import json
        with open(os.path.join(target, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump(manifest_out, f, ensure_ascii=False, indent=2)
        entry_path = os.path.join(target, entry)
        if not os.path.exists(entry_path):
            with open(entry_path, "w", encoding="utf-8") as f:
                f.write("# -*- coding: utf-8 -*-\n"
                        "def register(ctx):\n"
                        "    ctx.register_tool('name', %r)\n" % manifest["name"])
        return target
