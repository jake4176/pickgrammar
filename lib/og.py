"""Open Graph images (1200×630) in the same paper/ink/accent style as the site."""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PAPER = (250, 246, 236)
INK = (23, 20, 15)
INK2 = (75, 69, 57)
INK3 = (122, 115, 100)
ACCENT = (210, 69, 28)
RULE = (200, 191, 170)

SERIF = [
    "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJKkr-Regular.otf",
]
SANS = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf",
    "/workspace/scratch/kmong-lightquote-build/fonts/NotoSansKR-Bold.ttf",
    "/workspace/scratch/kmong-lightquote-build/fonts/NotoSansKR-Regular.ttf",
]


def _find(paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return None


def _font(path, size):
    return ImageFont.truetype(path, size=size)


def _wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        trial = cur + ch
        if draw.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            # prefer a break at the last space in the current line
            idx = cur.rfind(" ")
            if idx > len(cur) - 18 and idx > 0:
                lines.append(cur[:idx])
                cur = cur[idx + 1:] + ch
            else:
                lines.append(cur)
                cur = ch
    if cur.strip():
        lines.append(cur)
    return lines


def render(path: Path, title: str, sub: str, kicker: str) -> bool:
    serif_p, sans_p = _find(SERIF), _find(SANS)
    if not serif_p or not sans_p:
        return False
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    M = 84

    # frame lines
    d.rectangle([0, 0, W, 12], fill=INK)
    d.line([(M, H - 116), (W - M, H - 116)], fill=RULE, width=2)

    # masthead
    f_mast = _font(serif_p, 44)
    d.text((M, 54), "추천문법", font=f_mast, fill=INK)
    f_src = _font(sans_p, 22)
    src = "출처: GenRank.com"
    d.text((W - M - d.textlength(src, font=f_src), 72), src, font=f_src, fill=INK3)

    # kicker
    f_kick = _font(sans_p, 26)
    d.text((M, 176), kicker, font=f_kick, fill=ACCENT)

    # title
    tlen = len(title)
    if tlen <= 20:
        tsize, max_lines = 82, 3
    elif tlen <= 42:
        tsize, max_lines = 68, 3
    elif tlen <= 70:
        tsize, max_lines = 58, 4
    else:
        tsize, max_lines = 50, 4
    f_title = _font(serif_p, tsize)
    lines = _wrap(d, title, f_title, W - M * 2)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1][: max(1, len(lines[-1]) - 1)] + "…"
    y = 232
    line_h = int(tsize * 1.34)
    for ln in lines:
        d.text((M, y), ln, font=f_title, fill=INK)
        y += line_h

    # subtitle
    f_sub = _font(sans_p, 25)
    sub_lines = _wrap(d, sub, f_sub, W - M * 2)[:2]
    sy = H - 86
    for ln in sub_lines:
        d.text((M, sy), ln, font=f_sub, fill=INK2)
        sy += 34

    # small accent square bottom right (single accent colour)
    d.rectangle([W - M - 16, H - 72, W - M, H - 56], fill=ACCENT)

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG", optimize=True)
    return True
