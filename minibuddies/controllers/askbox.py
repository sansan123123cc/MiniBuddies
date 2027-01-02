"""말풍선 위 단추 줄(ActionBar) · 생각 중 · 물어보기 칸 열기. 칸 자체는 onebox.py (기획안 2탄 ① → 8탄)"""

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QHBoxLayout, QPushButton, QWidget

QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;color:#333;background:transparent;}
QLabel#hd{font-weight:bold;color:#5a3a4c;} QLabel#mode{color:#7d6573;font-size:8.5pt;} QLabel#tip{color:#7d6573;font-size:8pt;}
QPlainTextEdit{background:#fffafc;border:1px solid #f3c6d8;border-radius:10px;padding:4px 6px;font-size:10.5pt;}
QPlainTextEdit:focus{border-color:#e86a9b;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:9px;padding:4px 10px;}
QPushButton:hover{background:#f7cfe0;}
QPushButton#pri{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}
QPushButton#chip{background:#fff4f8;color:#9a4d6e;border-radius:12px;padding:2px 9px;font-size:9pt;}
QPushButton#link{background:transparent;border:none;color:#7d6573;text-decoration:underline;padding:0;font-size:8.5pt;}
QFrame#do{background:#fff6fa;border:1px solid #f3d3e0;border-radius:10px;} QFrame#do[on="1"]{background:#fde4ee;border:1px solid #e86a9b;}
QFrame#do QLabel{color:#8a6a7a;font-size:8.5pt;} QFrame#do QLabel#nm{color:#3f2735;font-size:10pt;font-weight:bold;} QFrame#do QLabel#ic{font-size:13pt;}
QFrame#do QLabel#key{background:white;border:1px solid #e8a7c2;border-radius:5px;padding:1px 7px;color:#a83b65;font-weight:bold;}
"""


class ActionBar(QWidget):
    """말풍선 위에 붙는 작은 버튼 줄 — 그 말풍선이 닫히면 같이 사라짐"""
    def __init__(self, app, b, bubble, buttons, life_ms=120000, close_bubble=False):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.app, self.b, self.bubble = app, b, bubble
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(QSS)
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(5)
        for lab, fn in buttons:
            bt = QPushButton(lab); bt.setStyleSheet("padding:2px 9px;font-size:9pt;background:#fff4f8;")
            bt.clicked.connect(lambda _c, fn=fn: self.press(fn, close_bubble)); h.addWidget(bt)
        self.adjustSize()
        app._action_bars = [x for x in getattr(app, "_action_bars", []) if _alive(x)] + [self]   # 붙잡아 둠 (안 그러면 바로 지워짐)
        self.t = QTimer(self, timeout=self.track); self.t.start(150)
        QTimer.singleShot(min(life_ms, 2 ** 31 - 1), self.close)
        self.show(); self.track()

    def press(self, fn, close_bubble):
        b, bub = self.b, self.bubble
        self.close()
        if close_bubble and b in self.app.buddies and b.bubble is bub:      # 대답했으니 물어본 말풍선도 닫기
            bub.on_close = None; bub.close(); b.bubble_closed()
        fn()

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
    def open_palette(self):
        """단축키·빠른 패널: 같은 칸을 화면 가운데에"""
        from PyQt5.QtGui import QCursor
        from minibuddies.controllers.onebox import OneBox
        old = getattr(self, "palette", None)
        try:
            if old is not None and old.isVisible():
                old.close(); return
        except RuntimeError:
            pass
        qp = getattr(self, "quick_panel", None)
        if qp is not None and qp.isVisible():
            qp.close()
        cur = QCursor.pos(); bs = [b for b in self.buddies if b.state not in ("balloon", "dig")]
        self.palette = OneBox(self, min(bs, key=lambda x: (x.geometry().center() - cur).manhattanLength()) if bs else None, center=True)
        self.palette.show(); self.palette.raise_(); self.palette.activateWindow()
        self.ask_log("palette: open")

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
        from minibuddies.controllers.onebox import OneBox
        self.ask_box = OneBox(self, b)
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
