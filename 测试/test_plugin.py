# -*- coding: utf-8 -*-
"""插件测试：清单校验、合法/非法插件加载、启用开关、市场列表。"""

import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from 插件 import plugin_loader  # noqa: E402
from 插件.plugin_manager import PluginManager  # noqa: E402

VALID_PLUGIN = '''# -*- coding: utf-8 -*-
"""测试用插件。"""

def register(ctx):
    ctx.register_decoder("test_decoder", lambda bits: "decoded")
    ctx.register_menu("menu.plugin.test", lambda: None)
    ctx.register_tool("threshold", 12.5)
'''


class PluginCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="douya_plugin_")
        self.good = os.path.join(self.tmp, "good")
        self.bad = os.path.join(self.tmp, "bad")
        os.makedirs(self.good)
        os.makedirs(self.bad)
        self._write_good()
        self._write_bad()

    def _write_good(self):
        with open(os.path.join(self.good, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "测试插件", "version": "1.0.0", "entry": "main.py",
                       "author": "豆芽", "description": "单元测试用插件",
                       "api_version": "1"}, f, ensure_ascii=False)
        with open(os.path.join(self.good, "main.py"), "w", encoding="utf-8") as f:
            f.write(VALID_PLUGIN)

    def _write_bad(self):
        with open(os.path.join(self.bad, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "缺入口", "version": "1.0.0"}, f, ensure_ascii=False)

    def tearDown(self):
        for root, dirs, files in os.walk(self.tmp, topdown=False):
            for name in files:
                os.remove(os.path.join(root, name))
            for name in dirs:
                os.rmdir(os.path.join(root, name))
        os.rmdir(self.tmp)

    def test_manifest_missing(self):
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        with self.assertRaises(plugin_loader.PluginError) as ctx:
            plugin_loader.read_manifest(empty)
        self.assertEqual(ctx.exception.code, "manifest_missing")

    def test_manifest_incomplete(self):
        with self.assertRaises(plugin_loader.PluginError) as ctx:
            plugin_loader.read_manifest(self.bad)
        self.assertEqual(ctx.exception.code, "manifest_invalid")

    def test_manifest_api_version_mismatch(self):
        path = os.path.join(self.tmp, "oldapi")
        os.makedirs(path)
        with open(os.path.join(path, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "旧插件", "version": "0.1", "entry": "main.py",
                       "api_version": "0"}, f, ensure_ascii=False)
        open(os.path.join(path, "main.py"), "w").close()
        with self.assertRaises(plugin_loader.PluginError) as ctx:
            plugin_loader.read_manifest(path)
        self.assertEqual(ctx.exception.code, "version")

    def test_load_valid_plugin(self):
        result = plugin_loader.load_plugin(self.good)
        self.assertEqual(result["manifest"]["name"], "测试插件")
        self.assertIn("test_decoder", result["context"].decoders)
        self.assertIn("threshold", result["context"].tools)

    def test_manager_discover_and_load(self):
        manager = PluginManager(plugin_dir=self.tmp)
        names = manager.discover()
        self.assertIn("good", names)
        loaded = manager.load_all()
        self.assertEqual(loaded, 1)
        self.assertIn("bad", manager.errors)
        rows = manager.list_plugins()
        self.assertTrue(any(r.get("name") == "测试插件" for r in rows))

    def test_manager_toggle(self):
        from 通用.config_store import ConfigStore
        cfg_path = os.path.join(self.tmp, "_plugin_cfg.json")
        cfg = ConfigStore(path=cfg_path)
        cfg.load()
        manager = PluginManager(plugin_dir=self.tmp, config=cfg)
        self.assertTrue(manager.is_enabled("good"))
        manager.set_enabled("good", False)
        self.assertFalse(manager.is_enabled("good"))
        manager.set_enabled("good", True)
        self.assertTrue(manager.is_enabled("good"))
        if os.path.exists(cfg_path):
            os.remove(cfg_path)

    def test_manager_decoders(self):
        manager = PluginManager(plugin_dir=self.tmp)
        manager.load_all()
        self.assertIn("test_decoder", manager.decoders())

    def test_unload(self):
        manager = PluginManager(plugin_dir=self.tmp)
        manager.load("good")
        self.assertTrue(manager.unload("good"))
        self.assertFalse(manager.unload("good"))

    def test_market_offline(self):
        manager = PluginManager(plugin_dir=self.tmp)
        items = manager.market()
        self.assertIsInstance(items, list)


if __name__ == "__main__":
    unittest.main()
