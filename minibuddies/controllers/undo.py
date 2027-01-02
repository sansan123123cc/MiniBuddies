"""되돌리기 알림 (기획안 3탄 ②): 확인창 없이 바로 하고, 6초 동안 오른쪽 아래에 [되돌리기].

쓰는 곳: 친구 보내기·위젯 지우기·알림 모두 지우기·배경 바꾸기·위젯 정리하기. 최대 3개, 마우스 올리면 시간 멈춤.
게임 모드 중엔 띄우지 않음. 되돌리기는 메모리에만(끄면 사라짐).
"""

from PyQt5.QtCore import QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from minibuddies.ui import theme as th

LIFE_MS = 6000
QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;color:#5a3a4c;background:transparent;}
QPushButton#undo{background:#cf3f76;color:white;border:1px solid #cf3f76;border-radius:8px;padding:3px 10px;font-weight:bold;}
QPushButton#undo:hover{background:#c23f72;}
QPushButton#x{background:transparent;border:none;color:#7d6573;padding:0 2px;}
"""


class Toast(QWidget):
    def __init__(self, stack, msg, undo):
        super().__init__()
        self.stack, self.undo_fn = stack, undo
        self.setFixedWidth(th.px(340))
        h = QHBoxLayout(self); h.setContentsMargins(12, 10, 10, 12); h.setSpacing(8)
        lb = QLabel(msg); lb.setWordWrap(True); h.addWidget(lb, 1)
        if undo:
            b = QPushButton("되돌리기"); b.setObjectName("undo"); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(self.do_undo); h.addWidget(b)
        x = QPushButton("✕"); x.setObjectName("x"); x.setCursor(Qt.PointingHandCursor); x.clicked.connect(self.dismiss); h.addWidget(x)
        self.left = LIFE_MS
        self.t = QTimer(self, timeout=self.tick); self.t.start(50)

    def tick(self):
        if self.underMouse():                      # 마우스 올리면 멈춤
            return
        self.left -= 50
        self.update()
        if self.left <= 0:
            self.dismiss()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath(); path.addRoundedRect(r, 12, 12)
        p.fillPath(path, th.bg(QColor(255, 240, 247, 250))); p.setPen(QPen(th.line(QColor(232, 106, 155, 115)), 1)); p.drawPath(path)
        p.setClipPath(path)
        p.fillRect(QRectF(0, self.height() - 3, self.width() * max(0, self.left) / LIFE_MS, 3), QColor("#e86a9b"))

    def do_undo(self):
        fn = self.undo_fn; self.undo_fn = None
        self.dismiss()
        if fn:
            try:
                fn()
                self.stack.app.ask_log("undo: done")
            except Exception as e:
                self.stack.app.ask_log(f"undo error: {e}")

    def dismiss(self):
        self.t.stop()
        self.stack.remove(self)


class ToastStack(QWidget):
    def __init__(self, app):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.app = app
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(QSS)
        self.v = QVBoxLayout(self); self.v.setContentsMargins(0, 0, 0, 0); self.v.setSpacing(8)
        self.items = []

    def push(self, msg, undo):
        t = Toast(self, msg, undo)
        self.items.insert(0, t); self.v.insertWidget(0, t)
        while len(self.items) > 3:
            self.items[-1].dismiss()
        self.place(); self.show(); self.raise_()

    def remove(self, t):
        if t in self.items:
            self.items.remove(t)
            self.v.removeWidget(t); t.deleteLater()
        if not self.items:
            self.hide()
        else:
            QTimer.singleShot(0, self.place)

    def place(self):
        self.adjustSize()
        side = self.app.side_screen() if hasattr(self.app, "side_screen") else None      # 게임 중이면 게임이 안 덮은 화면에
        g = (side or QApplication.primaryScreen()).availableGeometry()
        self.move(g.right() - self.width() - 16, g.bottom() - self.height() - 10)


class UndoController:
    def undo_toast(self, msg, undo=None):
        """바로 한 일 알림 (+ 되돌리기). 게임 모드면 안 띄움"""
        self.ask_log(f"undo toast: {msg}")
        if getattr(self, "game_on", False):
            return
        st = getattr(self, "toast_stack", None)
        if st is None:
            st = self.toast_stack = ToastStack(self)
        st.push(msg, undo)

    # ── 바로 하고 되돌리는 4가지 ──
    def undo_leave(self, b):
        """친구 보내기 (풍선/땅굴) → 되돌리면 그 자리로"""
        c, x = b.char, int(b.cx)
        lab = self.chars[c]["label"]
        self.leave(b) if b.surface else self.remove(b)

        def back():
            if b in self.buddies:              # 아직 떠나는 중이면 그 아이는 바로 치우고 제자리에 다시
                self.remove(b)
            self.add(x, "stand", c)
        self.undo_toast(f"{lab}{_eul(lab)} 보냈어요", back)

    def undo_widget_remove(self, iid):
        it = self.widget_item(iid)
        if not it:
            return
        import copy
        saved = copy.deepcopy(it)
        from minibuddies.widgets.desk import TYPES
        name = TYPES.get(it.get("type"), (it.get("type"),))[0]
        self.widget_remove(iid)

        def back():
            self.wgcfg()["items"].append(saved); self.save_cfg()
            self.widget_open(saved)
        self.undo_toast(f"{name} 위젯을 지웠어요", back)

    def undo_inbox_clear(self):
        import copy
        saved = copy.deepcopy(self.inbox_load())
        n = len(saved)
        self.inbox_delete(None)

        def back():
            lst = self.inbox_load(); lst[:] = saved; self.inbox_save()
            for fn in list(getattr(self, "inbox_listeners", [])):
                fn()
        self.undo_toast(f"알림 {n}개를 지웠어요", back)

    def wall_undoable(self, fn):
        """배경 바꾸기(메뉴·설정·팔레트에서 사용자가) → 되돌리면 바로 전 배경"""
        import copy
        w = self.wcfg()
        before = {"mon": copy.deepcopy(w.get("mon", {})), "span": w.get("span"), "on": w.get("on")}
        r = fn()
        after = self.wcfg()
        if after.get("mon") == before["mon"] and after.get("span") == before["span"]:
            return r
        name = ""
        try:
            iid = after.get("span") if after.get("mode") == "span" else next((v for k, v in after.get("mon", {}).items() if before["mon"].get(k) != v), None)
            it = self.wall_item(iid) if iid else None
            name = (it or {}).get("title", "")
        except Exception:
            pass

        def back():
            ww = self.wcfg(); ww["mon"] = before["mon"]; ww["span"] = before["span"]; ww["on"] = before["on"]; self.save_cfg()
            self.wall_apply_all()
        self.undo_toast(f"배경을 '{name}'(으)로 바꿨어요" if name else "배경을 바꿨어요", back)
        return r


def _eul(w):
    c = ord(w[-1]) - 0xAC00
    return "을" if 0 <= c < 11172 and c % 28 else "를"
