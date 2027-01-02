"""진짜 화면 위에 바로 칠하기: 모니터마다 살짝 어두운 판을 한 장씩 덮고, 끌어서 못 가는 곳을 칠하거나 집을 놓음.

paint_start(app, 구역, 집, 끝(구역, 집 | None)) — [다 했어요]/Enter 면 새 값, Esc/[그만두기]면 None 을 넘김. 좌표는 모니터마다 비율(cfg.zones 와 같음)
아래끝이 바닥 가까이면 바닥까지 붙임(SNAP) — 조금 띄워 칠하면 바닥 길이 안 막혀서
"""

import copy

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QBrush, QColor, QCursor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies.ui import theme as th

SNAP = .9
QSS = """
QFrame#bar{background:#fffafc;border:2px solid #e86a9b;border-radius:16px;} QLabel{color:#4a3a44;font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:11pt;font-weight:bold;} QLabel#s{color:#7d6573;font-size:9.5pt;font-weight:normal;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:10px;padding:7px 14px;font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10.5pt;} QPushButton:hover{background:#f7cfe0;}
QPushButton:checked{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;} QPushButton#pri{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}
"""


def tidy(zs, z):
    """새로 칠한 z 를 더함: 바닥 가까이면 바닥까지, 통째로 덮인 예전 것은 뺌"""
    x, y, w, h = z
    if y + h >= SNAP:
        h = 1 - y
    z = [round(v, 4) for v in (x, y, w, h)]; e = .005
    return [o for o in zs if not (o[0] >= x - e and o[1] >= y - e and o[0] + o[2] <= x + w + e and o[1] + o[3] <= y + h + e)] + [z]


class Sheet(QWidget):
    """모니터 하나를 덮는 판"""

    def __init__(self, job, sc):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint); self.job, self.sc = job, sc; self.now = None; self.hot = None
        self.setAttribute(Qt.WA_TranslucentBackground); self.setGeometry(sc.geometry()); self.setMouseTracking(True); self.setCursor(Qt.CrossCursor)

    def zs(self):
        return self.job.zones.get(self.sc.name(), [])

    def px(self, z):
        return QRectF(z[0] * self.width(), z[1] * self.height(), z[2] * self.width(), z[3] * self.height())

    def hit(self, p):
        return next((i for i in range(len(self.zs()) - 1, -1, -1) if self.px(self.zs()[i]).contains(QPointF(p))), None)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), QColor(20, 8, 24, 70)); f = QFont("Malgun Gothic"); f.setPixelSize(15); f.setBold(True); p.setFont(f)
        for i, z in enumerate(self.zs() + ([self.now] if self.now else [])):
            q = self.px(z); hot = i == self.hot and self.job.tool == "del"; p.setPen(QPen(QColor("#ffffff") if hot else QColor("#ff4f70"), 3)); p.setBrush(QColor(255, 79, 112, 120 if hot else 80)); p.drawRoundedRect(q, 10, 10); p.setPen(Qt.NoPen); p.setBrush(QBrush(QColor(255, 79, 112, 130), Qt.BDiagPattern)); p.drawRoundedRect(q, 10, 10)
            low = z[1] + z[3] >= SNAP; t = "누르면 지워요" if hot else "여기는 안 가요" if low else "위쪽만 막혀요. 바닥까지 칠하면 걸어서도 못 가요"
            if q.width() > 130 and q.height() > 34:
                r = QRectF(q.x() + 6, q.y() + 8, q.width() - 12, 44); p.setPen(QColor("white")); p.drawText(r, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, t)
        h = self.job.home
        if h and h["mon"] == self.sc.name():
            g = self.sc.availableGeometry(); y = g.bottom() - self.sc.geometry().top(); f.setPixelSize(54); p.setFont(f); x = h["x"] * self.width(); p.setPen(QColor("white")); p.drawText(QRectF(x - 50, y - 76, 100, 74), Qt.AlignCenter, "🏠")

    def mousePressEvent(self, e):
        j, i = self.job, self.hit(e.pos()); x, y = e.x() / self.width(), e.y() / self.height()
        if e.button() == Qt.RightButton or j.tool == "del":
            if i is not None:
                self.zs().pop(i)
            elif j.home and j.home["mon"] == self.sc.name() and abs(j.home["x"] - x) < .04:
                j.home = None
            self.hot = None; j.refresh()
        elif j.tool == "home":
            j.home = {"mon": self.sc.name(), "x": round(min(.97, max(.03, x)), 3)}; j.refresh()
        else:
            self.a = (x, y); self.now = [x, y, 0, 0]

    def mouseMoveEvent(self, e):
        if self.now is not None:
            x, y = min(1, max(0, e.x() / self.width())), min(1, max(0, e.y() / self.height())); a, b = self.a; self.now = [min(x, a), min(y, b), abs(x - a), abs(y - b)]
        self.hot = self.hit(e.pos()); self.update()

    def mouseReleaseEvent(self, e):
        self.mouseMoveEvent(e); z, self.now = self.now, None        # 빨리 그으면 마지막 움직임이 안 올 수 있음
        if z and z[2] * self.width() > 30 and z[3] * self.height() > 30:
            self.job.zones[self.sc.name()] = tidy(self.zs(), z)
        self.job.refresh()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.job.end(False)
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.job.end(True)

    def closeEvent(self, e):                                     # Alt+F4 로 한 장만 닫혀도 다 같이
        super().closeEvent(e); self.job.end(False)


class Job:
    def __init__(self, app, zones, home, then):
        self.app, self.then = app, then; self.zones, self.home, self.tool, self.over = copy.deepcopy(zones), copy.deepcopy(home), "zone", False; self.sheets = [Sheet(self, s) for s in QApplication.screens()]
        for s in self.sheets:
            s.show()
        on = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen(); top = next((s for s in self.sheets if s.sc is on or s.sc.name() == on.name()), self.sheets[0]); self.make_bar(top); top.raise_(); top.activateWindow(); top.setFocus()

    def make_bar(self, sheet):
        b = self.bar = QFrame(sheet); b.setObjectName("bar"); b.setStyleSheet(QSS); b.setCursor(Qt.ArrowCursor); v = QVBoxLayout(b); v.setContentsMargins(18, 12, 18, 14); v.setSpacing(8); self.t = QLabel("펫이 안 갔으면 하는 곳을 끌어서 칠하세요"); v.addWidget(self.t); h = QHBoxLayout(); h.setSpacing(7); v.addLayout(h); self.g = QButtonGroup(b)
        for k, n in (("zone", "🚫 칠하기"), ("home", "🏠 집 놓기"), ("del", "🧽 지우기")):
            x = QPushButton(n); x.setCheckable(True); x.setChecked(k == "zone"); x.setFocusPolicy(Qt.NoFocus); x.clicked.connect(lambda _c=False, k=k: self.pick(k)); self.g.addButton(x); h.addWidget(x)
        c = QPushButton("모두 지우기"); c.setFocusPolicy(Qt.NoFocus); c.clicked.connect(lambda _c=False: self.wipe()); h.addWidget(c); h.addSpacing(18)
        for n, ok in (("그만두기", False), ("다 했어요", True)):
            x = QPushButton(n); x.setObjectName("pri" if ok else ""); x.setFocusPolicy(Qt.NoFocus); x.clicked.connect(lambda _c=False, ok=ok: self.end(ok)); h.addWidget(x)
        s = QLabel("오른쪽 클릭하면 바로 지워져요 · Enter 다 했어요 · Esc 그만두기"); s.setObjectName("s"); v.addWidget(s); b.adjustSize(); b.move((sheet.width() - b.width()) // 2, max(20, sheet.height() // 14)); b.show()

    def pick(self, k):
        self.tool = k; self.t.setText({"zone": "펫이 안 갔으면 하는 곳을 끌어서 칠하세요", "home": "펫이 쉴 집을 놓을 곳을 누르세요", "del": "지울 곳을 누르세요"}[k])
        for s in self.sheets:
            s.setCursor(Qt.CrossCursor if k == "zone" else Qt.PointingHandCursor); s.update()

    def wipe(self):
        self.zones = {k: v for k, v in self.zones.items() if k not in {s.sc.name() for s in self.sheets}}; self.home = None; self.refresh()

    def refresh(self):
        for s in self.sheets:
            s.update()

    def end(self, ok):
        if self.over:
            return
        self.over = True
        for s in self.sheets:
            s.close(); s.deleteLater()
        if getattr(self.app, "zone_job", None) is self:
            self.app.zone_job = None
        self.then(({k: v for k, v in self.zones.items() if v}, self.home) if ok else None)


def paint_start(app, zones, home, then):
    if getattr(app, "zone_job", None) is None:
        app.zone_job = Job(app, zones, home, then)
    return app.zone_job
