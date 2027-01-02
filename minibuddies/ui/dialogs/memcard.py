"""'램 뭐가 먹어?' 결과: 펫 머리 위 작은 막대 표 (기획안 6탄 ④)."""

from PyQt5.QtCore import QPoint, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from minibuddies.ui import theme as th

QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:9.5pt;color:#4a2f40;background:transparent;}
QLabel#hd{font-weight:bold;font-size:10.5pt;color:#3f2735;} QLabel#sub{color:#7d6573;font-size:8.5pt;} QLabel#n{color:#5a3a4c;font-weight:bold;}
QPushButton#x{background:transparent;border:none;color:#7d6573;font-size:11pt;padding:0 4px;} QPushButton#x:hover{color:#5a3a4c;}
"""


class _Bar(QWidget):
    def __init__(self, frac, mine):
        super().__init__(); self.frac, self.mine = max(0.015, min(1.0, frac)), mine
        self.setFixedHeight(11); self.setMinimumWidth(th.px(150))

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        p.setBrush(th.bg(QColor("#fbe3ee"))); p.drawRoundedRect(QRectF(0, 1, self.width(), 9), 4.5, 4.5)
        p.setBrush(th.bg(QColor("#9b8ad6" if self.mine else "#e86a9b"))); p.drawRoundedRect(QRectF(0, 1, max(9, self.width() * self.frac), 9), 4.5, 4.5)


class MemCard(QWidget):
    def __init__(self, app, b, d, life_ms=45000):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        from minibuddies.controllers.quickdo import gb
        old = getattr(app, "mem_card", None)
        try:
            old and old.close()
        except RuntimeError:
            pass
        self.app, self.b = app, b
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(QSS); self.setFixedWidth(th.px(400))
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 14, 24); v.setSpacing(8)
        hd = QHBoxLayout(); v.addLayout(hd)
        h = QLabel("📊 " + d["say"]); h.setObjectName("hd"); h.setWordWrap(True); hd.addWidget(h, 1)
        x = QPushButton("✕"); x.setObjectName("x"); x.clicked.connect(self.close); hd.addWidget(x, 0, Qt.AlignTop)
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(5); g.setColumnStretch(1, 1); v.addLayout(g)
        top = max([n for _n, n, _m in d["rows"]] or [1])
        for i, (name, n, mine) in enumerate(d["rows"]):
            lb = QLabel(name if len(name) <= 14 else name[:13] + "…"); lb.setToolTip(name); g.addWidget(lb, i, 0)
            g.addWidget(_Bar(n / top, mine), i, 1, Qt.AlignVCenter)
            s = QLabel(gb(n)); s.setObjectName("n"); g.addWidget(s, i, 2, Qt.AlignRight)
        t = f"전체 {d['total'] / 1073741824:.0f}GB 중 {d['used'] / 1073741824:.0f}GB 쓰는 중" if d["total"] else ""
        t += (" · " if t else "") + f"못 잰 것 {d['miss']}개" if d["miss"] else ""
        if t:
            s = QLabel(t); s.setObjectName("sub"); v.addWidget(s)
        if b.bubble is not None and not b.bubble.sticky:          # 말하던 말풍선과 겹치지 않게
            b.bubble.close(); b.bubble = None
        b.set("surprise", 30) if b.surface else None
        self.adjustSize(); self.place(); self.show()
        self.t = QTimer(self, timeout=self.place); self.t.start(120)
        QTimer.singleShot(life_ms, self._end)

    def _end(self):
        try:
            self.close()
        except RuntimeError:
            pass

    def place(self):
        b = self.b
        if b not in self.app.buddies or not b.isVisible():
            self.close(); return
        sc = b.scr()
        x = max(sc.left() + 4, min(int(b.cx - self.width() / 2), sc.right() - self.width() - 4))
        y = max(sc.top() + 4, int(b.fy + b.S * 0.12 - self.height()))
        if self.pos() != QPoint(x, y):
            self.move(x, y)

    def paintEvent(self, e):
        from minibuddies.controllers.askbox import bubble_path
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = bubble_path(self.width(), self.height())
        p.fillPath(path, th.bg(QColor(255, 255, 255, 250))); p.setPen(QPen(th.edge(), 2)); p.drawPath(path)
