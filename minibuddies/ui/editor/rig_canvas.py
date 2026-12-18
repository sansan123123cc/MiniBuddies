"""Interactive preview for the character rig editor."""

from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from minibuddies.plugins.packs import CELL, sprite_bounds


class RigCanvas(QWidget):
    selected = pyqtSignal(str)
    moved = pyqtSignal(str, QPointF)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(200, 200)
        self.renderer = None
        self.clip = None
        self.tick = 0
        self.highlight = None
        self.show_bones = True
        self.preview_frame = False
        self.prepared = {}
        self.drawing_view = "mixed"
        self.ground = None
        self.drag = None

    def stage(self):
        side = max(1, min(self.width(), self.height()) - 22)
        return QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)

    def point(self, event):
        stage = self.stage()
        return (event.localPos() - stage.topLeft()) * (CELL / stage.width())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#292434"))
        stage = self.stage()
        painter.fillRect(stage, QColor("#393143"))
        painter.translate(stage.topLeft())
        painter.scale(stage.width() / CELL, stage.height() / CELL)
        painter.setClipRect(QRectF(0, 0, CELL, CELL))
        painter.setPen(QPen(QColor("#493d52"), 0))
        for point in range(32, CELL, 32):
            painter.drawLine(point, 0, point, CELL)
            painter.drawLine(0, point, CELL, point)
        if self.renderer:
            poses = self.renderer.poses(self.clip, self.tick)
            mixed = self.clip and self.clip.get("drawings") and self.drawing_view != "parts"
            pixel = self.clip and self.clip.get("pixel")
            if self.preview_frame or mixed or pixel:
                if mixed:
                    overlay = self.drawing_view == "overlay" and not self.preview_frame
                    image = self.prepared.get(self.tick) if self.preview_frame else None
                    if image is None:
                        image = self.renderer.frame(self.clip, self.tick,
                                                    originals_only=overlay or self.drawing_view == "drawings")
                elif pixel:
                    image = self.renderer.frame(self.clip, self.tick)
                else:
                    image = self.renderer.render(poses)
                offset = 0
                if self.preview_frame and self.ground is not None and (bounds := sprite_bounds(image)):
                    offset = (self.ground - bounds["bottom"]) * CELL
                painter.setRenderHint(QPainter.SmoothPixmapTransform, not pixel)
                painter.drawImage(QPointF(0, offset), image)
                if not self.preview_frame:
                    if mixed and overlay:
                        painter.setOpacity(0.48)
                        self.renderer.paint(painter, poses)
                        painter.setOpacity(1.0)
                    if self.show_bones:
                        self.paint_bones(painter, self.renderer.world_transforms(poses))
            else:
                transforms = self.renderer.paint(painter, poses)
                if self.show_bones:
                    self.paint_bones(painter, transforms)
        painter.end()

    def paint_bones(self, painter, transforms):
        joints = {key: transform.map(QPointF()) for key, transform in transforms.items()}
        for key, bone in self.renderer.bones.items():
            parent = bone.get("parent")
            color = QColor("#ffafd2" if key == self.highlight else "#c4b0ff")
            painter.setPen(QPen(color, 1.4))
            if parent is not None:
                painter.drawLine(joints[parent], joints[key])
            painter.setBrush(QColor("#3b3147"))
            radius = 4.5 if key == self.highlight else 3
            painter.drawEllipse(joints[key], radius, radius)

    def mousePressEvent(self, event):
        self.drag = None
        if event.button() != Qt.LeftButton or self.preview_frame or not self.show_bones or not self.renderer:
            return
        point = self.point(event)
        transforms = self.renderer.transforms(self.clip, self.tick)
        joints = {key: transform.map(QPointF()) for key, transform in transforms.items()}
        if not joints:
            return
        chosen = min(reversed(joints), key=lambda key: (joints[key] - point).manhattanLength())
        if (joints[chosen] - point).manhattanLength() * self.stage().width() / CELL > 12:
            return
        self.selected.emit(chosen)
        self.drag = (chosen, joints[chosen] - point)

    def mouseMoveEvent(self, event):
        if self.drag is None or not event.buttons() & Qt.LeftButton:
            return
        key, offset = self.drag
        point = self.point(event) + offset
        parent = self.renderer.bones[key].get("parent")
        if parent:
            transform = self.renderer.transforms(self.clip, self.tick)[parent]
            point = transform.inverted()[0].map(point)
        self.moved.emit(key, point)

    def mouseReleaseEvent(self, event):
        self.drag = None
