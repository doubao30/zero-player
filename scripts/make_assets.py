#!/usr/bin/env python3
"""生成 Zero Player 品牌图标（logo / ico）。"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FONT_MED = "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc"
FONT_REG = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size, index=2)


def vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        c = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        for x in range(w):
            px[x, y] = c
    return img


def diagonal_gradient(size: tuple[int, int], c1: tuple[int, int, int], c2: tuple[int, int, int]) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    px = img.load()
    for y in range(h):
        for x in range(w):
            t = max(0.0, min(1.0, (x / w * 0.55 + y / h * 0.45)))
            px[x, y] = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3))
    return img


def rounded_mask(size: int, radius: int) -> Image.Image:
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return m


def make_mark(size: int = 1024) -> Image.Image:
    S = 4  # 超采样
    W = size * S
    img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    margin = int(W * 0.045)
    rad = int(W * 0.215)
    box = (margin, margin, W - margin, W - margin)

    # 深色圆角底板
    base = diagonal_gradient((W, W), (17, 27, 45), (7, 11, 20)).convert("RGBA")
    mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=rad, fill=255)
    img.paste(base, (0, 0), mask)

    # 顶部柔光
    glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((int(W * 0.12), int(W * 0.02), int(W * 0.88), int(W * 0.74)), fill=(70, 170, 255, 48))
    glow = glow.filter(ImageFilter.GaussianBlur(int(W * 0.09)))
    img.alpha_composite(Image.composite(glow, Image.new("RGBA", (W, W), (0, 0, 0, 0)), mask))

    # 外框描边
    border = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    bd = ImageDraw.Draw(border)
    bd.rounded_rectangle(box, radius=rad, outline=(86, 110, 145, 135), width=int(W * 0.008))
    img.alpha_composite(border)

    # 中央渐变圆盘（播放键底）
    cx, cy = W // 2, int(W * 0.435)
    R = int(W * 0.255)
    disc_glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(disc_glow).ellipse((cx - R - 30 * S, cy - R - 20 * S, cx + R + 30 * S, cy + R + 40 * S), fill=(60, 225, 190, 115))
    disc_glow = disc_glow.filter(ImageFilter.GaussianBlur(int(W * 0.055)))
    img.alpha_composite(disc_glow)

    grad = diagonal_gradient((2 * R, 2 * R), (108, 246, 207), (61, 140, 255)).convert("RGBA")
    dmask = Image.new("L", (2 * R, 2 * R), 0)
    ImageDraw.Draw(dmask).ellipse((0, 0, 2 * R - 1, 2 * R - 1), fill=255)
    img.paste(grad, (cx - R, cy - R), dmask)

    # 圆盘高光
    hi = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(hi).ellipse((cx - int(R * 0.82), cy - int(R * 0.92), cx + int(R * 0.45), cy - int(R * 0.18)), fill=(255, 255, 255, 46))
    hi = hi.filter(ImageFilter.GaussianBlur(int(W * 0.02)))
    full_disc_mask = Image.new("L", (W, W), 0)
    ImageDraw.Draw(full_disc_mask).ellipse((cx - R, cy - R, cx + R, cy + R), fill=255)
    img.alpha_composite(Image.composite(hi, Image.new("RGBA", (W, W), (0, 0, 0, 0)), full_disc_mask))

    # 白色播放三角（圆角处理）
    d = ImageDraw.Draw(img)
    size_tri = R * 0.82
    off_x, off_y = R * 0.08, 0
    p1 = (cx - size_tri * 0.60 + off_x, cy - size_tri * 0.76 + off_y)
    p2 = (cx - size_tri * 0.60 + off_x, cy + size_tri * 0.76 + off_y)
    p3 = (cx + size_tri * 0.98 + off_x, cy + off_y)
    shadow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).polygon([(p1[0] + 8 * S, p1[1] + 16 * S), (p2[0] + 8 * S, p2[1] + 16 * S), (p3[0] + 8 * S, p3[1] + 16 * S)], fill=(3, 28, 52, 80))
    shadow = shadow.filter(ImageFilter.GaussianBlur(int(W * 0.013)))
    img.alpha_composite(shadow)
    d.polygon([p1, p2, p3], fill=(255, 255, 255, 255))
    # 很小的顶点圆角，避免出现“节点连线”的观感
    for p in (p1, p2, p3):
        r = int(W * 0.009)
        d.ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), fill=(255, 255, 255, 255))

    # 底部小字 “zero player”
    text = "zero player"
    ft = font(FONT_MED, int(W * 0.066))
    tracking = int(W * 0.008)
    widths = [d.textlength(ch, font=ft) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x = (W - total) / 2
    ty = int(W * 0.795)
    for ch, w in zip(text, widths):
        d.text((x, ty), ch, font=ft, fill=(233, 241, 252, 245))
        x += w + tracking

    return img.resize((size, size), Image.Resampling.LANCZOS)


def make_wordmark() -> Image.Image:
    mark = make_mark(1024)
    return mark


def make_ico(mark: Image.Image) -> None:
    sizes = [256, 128, 64, 48, 32, 24, 16]
    imgs = [mark.resize((s, s), Image.Resampling.LANCZOS) for s in sizes]
    imgs[0].save(ASSETS / "zero_player.ico", format="ICO", sizes=[(s, s) for s in sizes], append_images=imgs[1:])


def main() -> None:
    mark = make_mark(1024)
    mark.save(ASSETS / "logo_wordmark.png")
    mark.resize((256, 256), Image.Resampling.LANCZOS).save(ASSETS / "logo_mark.png")
    # 无字版本，用于界面小图标（保留仅图形部分）
    icon_only = mark.crop((0, 0, 1024, 735))
    side = max(icon_only.size)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(icon_only, ((side - icon_only.width) // 2, 0), icon_only)
    sq.resize((256, 256), Image.Resampling.LANCZOS).save(ASSETS / "logo_icon.png")
    make_ico(mark)
    # NSIS 侧栏图：品牌色渐变 + 图标
    sidebar = Image.new("RGB", (164, 314), (10, 14, 22))
    px = sidebar.load()
    for y in range(314):
        for x in range(164):
            t = (x / 164 * 0.4 + y / 314 * 0.6)
            px[x, y] = (int(11 + 8 * t), int(16 + 24 * t), int(28 + 40 * t))
    s = mark.resize((112, 112), Image.Resampling.LANCZOS)
    sidebar.paste(s, (26, 78), s)
    draw = ImageDraw.Draw(sidebar)
    f = font(FONT_MED, 16)
    draw.text((82, 242), "zero player", font=f, fill=(230, 240, 252), anchor="mm")
    f2 = font(FONT_REG, 10)
    draw.text((82, 266), "全格式 · 4K HDR", font=f2, fill=(126, 146, 172), anchor="mm")
    sidebar.save(ASSETS / "installer_sidebar.bmp")
    print("assets generated:", sorted(p.name for p in ASSETS.iterdir()))


if __name__ == "__main__":
    main()