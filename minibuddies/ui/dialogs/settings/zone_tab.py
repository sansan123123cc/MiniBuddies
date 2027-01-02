"""환경설정 › 움직임·놀이 › 다니는 곳 (기획안 25탄): 못 가는 곳을 칠하고 집을 놓음. [진짜 화면에 칠하기] = ui/zonepaint.py, 아래 그림은 지금 화면을 줄인 것(메모리에만)"""

import copy

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QApplication, QButtonGroup, QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies.ui import theme as th
from minibuddies.ui.dialogs.settings.cards import small
from minibuddies.ui.zonepaint import paint_start, tidy

TOOL = (("zone", "🚫 못 가는 곳 칠하기"), ("home", "🏠 집 놓기"), ("del", "🧽 지우기"))


class ZoneMap(QWidget):
    def __init__(self, app, changed):
        super().__init__()
        self.app, self.changed, self.tool = app, changed, "zone"
        self.zones = copy.deepcopy(app.zones_cfg()); self.home = copy.deepcopy(app.cfg.get("home") or None); self.now = None; self.shots = {}
        self.setMinimumHeight(th.px(200)); self.setMouseTracking(True); self.setCursor(Qt.CrossCursor)

    def screens(self):
        """[(이름, 그릴 네모)] — 실제 놓인 모양대로"""
        scs = QApplication.screens(); rs = [s.geometry() for s in scs]
        l, t = min(r.left() for r in rs), min(r.top() for r in rs); W, H = max(r.right() for r in rs) - l + 1, max(r.bottom() for r in rs) - t + 1
        k = min((self.width() - 12) / W, (self.height() - 12) / H); ox, oy = (self.width() - W * k) / 2, (self.height() - H * k) / 2
        return [(s.name(), QRectF(ox + (r.left() - l) * k + 3, oy + (r.top() - t) * k + 3, r.width() * k - 6, r.height() * k - 6), i) for i, (s, r) in enumerate(zip(scs, rs))]

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "clean", False):                 # 설정 창이 숨었을 때 찍어 둔 게 있으면 그걸로
            QTimer.singleShot(60, self.shoot)

    def shoot(self):
        """지금 화면을 작게 (어디인지 알아보게). 파일로 안 남김"""
        try:
            for s in QApplication.screens():
                q = s.grabWindow(0)
                if not q.isNull():
                    self.shots[s.name()] = q.scaled(640, 640, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.update()
        except RuntimeError:                                 # 그새 닫힘
            pass

    def at(self, p):
        for n, r, _i in self.screens():
            if r.contains(QPointF(p)):
                return n, r, (p.x() - r.left()) / r.width(), (p.y() - r.top()) / r.height()
        return None

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        for n, r, i in self.screens():
            p.setPen(QPen(th.line(QColor("#c9a9b8")), 2)); p.setBrush(th.bg(QColor("#f4eef9"))); p.drawRoundedRect(r, 7, 7); q = self.shots.get(n)
            if q is not None:
                p.drawPixmap(r.adjusted(2, 2, -2, -2), q, QRectF(q.rect())); p.fillRect(r.adjusted(2, 2, -2, -2), QColor(20, 8, 24, 60))
            f = QFont(self.font()); f.setPointSizeF(th.pt(9)); p.setFont(f); t = f"모니터 {i + 1}"; b = QRectF(r.left() + 7, r.top() + 6, p.fontMetrics().horizontalAdvance(t) + 14, p.fontMetrics().height() + 4); p.setPen(Qt.NoPen); p.setBrush(QColor(20, 8, 24, 170)); p.drawRoundedRect(b, 6, 6); p.setPen(QColor("white")); p.drawText(b, Qt.AlignCenter, t)
            if self.app.cfg.get("climb", True):
                k = r.width() / max(1, QApplication.screens()[i].geometry().width()); g = QApplication.screens()[i].geometry()
                p.setPen(QPen(th.line(QColor("#d8c4e6")), 2))
                for wl, wt, wr in list(self.app.windows)[:12]:           # 지금 떠 있는 창의 윗선
                    a, b = max(wl, g.left()), min(wr, g.right())
                    if b > a and g.top() < wt < g.bottom():
                        y = r.top() + (wt - g.top()) * k; p.drawLine(QPointF(r.left() + (a - g.left()) * k, y), QPointF(r.left() + (b - g.left()) * k, y))
            for z in self.zones.get(n, []) + ([self.now[1]] if self.now and self.now[0] == n else []):
                q = QRectF(r.left() + z[0] * r.width(), r.top() + z[1] * r.height(), z[2] * r.width(), z[3] * r.height())
                p.setPen(QPen(QColor("#e0526a"), 1.5)); p.setBrush(QColor(255, 95, 122, 60)); p.drawRoundedRect(q, 5, 5); p.setPen(Qt.NoPen); p.setBrush(QBrush(QColor(224, 82, 106, 120), Qt.BDiagPattern)); p.drawRoundedRect(q, 5, 5)
            if self.home and self.home["mon"] == n:
                f.setPointSizeF(th.pt(16)); p.setFont(f); p.setPen(th.fg(QColor("#4a3a44"))); x = r.left() + self.home["x"] * r.width(); p.drawText(QRectF(x - 20, r.bottom() - 34, 40, 32), Qt.AlignCenter, "🏠")

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        h = self.at(e.pos())
        if not h:
            return
        n, _r, x, y = h
        if self.tool == "home":
            self.home = {"mon": n, "x": round(min(.97, max(.03, x)), 3)}; self.done()
        elif self.tool == "del":
            z = self.zones.get(n, []); i = next((i for i in range(len(z) - 1, -1, -1) if z[i][0] <= x <= z[i][0] + z[i][2] and z[i][1] <= y <= z[i][1] + z[i][3]), None)
            if i is not None:
                z.pop(i)
            elif self.home and self.home["mon"] == n and abs(self.home["x"] - x) < .05 and y > .8:
                self.home = None
            self.done()
        else:
            self.now = [n, [x, y, 0, 0], (x, y)]

    def mouseMoveEvent(self, e):
        if not self.now:
            return
        r = next(r for n, r, _i in self.screens() if n == self.now[0]); x0, y0 = self.now[2]
        x, y = min(1, max(0, (e.x() - r.left()) / r.width())), min(1, max(0, (e.y() - r.top()) / r.height()))
        self.now[1] = [min(x, x0), min(y, y0), abs(x - x0), abs(y - y0)]; self.update()

    def mouseReleaseEvent(self, e):
        if self.now:
            n, z, _s = self.now; self.now = None
            if z[2] > .03 and z[3] > .04:
                self.zones[n] = tidy(self.zones.get(n, []), z)
            self.done()

    def done(self):
        self.zones = {k: v for k, v in self.zones.items() if v}; self.update(); self.changed()

    def preset(self, k):
        self.zones = {} if k is None else {s.name(): [[0, 0, 1, 1]] for i, s in enumerate(QApplication.screens()) if i != k}; self.done()


class ZoneTab:
    def tab_zone(self):
        a = self.app; w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(7)
        r = QHBoxLayout(); self.zone_real = QPushButton("🖍️ 진짜 화면에 칠하기"); self.zone_real.setAutoDefault(False); self.zone_real.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;padding:8px 18px;"); self.zone_real.clicked.connect(lambda _c=False: self.zone_paint()); r.addWidget(self.zone_real); r.addWidget(small("이 창이 잠깐 숨고, 바탕화면 위에 바로 칠해요."), 1); v.addLayout(r)
        v.addWidget(small("아래 그림에 칠해도 돼요. 지금 화면을 줄인 그림이에요."))
        self.zone_info = QLabel(); self.zone_info.setProperty("nosearch", True)
        self.zmap = ZoneMap(a, self.zone_changed)
        r = QHBoxLayout(); self.zone_tools = QButtonGroup(w)
        for k, lab in TOOL:
            b = QPushButton(lab); b.setCheckable(True); b.setAutoDefault(False); b.setChecked(k == "zone"); self.zone_tools.addButton(b); r.addWidget(b)
            b.setStyleSheet("QPushButton:checked{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}")
            b.clicked.connect(lambda _c=False, k=k: (setattr(self.zmap, "tool", k), self.zmap.setCursor(Qt.CrossCursor if k == "zone" else Qt.PointingHandCursor)))
        r.addStretch(1); v.addLayout(r); v.addWidget(self.zmap)
        r = QHBoxLayout(); r.addWidget(QLabel("한 번에:"))
        b = QPushButton("어디든"); b.setAutoDefault(False); b.clicked.connect(lambda: self.zmap.preset(None)); r.addWidget(b)
        if len(QApplication.screens()) > 1:
            for i in range(len(QApplication.screens())):
                b = QPushButton(f"모니터 {i + 1}만"); b.setAutoDefault(False); b.clicked.connect(lambda _c=False, i=i: self.zmap.preset(i)); r.addWidget(b)
        r.addStretch(1); self.zone_info.setStyleSheet("color:#7d6573;font-size:9pt;"); r.addWidget(self.zone_info); v.addLayout(r)
        self.zone_home = QCheckBox("집에만 있기"); self.zone_home.setChecked(bool(a.cfg.get("zone_home"))); v.addWidget(self.zone_home)
        r = QHBoxLayout(); r.addWidget(QLabel("글 쓸 때 비키기")); self.type_way = QComboBox()
        for lab, k in (("옆으로 비키기", "side"), ("비치게 하기 (클릭도 지나가요)", "fade"), ("그대로 있기", "off")):
            self.type_way.addItem(lab, k)
        self.type_way.setCurrentIndex(max(0, self.type_way.findData(a.cfg.get("type_way", "side")))); r.addWidget(self.type_way); r.addStretch(1); v.addLayout(r)
        v.addWidget(small("글 쓰는 창을 가리면 비켰다가, 1분 동안 안 쓰면 돌아와요. 커서가 움직이는지만 보고 무엇을 쓰는지는 안 봐요. 브라우저처럼 커서 자리를 안 알려 주는 창에서는 안 비켜요."))
        self.zone_changed()
        return w

    def zone_paint(self):
        """설정 창을 숨기고 화면에 바로. [다 했어요]면 그 자리에서 저장 + 되돌리기"""
        a = self.app; old = (copy.deepcopy(a.zones_cfg()), copy.deepcopy(a.cfg.get("home") or None)); self.hide()

        def put(z, h):
            a.cfg.update(zones=copy.deepcopy(z), home=copy.deepcopy(h)); a.cfg["zone_home"] = bool(a.cfg.get("zone_home") and h); a.zones_apply(); a.save_cfg()
            try:
                self.zmap.zones, self.zmap.home = copy.deepcopy(z), copy.deepcopy(h); self.zmap.done()
            except RuntimeError:                                 # 설정 창이 이미 닫혔음
                pass

        def end(got):
            if got is not None and got != old:
                put(*got); a.undo_toast("다니는 곳을 바꿨어요", lambda: put(*old))
            self.show(); self.raise_(); self.activateWindow()
        QTimer.singleShot(250, lambda: (self.zmap.shoot(), setattr(self.zmap, "clean", True)) and paint_start(a, self.zmap.zones, self.zmap.home, end))

    def zone_changed(self):
        n = sum(len(x) for x in self.zmap.zones.values())
        self.zone_info.setText(f"못 가는 곳 {n}군데" + (" · 집 있음" if self.zmap.home else ""))
        if getattr(self, "zone_home", None) is not None:
            self.zone_home.setEnabled(bool(self.zmap.home)); self.zone_home.setToolTip("" if self.zmap.home else "먼저 그림에 집을 놓으세요")

    def zone_apply(self):
        if getattr(self, "zmap", None) is None:
            return
        c = self.app.cfg; new = (self.zmap.zones, self.zmap.home, self.zone_home.isChecked() and bool(self.zmap.home), self.type_way.currentData())
        if new != (c.get("zones") or {}, c.get("home") or None, bool(c.get("zone_home")), c.get("type_way", "side")):
            c.update(zones=copy.deepcopy(new[0]), home=copy.deepcopy(new[1]), zone_home=new[2], type_way=new[3]); self.app.zones_apply()
