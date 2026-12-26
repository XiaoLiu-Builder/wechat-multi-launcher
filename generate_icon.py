# -*- coding: utf-8 -*-
"""生成微信多开启动器图标 app.ico（多尺寸）。"""
from PIL import Image, ImageDraw
import os

SIZE = 256
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.ico")


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# 微信绿渐变
TOP = (7, 193, 96)
BOTTOM = (6, 150, 74)

img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
dr = ImageDraw.Draw(img)

# 渐变背景（圆角）
bg = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
bd = ImageDraw.Draw(bg)
for y in range(SIZE):
    color = lerp(TOP, BOTTOM, y / SIZE)
    bd.line([(0, y), (SIZE, y)], fill=color + (255,))
# 圆角遮罩
mask = Image.new("L", (SIZE, SIZE), 0)
md = ImageDraw.Draw(mask)
md.rounded_rectangle([0, 0, SIZE - 1, SIZE - 1], radius=56, fill=255)
img.paste(bg, (0, 0), mask)

# 次气泡（右下，浅色，靠后）
dr.rounded_rectangle([128, 138, 224, 214], radius=26, fill=(255, 255, 255, 90))
dr.polygon([(176, 200), (160, 224), (190, 206)], fill=(255, 255, 255, 90))

# 主气泡（白色，左上靠前）
dr.rounded_rectangle([34, 56, 176, 150], radius=30, fill=(255, 255, 255, 255))
dr.polygon([(70, 132), (52, 162), (92, 138)], fill=(255, 255, 255, 255))

# 主气泡内对话圆点（深绿）
dot = (7, 150, 74)
cy = 103
for i, cx in enumerate((74, 105, 136)):
    dr.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], fill=dot)

# 次气泡内小圆点（白色）
for cx in (158, 186, 210):
    dr.ellipse([cx - 7, 172 - 7, cx + 7, 172 + 7], fill=(255, 255, 255, 220))

# 保存多尺寸 ico
sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
img.save(OUT, format="ICO", sizes=sizes)
print("图标已生成:", OUT)
