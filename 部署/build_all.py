# -*- coding: utf-8 -*-
"""一键构建：编译 C DSP 核心 → 跑测试 → 打包 Windows 单文件 exe → 生成安装包。

用法（Windows 目标机，需已安装 Python 3.10+、PyInstaller、makensis）：
    python 部署/build_all.py            # 全流程
    python 部署/build_all.py --skip-nsis  # 只出 exe

在 Linux/macOS 上只会执行"编译 C 核心 + 跑测试"两步，并明确提示后续步骤需在 Windows 完成。
"""

import os
import platform
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "源代码")
CCORE = os.path.join(SRC, "c核心")
PACK = os.path.join(ROOT, "打包配置")
DOC = os.path.join(ROOT, "文档")


def run(cmd, cwd=None):
    print(">> " + " ".join(cmd))
    return subprocess.call(cmd, cwd=cwd)


def step_banner(index, total, text):
    print("\n[%d/%d] %s" % (index, total, text))


def build_core():
    """编译 C DSP 核心；Linux 出 .so，Windows 出 .dll。"""
    if platform.system() == "Windows":
        # Windows 上优先尝试 gcc（MinGW），没有则提示手写命令
        gcc = shutil.which("gcc")
        if not gcc:
            print("未找到 gcc：请安装 MinGW 或改用 Visual Studio 编译 dsp_core.c")
            print("命令示例：gcc -O2 -shared -o libdspcore.dll dsp_core.c")
            return False
        return run([gcc, "-O2", "-shared", "-o", os.path.join(CCORE, "libdspcore.dll"),
                    os.path.join(CCORE, "dsp_core.c")]) == 0
    return run(["make"], cwd=CCORE) == 0


def run_tests():
    return run([sys.executable, os.path.join(ROOT, "部署", "test_all.py")]) == 0


def build_exe():
    if platform.system() != "Windows":
        print("跳过：PyInstaller 单文件打包需在 Windows 上执行。")
        return True
    if shutil.which("pyinstaller") is None:
        print("未找到 pyinstaller，请先 pip install pyinstaller")
        return False
    return run(["pyinstaller", "--noconfirm", os.path.join(PACK, "build_exe_zh.spec")]) == 0


def build_installer(skip=False):
    if skip:
        print("按参数跳过 NSIS 安装包。")
        return True
    if platform.system() != "Windows":
        print("跳过：NSIS 安装包需在 Windows 上执行。")
        return True
    if shutil.which("makensis") is None:
        print("未找到 makensis，请先安装 NSIS 并加入 PATH")
        return False
    return run(["makensis", os.path.join(PACK, "installer_zh.nsi")]) == 0


def main():
    skip_nsis = "--skip-nsis" in sys.argv
    steps = 4
    ok = True

    step_banner(1, steps, "编译 C DSP 核心")
    ok = build_core() and ok

    step_banner(2, steps, "运行全部单元测试")
    ok = run_tests() and ok
    if not ok:
        print("\n测试未通过，已中止打包。")
        return 1

    step_banner(3, steps, "打包 Windows 单文件程序")
    ok = build_exe() and ok

    step_banner(4, steps, "生成 NSIS 安装包")
    ok = build_installer(skip=skip_nsis) and ok

    print("\n构建结果：" + ("成功" if ok else "存在失败项，请查看上方日志"))
    print("产物目录：dist/")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
