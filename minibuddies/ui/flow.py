"""왼쪽부터 채우고 모자라면 다음 줄로 (칩·단추 줄). 좁은 창에서 오른쪽이 안 잘리게"""

from PyQt5.QtCore import QPoint, QRect, QSize, Qt
from PyQt5.QtWidgets import QLayout


class FlowLayout(QLayout):
    def __init__(self, gap=6):
        super().__init__(); self.it = []; self.gap = gap; self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, x):
        self.it.append(x)

    def count(self):
        return len(self.it)

    def itemAt(self, i):
        return self.it[i] if 0 <= i < len(self.it) else None

    def takeAt(self, i):
        return self.it.pop(i) if 0 <= i < len(self.it) else None

    def expandingDirections(self):
        return Qt.Orientations(Qt.Orientation(0))

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self.lay(QRect(0, 0, w, 0), False)

    def setGeometry(self, r):
        super().setGeometry(r); self.lay(r, True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for x in self.it:
            s = s.expandedTo(x.minimumSize())
        return s

    def lay(self, r, put):
        x, y, row = r.x(), r.y(), 0
        for i in self.it:
            if i.isEmpty():
                continue
            s = i.sizeHint()
            if x > r.x() and x + s.width() > r.right() + 1:
                x = r.x(); y += row + self.gap; row = 0
            if put:
                i.setGeometry(QRect(QPoint(x, y), s))
            x += s.width() + self.gap; row = max(row, s.height())
        return y + row - r.y()
