"""Render an assembled rig. Keep accessories bound to the *solved* hand."""

from dataclasses import dataclass
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QImage, QPainter

from minibuddies.authoring.rig_mesh import paint_mesh
from minibuddies.plugins.packs import CELL, sprite_bounds
from minibuddies.behaviors.face_region import expression_texture
from minibuddies.behaviors.rig_surface import surface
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
    backend: str = "cpu"


def draw_face(painter, pose, matrix, item):
    sk = pose.sk
    head = sk.bones[sk.roles["head"]]
    ref = sk.rects[head["part"]]
    rect = sk.rects[item["part"]]
    painter.save()
    painter.setWorldTransform(matrix, True)
    if "region" in item:
        painter.translate(-head["pivot_x"], -head["pivot_y"])
        texture = expression_texture(sk, head, item)
        offsets = pose.parts[head["id"]].get("warp", ())
        paint_mesh(painter, texture, sk.renderer.controls.get("meshes", {}).get(head["id"]), offsets)
        painter.restore()
        return
    painter.translate(ref.center() - QPointF(head["pivot_x"], head["pivot_y"]))
    painter.rotate(item.get("angle", 0))
    scale = ref.height() / rect.height() * item.get("size", 100) / 100
    painter.scale(scale, scale)
    anchor = rect.topLeft() + QPointF(rect.width() * item.get("x", 50) / 100, rect.height() * item.get("y", 50) / 100)
    mesh = sk.renderer.controls.get("meshes", {}).get(head["id"])
    offsets = pose.parts[head["id"]].get("warp")
    if mesh and offsets:
        painter.translate(-anchor)
        paint_mesh(painter, sk.renderer.images[item["part"]], mesh, offsets)
    else:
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
    def before(key):
        if key == arm and item and not item.get("front"):
            draw_prop(painter, pose, transforms, item)

    custom = {}
    if head and expression and sk.bones[head].get("part"):
        custom[head] = lambda p: draw_face(p, pose, transforms[head], expression)
    sk.renderer.paint_layers(painter, parts, transforms, live=True, custom=custom, before=before if item else None)
    if item and (item.get("front") or not arm):
        draw_prop(painter, pose, transforms, item)


def render_pose(pose, *, resolution=None, backend=None):
    # For prone poses the back, hands or knees carry weight. Measure the
    # rotated parts before cutting the final cell, preserving the model scale.
    pad = 48 if pose.align else 0
    edge = CELL + pad * 2
    item = pose.sk.art.get(pose.prop)
    overhead = 0
    if item and pose.prop in ("umbrella", "balloon"):
        # A constant extent per prop avoids resizing the window on every sway.
        overhead = min(CELL, round(item.get("size", 36) * pose.sk.unit * .8))
    options = pose.sk.renderer.controls
    factor = (resolution or options.get("resolution", CELL)) // CELL
    scale = max(2, factor)

    def paint(painter):
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.scale(scale, scale)
        painter.translate(pad, pad + overhead)
        draw_pose(painter, pose)

    image, used = surface(edge*scale, (edge+overhead)*scale, paint, backend or options.get("backend", "cpu"))
    # Contact geometry is always expressed in the original 256px coordinate system.
    small = image.scaled(edge, edge + overhead, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if factor == 1:
        image = small
    offset = (0, 0)
    if pad:
        rect = ink(small)
        x = min(max(pad, rect.right() - CELL + 3), rect.left() - 3)
        left, top = round(x), round(rect.bottom() - pose.sk.floor - overhead)
        offset = (pad - left, pad - top)
        small = small.copy(left, top, CELL, CELL + overhead)
        image = small if factor == 1 else image.copy(left*factor, top*factor, CELL*factor, (CELL+overhead)*factor)
    if overhead:
        rect = ink(small).translated(0, -overhead)
        bounds = dict(left=rect.left() / CELL, right=rect.right() / CELL,
                      top=rect.top() / CELL, bottom=rect.bottom() / CELL)
    else:
        bounds = sprite_bounds(small)
    return Visual(image, bounds, pose, overhead=overhead, offset=offset, backend=used)
