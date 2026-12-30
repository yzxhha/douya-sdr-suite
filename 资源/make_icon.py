# -*- coding: utf-8 -*-
"""重新生成应用图标（icon.png 与 icon.ico）。

用法（需要 Pillow）：
    python 资源/make_icon.py

图标含义：深色底 + 频谱柱状图，代表"豆芽SDR套件"的频率显示能力。
"""

import os
import sys

try:
    from PIL import Image, ImageDraw
except ImportError:
    print("未安装 Pillow，请先执行：pip install pillow")
    sys.exit(1)

SIZES = (16, 24, 32, 48, 64, 128, 256)
OUT_DIR = os.path.dirname(os.path.abspath(__file__))


def build(size=256):
    img = Image.new("RGBA", (size, size), (14, 17, 22, 255))
    d = ImageDraw.Draw(img)
    edge = max(2, size // 40)
    d.rounded_rectangle([size * 0.03, size * 0.03, size * 0.97, size * 0.97],
                        radius=size * 0.18, fill=(14, 17, 22, 255),
                        outline=(58, 160, 255, 255), width=edge)
    bars = (0.35, 0.55, 0.85, 0.6, 0.95, 0.45, 0.75, 0.3, 0.65, 0.9, 0.5, 0.4)
    bar_w = size * 0.0625
    gap = size * 0.0156
    total = len(bars) * bar_w + (len(bars) - 1) * gap
    x0 = (size - total) / 2
    for i, h in enumerate(bars):
        x = x0 + i * (bar_w + gap)
        top = size * 0.91 - h * size * 0.59
        color = (58, 160, 255, 255) if i % 3 else (46, 204, 113, 255)
        d.rounded_rectangle([x, top, x + bar_w, size * 0.91],
                            radius=size * 0.02, fill=color)
    d.line([x0 - size * 0.015, size * 0.925, x0 + total + size * 0.015, size * 0.925],
           fill=(230, 237, 243, 180), width=max(2, size // 80))
    return img


def main():
    base = build(256)
    png = os.path.join(OUT_DIR, "icon.png")
    ico = os.path.join(OUT_DIR, "icon.ico")
    base.save(png)
    base.save(ico, sizes=[(s, s) for s in SIZES])
    print("已生成：%s（%d 字节）" % (png, os.path.getsize(png)))
    print("已生成：%s（%d 字节）" % (ico, os.path.getsize(ico)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
