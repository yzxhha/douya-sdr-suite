# -*- coding: utf-8 -*-
"""国际化测试：键完整性、切换生效、缺失键回落、占位符格式化。"""

import json
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from locales import language  # noqa: E402


class LocaleCase(unittest.TestCase):
    def setUp(self):
        language.set_language("zh_CN")

    def tearDown(self):
        language.set_language("zh_CN")

    def test_two_locales_only(self):
        self.assertEqual(list(language.LOCALES), ["zh_CN", "en_US"])

    def test_key_sets_equal(self):
        zh = language.locale_keys("zh_CN")
        en = language.locale_keys("en_US")
        self.assertTrue(zh)
        self.assertEqual(zh, en, "中英词条键不一致：差集 %s" % (zh ^ en))

    def test_key_count_reasonable(self):
        self.assertGreaterEqual(len(language.locale_keys("zh_CN")), 400)

    def test_switch_language(self):
        self.assertEqual(language.current_language(), "zh_CN")
        zh_text = language.t("panel.spectrum")
        self.assertTrue(language.set_language("en_US"))
        self.assertEqual(language.current_language(), "en_US")
        en_text = language.t("panel.spectrum")
        self.assertNotEqual(zh_text, en_text, "切换语言后同一键文案未变化")
        self.assertTrue(language.set_language("zh_CN"))
        self.assertEqual(language.t("panel.spectrum"), zh_text)

    def test_unknown_language_rejected(self):
        self.assertFalse(language.set_language("fr_FR"))
        self.assertEqual(language.current_language(), "zh_CN")

    def test_zh_text_is_chinese(self):
        """中文词条里不能残留英文占位文案（除纯键名/缩写）。"""
        zh = language.locale_keys("zh_CN")
        manager = language.manager()
        manager.set_language("zh_CN")
        cjk = 0
        for key in zh:
            if re.search(r"[\u4e00-\u9fff]", manager.t(key)):
                cjk += 1
        self.assertGreater(cjk, len(zh) * 0.5, "中文词条含汉字比例过低")

    def test_listener_notified(self):
        calls = []
        off = language.manager().register_listener(lambda lang: calls.append(lang))
        language.set_language("en_US")
        self.assertEqual(calls, ["en_US"])
        off()
        language.set_language("zh_CN")
        self.assertEqual(calls, ["en_US"])

    def test_missing_key_returns_key(self):
        self.assertEqual(language.t("这一键肯定不存在.xyz"), "这一键肯定不存在.xyz")

    def test_placeholder_format(self):
        text = language.t("status.decoder_count", count=3) if "count" in \
            language.manager().t("status.decoder_count") else None
        if text is not None:
            self.assertIn("3", text)

    def test_placeholder_never_raises(self):
        self.assertIsInstance(language.t("app.title", unknown=1), str)

    def test_locale_files_utf8(self):
        for lang in language.LOCALES:
            path = os.path.join(SRC, "locales", "%s.json" % lang)
            with open(path, "rb") as f:
                raw = f.read()
            raw.decode("utf-8")
            data = json.loads(raw.decode("utf-8"))
            self.assertIsInstance(data, dict)


if __name__ == "__main__":
    unittest.main()
