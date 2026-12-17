"""Draw joint strokes and sprite silhouettes on a small, integer-aligned pixel grid."""

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QPen

from minibuddies.plugins.packs import CELL


PALETTES = (
    ("은빛", "#302942", "#9c96ba", "#e8e6ff"),
    ("검정", "#1d182b", "#41394f", "#736682"),
    ("살구", "#6a3947", "#efa192", "#ffdfc2"),
    ("선홍", "#461833", "#cb2d52", "#ff9090"),
    ("바다", "#112844", "#287ea3", "#84f9f9"),
    ("금빛", "#603526", "#eb9c33", "#ffef95"),
)
# Reduce contour noise without changing the source PNGs.
_TONES = bytes(round(round(v * 15 / 255) * 255 / 15) for v in range(256))


def pixel_frame(image, clip, transforms):
    size = clip["pixel"]
    shift = 0
    if image is None:
        grid = QImage(size, size, QImage.Format_ARGB32)
        grid.fill(Qt.transparent)
    else:
        # Align the contact plane before sampling so a shoe never flickers
        # across two grid rows when the sole is exactly half a cell down.
        contact = next((c for c in clip.get("motion", []) if c["kind"] == "walk" and c.get("sole")), None)
        if contact:
            step = CELL // size
            shift = round(contact["y"] / step) * step - contact["y"]
            if shift:
                aligned = QImage(CELL, CELL, QImage.Format_ARGB32_Premultiplied)
                aligned.fill(Qt.transparent)
                painter = QPainter(aligned)
                painter.drawImage(0, shift, image)
                painter.end()
                image = aligned
        grid = image.scaled(size, size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        grid = grid.convertToFormat(QImage.Format_ARGB32)
        bits = grid.bits()
        bits.setsize(grid.sizeInBytes())
        data = bytearray(bits.asstring(grid.sizeInBytes()))
        for i in range(0, len(data), 4):
            if data[i + 3] < 112:
                data[i:i + 4] = b"\0\0\0\0"
            else:
                data[i:i + 3] = data[i:i + 3].translate(_TONES)
                data[i + 3] = 255
        bits[:] = bytes(data)

    def position(key):
        p = transforms[key].map(QPointF()) * (size / CELL)
        return round(p.x()), round(p.y() + shift * size / CELL)

    painter = QPainter(grid)
    for c in clip.get("motion", []):
        if c["kind"] != "ink":
            continue
        x, y = position(c["bone"])
        u, v = position(c["joint"])
        width = c["width"]
        _, border, fill, shine = PALETTES[c["palette"]]
        for color, thickness, offset in ((border, width + 2, 0), (fill, width, 0),
                                         (shine, 1, -(width // 3))):
            painter.setPen(QPen(QColor(color), thickness, Qt.SolidLine, Qt.RoundCap))
            if (x, y) == (u, v):
                painter.drawPoint(x + offset, y + offset)
            else:
                painter.drawLine(x + offset, y + offset, u + offset, v + offset)
    painter.end()
    return grid.scaled(CELL, CELL, Qt.IgnoreAspectRatio, Qt.FastTransformation)
