"""第 2 話 3/4 のコマ（ep2_usb_overwrite）の USB メモリから、中の基板が透けて見える窓を消し、白いラベルを貼った普通の USB メモリにする。
出力: work/manga_usbfix/final/ep2_usb_overwrite.png
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "work", "manga_full", "ep2_usb_overwrite.png")
DST = os.path.join(ROOT, "work", "manga_usbfix", "final", "ep2_usb_overwrite.png")
WIN = [(697, 440), (899, 497), (840, 592), (618, 521)]


def grow(quad, d):
    cx = sum(p[0] for p in quad) / 4
    cy = sum(p[1] for p in quad) / 4
    out = []
    for x, y in quad:
        vx, vy = x - cx, y - cy
        n = math.hypot(vx, vy)
        out.append((x + vx / n * d, y + vy / n * d))
    return out


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def main():
    im = Image.open(SRC).convert("RGB")
    arr = np.array(im)
    big = Image.new("L", im.size, 0)
    ImageDraw.Draw(big).polygon(grow(WIN, 18), fill=255)
    small = Image.new("L", im.size, 0)
    ImageDraw.Draw(small).polygon(grow(WIN, 10), fill=255)
    ring = (np.array(big) > 0) & ~(np.array(small) > 0)
    body = np.median(arr[ring], axis=0).astype(int)

    top = tuple(int(min(255, c * 1.25)) for c in body)
    fill = Image.new("RGB", im.size, tuple(body))
    grad = Image.linear_gradient("L").resize(im.size)
    fill = Image.composite(fill, Image.new("RGB", im.size, top), grad)
    m = small.filter(ImageFilter.GaussianBlur(2))
    im = Image.composite(fill, im, m)

    tl, tr, br, bl = WIN
    lab = [lerp(tl, br, 0.10), lerp(tr, bl, 0.10), lerp(br, tl, 0.10), lerp(bl, tr, 0.10)]
    d = ImageDraw.Draw(im)
    d.polygon(lab, fill=(246, 244, 236), outline=(120, 120, 128))
    ang = math.degrees(math.atan2(tr[1] - tl[1], tr[0] - tl[0]))
    font = ImageFont.truetype("C:/Windows/Fonts/BIZ-UDGothicB.ttc", 40)
    txt = Image.new("RGBA", (300, 70), (0, 0, 0, 0))
    ImageDraw.Draw(txt).text((150, 35), "重要案件", font=font, fill=(40, 40, 60, 255), anchor="mm")
    txt = txt.rotate(-ang, resample=Image.BICUBIC, expand=True)
    cx = sum(p[0] for p in lab) / 4
    cy = sum(p[1] for p in lab) / 4
    im.paste(txt, (int(cx - txt.width / 2), int(cy - txt.height / 2)), txt)
    os.makedirs(os.path.dirname(DST), exist_ok=True)
    im.save(DST)
    print(DST, tuple(body))


if __name__ == "__main__":
    main()
