# -*- coding: utf-8 -*-
"""把项目推送到 GitHub 仓库 https://github.com/yzxhha/douya-sdr-suite 。

前置条件（二选一）：
1) 已安装 GitHub CLI 并登录：gh auth login
2) 已配置 git 与远端凭据（HTTPS + Token 或 SSH）

用法：
    python 部署/push_to_github.py            # 推送 main 分支
    python 部署/push_to_github.py --dry-run  # 只检查，不真正推送
"""

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REMOTE = "https://github.com/yzxhha/douya-sdr-suite.git"
BRANCH = "main"

SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "dist", "build", ".idea", ".vscode"}
SKIP_EXTS = {".pyc", ".pyo", ".so", ".dll", ".dylib", ".o", ".cs16", ".wav", ".png",
             ".jpg", ".exe", ".zip"}
KEEP_EXTS = {".png", ".ico"}  # 图标要提交


def run(cmd, cwd=ROOT, check=True):
    print(">> " + " ".join(cmd))
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.returncode != 0 and check:
        print(proc.stderr.strip())
        raise SystemExit("命令失败：%s" % " ".join(cmd))
    return proc


def check_preconditions():
    if shutil.which("git") is None:
        print("未找到 git，请先安装 Git。")
        return False
    proc = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                          capture_output=True, text=True)
    if proc.returncode != 0:
        print("当前目录不是 git 仓库，请先执行 git init。")
        return False
    return True


def count_files():
    total = 0
    for cur, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            ext = os.path.splitext(name)[1].lower()
            if ext in KEEP_EXTS or ext not in SKIP_EXTS:
                total += 1
    return total


def main():
    dry = "--dry-run" in sys.argv
    if not check_preconditions():
        return 1

    print("待提交文件约 %d 个。" % count_files())
    print("远端：%s" % REMOTE)

    if dry:
        print("干跑模式：未执行任何写操作。")
        return 0

    run(["git", "add", "-A"])
    proc = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if proc.returncode == 0:
        print("没有需要提交的改动。")
    else:
        run(["git", "commit", "-m", "feat: 豆芽SDR套件 v1.0.0 首次完整提交"])

    remotes = subprocess.run(["git", "remote"], cwd=ROOT, capture_output=True, text=True)
    if "origin" not in remotes.stdout.split():
        run(["git", "remote", "add", "origin", REMOTE])
    else:
        run(["git", "remote", "set-url", "origin", REMOTE])

    run(["git", "branch", "-M", BRANCH])
    run(["git", "push", "-u", "origin", BRANCH])
    print("推送完成：%s" % REMOTE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
