"""第 2 話 1/4 のコマに重ねる、ラベル付き USB メモリの丸い拡大図を作る（描き直した 3/4 のコマから切り出す）。
出力: work/manga_usbfix/inset_stick.png
"""
import os

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "work", "manga_usbfix", "final", "ep2_usb_overwrite.png")
DST = os.path.join(ROOT, "work", "manga_usbfix", "inset_stick.png")


def main():
    im = Image.open(SRC).convert("RGB")
    cx, cy, r = 760, 520, 250
    sq = im.crop((cx - r, cy - r, cx + r, cy + r)).resize((600, 600), Image.LANCZOS)
    mask = Image.new("L", (600, 600), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 599, 599), fill=255)
    out = Image.new("RGBA", (600, 600), (0, 0, 0, 0))
    out.paste(sq, (0, 0), mask)
    ImageDraw.Draw(out).ellipse((6, 6, 593, 593), outline=(17, 24, 39, 255), width=12)
    out.save(DST)
    print(DST)


if __name__ == "__main__":
    main()
