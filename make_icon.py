# -*- coding: utf-8 -*-
"""生成桌面快捷方式图标：深蓝圆角底 + 白色播放三角 + 绿色对勾（自动答题）"""
import os
from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zhidao.ico")
S = 256


def make():
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # 主体：深蓝圆角方块
    m = int(S * 0.045)
    d.rounded_rectangle([m, m, S - m, S - m], radius=int(S * 0.235),
                        fill=(28, 92, 186, 255))
    # 顶部高光带
    d.rounded_rectangle([m, m, S - m, int(S * 0.30)], radius=int(S * 0.20),
                        fill=(46, 116, 214, 255))
    # 白色播放三角（略偏左上，给右下对勾留位置）
    d.polygon([(int(S * 0.38), int(S * 0.31)),
               (int(S * 0.38), int(S * 0.69)),
               (int(S * 0.70), int(S * 0.50))], fill=(255, 255, 255, 255))
    # 右下绿色圆 + 白色对勾 = 自动答题
    cx, cy, r = int(S * 0.735), int(S * 0.735), int(S * 0.205)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(38, 196, 108, 255))
    d.line([(cx - r * 0.50, cy + r * 0.02),
            (cx - r * 0.10, cy + r * 0.42),
            (cx + r * 0.55, cy - r * 0.46)],
           fill=(255, 255, 255, 255), width=max(3, int(S * 0.048)), joint="curve")
    return im


if __name__ == "__main__":
    base = make()
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base.save(OUT, format="ICO", sizes=sizes)
    print("icon saved:", OUT, os.path.getsize(OUT), "bytes")
