"""바탕화면에서 바로 꾸미기 (기획안 15탄 ①): 모니터마다 반투명한 판을 덮고, 아래 상자에서 위젯을 끌어다 놓음.

꾸미는 동안 진짜 위젯 창은 닫고 그 그림만 판 위에 그림 → 끌기가 부드럽고 모니터 사이도 넘어감. 20픽셀 눈금 + 다른 위젯 끝 자석(Alt = 끔)
Esc·Enter·[다 했어] = 저장하고 잠금(실수로 안 움직이게), Ctrl+Z·[되돌리기], Delete = 치우기, 화살표 = 한 칸
"""

import copy
import uuid

from PyQt5.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QCursor, QPainter, QPen
from PyQt5.QtWidgets import QApplication, QFrame, QHBoxLayout, QInputDialog, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies.controllers.widgetsets import MANY, SIZE, SIZE_NAME, size_of
from minibuddies.ui import theme as th
from minibuddies.ui.flow import FlowLayout
from minibuddies.widgets import desk

STEP = 20
ICON = {"clock": "🕒", "calendar": "📅", "weather": "⛅", "sys": "🖥️", "memo": "📝", "todo": "✅", "dday": "🎯", "music": "🎵", "friend": "🖼️", "alarm": "⏰", "launcher": "🚀", "focus": "⏱️", "attend": "🗓️", "today": "☀️", "usage": "📊"}
QSS = """
QFrame#tray{background:#fff8fb;border:1px solid #e9a3bf;border-radius:18px;} QFrame#tools{background:#2a2233;border-radius:11px;}
QLabel{color:#4a3a44;background:transparent;font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;}
QPushButton{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;background:white;color:#a83b65;border:1px solid #f3c6d8;border-radius:10px;padding:5px 11px;} QPushButton:hover{background:#fdeaf2;} QPushButton:disabled{color:#b9a3ae;background:#fdf6f9;}
QPushButton#kind{color:#4a3a44;padding:6px 4px;} QPushButton#pri,QPushButton:checked{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}
"""


def snap(r, others, g, free=False):
    """끌고 있는 네모 r(전체 좌표) → (붙인 왼쪽 위, 맞은 줄). 다른 위젯·가장자리에 가까우면 거기, 아니면 눈금"""
    if free:
        return r.topLeft(), []
    E, G, lines, out = desk.EDGE, desk.GAP, [], []
    for axis in (0, 1):
        p, n, lo, hi = (r.x(), r.width(), g.left(), g.right() + 1) if axis == 0 else (r.y(), r.height(), g.top(), g.bottom() + 1); c = [(lo + E, lo + E), (hi - E - n, hi - E)]
        for o in others:
            a, b = (o.left(), o.right() + 1) if axis == 0 else (o.top(), o.bottom() + 1); c += [(a, a), (b - n, b), (b + G, b + G), (a - G - n, a - G)]
        best = min(c, key=lambda t: abs(t[0] - p))
        if abs(best[0] - p) <= desk.SNAP:
            out.append(best[0]); lines.append(("v" if axis == 0 else "h", best[1]))
        else:
            out.append(lo + E + round((p - lo - E) / STEP) * STEP)
    x = max(g.left(), min(out[0], g.right() + 1 - r.width())); y = max(g.top(), min(out[1], g.bottom() + 1 - r.height()))
    return QPoint(x, y), lines


class Deco:
    """모니터마다 있는 판(Layer)들이 같이 쓰는 상태"""

    def __init__(self, app):
        self.app = app; self.w = app.wgcfg(); self.first = copy.deepcopy(self.w["items"]); self.items = self.w["items"]; self.undos = []; self.sel = None; self.px = {}; self.drag = None; self.lines = []; self.made = set()
        for q in list(getattr(app, "widget_wins", {}).values()):
            q.close(); q.deleteLater()
        app.widget_wins = {}; busy = set(); side = getattr(app, "game_side", None) or {}
        for s in QApplication.screens():
            for m in side.get("mons", []):
                if (isinstance(m, QRect) and m.intersects(s.geometry())) or m == s.name():
                    busy.add(s.name())
        self.layers = [Layer(self, s) for s in QApplication.screens() if s.name() not in busy]
        for l in self.layers:
            l.show(); l.raise_()
        me = next((l for l in self.layers if l.geometry().contains(QCursor.pos())), self.layers[0] if self.layers else None)
        if me:
            me.activateWindow(); me.setFocus()

    # ── 그림 · 자리 ──
    def pix(self, it):
        k = (it.get("w"), it.get("h"), it.get("scale"), it.get("theme")); old = self.px.get(it["id"])
        if old and old[0] == k:
            return old[1]
        try:
            q = desk.make(self.app, {**it, "lock": True, "through": False, "layer": "normal"}); q.resize(int(it["w"]), int(it["h"])); q.ensurePolished(); q.layout().activate(); pm = q.grab(); q.deleteLater()
        except Exception as e:
            self.app.ask_log(f"deco: {it.get('type')} {e!r}"); pm = None
        self.px[it["id"]] = (k, pm); return pm

    def screen(self, it):
        return next((l.sc for l in self.layers if l.sc.name() == it.get("mon")), None)

    def rect(self, it):
        from minibuddies.controllers.widgetsets import screen_named
        g = screen_named(it.get("mon")).availableGeometry(); w, h = size_of(it["type"], "m")
        if not it.get("w") or not it.get("h"):
            it["w"], it["h"] = int(w * it.get("scale", 100) / 100), int(h * it.get("scale", 100) / 100)
        return QRect(g.left() + int(it.get("x", 40)), g.top() + int(it.get("y", 40)), int(it["w"]), int(it["h"]))

    def others(self, it):
        return [self.rect(o) for o in self.items if o is not it and o.get("mon") == it.get("mon")]

    def put(self, it, p, l=None):
        l = l or next((l for l in self.layers if l.sc.name() == it.get("mon")), self.layers[0]); g = l.sc.availableGeometry(); it.update(mon=l.sc.name(), x=p.x() - g.left(), y=p.y() - g.top())

    # ── 하기 ──
    def keep(self):
        self.undos.append(copy.deepcopy(self.items)); del self.undos[:-40]

    def undo(self):
        if self.undos:
            self.items[:] = self.undos.pop(); self.sel = None; self.paint()

    def add(self, kind, l, at=None):
        """새로 놓기. at 없으면 그 모니터의 빈자리"""
        old = next((i for i in self.items if i["type"] == kind), None)
        if old is not None and kind not in MANY:                       # 하나면 되는 것: 있던 것을 골라 줌
            self.sel = old["id"]; self.paint(); return old
        self.keep(); w, h = size_of(kind, "m"); it = {"id": uuid.uuid4().hex[:8], "type": kind, "mon": l.sc.name(), "x": 0, "y": 0, "w": w, "h": h, "size": "m", "theme": self.items[-1].get("theme", "pink") if self.items else "pink", "opacity": 100, "scale": 100, "layer": "desk", "through": False, "lock": False, "opts": {}}
        g = l.sc.availableGeometry(); self.items.append(it); p = at
        if p is None:
            os = self.others(it); E, G = desk.EDGE, desk.GAP; spots = ((x, y) for x in range(g.right() + 1 - E - w, g.left(), -STEP * 2) for y in range(g.top() + E, g.bottom() - h - th.px(150), STEP)); p = next((QPoint(x, y) for x, y in spots if not any(QRect(x - G + 1, y - G + 1, w + 2 * G - 2, h + 2 * G - 2).intersects(o) for o in os)), QPoint(g.center().x() - w // 2, g.center().y() - h // 2))
        else:
            p, _ = snap(QRect(at, self.rect(it).size()), self.others(it), g)
        self.put(it, p, l); self.sel = it["id"]; self.paint(); return it

    def one(self):
        return next((i for i in self.items if i["id"] == self.sel), None)

    def size(self, s):
        it = self.one()
        if it:
            self.keep(); r = self.rect(it); w, h = size_of(it["type"], s); it.update(w=w, h=h, scale=int(SIZE[s] * 100), size=s); g = next(l for l in self.layers if l.sc.name() == it["mon"]).sc.availableGeometry(); right = r.center().x() > g.center().x()
            self.put(it, QPoint(max(g.left(), min(r.right() + 1 - w if right else r.left(), g.right() + 1 - w)), max(g.top(), min(r.top(), g.bottom() + 1 - h)))); self.paint()

    def color(self):
        it = self.one(); ks = list(desk.THEMES)
        if it:
            self.keep(); it["theme"] = ks[(ks.index(it.get("theme", "pink")) + 1) % len(ks)]; self.paint()

    def remove(self):
        it = self.one()
        if it:
            self.keep(); self.items.remove(it); self.sel = None; self.paint()

    def nudge(self, dx, dy):
        it = self.one()
        if it:
            self.keep(); r = self.rect(it); g = self.screen(it).availableGeometry(); self.put(it, QPoint(max(g.left(), min(r.x() + dx, g.right() + 1 - r.width())), max(g.top(), min(r.y() + dy, g.bottom() + 1 - r.height())))); self.paint()

    def use(self, name, l):
        rows = self.app.widget_set_rows(name, l.sc.name())
        if rows is not None:
            self.keep(); new = self.app.widget_plan(rows); self.items[:] = new; self.sel = None; self.paint()

    def paint(self):
        for l in self.layers:
            l.sync(); l.update()

    def finish(self):
        """저장하고 잠금"""
        a = self.app; a.deco = None; first = self.first; same = [{**i, "lock": 0} for i in first] == [{**i, "lock": 0} for i in self.items]
        for i in self.items:
            i["lock"] = True
        for l in self.layers:
            l.hide(); l.deleteLater()
        self.layers = []; a.widgets_put(self.items, slide=False)
        if not same:
            a.undo_toast("위젯 자리를 저장했어요. 이제 안 움직여요", lambda: a.widgets_put(first))


class Kind(QPushButton):
    """상자 안의 위젯 하나: 누르면 빈자리에, 끌면 놓은 자리에"""

    def __init__(self, l, k):
        super().__init__(f"{ICON.get(k, '▫')}\n{desk.TYPES[k][0]}"); self.l, self.k = l, k; self.setObjectName("kind"); self.setFixedSize(th.px(86), th.px(58)); self.setToolTip(desk.TYPES[k][1]); self.setFocusPolicy(Qt.NoFocus); self.setCursor(Qt.OpenHandCursor); self.at = None

    def mousePressEvent(self, e):
        self.at = e.globalPos() if e.button() == Qt.LeftButton else None

    def mouseMoveEvent(self, e):
        d = self.l.d
        if self.at is not None and d.drag is None and (e.globalPos() - self.at).manhattanLength() > 8:
            d.drag = ("new", self.k)
        if d.drag is not None:
            d.ghost = e.globalPos(); d.paint()

    def mouseReleaseEvent(self, e):
        d = self.l.d; new = d.drag is not None; d.drag = None
        if self.at is None:
            return
        self.at = None
        if not new:
            d.add(self.k, self.l); return
        l = next((l for l in d.layers if l.geometry().contains(e.globalPos())), self.l)
        if not (l.tray.isVisible() and l.tray.geometry().contains(l.mapFromGlobal(e.globalPos()))):          # 상자 위에서 놓으면 안 놓음
            w, h = size_of(self.k, "m"); d.add(self.k, l, e.globalPos() - QPoint(w // 2, h // 2))
        d.paint()


class Layer(QWidget):
    def __init__(self, d, sc):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint); self.d, self.sc = d, sc; self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_DeleteOnClose, False); self.setGeometry(sc.geometry()); self.setFocusPolicy(Qt.StrongFocus); self.setMouseTracking(True); self.setStyleSheet(QSS); self.setWindowTitle("위젯 꾸미기"); self.hold = None
        self.tray = QFrame(self); self.tray.setObjectName("tray"); v = QVBoxLayout(self.tray); v.setContentsMargins(14, 10, 14, 11); v.setSpacing(8); h = QHBoxLayout(); h.setSpacing(6); h.addWidget(QLabel("<b>위젯을 누르거나 끌어서 놓으세요</b>"), 1); self.ub = QPushButton("되돌리기"); self.ub.clicked.connect(d.undo); h.addWidget(self.ub); ok = QPushButton("다 했어"); ok.setObjectName("pri"); ok.clicked.connect(lambda: QTimer.singleShot(0, d.finish)); h.addWidget(ok); v.addLayout(h)
        box = QWidget(); f = FlowLayout(6); box.setLayout(f); self.kinds = {}
        for k in ("clock", "today", "attend", "usage", "alarm", "music", "sys", "weather", "calendar", "todo", "memo", "dday", "focus", "friend", "launcher"):
            b = Kind(self, k); f.addWidget(b); self.kinds[k] = b
        v.addWidget(box); h = QHBoxLayout(); h.setSpacing(6); h.addWidget(QLabel("묶음")); self.sets = QHBoxLayout(); self.sets.setSpacing(6); h.addLayout(self.sets); h.addStretch(1); s = QPushButton("지금 배치를 묶음으로 저장"); s.clicked.connect(self.save); h.addWidget(s); v.addLayout(h)
        for b in (self.ub, ok, s):
            b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor)
        g = sc.availableGeometry(); cols = max(4, min(15, (g.width() - 120) // th.px(92))); cols = 8 if cols >= 8 else cols; w = cols * th.px(92) + 30; self.tray.setFixedWidth(w); box.setFixedHeight(f.heightForWidth(w - 30)); self.fill_sets(); self.tray.adjustSize(); self.tray.move(g.center().x() - self.x() - w // 2, g.bottom() - self.y() - self.tray.height() - 18)
        self.tools = QFrame(self); self.tools.setObjectName("tools"); h = QHBoxLayout(self.tools); h.setContentsMargins(5, 5, 5, 5); h.setSpacing(4); self.sz = {}
        for k, n in SIZE_NAME:
            b = QPushButton(n); b.setCheckable(True); b.clicked.connect(lambda _c=False, k=k: d.size(k)); h.addWidget(b); self.sz[k] = b
        for n, fn, tip in (("색", d.color, "누를 때마다 분홍 · 하양 · 어둠 · 유리"), ("치우기", d.remove, "Delete 키로도 돼요")):
            b = QPushButton(n); b.setToolTip(tip); b.clicked.connect(lambda _c=False, fn=fn: fn()); h.addWidget(b)
        for b in self.tools.findChildren(QPushButton):
            b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor)
        self.sync()

    def fill_sets(self):
        while self.sets.count():
            w = self.sets.takeAt(0).widget(); w.hide(); w.setParent(None); w.deleteLater()
        for n in self.d.app.widget_sets():
            b = QPushButton(n); b.setFocusPolicy(Qt.NoFocus); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c=False, n=n: self.d.use(n, self)); self.sets.addWidget(b)

    def save(self):
        n, ok = QInputDialog.getText(self, "묶음 저장", "묶음 이름 (14자까지)")
        if ok and self.d.app.widget_set_save(n):
            for l in self.d.layers:
                l.fill_sets()

    def sync(self):
        """고른 위젯의 단추 줄 · 되돌리기 단추"""
        it = self.d.one(); self.ub.setEnabled(bool(self.d.undos)); here = it is not None and it.get("mon") == self.sc.name() and self.d.drag is None; self.tools.setVisible(here); have = {i["type"] for i in self.d.items}
        for k, b in self.kinds.items():
            b.setStyleSheet("" if k in MANY or k not in have else "QPushButton#kind{background:#fdeaf2;color:#856174;}")
        if here:
            for k, b in self.sz.items():
                b.setChecked(it.get("size") == k)
            self.tools.adjustSize(); r = self.d.rect(it).translated(-self.x(), -self.y()); y = r.top() - self.tools.height() - 6; self.tools.move(max(6, min(r.left(), self.width() - self.tools.width() - 6)), y if y > 4 else r.bottom() + 7); self.tools.raise_()

    def hit(self, p):
        return next((i for i in reversed(self.d.items) if i.get("mon") == self.sc.name() and self.d.rect(i).contains(p)), None)

    def corner(self, it, p):
        r = self.d.rect(it); return p.x() > r.right() - 18 and p.y() > r.bottom() - 18

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        d = self.d; it = self.hit(e.globalPos()); d.sel = it["id"] if it else None; self.hold = None
        if it:
            self.hold = (it, e.globalPos() - self.d.rect(it).topLeft(), e.globalPos(), bool(e.modifiers() & Qt.AltModifier) and self.corner(it, e.globalPos())); self.moved = False
        d.paint()

    def mouseMoveEvent(self, e):
        d = self.d
        if self.hold is None:
            self.setCursor(Qt.OpenHandCursor if self.hit(e.globalPos()) else Qt.ArrowCursor); return
        it, off, at, grow = self.hold
        if not self.moved:
            if (e.globalPos() - at).manhattanLength() < 4:
                return
            self.moved = True; d.keep(); d.drag = ("move", it["id"])
        if grow:                                                       # Alt + 모서리: 내 크기
            r = d.rect(it); it.update(w=max(120, e.globalPos().x() - r.left()), h=max(70, e.globalPos().y() - r.top()), size=None)
        else:
            l = next((l for l in d.layers if l.geometry().contains(e.globalPos())), self); it["mon"] = l.sc.name(); p, d.lines = snap(QRect(e.globalPos() - off, d.rect(it).size()), d.others(it), l.sc.availableGeometry(), bool(e.modifiers() & Qt.AltModifier)); d.put(it, p, l)
        d.paint()

    def mouseReleaseEvent(self, e):
        self.hold = None; self.d.drag = None; self.d.lines = []; self.d.paint()

    def keyPressEvent(self, e):
        k, d = e.key(), self.d; n = 1 if e.modifiers() & Qt.AltModifier else STEP; go = {Qt.Key_Left: (-n, 0), Qt.Key_Right: (n, 0), Qt.Key_Up: (0, -n), Qt.Key_Down: (0, n)}.get(k)
        if k in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            QTimer.singleShot(0, d.finish)
        elif k in (Qt.Key_Delete, Qt.Key_Backspace):
            d.remove()
        elif k == Qt.Key_Z and e.modifiers() & Qt.ControlModifier:
            d.undo()
        elif go:
            d.nudge(*go)

    def paintEvent(self, e):
        d = self.d; p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.fillRect(self.rect(), QColor(14, 12, 30, 120)); p.setPen(QPen(QColor(255, 255, 255, 16), 1)); p.setRenderHint(QPainter.Antialiasing, False)
        for x in range(0, self.width(), STEP * 2):
            p.drawLine(x, 0, x, self.height())
        for y in range(0, self.height(), STEP * 2):
            p.drawLine(0, y, self.width(), y)
        p.setRenderHint(QPainter.Antialiasing); p.translate(-self.x(), -self.y()); mine = [i for i in d.items if i.get("mon") == self.sc.name()]
        for it in mine:
            r = d.rect(it); pm = d.pix(it)
            if pm is not None:
                p.drawPixmap(r, pm)
            if it["id"] == d.sel:
                p.setPen(QPen(QColor("#ff5c9a"), 2.5)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(QRectF(r).adjusted(1, 1, -1, -1), 16, 16)
        if d.drag and d.drag[0] == "new":
            w, h = size_of(d.drag[1], "m"); r = QRect(d.ghost - QPoint(w // 2, h // 2), d.ghost + QPoint(w // 2, h // 2))
            if self.geometry().contains(d.ghost):
                s, lines = snap(r, [d.rect(i) for i in mine], self.sc.availableGeometry()); r.moveTopLeft(s); self.guide(p, lines)
            p.setPen(QPen(QColor("#ff5c9a"), 2, Qt.DashLine)); p.setBrush(QColor(255, 240, 247, 210)); p.drawRoundedRect(QRectF(r), 16, 16); f = p.font(); f.setPixelSize(th.px(16)); p.setFont(f); p.setPen(QColor("#4a3a44")); p.drawText(r, Qt.AlignCenter, f"{ICON.get(d.drag[1])} {desk.TYPES[d.drag[1]][0]}")
        elif d.drag:
            self.guide(p, d.lines)
        if not d.items and not d.drag:
            f = p.font(); f.setPixelSize(th.px(26)); f.setBold(True); p.setFont(f); p.setPen(QColor("white")); p.drawText(self.geometry().adjusted(0, 0, 0, -self.tray.height()), Qt.AlignCenter, "하나 놓아 볼래?")

    def guide(self, p, lines):
        p.setPen(QPen(QColor("#ff4fa3"), 1.5)); g = self.geometry()
        for k, v in lines:
            p.drawLine(v, g.top(), v, g.bottom()) if k == "v" else p.drawLine(g.left(), v, g.right(), v)
