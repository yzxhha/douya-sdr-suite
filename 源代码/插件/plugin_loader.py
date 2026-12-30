# -*- coding: utf-8 -*-
"""插件加载器：校验清单、按路径导入模块、注入受限 API。"""
import importlib.util
import json
import os
import sys


class PluginError(RuntimeError):
    """插件非法或加载失败，消息必须让用户能看懂。"""

    CODES = ("manifest_missing", "manifest_invalid", "entry_missing",
             "import_failed", "api_invalid", "version")

    def __init__(self, code, message="", path=""):
        self.code = code if code in self.CODES else "import_failed"
        self.path = path
        super().__init__(message or self.code)


REQUIRED_KEYS = ("name", "version", "entry")
API_VERSION = "1"


def read_manifest(plugin_dir):
    """读取并校验 plugin.json，失败抛 PluginError。"""
    manifest_path = os.path.join(plugin_dir, "plugin.json")
    if not os.path.exists(manifest_path):
        raise PluginError("manifest_missing", "插件清单文件缺失: %s" % manifest_path, plugin_dir)
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as exc:
        raise PluginError("manifest_invalid", "插件清单格式错误: %s" % exc, plugin_dir) from exc
    if not isinstance(data, dict):
        raise PluginError("manifest_invalid", "插件清单根节点必须是对象", plugin_dir)
    for key in REQUIRED_KEYS:
        if not data.get(key):
            raise PluginError("manifest_invalid", "插件清单缺少必需字段: %s" % key, plugin_dir)
    api = str(data.get("api_version", API_VERSION))
    if api != API_VERSION:
        raise PluginError("version", "插件 API 版本 %s 与本程序 %s 不兼容" % (api, API_VERSION),
                          plugin_dir)
    entry = str(data["entry"])
    entry_path = os.path.join(plugin_dir, entry)
    if not os.path.exists(entry_path):
        raise PluginError("entry_missing", "插件入口文件不存在: %s" % entry, plugin_dir)
    return data, entry_path


class PluginContext:
    """暴露给插件的受限上下文：只提供登记接口与常用工具。"""

    def __init__(self, name="", config=None):
        self.name = name
        self.config = config or {}
        self.decoders = {}
        self.menus = []
        self.tools = {}

    def register_decoder(self, key, func):
        if not callable(func):
            raise PluginError("api_invalid", "register_decoder 需要可调用对象")
        if not key or not isinstance(key, str):
            raise PluginError("api_invalid", "register_decoder 的 key 必须是非空字符串")
        self.decoders[key] = func
        return True

    def register_menu(self, title_key, callback):
        if not callable(callback):
            raise PluginError("api_invalid", "register_menu 需要可调用对象")
        self.menus.append({"title": title_key, "callback": callback})
        return True

    def register_tool(self, key, value):
        self.tools[key] = value
        return True


def load_plugin(plugin_dir, context=None):
    """导入插件模块并调用其 register()（如果存在）。"""
    if not plugin_dir or not os.path.isdir(plugin_dir):
        raise PluginError("entry_missing", "插件目录不存在: %s" % plugin_dir, plugin_dir or "")
    manifest, entry_path = read_manifest(plugin_dir)
    module_name = "douya_plugin_%s" % str(manifest["name"]).replace(" ", "_")
    spec = importlib.util.spec_from_file_location(module_name, entry_path)
    if spec is None or spec.loader is None:
        raise PluginError("import_failed", "无法创建插件模块: %s" % entry_path, plugin_dir)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        sys.modules.pop(module_name, None)
        raise PluginError("import_failed", "插件执行异常: %s" % exc, plugin_dir) from exc
    ctx = context or PluginContext(manifest["name"])
    register = getattr(module, "register", None)
    if callable(register):
        try:
            register(ctx)
        except PluginError:
            raise
        except Exception as exc:
            raise PluginError("import_failed", "插件 register() 失败: %s" % exc, plugin_dir) from exc
    return {"manifest": manifest, "module": module, "context": ctx, "dir": plugin_dir}
