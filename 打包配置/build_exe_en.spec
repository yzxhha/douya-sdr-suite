# -*- coding: utf-8 -*-
"""PyInstaller 打包配置（英文版）

用法（在 Windows 目标机上）：
    pyinstaller 打包配置/build_exe_en.spec

产物：dist/DouyaSDRSuite.exe（单文件，含图标与语言资源）
"""

import os
import sys

# SPEC 由 PyInstaller 注入，指向本 .spec 文件
SPEC_DIR = os.path.dirname(os.path.abspath(SPEC))  # noqa: F821
ROOT = os.path.dirname(SPEC_DIR)                    # 项目根目录
SRC = os.path.join(ROOT, "源代码")

# 需要一并打包进 exe 的数据文件：语言资源、插件样例、C 核心动态库
datas = [
    (os.path.join(SRC, "locales", "zh_CN.json"), "locales"),
    (os.path.join(SRC, "locales", "en_US.json"), "locales"),
    (os.path.join(SRC, "c核心", "libdspcore.dll"), "c核心"),
]
# 缺失的源文件直接跳过，避免打包报错阻断流程
datas = [item for item in datas if os.path.exists(item[0])]

hiddenimports = [
    "matplotlib.backends.backend_tkagg",
    "scipy.signal",
    "scipy.fft",
    "numpy",
]

a = Analysis(  # noqa: F821
    [os.path.join(SRC, "主程序", "main_windows.py")],
    pathex=[SRC],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["PyQt5", "PySide2", "PySide6", "wx"],
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="DouyaSDRSuite",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=os.path.join(ROOT, "资源", "icon.ico"),
)

app = exe
