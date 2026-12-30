"""말풍선 물어보기 (기획안 2탄 ①): 윈도우 입력창 대신 펫 머리 위 말풍선 입력칸.

- 추천 칩(눌러도 바로 안 보냄), 쓰던 글은 닫아도 캐릭터마다 남김(ask_drafts), Enter 보내기·Shift+Enter 줄바꿈·Esc 닫기
- 대답 기다리는 동안 생각 중 말풍선 뒤에 점이 움직이고, 위에 [그만 물어보기]
- 대답 말풍선 위에 [이어서 물어보기][알림함] (말풍선이 닫히면 같이 사라짐)
"""

from PyQt5.QtCore import QPoint, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

CHIPS = ("10분 뒤에 알려 줘", "오늘 브리핑 보여 줘", "배경 바꿔 줘", "집중 25분 시작")
QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;color:#333;background:transparent;}
QLabel#hd{font-weight:bold;color:#5a3a4c;} QLabel#mode{color:#a0708a;font-size:8.5pt;} QLabel#tip{color:#a0708a;font-size:8pt;}
QPlainTextEdit{background:#fffafc;border:1px solid #f3c6d8;border-radius:10px;padding:4px 6px;font-size:10.5pt;}
QPlainTextEdit:focus{border-color:#e86a9b;}
QPushButton{background:#fbe3ee;color:#b0476f;border:1px solid #f3c6d8;border-radius:9px;padding:4px 10px;}
QPushButton:hover{background:#f7cfe0;}
QPushButton#pri{background:#e86a9b;color:white;border-color:#e86a9b;font-weight:bold;}
QPushButton#chip{background:#fff4f8;color:#9a4d6e;border-radius:12px;padding:2px 9px;font-size:9pt;}
QPushButton#link{background:transparent;border:none;color:#a0708a;text-decoration:underline;padding:0;font-size:8.5pt;}
"""


class _Edit(QPlainTextEdit):
    def __init__(self, box):
        super().__init__(); self.box = box

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.box.send(); return
        if e.key() == Qt.Key_Escape:
            self.box.close(); return
        super().keyPressEvent(e)


class AskBox(QWidget):
    def __init__(self, app, b):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.app, self.b = app, b
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(QSS); self.setFixedWidth(440)
        lab = app.chars[b.char]["label"]
        self.window_only = False
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 22); v.setSpacing(7)
        hd = QHBoxLayout()
        h = QLabel(f"{lab}에게 물어보기"); h.setObjectName("hd"); hd.addWidget(h); hd.addStretch(1)
        self.hidden = app.ask_will_hide()
        eng = app.ask_engine()
        m = QLabel("대답은 말풍선으로 와요 ·" if self.hidden else ("ChatGPT 창이 열려요" if eng == "codex" else "Claude 창이 열려요"))
        m.setObjectName("mode"); hd.addWidget(m)
        if self.hidden and eng == "claude":
            lk = QPushButton("Claude 창으로 열기"); lk.setObjectName("link"); lk.setCursor(Qt.PointingHandCursor)
            lk.clicked.connect(lambda: (setattr(self, "window_only", True), self.send()))
            hd.addWidget(lk)
        v.addLayout(hd)
        self.ed = _Edit(self); self.ed.setFixedHeight(62)
        self.ed.setPlaceholderText(f"{lab}한테 궁금한 거 있어?")
        self.ed.setPlainText((app.cfg.get("ask_drafts") or {}).get(b.char, ""))
        self.ed.textChanged.connect(self.keep)
        v.addWidget(self.ed)
        last = self.last_question()
        items = list(CHIPS) + ([f"이어서: {last[:12]}…" if len(last) > 12 else f"이어서: {last}"] if last else [])
        for row in (items[:3], items[3:]):                  # 두 줄 (한 줄이면 글자가 잘림)
            if not row:
                continue
            chips = QHBoxLayout(); chips.setSpacing(5)
            for t in row:
                c = QPushButton(t); c.setObjectName("chip"); c.setCursor(Qt.PointingHandCursor)
                c.clicked.connect(lambda _c, t=t: self.chip(t)); chips.addWidget(c)
            chips.addStretch(1); v.addLayout(chips)
        ft = QHBoxLayout()
        tip = QLabel("Enter 보내기 · Shift+Enter 줄바꿈 · Esc 닫기"); tip.setObjectName("tip"); ft.addWidget(tip); ft.addStretch(1)
        cl = QPushButton("닫기"); cl.clicked.connect(self.close); ft.addWidget(cl)
        sd = QPushButton("보내기"); sd.setObjectName("pri"); sd.clicked.connect(self.send); ft.addWidget(sd)
        v.addLayout(ft)
        self.follow = QTimer(self, timeout=self.place); self.follow.start(120)
        self.adjustSize(); self.place()

    def last_question(self):
        room = "_room" if self.app.cfg.get("ask_room", "one") == "one" else self.b.char
        hs = (self.app.cfg.get("ask_hist") or {}).get(room) or []
        return hs[-1][1] if hs and self.app.cfg.get("ask_sessions", {}).get(room) else ""

    def chip(self, t):
        if t.startswith("이어서:"):
            t = "아까 물어본 거 이어서: "
        self.ed.setPlainText(t); self.ed.setFocus()
        cur = self.ed.textCursor(); cur.movePosition(cur.End); self.ed.setTextCursor(cur)

    def keep(self):
        self.app.cfg.setdefault("ask_drafts", {})[self.b.char] = self.ed.toPlainText()[:2000]

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        path = QPainterPath(); path.addRoundedRect(QRectF(1, 1, w - 2, h - 12), 16, 16)
        tail = QPolygonF([QPointF(w / 2 - 9, h - 12), QPointF(w / 2 + 9, h - 12), QPointF(w / 2, h - 2)])
        tp = QPainterPath(); tp.addPolygon(tail); path = path.united(tp)
        p.fillPath(path, QColor(255, 255, 255, 250)); p.setPen(QPen(QColor(40, 30, 45), 2)); p.drawPath(path)

    def place(self):
        b = self.b
        if b not in self.app.buddies:
            self.close(); return
        sc = b.scr()
        x = max(sc.left() + 4, min(int(b.cx - self.width() / 2), sc.right() - self.width() - 4))
        y = int(b.fy + b.S * 0.12 - self.height())
        y = max(sc.top() + 4, y)
        if self.pos() != QPoint(x, y):
            self.move(x, y)

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, lambda: (self.activateWindow(), self.ed.setFocus()))

    def closeEvent(self, e):
        self.keep(); self.app.save_cfg()
        self.app._asking = False
        if getattr(self.app, "ask_box", None) is self:
            self.app.ask_box = None
        super().closeEvent(e)

    def send(self):
        q = self.ed.toPlainText().strip()
        if not q:
            self.ed.setStyleSheet("border:1px solid #e5484d;"); self.ed.setPlaceholderText("물어볼 말을 적어 줘~"); self.ed.setFocus(); return
        self.ed.blockSignals(True)
        self.app.cfg.setdefault("ask_drafts", {}).pop(self.b.char, None)
        b, win = self.b, self.window_only
        self.follow.stop(); self.hide()
        self.app.ask_log("ask box: send")
        self.app._asking = False
        self.app.ask_send(b, q, force_window=win)
        self.close()


class ActionBar(QWidget):
    """말풍선 위에 붙는 작은 버튼 줄 — 그 말풍선이 닫히면 같이 사라짐"""
    def __init__(self, app, b, bubble, buttons, life_ms=120000):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.app, self.b, self.bubble = app, b, bubble
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(QSS)
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(5)
        for lab, fn in buttons:
            bt = QPushButton(lab); bt.setStyleSheet("padding:2px 9px;font-size:9pt;background:#fff4f8;")
            bt.clicked.connect(lambda _c, fn=fn: (self.close(), fn())); h.addWidget(bt)
        self.adjustSize()
        app._action_bars = [x for x in getattr(app, "_action_bars", []) if _alive(x)] + [self]   # 붙잡아 둠 (안 그러면 바로 지워짐)
        self.t = QTimer(self, timeout=self.track); self.t.start(150)
        QTimer.singleShot(life_ms, self.close)
        self.show(); self.track()

    def closeEvent(self, e):
        try:
            self.app._action_bars = [x for x in getattr(self.app, "_action_bars", []) if x is not self]
        except Exception:
            pass
        super().closeEvent(e)

    def track(self):
        try:
            if self.b not in self.app.buddies or self.b.bubble is not self.bubble or not self.bubble.isVisible():
                self.close(); return
            g = self.bubble.geometry()
            self.move(int(g.center().x() - self.width() / 2), int(g.top() - self.height() - 2))
        except RuntimeError:
            self.close()


def _alive(w):
    try:
        w.isVisible(); return True
    except RuntimeError:
        return False


class AskBoxController:
    def ask_will_hide(self):
        eng = self.ask_engine()
        return eng == "gemini" or (self.cfg.get("ask_mode") or ("hidden" if self.ask_ready() else "window")) == "hidden"

    def ask_open_box(self, b):
        old = getattr(self, "ask_box", None)
        try:
            if old is not None:
                if old.b is b and old.isVisible():
                    old.activateWindow(); old.ed.setFocus(); return
                old.close()
        except RuntimeError:
            pass
        self.ask_box = AskBox(self, b)
        self.ask_box.show(); self.ask_box.raise_()
        self.ask_log("ask box: open")

    # ── 생각 중 · 그만 물어보기 ──
    def ask_thinking(self, b, room):
        """ask_hidden 이 생각 중 말풍선을 띄운 뒤 부름: 점 움직이기 + [그만 물어보기]"""
        bub = b.bubble
        if bub is None:
            return
        base = bub.text.rstrip(". …·")
        n = {"i": 0}

        def tick():
            if not getattr(self, "_ask_busy", {}).get(room) or b not in self.buddies or b.bubble is not bub:
                t.stop(); return
            n["i"] = (n["i"] + 1) % 4
            bub.text = base + " " + "·" * n["i"] + ("  (조금 오래 걸려요)" if n["i"] >= 0 and getattr(t, "_age", 0) > 150 else "")
            t._age = getattr(t, "_age", 0) + 1
            bub.fit(); b.place_bubble(); bub.update()
        t = QTimer(bub, timeout=tick); t.start(400)
        ActionBar(self, b, bub, [("그만 물어보기", lambda: self.ask_cancel(b, room))], life_ms=10 ** 8)

    def ask_cancel(self, b, room):
        self._ask_cancel = {**getattr(self, "_ask_cancel", {}), room: True}
        p = getattr(self, "_ask_procs", {}).get(room)
        if p is not None:
            try:
                p.kill()
            except Exception:
                pass
        self.ask_log("ask: cancel")
        if b in self.buddies:
            b.say_lock = 0
            b.say("알았어, 그만할게~", 120, force=True)

    def ask_answer_bar(self, b):
        """대답 말풍선 위에 [이어서 물어보기][알림함]"""
        if b in self.buddies and b.bubble is not None:
            ActionBar(self, b, b.bubble, [("이어서 물어보기", lambda: self.ask_claude(b)), ("알림함에서 보기", self.open_inbox)])
