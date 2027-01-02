"""펫 만지는 법 (기획안 10탄): 손짓 하나에 결과 하나.

- 손짓: tap 누르기 · dbl 따닥 · ctx 오른쪽 클릭 · drag 끌기 · pat 올려 두기 · wheel 올려 두고 휠. 결과는 cfg.gest, 없으면 예전 설정(name_card·ask_dbl)에서 (NameCardController.gest)
- 힌트: 마우스가 펫 120px 안에 0.3초 있으면 머리 위에 아직 두 번 안 써 본 손짓만. 7일 지나면 끝. 게임·집중·회의 중엔 안 뜸
- Alt 를 누르고 있는 동안: 마우스가 펫이나 말풍선 위면 모두 비치고 클릭이 지나감 (Alt+Tab 에 깜빡이지 않게 펫 위일 때만)
- 쓴 횟수 cfg.gest_n — 이 PC 에만
"""

import sys
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QCursor, QGuiApplication
from PyQt5.QtWidgets import QHBoxLayout, QLabel, QWidget

GEST = (("tap", "👆", "한 번 누르기", ("card", "ask", "menu", "none")), ("dbl", "✌️", "따닥 (더블클릭)", ("ask", "card", "menu", "none")),
        ("pat", "✋", "가만히 올려 두기", ("pat", "card", "none")), ("wheel", "🖱️", "올려 두고 휠", ("none", "size", "alpha")))
WHAT = {"card": "이름표 카드", "ask": "물어보기", "menu": "메뉴", "pat": "쓰다듬기", "size": "크기 바꾸기", "alpha": "투명도 바꾸기", "none": "아무것도 안 함"}
HINT = (("tap", "👆"), ("dbl", "✌️"), ("ctx", "🖱️"), ("drag", "✊"), ("pat", "✋"))
WORD = {"tap": "누르면", "dbl": "따닥하면", "ctx": "오른쪽 클릭", "drag": "끌면", "pat": "올려 두면"}
NEAR, LEARN, DAYS = 120, 2, 7


def alt_down():
    if sys.platform == "win32":                        # 다른 창을 보고 있어도 알 수 있는 것은 이것뿐
        try:
            import ctypes
            return bool(ctypes.windll.user32.GetAsyncKeyState(0x12) & 0x8000)
        except Exception:
            return False
    return bool(QGuiApplication.queryKeyboardModifiers() & Qt.AltModifier)


class Hint(QWidget):
    """펫 머리 위 작은 그림들 (클릭은 지나감)"""

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.h = QHBoxLayout(self); self.h.setContentsMargins(0, 0, 0, 0); self.h.setSpacing(5); self.key = None

    def fill(self, cells):
        if cells == self.key:
            return
        self.key = cells
        while self.h.count():
            w = self.h.takeAt(0).widget(); w.hide(); w.deleteLater()
        for ic, a, b in cells:
            q = QLabel(f"<div align='center'><span style='font-size:13pt'>{ic}</span><br>{a}<br><b>{b}</b></div>")
            q.setStyleSheet("background:rgba(31,26,37,225);color:white;border-radius:10px;padding:5px 9px;font-family:'Malgun Gothic';font-size:8.5pt;"); self.h.addWidget(q)
        self.layout().activate(); self.adjustSize()


class GestureController:
    alt_through = False
    gest_hint = None

    def gest_start(self):
        c = self.cfg
        if "pass_btn" not in c:                          # 떠 있는 단추: 쓰던 사람은 그대로, 처음 깐 사람은 숨김 (Alt 로 대신)
            c["pass_btn"] = bool(self.used_before)
        c.setdefault("gest_t0", time.time())
        self._near = None
        self.gt_ = QTimer(timeout=self.gest_tick); self.gt_.start(90)
        if c.get("passthru") and not c.get("alt_told"):  # 클릭 통과를 켜 둔 사람에게 처음 한 번
            QTimer.singleShot(30000, self.alt_tell)

    def alt_tell(self):
        b = self.brief_pet()
        if b and not self.game_busy():
            self.cfg["alt_told"] = True; self.save_cfg()
            from minibuddies.controllers.gameside import tone
            self.force_say(b, tone(b.char, "이제 클릭 통과를 안 켜도 돼. Alt를 누르고 있으면 내 뒤의 것이 눌려!", "이제 클릭 통과를 안 켜도 돼요. Alt를 누르고 있으면 제 뒤의 것이 눌려요!"), 12, raw=True)

    # ── 센 횟수 ──
    def gest_count(self, k):
        n = self.cfg.setdefault("gest_n", {}); n[k] = int(n.get(k, 0)) + 1
        if n[k] <= LEARN:
            self.save_cfg()

    def gest_tap(self, b):
        self.gest_count("tap"); self.gest_run(self.gest("tap"), b, toggle=True)

    def gest_run(self, what, b, toggle=False):
        if b not in self.buddies:
            return
        if what == "card":
            self.name_card_click(b) if toggle else self.name_card_open(b)
        elif what == "ask":
            self.ask_claude(b)
        elif what == "menu":
            self.menu_open(QCursor.pos(), b)
        elif what == "pat":
            b.vx = 0; b.set("happy", 150); self.touch(b, "pat")

    def gest_wheel(self, b, up):
        w = self.gest("wheel")
        if w == "size":
            self.set_size(max(64, min(800, int(round(self.size * (1.06 if up else 1 / 1.06) / 2) * 2))))
        elif w == "alpha":
            from minibuddies.features.passthrough import PET_ALPHA
            self.set_pet_alpha(PET_ALPHA["a"] + (.05 if up else -.05))
        return w != "none"

    # ── 힌트 ──
    def gest_left(self):
        """아직 안 배운 손짓 [(그림, 손짓, 결과)]"""
        if time.time() - float(self.cfg.get("gest_t0") or 0) > DAYS * 86400:
            return []
        n = self.cfg.get("gest_n") or {}
        res = {"ctx": "메뉴", "drag": "옮기기", **{k: WHAT[self.gest(k)] for k in ("tap", "dbl", "pat")}}
        return [(ic, WORD[k], res[k]) for k, ic in HINT if n.get(k, 0) < LEARN and not (k in ("tap", "dbl", "pat") and self.gest(k) == "none")]

    def gest_learning(self):
        """만지는 법을 아직 배우는 중 (힌트를 켜 둔 처음 일주일)"""
        return self.cfg.get("gest_hint") is not False and bool(self.gest_left())

    def gest_again(self):
        """힌트 다시 보기"""
        self.cfg.update(gest_n={}, gest_t0=time.time()); self.save_cfg()

    def gest_tick(self):
        pos = QCursor.pos()
        try:
            self._alt_tick(pos)
            self._hint_tick(pos)
        except RuntimeError:
            pass

    def _hint_tick(self, pos):
        h = self.gest_hint
        busy = self.cfg.get("gest_hint") is False or self.alt_through or self.game_busy() or self.quiet_now == "meet" or getattr(self, "focus_phase", None) == "work" or self.cfg.get("passthru") \
            or getattr(self, "ring", None) is not None or self.scene or self.group
        b = None
        if not busy:
            m = NEAR
            for x in self.buddies:
                if x.surface is None or not x.isVisible() or x.drag is not None:
                    continue
                g = x.geometry(); i = int(x.S * .2); g = g.adjusted(i, i, -i, 0)
                dx, dy = max(g.left() - pos.x(), 0, pos.x() - g.right()), max(g.top() - pos.y(), 0, pos.y() - g.bottom())
                d = (dx * dx + dy * dy) ** .5
                if d < m:
                    m, b = d, x
        now = time.monotonic()
        if b is None:
            self._near = None
            if h is not None and h.isVisible():
                h.hide()
            return
        if self._near is None or self._near[0] is not b:
            self._near = (b, now)
        if now - self._near[1] < .3:
            return
        cells = self.gest_left()
        nc = getattr(self, "name_card", None)
        if not cells or b.bubble is not None or (nc is not None and nc.isVisible()):       # 말풍선·카드와 겹치지 않게
            if h is not None:
                h.hide()
            return
        if h is None:
            h = self.gest_hint = Hint()
        h.fill(cells)
        scr = b.scr(); x = int(max(scr.left() + 4, min(b.cx - h.width() / 2, scr.right() - h.width() - 4)))
        h.move(x, int(max(scr.top() + 4, b.fy + b.S * .12 - h.height())))
        if not h.isVisible():
            h.show()

    # ── Alt ──
    def _alt_tick(self, pos):
        on = False
        if self.buddies and not self.cfg.get("passthru") and self.cfg.get("alt_pass", True) and not self.game_busy() and alt_down():
            if self.alt_through:
                on = True                                # 누르는 동안은 펫 밖으로 나가도 그대로
            else:
                on = any(b.isVisible() and (b.geometry().contains(pos) or (b.bubble is not None and b.bubble.geometry().contains(pos))) for b in self.buddies)
        if on == self.alt_through:
            return
        self.alt_through = on
        if on:
            self.name_card_hide()
            self.gest_count("alt")
        from minibuddies.features.passthrough import _pt_set_click_through
        for b in self.buddies:
            b._pt_on = None
            if b.bubble is not None and b.bubble.sticky:
                _pt_set_click_through(b.bubble, on)
        self.passthru_apply()
