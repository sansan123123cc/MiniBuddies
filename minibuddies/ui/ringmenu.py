"""펫 오른쪽 클릭: 펫을 둘러싼 동그란 단추 (기획안 24탄).

- 여섯 자리(cfg.ring, 기본 물어보기·옷·노래·집중·숨기·더 보기). 마지막 '더 보기'는 못 바꿈. 많이 쓴 것을 저절로 옮기지 않음 — 손이 자리를 기억하니까
- 한 단계만 더 들어감(옷·노래·집중·숨기). 나머지는 '더 보기'(네 묶음 + 찾기), 안에서 예전 메뉴의 아래 칸을 그대로 씀 → 메뉴에 새로 넣은 것도 안 빠짐
- 화면 끝에선 들어가는 쪽으로 접어 반원으로, 차례는 그대로
- 닫기: 바깥 누르기 · Esc · 3초 동안 가만히. 키보드: 숫자, 방향키, Enter, Backspace(뒤로)
- cfg.menu_style == "list" 면 예전 줄 메뉴. 트레이·위젯 메뉴는 그대로
"""

import math
import time

from PyQt5.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QCursor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QApplication, QFrame, QGridLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget

from minibuddies.ui import theme as th

D, R0, IDLE = 76, 132, 3.0                  # 단추 지름 · 가운데에서 거리 · 가만히 있으면 닫히는 초
ITEMS = {                                   # 자리에 넣을 수 있는 것: (그림, 이름)
    "ask": ("💬", "물어보기"), "outfit": ("👗", "옷"), "music": ("🎵", "노래"), "focus": ("⏱️", "집중"), "hide": ("🙈", "숨기"),
    "wall": ("🌄", "배경"), "widget": ("🧩", "위젯"), "inbox": ("🔔", "알림함"), "brief": ("📰", "브리핑"), "diary": ("📔", "일기"),
    "night": ("🌙", "잘 자"), "watch": ("👀", "지켜봐"), "attend": ("📅", "출석"), "settings": ("⚙️", "설정"), "more": ("⋯", "더 보기"),
}
DEFAULT = ["ask", "outfit", "music", "focus", "hide", "more"]


def slots(cfg):
    s = [k for k in (cfg.get("ring") or []) if k in ITEMS and k != "more"]
    s = list(dict.fromkeys(s))[:5]
    return s + [k for k in DEFAULT if k not in s and k != "more"][:5 - len(s)] + ["more"]


def place(n, cx, cy, r, half, area):
    """단추 n개의 가운데 자리. area = (왼, 위, 오른, 아래) 안에 다 들어가게 — 모자라면 들어가는 쪽으로 펼친 호"""
    l, t, rr, b = area
    ok = lambda a, r: l <= cx + math.cos(a) * r - half and cx + math.cos(a) * r + half <= rr and t <= cy + math.sin(a) * r - half and cy + math.sin(a) * r + half <= b
    full = [-math.pi / 2 + i * 2 * math.pi / n for i in range(n)]
    if all(ok(a, r) for a in full):
        return [(cx + math.cos(a) * r, cy + math.sin(a) * r) for a in full]
    for _ in range(14):
        N = 180; good = [ok(-math.pi + k * 2 * math.pi / N, r) for k in range(N)]
        best, k = (0, 0), 0
        while k < N:                                             # 가장 긴 이어진 자리 (한 바퀴 돌아 이어지는 것까지)
            if good[k] and not good[k - 1]:
                m = 0
                while m < N and good[(k + m) % N]:
                    m += 1
                best = max(best, (m, -k))
            k += 1
        span = (best[0] - 1) * 2 * math.pi / N
        if best[0] and (n == 1 or 2 * r * math.sin(min(math.pi, span / (n - 1)) / 2) >= half * 2 + 4):
            a0 = -math.pi - best[1] * 2 * math.pi / N; step = span / max(1, n - 1)
            pts = [a0 + i * step for i in range(n)]
            if math.cos(a0 + span / 2) < -.3:                    # 왼쪽으로 펼칠 땐 위에서 아래로 (차례 그대로)
                pts.reverse()
            return [(cx + math.cos(a) * r, cy + math.sin(a) * r) for a in pts]
        r += 14
    step = half * 2 + 6                                          # 아주 좁은 화면: 줄로 세움
    per = max(1, int((rr - l) // step))
    x0, y0 = max(l, min(rr - step * min(n, per), cx - step * min(n, per) / 2)), max(t, min(b - step * math.ceil(n / per), cy - step / 2))
    return [(x0 + half + (i % per) * step, y0 + half + (i // per) * step) for i in range(n)]


class Ring(QWidget):
    """items = [(그림 글자나 QPixmap, 이름, 누르면 할 일)] — 할 일이 리스트를 돌려주면 그걸로 바꿔 그림"""

    def __init__(self, app, b, pos):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_DeleteOnClose); self.setMouseTracking(True)
        self.app, self.b, self.pos0 = app, b, pos
        self.k = max(1.0, th.state["k"]); self.half = D * self.k / 2
        sc = QApplication.screenAt(pos) or QApplication.primaryScreen(); self.g = sc.availableGeometry()
        big = b.stay_art() or b.S > 420                          # 큰 캐릭터는 누른 자리가 가운데
        self.c = pos if big else QPoint(int(b.cx), int(b.fy + b.S * .55))
        self.r = max(R0 * self.k, 0 if big else b.S * .36 + self.half + 12)
        self.at, self.hot, self.back, self.t0, self.anim = [], -1, False, time.monotonic(), 0.0
        self.setGeometry(self.g)
        self.tm = QTimer(self, timeout=self.tick); self.tm.start(30)

    def fill(self, items, back=False):
        self.items, self.back = items, back
        g = self.g; c = self.mapFromGlobal(self.c) if self.isVisible() else self.c - g.topLeft()
        self.cc = c
        r = max(self.r, (self.half * 2 + 8) / 2 / math.sin(math.pi / max(3, len(items))))
        self.at = place(len(items), c.x(), c.y(), r, self.half, (4, 4, g.width() - 4, g.height() - 4))
        self.hot, self.anim, self.t0 = -1, 0.0, time.monotonic()
        self.update()

    def back_rect(self):
        w, h = 74 * self.k, 30 * self.k
        x = max(w / 2 + 4, min(self.width() - w / 2 - 4, self.cc.x())); y = max(h / 2 + 4, min(self.height() - h / 2 - 4, self.cc.y()))
        return QRectF(x - w / 2, y - h / 2, w, h)

    def tick(self):
        b = self.b
        if b not in self.app.buddies:
            self.close(); return
        if b.surface is not None and b.state in ("walk", "run", "crawl", "roll"):     # 메뉴를 두고 걸어가지 않게
            b.vx = 0; b.goal = None; b.set("idle", 60)
        if self.anim < 1:
            self.anim = min(1.0, self.anim + .2); self.update()
        if self.hot < 0 and time.monotonic() - self.t0 > IDLE:
            self.close()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))              # 빈 곳을 눌러도 닫히게 (완전히 투명하면 뒤로 지나감)
        k, h = self.k, self.half
        for i, ((ic, name, _fn), (x, y)) in enumerate(zip(self.items, self.at)):
            s = min(1.0, max(.2, self.anim * 1.5 - i * .06)); on = i == self.hot; rr = h * s * (1.06 if on else 1)
            p.setOpacity(s)
            p.setPen(Qt.NoPen); p.setBrush(QColor(40, 20, 35, 45)); p.drawEllipse(QPointF(x, y + 3), rr, rr)
            p.setPen(QPen(QColor("#cf3f76") if on else th.line(QColor("#f3a9c6")), 2)); p.setBrush(QColor("#cf3f76") if on else th.bg(QColor("#fffafc"))); p.drawEllipse(QPointF(x, y), rr - 1, rr - 1)
            col = QColor("white") if on else th.fg(QColor("#4a3a44"))
            p.setPen(col)
            f = QFont("Malgun Gothic"); f.setBold(True)
            if not isinstance(ic, str):
                pm = ic.scaled(int(50 * k), int(46 * k), Qt.KeepAspectRatio, Qt.SmoothTransformation); p.drawPixmap(int(x - pm.width() / 2), int(y - 34 * k), pm)
            else:
                f.setPixelSize(int((20 if ic.isdigit() else 24) * k)); p.setFont(f); p.drawText(QRectF(x - h, y - 31 * k, 2 * h, 34 * k), Qt.AlignCenter, ic)
            f.setPixelSize(int((12 if len(name) < 6 else 10.5) * k)); p.setFont(f)
            p.drawText(QRectF(x - h + 5, y + 9 * k, 2 * h - 10, 17 * k), Qt.AlignCenter, p.fontMetrics().elidedText(name, Qt.ElideRight, int(2 * h - 12)))
        p.setOpacity(1)
        if self.back:
            r = self.back_rect(); on = self.hot == 99
            p.setPen(QPen(th.line(QColor("#f3a9c6")), 1.5)); p.setBrush(QColor("#cf3f76") if on else th.bg(QColor("#fbe3ee"))); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
            f = QFont("Malgun Gothic"); f.setBold(True); f.setPixelSize(int(12 * k)); p.setFont(f); p.setPen(QColor("white") if on else th.fg(QColor("#a83b65"))); p.drawText(r, Qt.AlignCenter, "‹ 뒤로")

    def find(self, q):
        for i, (x, y) in enumerate(self.at):
            if (q.x() - x) ** 2 + (q.y() - y) ** 2 <= self.half ** 2:
                return i
        return 99 if self.back and self.back_rect().contains(QPointF(q)) else -1

    def mouseMoveEvent(self, e):
        self.t0 = time.monotonic(); h = self.find(e.pos())
        if h != self.hot:
            self.hot = h; self.setCursor(Qt.PointingHandCursor if h >= 0 else Qt.ArrowCursor); self.update()

    def mousePressEvent(self, e):
        self.hot = self.find(e.pos()); self.t0 = time.monotonic()
        if self.hot < 0:
            self.close()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.hot >= 0 and self.find(e.pos()) == self.hot:
            self.go(self.hot)

    def go(self, i):
        if i == 99:
            self.fill(self.app.ring_items(self.b)); return
        fn = self.items[i][2]
        got = fn(self)
        if isinstance(got, list):
            self.fill(got, back=True)
        else:
            self.close()

    def keyPressEvent(self, e):
        self.t0 = time.monotonic(); k, n = e.key(), len(self.items)
        if k == Qt.Key_Escape or k == Qt.Key_Menu:
            self.close()
        elif k == Qt.Key_Backspace and self.back:
            self.go(99)
        elif Qt.Key_1 <= k < Qt.Key_1 + n:
            self.go(k - Qt.Key_1)
        elif k in (Qt.Key_Right, Qt.Key_Down, Qt.Key_Tab):
            self.hot = (self.hot + 1) % n if self.hot < n else 0; self.update()
        elif k in (Qt.Key_Left, Qt.Key_Up):
            self.hot = (self.hot - 1) % n if 0 <= self.hot < n else n - 1; self.update()
        elif k in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and self.hot >= 0:
            self.go(self.hot)

    def closeEvent(self, e):
        self.tm.stop(); self.app.ring = None
        QTimer.singleShot(0, self.app.passthru_apply)            # 흐리게 해 둔 옆 친구 되돌리기
        super().closeEvent(e)


MORE_QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;color:#4a3a44;background:transparent;}
QFrame#box{background:#fffafc;border:1px solid #f3a9c6;border-radius:16px;}
QLabel#g{color:#c23f72;font-weight:bold;font-size:9pt;}
QPushButton{background:#fbe3ee;color:#4a3a44;border:1px solid #f3c6d8;border-radius:9px;padding:6px 9px;text-align:left;}
QPushButton:hover,QPushButton:focus{background:#f7cfe0;border-color:#cf3f76;}
QPushButton#find{background:#ffffff;color:#7d6573;padding:8px 12px;border-radius:11px;}
"""


class More(QWidget):
    """더 보기: 찾기 + 네 묶음. ▸ 는 예전 메뉴의 아래 칸"""

    def __init__(self, app, b, pos):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint | Qt.WindowStaysOnTopHint)
        self.app = app
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(MORE_QSS)
        self.classic = app.menu(pos, b, build_only=True)           # 붙잡고 있어야 아래 칸이 살아 있음
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        box = QFrame(); box.setObjectName("box"); v.addWidget(box); v = QVBoxLayout(box); v.setContentsMargins(14, 12, 14, 14); v.setSpacing(6)
        f = QPushButton("🔍  찾기 (초성도 돼요)"); f.setObjectName("find"); f.setCursor(Qt.PointingHandCursor); f.clicked.connect(lambda: (self.close(), app.open_palette())); v.addWidget(f)
        for title, cells in self.groups(b):
            cells = [c for c in cells if c[1] is not None]
            if not cells:
                continue
            g = QLabel(title); g.setObjectName("g"); v.addWidget(g)
            grid = QGridLayout(); grid.setSpacing(6); v.addLayout(grid)
            for i, (name, what) in enumerate(cells):
                bt = QPushButton(name + ("  ▸" if isinstance(what, QMenu) else "")); bt.setCursor(Qt.PointingHandCursor)
                bt.clicked.connect(lambda _c=False, bt=bt, what=what: self.run(bt, what)); grid.addWidget(bt, i // 3, i % 3)
            for c in range(3):
                grid.setColumnStretch(c, 1)
        self.adjustSize()
        g = (QApplication.screenAt(pos) or QApplication.primaryScreen()).availableGeometry()
        self.move(max(g.left() + 4, min(pos.x() - self.width() // 2, g.right() - self.width() - 4)), max(g.top() + 4, min(pos.y() - self.height() // 2, g.bottom() - self.height() - 4)))

    def sub(self, *heads, menu=None):
        """예전 메뉴에서 그 글자로 시작하는 아래 칸"""
        for ac in (menu or self.classic).actions():
            if ac.menu() is not None and ac.text().startswith(heads):
                return ac.menu() if ac.menu().actions() else None
        return None

    def groups(self, b):
        a = self.app; lab = a.chars[b.char]["label"]
        play = next((ac.menu() for ac in self.classic.actions() if ac.menu() is not None and ac.text().startswith(lab) and ac.text().endswith("놀기")), None)
        both = self.sub("다 같이"); tool = self.sub("도구"); n = len(a.inbox_load())
        pet = [("🏷️ 이름표", lambda: a.name_card_open(b)), ("🧸 둘이 놀기", play), ("👗 옷", self.sub(lab)), ("💗 도감", lambda: a.open_dex(b.char)), ("📔 일기", a.open_diary),
               ("🎈 잠깐 외출", (lambda: a.leave(b, travel=True)) if b.surface and a.one_each and not b.stay_art() else None)]
        team = [("🎉 모여 놀기", both and self.sub("같이 놀기", menu=both)), ("🎬 합동 장면", both and self.sub("합동 장면", "4인 합동", menu=both)),
                ("👋 친구 부르기", both and (self.sub("멤버 부르기", menu=both) or self.sub("부르기", menu=both))), ("🏠 외출한 친구", both and self.sub("외출한", menu=both))]
        desk = [("🌄 배경", self.sub("배경화면")), ("🧩 위젯", self.sub("위젯")), ("◐ 투명도", self.sub("펫 투명도")), ("👆 클릭 통과", lambda: a.set_passthru(True))]
        app = [("🏠 꼬마 집", a.open_home), (f"🔔 알림함 ({n})", a.open_inbox), ("📰 브리핑", tool and self.sub("관심사 브리핑", menu=tool)), ("⏰ 예약 알림", tool and self.sub("예약 알림", menu=tool)),
               ("📅 출석", a.attend_start if a.attend_sites() else None), ("👀 창 지켜봐", lambda: a.watch_front(b)), ("🌙 잘 자", lambda: a.night_open(b)), ("📊 사용량", a.open_usage), ("🎵 노래", self.sub("노래 틀기")), ("⏱️ 집중", self.sub("집중 모드")),
               ("⚙️ 설정", a.open_settings), ("🔁 다시 시작", a.restart_with_update), ("⏻ 종료", a.qapp.quit)]
        return (("이 친구", pet), ("다 같이", team), ("바탕화면", desk), ("비서와 앱", app))

    def run(self, bt, what):
        if isinstance(what, QMenu):
            hit = what.exec_(bt.mapToGlobal(QPoint(0, bt.height())))
            if hit is not None:
                self.close()
            return
        self.close(); QTimer.singleShot(0, what)


class RingController:
    ring = None

    def menu_open(self, pos, b):
        """펫 오른쪽 클릭"""
        if self.cfg.get("menu_style", "ring") == "list" or b is None or b not in self.buddies:
            return self.menu(pos, b)
        if self.ring is not None:
            try:
                self.ring.close()
            except RuntimeError:
                pass
        if getattr(self, "name_card_hide", None):
            self.name_card_hide()
        self.ring = Ring(self, b, pos); self.ring.fill(self.ring_items(b)); self.ring.show(); self.ring.activateWindow(); self.ring.setFocus()
        self.passthru_apply()

    def ring_dim(self, b):
        """메뉴를 연 친구와 겹친 다른 친구는 잠깐 흐리게"""
        r = self.ring
        return r is not None and b is not r.b and b.geometry().intersects(r.b.geometry())

    def ring_items(self, b):
        one = len(self.outfits.get(b.char, {})) < 2
        out = []
        for k in slots(self.cfg):
            ic, name = ITEMS[k]
            if k == "outfit" and one:
                ic, name = "👋", "안녕 하기"
            out.append((ic, name, lambda w, k=k: self.ring_do(k, b, w)))
        return out

    def ring_do(self, k, b, w):
        later = lambda fn: QTimer.singleShot(0, fn)
        if k == "ask":
            later(lambda: self.ask_claude(b))
        elif k == "outfit":
            return self.ring_outfits(b, w)
        elif k == "music":
            lst = self.music_list(); out = []
            if len(lst) > 1:
                out.append(("🔀", "아무거나", lambda _w: later(self.play_music)))
            out += [("🎧", str(it.get("name") or "노래"), lambda _w, it=it: later(lambda: self.play_music(it))) for it in lst[:5]]
            if getattr(self, "music_on", None):
                out.append(("⏹️", "끄기", lambda _w: later(self.stop_music)))
            return out + [("✏️", "목록 편집", lambda _w: later(lambda: self.open_settings("알림·노래")))]
        elif k == "focus":
            if self.focus_phase:
                paused = getattr(self, "focus_paused", None) is not None
                return [("▶️" if paused else "⏸️", "계속" if paused else "잠깐 멈춤", lambda _w: later(self.focus_pause)),
                        ("☕" if self.focus_phase == "work" else "⏱️", "지금 쉬기" if self.focus_phase == "work" else "다시 집중", lambda _w: later(self.focus_skip)), ("⏹️", "끝내기", lambda _w: later(self.focus_stop))]
            return [(str(m), "분 집중", lambda _w, m=m: later(lambda: self.focus_start(m))) for m in (25, 50, 90)]
        elif k == "hide":
            out = [("🎮", "게임 모드", lambda _w: later(self.game_toggle)), ("⏳", "10분만", lambda _w: later(self.hide_ten))]
            if b.surface and self.one_each and not b.stay_art():
                out.append(("🎈", "외출", lambda _w: later(lambda: self.leave(b, travel=True))))
            return out + [("👆", "클릭 통과", lambda _w: later(lambda: self.set_passthru(True)))]
        elif k == "wall":
            on = bool(self.wcfg().get("on")); pick = ("🖼️", "고르기", lambda _w: later(lambda: self.open_settings("배경화면")))
            return ([("🔀", "아무거나", lambda _w: later(lambda: self.wall_undoable(self.wall_random))),
                     ("⏯️", "다시 재생" if getattr(self, "wall_paused", False) else "멈추기", lambda _w: later(lambda: self.wall_pause_all(not getattr(self, "wall_paused", False)))), pick] if on else [pick])
        elif k == "more":
            pos = w.mapToGlobal(w.cc); later(lambda: self.menu_more(b, pos))
        else:
            later({"widget": lambda: self.open_settings("위젯"), "inbox": self.open_inbox, "brief": self.open_briefing, "diary": self.open_diary, "night": lambda: self.night_open(b), "watch": lambda: self.watch_front(b), "attend": self.attend_start, "settings": self.open_settings}[k])

    def ring_outfits(self, b, w):
        ofs = list(self.outfits.get(b.char, {}))
        if len(ofs) < 2:
            b.vx = 0
            if b.surface:
                b.set("wave", 90)
            b.say(self.hello_line(b) if hasattr(self, "hello_line") else "안녕!", 110, force=True); return None
        from minibuddies.ui.dialogs.settings.chargrid import outfit_thumb
        out = []
        for o in ofs[:11]:
            pm = outfit_thumb(self, b.char, o)
            out.append((pm if pm is not None and not pm.isNull() else "👗", self.outfit_label(b.char, o) + (" ✓" if self.outfit.get(b.char) == o else ""),
                        lambda _w, o=o: QTimer.singleShot(0, lambda: self.set_outfit(b.char, o))))
        return out

    def hide_ten(self):
        """10분만 전부 숨기 (다시 부르면 바로)"""
        self.game_mode(True)
        self._ten = tok = object()
        QTimer.singleShot(10 * 60 * 1000, lambda: self.game_mode(False) if self._ten is tok and self.game_on and not getattr(self, "game_by_auto", 0) else None)

    def menu_more(self, b, pos):
        if b in self.buddies:
            self._more = More(self, b, pos); self._more.show(); self._more.activateWindow()
