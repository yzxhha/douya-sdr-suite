# -*- coding: utf-8 -*-
"""安卓工程测试：校验 Kotlin/Compose 工程结构、JNI 符号一致性与中英资源对齐。

说明：本机没有 Android SDK 与 Gradle 环境，因此这里做静态校验：
- 工程必需文件齐全；
- JNI 桥接的 C 函数名与 Kotlin external 声明一一对应；
- 共享 C DSP 核心被正确引用（同一份 dsp_core.c）；
- 中英字符串资源键集合一致。
"""

import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "安卓")
JAVA = os.path.join(APP, "app", "src", "main", "java", "com", "douya", "sdr")
CPP = os.path.join(APP, "app", "src", "main", "cpp")


def read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


class AndroidStructureCase(unittest.TestCase):
    def test_required_files(self):
        files = [
            os.path.join(APP, "settings.gradle.kts"),
            os.path.join(APP, "build.gradle.kts"),
            os.path.join(APP, "app", "build.gradle.kts"),
            os.path.join(APP, "app", "src", "main", "AndroidManifest.xml"),
            os.path.join(JAVA, "MainActivity.kt"),
            os.path.join(JAVA, "DouyaApplication.kt"),
            os.path.join(JAVA, "dsp", "DspNative.kt"),
            os.path.join(JAVA, "ui", "Theme.kt"),
            os.path.join(JAVA, "ui", "SpectrumScreen.kt"),
            os.path.join(JAVA, "ui", "WaterfallScreen.kt"),
            os.path.join(JAVA, "ui", "DemodScreen.kt"),
            os.path.join(JAVA, "ui", "DecoderScreen.kt"),
            os.path.join(JAVA, "ui", "SettingsScreen.kt"),
            os.path.join(CPP, "CMakeLists.txt"),
            os.path.join(CPP, "jni_bridge.c"),
        ]
        for path in files:
            self.assertTrue(os.path.exists(path), "缺少文件: %s" % path)

    def test_manifest_permissions(self):
        text = read(os.path.join(APP, "app", "src", "main", "AndroidManifest.xml"))
        for perm in ("INTERNET", "ACCESS_FINE_LOCATION", "RECORD_AUDIO"):
            self.assertIn(perm, text)

    def test_gradle_uses_compose_and_cmake(self):
        text = read(os.path.join(APP, "app", "build.gradle.kts"))
        self.assertIn("compose = true", text)
        self.assertIn("externalNativeBuild", text)
        self.assertIn("arm64-v8a", text)
        self.assertIn('applicationId = "com.douya.sdr"', text)

    def test_only_two_locales(self):
        text = read(os.path.join(APP, "app", "build.gradle.kts"))
        self.assertIn('resourceConfigurations += listOf("zh", "en")', text)

    def test_screens_cover_five_pages(self):
        main = read(os.path.join(JAVA, "MainActivity.kt"))
        for screen in ("SpectrumScreen", "WaterfallScreen", "DemodScreen",
                       "DecoderScreen", "SettingsScreen"):
            self.assertIn(screen, main)


class JNIBridgeCase(unittest.TestCase):
    def test_cpp_refers_shared_core(self):
        cmake = read(os.path.join(CPP, "CMakeLists.txt"))
        self.assertIn("源代码/c核心", cmake)
        self.assertIn("dsp_core.c", cmake)

    def test_jni_symbols_match_kotlin(self):
        kotlin = read(os.path.join(JAVA, "dsp", "DspNative.kt"))
        c_code = read(os.path.join(CPP, "jni_bridge.c"))
        natives = re.findall(r"external fun (\w+)\(", kotlin)
        self.assertTrue(natives, "Kotlin 侧没有任何 external 声明")
        for name in natives:
            symbol = "Java_com_douya_sdr_dsp_DspNative_%s" % name
            self.assertIn(symbol, c_code, "C 侧缺少 JNI 符号: %s" % symbol)

    def test_jni_only_uses_public_c_api(self):
        """JNI 桥接只能调用头文件里声明的函数，避免链接失败。"""
        header = read(os.path.join(ROOT, "源代码", "c核心", "dsp_core.h"))
        c_code = read(os.path.join(CPP, "jni_bridge.c"))
        used = set(re.findall(r"\bdouya_[a-z_]+\(", c_code))
        self.assertTrue(used)
        for func in used:
            self.assertIn(func[:-1], header, "调用了头文件中不存在的函数: %s" % func)

    def test_native_library_names(self):
        kotlin = read(os.path.join(JAVA, "dsp", "DspNative.kt"))
        self.assertIn('System.loadLibrary("dspcore")', kotlin)
        self.assertIn('System.loadLibrary("dspjni")', kotlin)


class AndroidResourceCase(unittest.TestCase):
    def _keys(self, path):
        text = read(path)
        return set(re.findall(r'<string name="([^"]+)"', text))

    def test_string_keys_align(self):
        zh = self._keys(os.path.join(APP, "app", "src", "main", "res", "values", "strings.xml"))
        en = self._keys(os.path.join(APP, "app", "src", "main", "res", "values-en", "strings.xml"))
        self.assertTrue(zh)
        self.assertEqual(zh, en, "中英安卓资源键不一致：%s" % (zh ^ en))

    def test_used_resources_exist(self):
        zh = self._keys(os.path.join(APP, "app", "src", "main", "res", "values", "strings.xml"))
        used = set()
        for name in ("MainActivity.kt", "SpectrumScreen.kt", "WaterfallScreen.kt",
                     "DemodScreen.kt", "DecoderScreen.kt", "SettingsScreen.kt"):
            used |= set(re.findall(r"R\.string\.(\w+)", read(os.path.join(JAVA, "ui", name))
                                   if name != "MainActivity.kt"
                                   else read(os.path.join(JAVA, name))))
        missing = used - zh
        self.assertFalse(missing, "引用了未定义的字符串资源: %s" % missing)


class AndroidTestSourceCase(unittest.TestCase):
    def test_unit_and_instrumented_tests(self):
        unit = os.path.join(APP, "app", "src", "test", "java", "com", "douya", "sdr",
                            "DspNativeTest.kt")
        inst = os.path.join(APP, "app", "src", "androidTest", "java", "com", "douya", "sdr",
                            "MainActivityTest.kt")
        self.assertTrue(os.path.exists(unit))
        self.assertTrue(os.path.exists(inst))
        self.assertIn("@Test", read(unit))
        self.assertIn("@Test", read(inst))


if __name__ == "__main__":
    unittest.main()
