"""Full sprite keys, and skinning for drawings without separated parts."""

from bisect import bisect_right
from math import hypot
from statistics import median

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QImage, QPainter, QTransform

from minibuddies.authoring.rig_deform import paint_triangle
from minibuddies.plugins.packs import CELL, sprite_bounds
from minibuddies.plugins.scenes import MAX_RIG_STEPS, integer


def validate_drawings(clip, frames):
    drawings = clip.get("drawings", [])
    if not isinstance(drawings, list) or len(drawings) > MAX_RIG_STEPS:
        raise ValueError(f"동작마다 원화는 최대 {MAX_RIG_STEPS}장까지 지정할 수 있어요.")
    previous = -1
    for item in drawings:
        if not isinstance(item, dict) or item.get("mode", "parts") not in ("parts", "skin", "tween", "hold"):
            raise ValueError("원화 사이를 채울 방식을 확인하세요.")
        previous = integer(item.get("at"), previous + 1, clip["ticks"] - 1, "원화 시점")
        number = integer(item.get("frame"), 0, 9999, "원화 번호")
        if frames is not None and number not in frames:
            raise ValueError(f"{clip['name']}의 원화 {number}번이 캐릭터 프레임에 없어요.")


def neighbors(clip, tick):
    keys = clip.get("drawings", ()) if clip else ()
    i = bisect_right(keys, tick, key=lambda item: item["at"])
    return (keys[i - 1] if i else None, keys[i] if i < len(keys) else None)


def drawing_at(clip, tick, *, originals_only=False):
    """Return a source frame number or None if the rig should draw this tick."""
    left, right = neighbors(clip, tick)
    if left is None:
        return right["frame"] if right else None
    if not right or tick == left["at"] or originals_only or left.get("mode") == "hold":
        return left["frame"]
    return None


def skin_source(clip, tick):
    left, right = neighbors(clip, tick)
    if left and right and left.get("mode") == "skin" and tick > left["at"]:
        return left if tick - left["at"] < right["at"] - tick else right
    return None


def tween_pair(clip, tick):
    left, right = neighbors(clip, tick)
    if left and right and left.get("mode") == "tween" and tick > left["at"]:
        return left, right
    return None


def bind_grid(image, transforms):
    """Keep the influence of each joint local to its neighborhood on the sprite."""
    bounds = sprite_bounds(image)
    if not bounds:
        raise ValueError("원화에서 보이는 부분을 찾지 못했어요.")
    joints = [(key, matrix.map(QPointF()), matrix.inverted()[0]) for key, matrix in transforms.items()]

    def vertex(x, y):
        point = QPointF(x, y)
        weights = []
        for name, center, inverse in joints:
            delta = point - center
            distance = QPointF.dotProduct(delta, delta)
            if distance < 56 ** 2:
                weight = ((1 - distance / 56 ** 2) / (distance + 14 ** 2)) ** 2
                weights.append((name, inverse.map(point), weight))
        total = sum(w for _, _, w in weights) + 1 / (38 ** 4)
        return point, [(name, local, weight / total) for name, local, weight in weights]

    def axis(start, end):
        return range(max(0, int(bounds[start] * CELL) // 16 - 1) * 16,
                     min(CELL, (int(bounds[end] * CELL) // 16 + 2) * 16) + 1, 16)

    return [[vertex(x, y) for x in axis("left", "right")] for y in axis("top", "bottom")]


def skin_image(image, grid, bind, transforms):
    """Apply the interpolated bone transforms, without cross-fading two silhouettes."""
    # A flat drawing cannot reveal hidden surfaces. Limit local pulls instead of
    # rotating the entire neighborhood of a wrist, including the face behind it.
    moves = {k: transforms[k].map(QPointF()) - matrix.map(QPointF()) for k, matrix in bind.items()}
    base = QPointF(median(v.x() for v in moves.values()), median(v.y() for v in moves.values()))

    def limited(vector, radius):
        length = hypot(vector.x(), vector.y())
        return vector * (radius / length) if length > radius else vector

    def move(vertex):
        point, weights = vertex
        rest = point + base
        moved = QPointF(rest)
        for key, local, weight in weights:
            turn = transforms[key].map(local) - point - moves[key]
            delta = moves[key] - base + limited(turn, 4)
            moved += limited(delta, 12) * weight
        return moved

    # The input is already a 256px sprite. Sampling it twice blurs even stationary features.
    output = QImage(CELL, CELL, QImage.Format_ARGB32_Premultiplied)
    output.fill(Qt.transparent)
    painter = QPainter(output)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    identity = QTransform()
    try:
        previous = None
        for row in grid:
            current = [(v[0], move(v)) for v in row]
            if previous is not None:
                for i in range(len(row) - 1):
                    a, b = previous[i], previous[i + 1]
                    c, d = current[i], current[i + 1]
                    paint_triangle(painter, image, identity, (a[0], b[0], c[0]), (a[1], b[1], c[1]))
                    paint_triangle(painter, image, identity, (d[0], c[0], b[0]), (d[1], c[1], b[1]))
            previous = current
    finally:
        painter.end()
    return output
