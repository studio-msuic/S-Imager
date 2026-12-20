"""Render the S-Imager icon with Qt and write assets/s_imager.ico (PNG-compressed ICO) + .png.

usage: python tools/make_icon.py
"""
import os
import struct
import sys

from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = (16, 24, 32, 48, 64, 128, 256)


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 256.0
    p.scale(s, s)
    # background tile
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor("#1f3a5f")))
    p.drawRoundedRect(QRectF(8, 8, 240, 240), 44, 44)
    # hard disk body
    p.setBrush(QBrush(QColor("#e8edf3")))
    p.drawRoundedRect(QRectF(40, 52, 150, 176), 18, 18)
    # platter
    p.setBrush(QBrush(QColor("#9fb3c8")))
    p.drawEllipse(QRectF(58, 70, 114, 114))
    p.setBrush(QBrush(QColor("#1f3a5f")))
    p.drawEllipse(QRectF(104, 116, 22, 22))
    # read arm
    p.setPen(QPen(QColor("#1f3a5f"), 12, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(164, 204), QPointF(122, 150))
    # verified check badge
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(QColor("#2e9e5b")))
    p.drawEllipse(QRectF(142, 142, 96, 96))
    path = QPainterPath()
    path.moveTo(164, 192)
    path.lineTo(184, 212)
    path.lineTo(218, 170)
    p.setPen(QPen(QColor("#ffffff"), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def main() -> int:
    QGuiApplication(sys.argv[:1] + ["-platform", "offscreen"])
    out_dir = os.path.join(ROOT, "assets")
    os.makedirs(out_dir, exist_ok=True)
    pngs = [png_bytes(render(n)) for n in SIZES]
    header = struct.pack("<HHH", 0, 1, len(SIZES))
    offset = 6 + 16 * len(SIZES)
    entries, data = b"", b""
    for n, png in zip(SIZES, pngs):
        entries += struct.pack("<BBBBHHII", n % 256, n % 256, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    with open(os.path.join(out_dir, "s_imager.ico"), "wb") as f:
        f.write(header + entries + data)
    with open(os.path.join(out_dir, "s_imager.png"), "wb") as f:
        f.write(pngs[-1])
    print("written:", os.path.join(out_dir, "s_imager.ico"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
