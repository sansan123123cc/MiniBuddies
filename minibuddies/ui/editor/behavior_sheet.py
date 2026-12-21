"""Pick a cell in a shared, evenly spaced PNG sheet."""

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from minibuddies.ui.editor.rig_layers import finish
from minibuddies.ui.editor.widgets import spin


class SheetPreview(QWidget):
    def __init__(self, dialog):
        super().__init__()
        self.dialog = dialog
        self.setMinimumSize(240, 240)
        self.setCursor(Qt.PointingHandCursor)

    def target(self):
        image = self.dialog.image
        scale = min(self.width() / image.width(), self.height() / image.height())
        w, h = image.width() * scale, image.height() * scale
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#30293e"))
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        target = self.target()
        p.drawImage(target, self.dialog.image)
        cols, rows, selected = self.dialog.selection()
        w, h = target.width() / cols, target.height() / rows
        p.translate(target.topLeft())
        p.setPen(QPen(QColor("#aaa1bb"), 1))
        for i in range(cols * rows):
            p.drawRect(QRectF(i % cols * w, i // cols * h, w, h))
        p.setPen(QPen(QColor("#60fcdb"), 3))
        p.drawRect(QRectF(selected % cols * w, selected // cols * h, w, h).adjusted(2, 2, -2, -2))
        p.end()

    def mousePressEvent(self, event):
        pos = QPointF(event.pos())
        dst = self.target()
        if dst.contains(pos):
            cols, rows, _ = self.dialog.selection()
            x = min(cols - 1, int(cols * (pos.x() - dst.x()) / dst.width()))
            y = min(rows - 1, int(rows * (pos.y() - dst.y()) / dst.height()))
            self.dialog.number.setValue(y * cols + x + 1)


class SheetDialog(QDialog):
    def __init__(self, parent, image):
        super().__init__(parent)
        self.image = image
        self.setWindowTitle("표정·소품 시트에서 선택")
        self.resize(550, 600)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("가로·세로 칸 수를 맞추고 사용할 그림을 눌러 주세요."))
        fields = QHBoxLayout()
        self.cols = spin(1, min(12, image.width()), 3, " 칸")
        self.rows = spin(1, min(12, image.height()), 3, " 칸")
        self.number = spin(1, 9, 1, " 번")
        self.preview = SheetPreview(self)
        for title, field in (("가로", self.cols), ("세로", self.rows), ("선택", self.number)):
            fields.addWidget(QLabel(title))
            fields.addWidget(field)
            field.valueChanged.connect(self.refresh)
        layout.addLayout(fields)
        layout.addWidget(self.preview, 1)
        self.refresh()
        finish(layout, self)

    def refresh(self, *_):
        self.number.setMaximum(self.cols.value() * self.rows.value())
        self.preview.update()

    def selection(self):
        return [self.cols.value(), self.rows.value(), self.number.value() - 1]
