"""왼쪽부터 채우고 모자라면 다음 줄로 (칩·단추 줄). 좁은 창에서 오른쪽이 안 잘리게"""

from PyQt5.QtCore import QPoint, QRect, QSize, Qt
from PyQt5.QtWidgets import QGridLayout, QLayout, QSizePolicy, QWidget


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
        m = self.contentsMargins(); return s + QSize(m.left() + m.right(), m.top() + m.bottom())

    def lay(self, r, put):
        m = self.contentsMargins(); r = r.adjusted(m.left(), m.top(), -m.right(), -m.bottom()); x, y, row = r.x(), r.y(), 0
        for i in self.it:
            if i.isEmpty():
                continue
            s = i.sizeHint()
            if x > r.x() and x + s.width() > r.right() + 1:
                x = r.x(); y += row + self.gap; row = 0
            if put:
                i.setGeometry(QRect(QPoint(x, y), s))
            x += s.width() + self.gap; row = max(row, s.height())
        return y + row - r.y() + m.top() + m.bottom()


class Cards(QWidget):
    """같은 너비 상자들. 창이 좁거나 글자가 크면 3줄 → 2줄 → 1줄로 (상자 하나가 least 보다 좁아지지 않게)"""
    def __init__(self, most=3, least=250, gap=8):
        super().__init__(); self.most, self.least, self.cols, self.it = most, least, 0, []
        self.g = QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(gap)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

    def add(self, w):
        self.it.append(w); self.put(self.cols or self.most, True)

    def put(self, n, force=False):
        if n == self.cols and not force:
            return
        for w in self.it:
            self.g.removeWidget(w)
        for i, w in enumerate(self.it):
            self.g.addWidget(w, i // n, i % n)
        for c in range(self.most):
            self.g.setColumnStretch(c, 1 if c < n else 0)
        self.cols = n; self.updateGeometry()

    def resizeEvent(self, e):
        super().resizeEvent(e); gap = self.g.spacing()
        self.put(max(1, min(self.most, (self.width() + gap) // (self.least + gap))))
