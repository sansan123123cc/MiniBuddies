"""바탕화면 위젯 창들 — 시계 · 달력 · 날씨 · 메모 · 할 일 · D-day · 컴퓨터 상태 · 음악 · 친구 액자 · 다음 알림 · 바로가기.

한 위젯 = 테두리 없는 작은 창 (작업 표시줄에 안 나옴). 설정 cfg["widgets"]["items"] 한 줄:
  {"id", "type", "mon"(모니터 이름), "x", "y"(그 모니터 안 위치), "w", "h", "theme", "opacity"(30~100),
   "scale"(70~160 %), "layer": "desk"|"normal"|"top", "through"(클릭 통과), "lock", "opts": {...}}
'desk' 층 = 다른 창 뒤 (바탕화면 바로 위). 잠금이 풀려 있으면 끌어서 옮기고 오른쪽 아래 모서리로 크기 조절.
"""

import datetime as dt
import os
import random
import threading
import time

from PyQt5.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
    QPushButton, QVBoxLayout, QWidget,
)

THEMES = {
    "pink":  {"bg": (255, 240, 247, 235), "fg": "#5a3a4c", "sub": "#7d6573", "acc": "#e86a9b", "line": (232, 106, 155, 90)},
    "white": {"bg": (255, 255, 255, 235), "fg": "#333344", "sub": "#8a8a99", "acc": "#5b7fd6", "line": (0, 0, 0, 40)},
    "dark":  {"bg": (28, 26, 36, 220), "fg": "#f2eef6", "sub": "#a9a3b8", "acc": "#ff8cc0", "line": (255, 255, 255, 40)},
    "glass": {"bg": (255, 255, 255, 70), "fg": "#ffffff", "sub": "#f0f0f8", "acc": "#ffd1e6", "line": (255, 255, 255, 90)},
}
THEME_NAME = {"pink": "분홍", "white": "하양", "dark": "어둠", "glass": "유리(투명)"}

TYPES = {   # 종류 → (이름, 설명, 기본 크기)
    "clock":    ("시계", "지금 시각·날짜", (260, 120)),
    "calendar": ("달력", "이번 달 + 다가오는 일정 (구글·네이버 캘린더 iCal 주소 연결)", (300, 320)),
    "weather":  ("날씨", "펫 날씨 놀이와 같은 곳의 지금 날씨", (220, 120)),
    "sys":      ("컴퓨터 상태", "CPU · 메모리 · GPU · 배터리 (FPS는 준비 중)", (240, 170)),
    "memo":     ("메모", "포스트잇처럼 적어 두기", (240, 200)),
    "todo":     ("할 일", "체크하며 지우는 목록", (250, 240)),
    "dday":     ("D-day", "날짜까지 남은 날", (220, 110)),
    "music":    ("음악", "재생·멈춤·이전·다음 (유튜브·스포티파이 등 어디서든)", (260, 110)),
    "friend":   ("친구 액자", "고른 친구 그림이 바뀌어 가며 · 누르면 불러옴", (180, 200)),
    "alarm":    ("다음 알림", "펫 알림·예약 중 가장 가까운 것", (240, 100)),
    "launcher": ("바로가기", "자주 여는 프로그램·폴더·사이트", (240, 180)),
    "attend":   ("출석", "오늘 출석한 곳과 남은 곳 · 누르면 시작", (240, 150)),
    "today":    ("오늘 한 줄", "오늘 챙길 것을 한 줄로 · 누르면 꼬마 집", (360, 92)),
    "usage":    ("AI 사용량", "Claude와 그림 사용량 막대 · 누르면 자세히", (250, 180)),
    "focus":    ("집중 타이머", "집중 모드 남은 시간 · 시작·멈춤·쉬기 · 오늘 기록", (300, 230)),
}


def _rgba(t):
    return QColor(*t)


class DeskWidget(QWidget):
    """위젯 바탕: 둥근 판 · 끌어 옮기기 · 크기 조절 · 우클릭 메뉴"""
    changed = pyqtSignal(str)            # 위치·크기가 바뀜 (id)
    desk_widget = True                   # 펫 창 '맨 위' 정리에서 빼기

    def __init__(self, app, item):
        flags = Qt.FramelessWindowHint | Qt.Tool
        layer = item.get("layer", "desk")
        if layer == "top":
            flags |= Qt.WindowStaysOnTopHint
        elif layer == "desk":
            flags |= Qt.WindowStaysOnBottomHint
        super().__init__(None, flags)
        self.app, self.item = app, item
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating, layer != "normal")
        self.setWindowTitle("꼬마 친구들 위젯")
        self.setMouseTracking(True)
        self._drag = None
        self._resize = None
        self.lay = QVBoxLayout(self); self.lay.setContentsMargins(14, 12, 14, 12); self.lay.setSpacing(4)
        self.th = THEMES.get(item.get("theme", "pink"), THEMES["pink"])
        self.k = max(0.7, min(1.6, item.get("scale", 100) / 100))
        self.build()
        self.apply_style()
        self.setWindowOpacity(max(0.3, min(1.0, item.get("opacity", 100) / 100)))
        self.place()
        if item.get("through"):
            QTimer.singleShot(300, lambda: self.set_through(True))

    # ── 꾸밈 ──
    def font_px(self, px, bold=False):
        f = QFont(self.font()); f.setPixelSize(max(8, int(px * self.k))); f.setBold(bold)
        return f

    def label(self, px=14, bold=False, sub=False, align=None):
        lb = QLabel(); lb.setFont(self.font_px(px, bold))
        lb.setStyleSheet(f"color:{self.th['sub'] if sub else self.th['fg']};background:transparent;")
        if align is not None:
            lb.setAlignment(align)
        return lb

    def apply_style(self):
        t = self.th
        self.setStyleSheet(
            f"QPushButton{{background:transparent;color:{t['fg']};border:1px solid rgba({t['line'][0]},{t['line'][1]},{t['line'][2]},{t['line'][3]});"
            f"border-radius:8px;padding:2px 8px;min-height:0;}} QPushButton:hover{{color:{t['acc']};border-color:{t['acc']};}}"
            f"QLineEdit,QPlainTextEdit{{background:rgba(255,255,255,40);color:{t['fg']};border:1px solid rgba({t['line'][0]},{t['line'][1]},{t['line'][2]},{t['line'][3]});border-radius:6px;}}"
            f"QListWidget{{background:transparent;border:none;color:{t['fg']};}} QCheckBox{{color:{t['fg']};background:transparent;}}")

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath(); path.addRoundedRect(r, 16, 16)
        p.fillPath(path, _rgba(self.th["bg"]))
        p.setPen(QPen(_rgba(self.th["line"]), 1)); p.drawPath(path)
        if not self.item.get("lock"):
            p.setPen(QPen(QColor(self.th["sub"]), 1.4))
            w, h = self.width(), self.height()
            for d in (6, 10, 14):
                p.drawLine(w - 4, h - d, w - d, h - 4)

    # ── 자리 ──
    def screen_of(self):
        for sc in QApplication.screens():
            if sc.name() == self.item.get("mon"):
                return sc
        return QApplication.primaryScreen()

    def place(self):
        sc = self.screen_of(); g = sc.availableGeometry()
        dw, dh = TYPES.get(self.item["type"], ("", "", (240, 160)))[2]
        w = int(self.item.get("w") or dw * self.k); h = int(self.item.get("h") or dh * self.k)
        x = g.left() + int(self.item.get("x", g.width() - w - 40)); y = g.top() + int(self.item.get("y", 40))
        x = max(g.left(), min(x, g.right() - 60)); y = max(g.top(), min(y, g.bottom() - 40))
        self.setGeometry(x, y, w, h)

    def remember(self):
        sc = QApplication.screenAt(self.geometry().center()) or self.screen_of()
        g = sc.availableGeometry()
        self.item.update(mon=sc.name(), x=self.x() - g.left(), y=self.y() - g.top(), w=self.width(), h=self.height())
        self.changed.emit(self.item["id"])

    # ── 끌기 · 크기 ──
    def _in_grip(self, pos):
        return pos.x() > self.width() - 18 and pos.y() > self.height() - 18

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self.item.get("lock"):
            if self._in_grip(e.pos()):
                self._resize = (e.globalPos(), self.size())
            else:
                self._drag = e.globalPos() - self.frameGeometry().topLeft()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._resize:
            p0, s0 = self._resize
            d = e.globalPos() - p0
            self.resize(max(120, s0.width() + d.x()), max(70, s0.height() + d.y()))
        elif self._drag is not None and e.buttons() & Qt.LeftButton:
            p = e.globalPos() - self._drag
            if self.app.cfg.get("widget_snap", True) and not (e.modifiers() & Qt.AltModifier):   # 자석 (Alt = 끔)
                p, lines = snap_pos(self, p)
                self.app.snap_guides(self, lines)
            else:
                self.app.snap_guides(self, [])
            self.move(p)
        elif not self.item.get("lock"):
            self.setCursor(Qt.SizeFDiagCursor if self._in_grip(e.pos()) else Qt.SizeAllCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag is not None or self._resize:
            self._drag = None; self._resize = None
            self.app.snap_guides(self, [])
            self.remember()
        super().mouseReleaseEvent(e)

    def contextMenuEvent(self, e):
        self.app.widget_menu(self, e.globalPos())

    def set_through(self, on):
        """클릭 통과: 위젯을 눌러도 아래 창이 눌림 (설정에서 다시 끔)"""
        try:
            import ctypes
            h = int(self.winId()); u = ctypes.windll.user32
            ex = u.GetWindowLongW(h, -20)
            u.SetWindowLongW(h, -20, (ex | 0x20 | 0x80000) if on else (ex & ~0x20))
        except Exception:
            pass

    # 종류마다 채움
    def build(self):
        pass

    def tick(self):
        """1초마다 (필요한 위젯만)"""
        pass


# ── 종류들 ─────────────────────────────────────────────

class ClockW(DeskWidget):
    def build(self):
        o = self.item.setdefault("opts", {})
        self.t = self.label(44, True, align=Qt.AlignCenter)
        self.d = self.label(14, sub=True, align=Qt.AlignCenter)
        self.lay.addStretch(1); self.lay.addWidget(self.t); self.lay.addWidget(self.d); self.lay.addStretch(1)
        self.sec = o.get("sec", False); self.h24 = o.get("h24", True)
        self.tick()

    def tick(self):
        n = dt.datetime.now()
        if self.h24:
            s = n.strftime("%H:%M:%S" if self.sec else "%H:%M")
        else:
            s = ("오전 " if n.hour < 12 else "오후 ") + f"{(n.hour % 12) or 12}:{n.minute:02d}" + (f":{n.second:02d}" if self.sec else "")
        self.t.setText(s)
        self.d.setText(f"{n.year}. {n.month}. {n.day}. {'월화수목금토일'[n.weekday()]}요일")


class CalendarW(DeskWidget):
    def build(self):
        from PyQt5.QtWidgets import QGridLayout
        self.head = self.label(15, True)
        self.lay.addWidget(self.head)
        self.grid = QGridLayout(); self.grid.setSpacing(1)
        self.cells = []
        for i, d in enumerate("일월화수목금토"):
            lb = self.label(10, sub=True, align=Qt.AlignCenter); lb.setText(d); self.grid.addWidget(lb, 0, i)
        for r in range(6):
            row = []
            for c in range(7):
                lb = self.label(11, align=Qt.AlignCenter); self.grid.addWidget(lb, r + 1, c); row.append(lb)
            self.cells.append(row)
        self.lay.addLayout(self.grid)
        self.ev = self.label(11); self.ev.setWordWrap(True); self.ev.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.lay.addWidget(self.ev, 1)
        self.events = []; self.err = ""; self.last = 0; self.day = None
        self.tick()

    def tick(self):
        now = time.time()
        urls = [u for u in (self.item.get("opts", {}).get("ical") or []) if u.strip()]
        if urls and now - self.last > 15 * 60:
            self.last = now
            threading.Thread(target=self._load, args=(urls,), daemon=True).start()
        if self.day != dt.date.today():
            self.day = dt.date.today(); self.render()

    def _load(self, urls):
        from minibuddies.widgets import calendar_feed as cf
        evs, err = [], ""
        for u in urls:
            try:
                evs += cf.parse(cf.fetch(u))
            except Exception as e:
                err = f"일정을 못 받았어요 ({type(e).__name__})"
        self.events, self.err = evs, err
        self.app.uiq.put(self.render)

    def render(self):
        from minibuddies.widgets import calendar_feed as cf
        today = dt.date.today()
        first = today.replace(day=1)
        self.head.setText(f"{today.year}년 {today.month}월")
        start = first - dt.timedelta(days=(first.weekday() + 1) % 7)
        mon0 = dt.datetime.combine(start, dt.time())
        occ = cf.expand(self.events, mon0, mon0 + dt.timedelta(days=42)) if self.events else []
        has = {o[0].date() for o in occ}
        for r in range(6):
            for c in range(7):
                d = start + dt.timedelta(days=r * 7 + c)
                lb = self.cells[r][c]
                col = self.th["acc"] if d == today else (self.th["sub"] if d.month != today.month else
                                                         ("#e0607e" if c == 0 else self.th["fg"]))
                dot = "•" if d in has else ""
                lb.setText(f"{d.day}{dot}")
                lb.setStyleSheet(f"color:{col};background:{'rgba(232,106,155,40)' if d == today else 'transparent'};border-radius:6px;"
                                 + ("font-weight:bold;" if d == today else ""))
        nowdt = dt.datetime.now()
        up = [o for o in cf.expand(self.events, nowdt.replace(hour=0, minute=0, second=0), nowdt + dt.timedelta(days=14))] if self.events else []
        lines = []
        for t, title, allday in up[:5]:
            day = "오늘" if t.date() == today else ("내일" if t.date() == today + dt.timedelta(days=1) else f"{t.month}/{t.day}")
            lines.append(f"<b>{day}</b> {'' if allday else t.strftime('%H:%M') + ' '}{title}")
        if not self.item.get("opts", {}).get("ical"):
            lines = ["<span>일정을 보려면 우클릭 › 설정에서 구글·네이버 캘린더 iCal 주소를 넣어 주세요</span>"]
        elif self.err and not lines:
            lines = [self.err]
        elif not lines:
            lines = ["다가오는 일정이 없어요"]
        self.ev.setText("<br>".join(lines))


class WeatherW(DeskWidget):
    ICON = {"rain": "🌧", "snow": "❄", "hot": "☀", "cold": "🥶", "clear": "☀", "cloud": "☁"}

    def build(self):
        h = QHBoxLayout(); self.ic = self.label(40, align=Qt.AlignCenter); h.addWidget(self.ic)
        v = QVBoxLayout(); self.t = self.label(30, True); self.s = self.label(13, sub=True)
        v.addWidget(self.t); v.addWidget(self.s); h.addLayout(v, 1)
        self.lay.addLayout(h)
        self.tick()

    def tick(self):
        try:
            from minibuddies.features.weather import WEATHER, WEATHER_NAME
        except Exception:
            return
        k = WEATHER.get("kind")
        if k is None:
            self.ic.setText("…"); self.t.setText("--°"); self.s.setText("날씨 확인 중 (펫 날씨 놀이가 꺼져 있으면 안 나와요)")
            self.s.setWordWrap(True)
            return
        self.ic.setText(self.ICON.get(k, "☁"))
        self.t.setText(f"{WEATHER.get('temp', 0):.0f}°")
        self.s.setText(f"{WEATHER.get('city') or '여기'} · {WEATHER_NAME.get(k, k)}")


class SysW(DeskWidget):
    ROWS = (("cpu", "CPU"), ("ram", "메모리"), ("gpu", "GPU"), ("fps", "FPS"), ("bat", "배터리"))

    def build(self):
        from minibuddies.widgets.sysinfo import SysInfo
        self.si = SysInfo()
        self.rows = {}
        show = self.item.setdefault("opts", {}).setdefault("show", ["cpu", "ram", "gpu", "bat"])
        for key, name in self.ROWS:
            if key not in show:
                continue
            h = QHBoxLayout(); a = self.label(12, sub=True); a.setText(name); b = self.label(14, True, align=Qt.AlignRight | Qt.AlignVCenter)
            h.addWidget(a); h.addWidget(b, 1); self.lay.addLayout(h); self.rows[key] = b
        self.lay.addStretch(1)
        self.n = 0
        self.tick()

    def tick(self):
        self.n += 1
        if self.n % 2 and self.n > 2:          # 2초마다
            return
        si = self.si
        bar = lambda v: ("▮" * int(round(v / 20))).ljust(5, "▯")
        if "cpu" in self.rows:
            v = si.cpu(); self.rows["cpu"].setText("—" if v is None else f"{bar(v)} {v:.0f}%")
        if "ram" in self.rows:
            m = si.mem(); self.rows["ram"].setText("—" if not m else f"{m[1]:.1f}/{m[2]:.0f}GB {m[0]}%")
        if "gpu" in self.rows:
            v = si.gpu(); self.rows["gpu"].setText("—" if v is None else f"{bar(v)} {v:.0f}%")
        if "fps" in self.rows:
            v = si.fps(); self.rows["fps"].setText("—" if v is None else f"{v:.0f}")
            self.rows["fps"].setToolTip("게임 FPS는 관리자 권한 도구(PresentMon)가 있어야 잴 수 있어서 아직 '—'예요")
        if "bat" in self.rows:
            b = si.battery(); self.rows["bat"].setText("없음 (데스크톱)" if b is None else f"{b[0]}%{' ⚡' if b[1] else ''}")


class MemoW(DeskWidget):
    def build(self):
        self.ed = QPlainTextEdit(); self.ed.setFont(self.font_px(14))
        self.ed.setPlainText(self.item.setdefault("opts", {}).get("text", ""))
        self.ed.setPlaceholderText("여기에 적어 두세요")
        self.ed.textChanged.connect(self._save)
        self.lay.addWidget(self.ed)
        self.saver = QTimer(singleShot=True, timeout=lambda: self.changed.emit(self.item["id"]))

    def _save(self):
        self.item["opts"]["text"] = self.ed.toPlainText()
        self.saver.start(800)


class TodoW(DeskWidget):
    def build(self):
        o = self.item.setdefault("opts", {}); o.setdefault("items", [])
        t = self.label(15, True); t.setText(o.get("title", "할 일")); self.lay.addWidget(t)
        self.lst = QListWidget(); self.lst.setFont(self.font_px(13)); self.lay.addWidget(self.lst, 1)
        self.inp = QLineEdit(); self.inp.setPlaceholderText("+ 할 일 적고 Enter"); self.inp.setFont(self.font_px(12))
        self.inp.returnPressed.connect(self.add); self.lay.addWidget(self.inp)
        self.lst.itemChanged.connect(self.toggled)
        self.lst.itemDoubleClicked.connect(self.remove)
        self.fill()

    def fill(self):
        self.lst.blockSignals(True); self.lst.clear()
        for i, (txt, done) in enumerate(self.item["opts"]["items"]):
            it = QListWidgetItem(txt); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if done else Qt.Unchecked)
            if done:
                f = it.font(); f.setStrikeOut(True); it.setFont(f); it.setForeground(QColor(self.th["sub"]))
            it.setToolTip("두 번 누르면 지워요")
            self.lst.addItem(it)
        self.lst.blockSignals(False)

    def add(self):
        t = self.inp.text().strip()
        if t:
            self.item["opts"]["items"].append([t, False]); self.inp.clear(); self.fill(); self.changed.emit(self.item["id"])

    def toggled(self, it):
        i = self.lst.row(it)
        self.item["opts"]["items"][i][1] = it.checkState() == Qt.Checked
        self.fill(); self.changed.emit(self.item["id"])

    def remove(self, it):
        self.item["opts"]["items"].pop(self.lst.row(it)); self.fill(); self.changed.emit(self.item["id"])


class DdayW(DeskWidget):
    def build(self):
        self.n = self.label(14, sub=True, align=Qt.AlignCenter)
        self.d = self.label(36, True, align=Qt.AlignCenter)
        self.lay.addStretch(1); self.lay.addWidget(self.n); self.lay.addWidget(self.d); self.lay.addStretch(1)
        self.tick()

    def tick(self):
        o = self.item.setdefault("opts", {})
        try:
            target = dt.date.fromisoformat(o.get("date") or "")
        except ValueError:
            self.n.setText("우클릭 › 설정에서 날짜를 정해 주세요"); self.d.setText("D-?"); return
        left = (target - dt.date.today()).days
        self.n.setText(f"{o.get('name') or '그날'} · {target.month}/{target.day}")
        self.d.setText("D-DAY" if left == 0 else (f"D-{left}" if left > 0 else f"D+{-left}"))


class MusicW(DeskWidget):
    def build(self):
        self.t = self.label(13, True); self.t.setWordWrap(True)
        self.lay.addWidget(self.t)
        h = QHBoxLayout()
        for txt, vk in (("⏮", 0xB1), ("⏯", 0xB3), ("⏭", 0xB0)):
            b = QPushButton(txt); b.setFont(self.font_px(16)); b.clicked.connect(lambda _=False, vk=vk: self.key(vk)); h.addWidget(b)
        self.lay.addLayout(h)
        self.tick()

    @staticmethod
    def key(vk):
        """윈도우 미디어 키 (어느 플레이어든 지금 재생 중인 것에)"""
        try:
            import ctypes
            u = ctypes.windll.user32
            u.keybd_event(vk, 0, 0, 0); u.keybd_event(vk, 0, 2, 0)
        except Exception:
            pass

    def tick(self):
        title = ""
        try:
            title = self.app.music_now() if hasattr(self.app, "music_now") else ""
        except Exception:
            title = ""
        self.t.setText(title or "♪ 재생 중인 곡을 미디어 키로 조절해요")


class FriendW(DeskWidget):
    def build(self):
        from PyQt5.QtWidgets import QSizePolicy
        self.pic = QLabel(); self.pic.setAlignment(Qt.AlignCenter); self.pic.setStyleSheet("background:transparent;")
        self.pic.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored); self.pic.setMinimumSize(40, 40)
        self.name = self.label(13, True, align=Qt.AlignCenter)
        self.lay.addWidget(self.pic, 1); self.lay.addWidget(self.name)
        self.cur = None; self.n = 0
        self.pic.mousePressEvent = lambda e: self.call() if e.button() == Qt.LeftButton and self.item.get("lock") else None
        self.next()

    def show_img(self):
        img = self.item.get("opts", {}).get("img")
        pm = QPixmap(img) if img and os.path.exists(img) else None
        if pm is None or pm.isNull():
            return False
        self.cur = None; self.name.hide(); self.pic.setPixmap(pm.scaled(max(40, self.width() - 24), max(40, self.height() - 24), Qt.KeepAspectRatio, Qt.SmoothTransformation)); self.pic.setToolTip("")
        return True

    def next(self):
        if self.show_img():
            return
        team = [c for c in (self.app.team or []) if c in self.app.chars] or list(self.app.chars)[:1]
        if not team:
            return
        fixed = self.item.get("opts", {}).get("char")
        c = fixed if fixed in self.app.chars else random.choice(team)
        self.cur = c
        pm = big_pic(self.app, c)
        if not pm.isNull():
            h = max(60, int(self.item.get("h") or 200) - 60); w = max(60, int(self.item.get("w") or 180) - 30)
            self.pic.setPixmap(pm.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.name.setText(self.app.chars[c].get("label", c))
        self.pic.setToolTip("잠근 상태에서 누르면 이 친구를 불러요")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.item.get("opts", {}).get("img"):
            self.show_img()
        if self.cur:
            pm = big_pic(self.app, self.cur)
            if not pm.isNull():
                self.pic.setPixmap(pm.scaled(max(40, self.width() - 30), max(40, self.height() - 60), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def call(self):
        try:
            self.app.call_char(self.cur) if hasattr(self.app, "call_char") else None
        except Exception:
            pass

    def tick(self):
        self.n += 1
        if self.n % 30 == 0 and not self.item.get("opts", {}).get("char"):
            self.next()


_big = {}


def big_pic(app, char):
    """친구 액자용 큰 그림 (대기 첫 장, 빈 곳 잘라 냄)"""
    from PyQt5.QtGui import QPixmap
    if char in _big:
        return _big[char]
    pm = QPixmap()
    data = app.chars.get(char) or {}
    d = data.get("dir") or ""; meta = data.get("meta") or {}
    for n in (400, 0):
        p = os.path.join(d, f"{n}.png")
        if os.path.exists(p):
            src = QPixmap(p)
            if src.isNull():
                continue
            b = meta.get(n) or {}
            if all(k in b for k in ("top", "bottom", "left", "right")):
                W, H = src.width(), src.height()
                x0, x1, y0, y1 = int(b["left"] * W), int(b["right"] * W), int(b["top"] * H), int(b["bottom"] * H)
                if x1 > x0 and y1 > y0:
                    src = src.copy(x0, y0, x1 - x0, y1 - y0)
            pm = src; break
    _big[char] = pm
    return pm


class AlarmW(DeskWidget):
    def build(self):
        self.a = self.label(12, sub=True); self.a.setText("다음 알림")
        self.t = self.label(22, True); self.s = self.label(12, sub=True)
        self.lay.addWidget(self.a); self.lay.addWidget(self.t); self.lay.addWidget(self.s); self.lay.addStretch(1)
        self.tick()

    def tick(self):
        try:
            from minibuddies.catalog import ALARMS, ALARM_NAME
        except Exception:
            return
        cfg = self.app.cfg
        al = dict(ALARMS); al.update(cfg.get("alarms", {}))
        off = set(cfg.get("alarms_off", []))
        now = dt.datetime.now()
        best = None
        for k, hm in al.items():
            if k in off:
                continue
            try:
                h, m = map(int, hm.split(":"))
            except ValueError:
                continue
            t = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if t <= now:
                t += dt.timedelta(days=1)
            if best is None or t < best[0]:
                best = (t, ALARM_NAME.get(k, k))
        for r in cfg.get("reminders", []) or []:
            try:
                t = dt.datetime.fromtimestamp(float(r.get("at"))) if isinstance(r, dict) else None
            except (TypeError, ValueError, OSError):
                t = None
            if t and t > now and (best is None or t < best[0]):
                best = (t, r.get("text") or "예약 알림")
        if not best:
            self.t.setText("없음"); self.s.setText(""); return
        t, name = best
        left = int((t - now).total_seconds() // 60)
        self.t.setText(f"{t.strftime('%H:%M')}  {name}")
        self.s.setText(f"{left // 60}시간 {left % 60}분 뒤" if left >= 60 else f"{left}분 뒤")


SNAP = 12          # 이만큼 안이면 붙음
EDGE = 16          # 화면 가장자리 여백
GAP = 12           # 위젯 사이 간격


def snap_pos(w, p):
    """끌고 있는 위젯 w 의 새 왼쪽 위 p → (붙인 자리, 가이드 선 [('v', x) / ('h', y)]) — 같은 모니터 안에서만"""
    from PyQt5.QtCore import QPoint
    sc = QApplication.screenAt(p + QPoint(w.width() // 2, w.height() // 2)) or w.screen_of()
    g = sc.availableGeometry()
    W, H = w.width(), w.height()
    xs = [(g.left() + EDGE, g.left() + EDGE), (g.right() - EDGE - W + 1, g.right() - EDGE + 1)]   # (붙일 x, 선 x)
    ys = [(g.top() + EDGE, g.top() + EDGE), (g.bottom() - EDGE - H + 1, g.bottom() - EDGE + 1)]
    for o in list(getattr(w.app, "widget_wins", {}).values()):
        if o is w or not o.isVisible():
            continue
        r = o.geometry()
        if not g.intersects(r):
            continue
        xs += [(r.left(), r.left()), (r.right() - W + 1, r.right() + 1), (r.right() + 1 + GAP, r.right() + 1 + GAP), (r.left() - GAP - W, r.left() - GAP)]
        ys += [(r.top(), r.top()), (r.bottom() - H + 1, r.bottom() + 1), (r.bottom() + 1 + GAP, r.bottom() + 1 + GAP), (r.top() - GAP - H, r.top() - GAP)]
    lines = []
    bx = min(xs, key=lambda c: abs(c[0] - p.x()))
    by = min(ys, key=lambda c: abs(c[0] - p.y()))
    x, y = p.x(), p.y()
    if abs(bx[0] - x) <= SNAP:
        x = bx[0]; lines.append(("v", bx[1]))
    if abs(by[0] - y) <= SNAP:
        y = by[0]; lines.append(("h", by[1]))
    return QPoint(x, y), lines


class FocusRing(QWidget):
    """남은 시간 고리 (지난 비율만큼 채움)"""
    def __init__(self, w):
        super().__init__(); self.w = w; self.frac = 0.0
        s = int(84 * w.k); self.setFixedSize(s, s)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        pw = max(5, int(8 * self.w.k)); r = QRectF(pw / 2 + 1, pw / 2 + 1, self.width() - pw - 2, self.height() - pw - 2)
        acc = QColor(self.w.th["acc"]); bg = QColor(acc); bg.setAlpha(55)
        p.setPen(QPen(bg, pw)); p.drawEllipse(r)
        if self.frac > 0:
            pen = QPen(acc, pw); pen.setCapStyle(Qt.RoundCap); p.setPen(pen)
            p.drawArc(r, 90 * 16, -int(360 * 16 * self.frac))


class FocusW(DeskWidget):
    """집중 타이머: 집중 모드(controllers/focus.py)를 보여 주고 조작 — 위젯이 여러 개여도 같은 타이머"""
    def build(self):
        top = QHBoxLayout(); top.setSpacing(4)
        self.ttl = self.label(15, True); self.ttl.setText("집중 타이머"); top.addWidget(self.ttl)
        top.addStretch(1); self.ph = self.label(12, sub=True); top.addWidget(self.ph)
        self.lay.addLayout(top)
        mid = QHBoxLayout(); mid.setSpacing(int(14 * self.k))
        self.ring = FocusRing(self); mid.addWidget(self.ring)
        col = QVBoxLayout(); col.setSpacing(2)
        self.big = self.label(34, True); self.sub = self.label(12, sub=True)
        col.addStretch(1); col.addWidget(self.big); col.addWidget(self.sub); col.addStretch(1)
        mid.addLayout(col, 1)
        self.lay.addLayout(mid)
        self.acts = QHBoxLayout(); self.acts.setSpacing(6)
        self.b1, self.b2, self.b3 = QPushButton(), QPushButton(), QPushButton()
        for b in (self.b1, self.b2, self.b3):
            b.setFont(self.font_px(12)); b.setMinimumHeight(int(26 * self.k)); self.acts.addWidget(b)
        self.b1.clicked.connect(lambda: self.press(1)); self.b2.clicked.connect(lambda: self.press(2)); self.b3.clicked.connect(lambda: self.press(3))
        self.lay.addLayout(self.acts)
        self.today = self.label(12, sub=True); self.lay.addWidget(self.today)
        self._state = None
        self.tick()

    def press(self, i):
        a = self.app
        if not a.focus_phase:
            a.focus_start(*{1: (25, 5), 2: (50, 10), 3: (90, 15)}[i])
        elif i == 1:
            a.focus_pause()
        elif i == 2:
            a.focus_skip()
        else:
            a.focus_stop()
        self.tick()

    def tick(self):
        a = self.app
        if not hasattr(a, "focus_progress"):
            return
        n, mins = a.focus_today()
        self.today.setText(f"오늘 집중 {n}번 · {mins}분")
        if a.focus_phase:
            total, left, frac = a.focus_progress()
            paused = getattr(a, "focus_paused", None) is not None
            self.ph.setText("쉬는 시간" if a.focus_phase == "break" else "집중 시간")
            self.big.setText(f"{left:02d}분")
            self.sub.setText("잠깐 멈춤" if paused else f"{total}분 중 {max(0, total - left)}분 지남")
            self.ring.frac = frac
            labels = ("계속" if paused else "잠깐 멈춤", "다시 집중" if a.focus_phase == "break" else "지금 쉬기", "끝내기")
        else:
            d, _r = a.focus_default() if hasattr(a, "focus_default") else (25, 5)
            self.ph.setText("")
            self.big.setText(f"{d}분")
            self.sub.setText("시간을 골라 시작해요")
            self.ring.frac = 0.0
            labels = ("25분", "50분", "90분")
        for b, t in zip((self.b1, self.b2, self.b3), labels):
            if b.text() != t:
                b.setText(t)
        self.ring.update()


class LauncherW(DeskWidget):
    def build(self):
        o = self.item.setdefault("opts", {}); o.setdefault("links", [])
        self.box = QVBoxLayout(); self.lay.addLayout(self.box); self.lay.addStretch(1)
        self.fill()

    def fill(self):
        while self.box.count():
            it = self.box.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        links = self.item["opts"]["links"]
        if not links:
            lb = self.label(12, sub=True); lb.setWordWrap(True); lb.setText("우클릭 › 설정에서 프로그램·폴더·사이트를 더해 주세요"); self.box.addWidget(lb)
        for name, target in links[:8]:
            b = QPushButton(name or os.path.basename(target) or target); b.setFont(self.font_px(13)); b.setToolTip(target)
            b.clicked.connect(lambda _=False, t=target: self.open(t)); self.box.addWidget(b)

    @staticmethod
    def open(target):
        try:
            if target.startswith(("http://", "https://")):
                import webbrowser; webbrowser.open(target)
            elif hasattr(os, "startfile"):
                os.startfile(target)
        except Exception:
            pass


CLASSES = {"clock": ClockW, "calendar": CalendarW, "weather": WeatherW, "sys": SysW, "memo": MemoW, "todo": TodoW,
           "dday": DdayW, "music": MusicW, "friend": FriendW, "alarm": AlarmW, "launcher": LauncherW, "focus": FocusW}


def make(app, item):
    if item.get("type") in ("attend", "today", "usage") and item["type"] not in CLASSES:
        from minibuddies.widgets import extra
        CLASSES.update(attend=extra.AttendW, today=extra.TodayW, usage=extra.UsageW)
    cls = CLASSES.get(item.get("type"))
    return cls(app, item) if cls else None
