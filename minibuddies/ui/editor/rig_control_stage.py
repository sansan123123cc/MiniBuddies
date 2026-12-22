"""The parameter inspector renders live poses and edits the same texture lattice."""
from math import hypot

from PyQt5.QtCore import QLineF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QTransform
from PyQt5.QtWidgets import QWidget

from minibuddies.authoring.rig_mesh import lattice


class ControlStage(QWidget):
    drag = pyqtSignal(int, int, int)
    drag_start = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(276, 244)
        self.setMouseTracking(True)
        self.visual = self.grid = self.plane = self.point = None
        self.focus = False
        self.stroke = None
        self.target = ""
        self.error = ""
        self.nodes = []
        self.setAccessibleName("세부 리깅 미리보기")

    def display(self, visual, key, grid, focus):
        self.visual, self.grid, self.focus, self.target = visual, grid, focus, key
        self.plane = None
        self.nodes = []
        self.error = ""
        self.update()

    def fail(self, error):
        self.visual = None
        self.nodes = []
        self.error = str(error)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        try:
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            p.fillRect(self.rect(), QColor("#30293e"))
            if not self.visual:
                p.setPen(QColor("#ffdae9"))
                p.drawText(self.rect().adjusted(20, 10, -20, -10), Qt.AlignCenter | Qt.TextWordWrap,
                           self.error or "미리 볼 파츠를 연결하세요.")
                return
            v = self.visual
            actor = QRectF(0, -v.overhead, 256, 256+v.overhead)
            pose = v.pose
            key = self.target
            center = actor.center()
            size = max(actor.width(), actor.height())
            bounds = None
            if pose and key in pose.parts:
                part = pose.parts[key]
                b = pose.sk.bones[key]
                image = pose.sk.renderer.images.get(part.get("part"))
                if image:
                    local = QTransform.fromTranslate(-b["pivot_x"], -b["pivot_y"])
                    plane = local * pose.world()[key] * QTransform.fromTranslate(*v.offset)
                    bounds = plane.mapRect(QRectF(image.rect()))
                    if self.focus:
                        center = bounds.center()
                        size = max(12., bounds.width(), bounds.height()) * 1.23
            k = min(self.width()-22, self.height()-22) / size
            p.translate(self.width()/2, self.height()/2)
            p.scale(k, k)
            p.translate(-center)
            if pose and (self.focus or 256*k > v.image.width()):
                from minibuddies.behaviors.paint import draw_pose
                p.save()
                p.translate(*v.offset)
                draw_pose(p, pose)
                p.restore()
            else:
                p.drawImage(actor, v.image)
            if self.grid and bounds:
                _, moved = lattice(self.grid, image.width(), image.height(), part.get("warp", ()))
                self.plane = plane * p.worldTransform()
                self.image_size = image.width(), image.height()
                self.nodes = [self.plane.map(pt) for pt in moved]
                p.resetTransform()
                p.setPen(QPen(QColor(102, 255, 228, 148), 1.15))
                cols = self.grid["cols"]+1
                for i, pt in enumerate(self.nodes):
                    if i >= cols:
                        p.drawLine(QLineF(self.nodes[i-cols], pt))
                    if i % cols:
                        p.drawLine(QLineF(self.nodes[i-1], pt))
                p.setPen(QPen(QColor("#30293e"), 1.15))
                for i, pt in enumerate(self.nodes):
                    p.setBrush(QColor("#fff18c" if i == self.point else "#7ff5e2"))
                    radius = 5. if i == self.point else 3.2
                    p.drawEllipse(pt, radius, radius)
        finally:
            p.end()

    def mousePressEvent(self, e):
        if not self.nodes or self.plane is None or e.button() != Qt.LeftButton:
            return
        pos = e.localPos()
        def distance(i):
            delta = self.nodes[i] - pos
            return hypot(delta.x(), delta.y())
        idx = min(range(len(self.nodes)), key=distance)
        if distance(idx) > 13.:
            return
        inverse, valid = self.plane.inverted()
        if valid:
            self.point = idx
            self.drag_start.emit(idx)
            self.stroke = inverse, inverse.map(pos), self.image_size
            self.update()

    def mouseMoveEvent(self, e):
        if self.stroke and self.point is not None:
            inverse, anchor, (width, height) = self.stroke
            delta = inverse.map(e.localPos()) - anchor
            self.drag.emit(self.point, round(1000*delta.x()/width), round(1000*delta.y()/height))

    def mouseReleaseEvent(self, e):
        self.stroke = None
