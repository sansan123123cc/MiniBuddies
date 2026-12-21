"""Render an assembled rig. Keep accessories bound to the *solved* hand."""

from dataclasses import dataclass
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QImage, QPainter

from minibuddies.plugins.packs import CELL, sprite_bounds
from minibuddies.behaviors.skeleton import ink


@dataclass
class Visual:
    image: QImage
    bounds: dict
    pose: object = None
    pixel: bool = False
    # Transparent room above the logical 256px cell. Never scale the body to fit a prop.
    overhead: int = 0
    # Logical translation after aligning a seated or prone pose to its support.
    offset: tuple = (0, 0)


def draw_face(painter, pose, matrix, item):
    sk = pose.sk
    head = sk.bones[sk.roles["head"]]
    ref = sk.rects[head["part"]]
    rect = sk.rects[item["part"]]
    painter.save()
    painter.setWorldTransform(matrix, True)
    painter.translate(ref.center() - QPointF(head["pivot_x"], head["pivot_y"]))
    painter.rotate(item.get("angle", 0))
    scale = ref.height() / rect.height() * item.get("size", 100) / 100
    painter.scale(scale, scale)
    anchor = rect.topLeft() + QPointF(rect.width() * item.get("x", 50) / 100, rect.height() * item.get("y", 50) / 100)
    painter.drawImage(-anchor, sk.renderer.images[item["part"]])
    painter.restore()


def draw_prop(painter, pose, transforms, item):
    painter.save()
    painter.setWorldTransform(pose.prop_transform(item, transforms), True)
    painter.drawImage(QPointF(), pose.sk.renderer.images[item["part"]])
    painter.restore()


def draw_pose(painter, pose):
    sk = pose.sk
    transforms = pose.world()
    parts = pose.parts
    head = sk.roles.get("head")
    expression = sk.art.get(pose.face)
    item = sk.art.get(pose.prop)
    arm = sk.roles.get(pose.grip)
    for key in sorted(parts, key=lambda k: parts[k].get("draw_rank", parts[k]["layer"])):
        if key == arm and item and not item.get("front"):
            draw_prop(painter, pose, transforms, item)
        if key == head and expression and sk.bones[head].get("part"):
            draw_face(painter, pose, transforms[key], expression)
        else:
            sk.renderer.paint_part(painter, parts, transforms, key, live=True)
    if item and (item.get("front") or not arm):
        draw_prop(painter, pose, transforms, item)


def render_pose(pose):
    # For prone poses the back, hands or knees carry weight. Measure the
    # rotated parts before cutting the final cell, preserving the model scale.
    pad = 48 if pose.align else 0
    edge = CELL + pad * 2
    item = pose.sk.art.get(pose.prop)
    overhead = 0
    if item and pose.prop in ("umbrella", "balloon"):
        # A constant extent per prop avoids resizing the window on every sway.
        overhead = min(CELL, round(item.get("size", 36) * pose.sk.unit * .8))
    image = QImage(edge * 2, (edge + overhead) * 2, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    try:
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.scale(2, 2)
        painter.translate(pad, pad + overhead)
        draw_pose(painter, pose)
    finally:
        painter.end()
    image = image.scaled(edge, edge + overhead, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    offset = (0, 0)
    if pad:
        rect = ink(image)
        x = min(max(pad, rect.right() - CELL + 3), rect.left() - 3)
        left, top = round(x), round(rect.bottom() - pose.sk.floor - overhead)
        offset = (pad - left, pad - top)
        image = image.copy(left, top, CELL, CELL + overhead)
    if overhead:
        rect = ink(image).translated(0, -overhead)
        bounds = dict(left=rect.left() / CELL, right=rect.right() / CELL,
                      top=rect.top() / CELL, bottom=rect.bottom() / CELL)
    else:
        bounds = sprite_bounds(image)
    return Visual(image, bounds, pose, overhead=overhead, offset=offset)
