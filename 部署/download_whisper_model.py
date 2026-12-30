# -*- coding: utf-8 -*-
"""下载 Whisper 本地语音识别模型。

用法：
    python 部署/download_whisper_model.py                 # 默认下载 small
    python 部署/download_whisper_model.py --model base    # 指定规格
    python 部署/download_whisper_model.py --list          # 列出可选规格

模型体积参考（量化前）：tiny 75 MB、base 142 MB、small 466 MB、medium 1.5 GB。
中文识别建议 base 起步，追求准确度用 small。
"""

import argparse
import os
import sys

MODELS = ("tiny", "base", "small", "medium")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET_DIR = os.path.join(ROOT, "资源", "whisper")


def ensure_whisper():
    try:
        import whisper  # noqa: F401
    except ImportError:
        print("未安装 openai-whisper，请先执行：pip install openai-whisper")
        return None
    import whisper
    return whisper


def main():
    parser = argparse.ArgumentParser(description="下载 Whisper 模型到本地资源目录")
    parser.add_argument("--model", default="small", choices=MODELS, help="模型规格")
    parser.add_argument("--list", action="store_true", help="只列出可选规格")
    args = parser.parse_args()

    if args.list:
        print("可选规格：" + "、".join(MODELS))
        return 0

    whisper = ensure_whisper()
    if whisper is None:
        return 1

    os.makedirs(TARGET_DIR, exist_ok=True)
    print("开始下载 Whisper 模型：%s" % args.model)
    try:
        model = whisper.load_model(args.model, download_root=TARGET_DIR)
    except Exception as exc:
        print("下载失败：%s" % exc)
        print("可手动从 https://openaipublic.azureedge.net/main/whisper/models/ 下载对应 .pt 文件")
        return 1

    path = os.path.join(TARGET_DIR, "%s.pt" % args.model)
    size_mb = os.path.getsize(path) / (1024.0 * 1024.0) if os.path.exists(path) else 0.0
    print("完成：%s（%.0f MB）" % (path, size_mb))
    print("程序启动时会自动在该目录查找模型，无需额外配置。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
