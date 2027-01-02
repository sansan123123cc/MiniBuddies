"""글자 크기 한 단계로 · 밤 색 (기획안 11탄).

창마다 색과 글자 크기가 QSS 에 따로 적혀 있어서, 창을 하나씩 고치는 대신 글이 위젯에 들어가는 길목(setStyleSheet·QLabel 글)에서 바꿈.
- 글자: font-size 를 단계만큼 곱함. cfg.text_size 0 작게 · 1 보통 · 2 크게 · 3 아주 크게. 말풍선은 창 글자의 1.25배
- 밤 색: 배경은 어두운 자두색, 글자는 밝게. cfg.theme night(22~7시, 기본) · light · dark. 윈도우 앱 모드가 어둡게면 늘 어둡게
- 그림을 직접 그리는 창(paintEvent)은 bg()·fg()·line() 으로 색을 물어봄
- 제작 에디터는 그대로(plain). 위젯은 고른 테마를 따름
새 창을 만들 땐 평소처럼 밝은 색으로 QSS 를 쓰면 됨. 고정 너비는 px(360) 처럼 감쌀 것.
"""

import colorsys
import datetime
import re
import sys

from PyQt5.QtCore import QObject, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QCursor
from PyQt5.QtWidgets import QApplication, QLabel, QWidget

SIZE_NAMES = ("작게", "보통", "크게", "아주 크게")
SIZES = (12, 14, 16.5, 19.5)
BUBBLE_K = 1.25
NIGHT = (22, 7)
# 자주 쓰는 바탕색은 손으로 맞춤 (나머지는 계산)
BG = {"#ffffff": "#352836", "#fff4f8": "#2a1f2b", "#fffafc": "#302431", "#fff0f7": "#2a1f2b", "#fff8fb": "#322633", "#fbe3ee": "#4a3546",
      "#f7cfe0": "#5c4257", "#fde4ee": "#54384d", "#fff6fa": "#32262f"}

state = {"k": 1.0, "level": 1, "dark": False, "plain": 0}
_set_qss, _set_text, _label_init = QWidget.setStyleSheet, QLabel.setText, QLabel.__init__


class _Bus(QObject):
    changed = pyqtSignal()


bus = _Bus()


def dark():
    return state["dark"]


def px(n):
    """고정 너비·높이: 글자가 커지면 같이 커짐 (작아질 땐 그대로)"""
    return int(round(n * max(1.0, state["k"])))


def size(w, h):
    """창 처음 크기: 글자만큼 키우되 모니터를 안 넘게"""
    g = (QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()).availableGeometry()
    return min(px(w), g.width() - 60), min(px(h), g.height() - 90)


def pt(n):
    return n * state["k"]


def _hls(c):
    return colorsys.rgb_to_hls(c.redF(), c.greenF(), c.blueF())


def _make(h, l, s, a=255):
    r, g, b = colorsys.hls_to_rgb(h, max(0, min(1, l)), max(0, min(1, s)))
    return QColor(int(r * 255), int(g * 255), int(b * 255), a)


def _plum(h, s):
    """분홍은 어둡게 하면 벽돌색이 돼서 자두색 쪽으로"""
    return .86 if s <= .08 or h > .86 or h < .04 else h


def bg(c):
    """바탕색 (밝은 것만 어둡게, 진한 강조색은 그대로)"""
    c = QColor(c)
    if not state["dark"]:
        return c
    k = BG.get(c.name())
    if k:
        q = QColor(k); q.setAlpha(c.alpha()); return q
    h, l, s = _hls(c)
    if l < .68:
        return c
    return _make(_plum(h, s), .17 + (1 - l) * .5, min(.24, s * .3 + .1), c.alpha())


def fg(c):
    """글자·선으로 그린 그림"""
    c = QColor(c)
    if not state["dark"]:
        return c
    h, l, s = _hls(c)
    if l > .8:
        return c
    if s < .25:
        return _make(h if s > .05 else .9, .93 - l * .35, .25, c.alpha())
    return _make(h, max(.76, l), min(1, s + .1), c.alpha())


def edge():
    """말풍선·카드의 진한 테두리"""
    return QColor("#8a6a80" if state["dark"] else "#281e2d")


def line(c):
    c = QColor(c)
    if not state["dark"]:
        return c
    h, l, s = _hls(c)
    return c if l < .62 else _make(_plum(h, s), .30 + (1 - l) * .4, .18, c.alpha())


COLOR = re.compile(r"#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\([^)]*\)|(?<![\w-])(?:white|black|gray|grey)(?![\w-])")
DECL = re.compile(r"([a-zA-Z-]+)(\s*:\s*)([^;{}\"']+)")
SIZE = re.compile(r"(font-size\s*:\s*)([\d.]+)(pt|px)")


def _q(t):
    if t.startswith("rgb"):
        v = [x.strip() for x in t[t.index("(") + 1:-1].split(",")]
        try:
            a = float(v[3].rstrip("%")) if len(v) > 3 else 1
            a = a / 100 if "%" in (v[3] if len(v) > 3 else "") else a / 255 if a > 1 else a
            return QColor(int(float(v[0])), int(float(v[1])), int(float(v[2])), int(a * 255))
        except (ValueError, IndexError):
            return None
    return QColor(t)


def _css(c):
    return c.name() if c.alpha() == 255 else f"rgba({c.red()},{c.green()},{c.blue()},{c.alpha()})"


def _decl(m):
    k = m.group(1).lower()
    f = bg if k.startswith("background") or k == "selection-background-color" or k == "alternate-background-color" else \
        line if k.startswith("border") or k == "gridline-color" else fg if k in ("color", "selection-color", "fill", "stroke") else None
    if f is None:
        return m.group(0)

    def one(x):
        c = _q(x.group(0))
        return x.group(0) if c is None or not c.isValid() else _css(f(c))
    return m.group(1) + m.group(2) + COLOR.sub(one, m.group(3))


def convert(s):
    """QSS 나 글 속 style 을 지금 크기·색으로"""
    if state["k"] != 1.0:
        s = SIZE.sub(lambda m: f"{m.group(1)}{float(m.group(2)) * state['k']:.4g}{m.group(3)}", s)
    if state["dark"]:
        s = DECL.sub(_decl, s)
    return s


def _plain(w):
    return state["plain"] or ((state["dark"] or state["k"] != 1.0) and bool(w.window().property("mbplain")))


def _style(self, s):
    if _plain(self):
        return _set_qss(self, s)
    try:
        self._qss0 = s
    except AttributeError:
        pass
    _set_qss(self, convert(s) if s else s)


def _rich(s):
    return isinstance(s, str) and "<" in s and ("color" in s or "font-size" in s)


def _text(self, s):
    if not _rich(s) or _plain(self):
        self._txt0 = None
        return _set_text(self, s)
    self._txt0 = s
    _set_text(self, convert(s))


def _init(self, *a, **k):
    _label_init(self, *a, **k)
    if a and not state["plain"] and _rich(a[0]):
        _text(self, a[0])


def install():
    if QWidget.setStyleSheet is not _style:
        QWidget.setStyleSheet, QLabel.setText, QLabel.__init__ = _style, _text, _init


class plain:
    """이 안에서 만든 창은 그대로 (제작 에디터)"""
    def __enter__(self):
        state["plain"] += 1

    def __exit__(self, *_):
        state["plain"] -= 1


def level_of(cfg):
    """글자 단계. 아직 안 정했으면 쓰던 말풍선 크기에서"""
    v = cfg.get("text_size")
    if v is None:
        b = int(cfg.get("bubble_px", 14))
        v = 0 if b <= 12 else 1 if b <= 15 else 2 if b <= 18 else 3
    return max(0, min(3, int(v)))


def bubble_px(level):
    return int(round(SIZES[level] * BUBBLE_K))


def windows_dark():
    """윈도우 설정 › 색 › 앱 모드가 어둡게인지"""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def high_contrast():
    """윈도우 고대비: 색을 안 건드림"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        class HC(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwFlags", ctypes.c_uint), ("name", ctypes.c_wchar_p)]
        h = HC(); h.cbSize = ctypes.sizeof(HC)
        return bool(ctypes.windll.user32.SystemParametersInfoW(0x42, h.cbSize, ctypes.byref(h), 0) and h.dwFlags & 1)
    except Exception:
        return False


def want_dark(cfg, now=None):
    m = cfg.get("theme", "night")
    if high_contrast() or m == "light":
        return False
    h = (now or datetime.datetime.now()).hour
    return m == "dark" or h >= NIGHT[0] or h < NIGHT[1] or windows_dark()


APP_QSS = ("QMenu{background:#ffffff;color:#4a3a44;border:1px solid #f3c6d8;padding:5px;} QMenu::item{padding:6px 24px 6px 22px;border-radius:6px;}"
           "QMenu::item:selected{background:#fbe3ee;color:#a83b65;} QMenu::item:disabled{color:#a79aa2;} QMenu::separator{height:1px;background:#f6d6e4;margin:5px 8px;}"
           "QToolTip{background:#fffafc;color:#4a3a44;border:1px solid #f3c6d8;padding:3px;}"
           "QMessageBox,QInputDialog{background:#fff4f8;} QMessageBox QLabel,QInputDialog QLabel{color:#4a3a44;}"
           "QMessageBox QPushButton,QInputDialog QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:8px;padding:5px 14px;min-width:60px;}"
           "QInputDialog QLineEdit,QInputDialog QPlainTextEdit,QInputDialog QComboBox{background:#ffffff;color:#4a3a44;border:1px solid #f3c6d8;border-radius:7px;padding:4px;}")


def apply(level, is_dark):
    """바뀐 것이 있으면 떠 있는 창까지 다시 칠함. 쓰던 글·스크롤은 그대로"""
    k = SIZES[level] / SIZES[1]
    if (state["k"], state["dark"]) == (k, is_dark):
        return False
    grew, turned = state["k"] != k, state["dark"] != is_dark
    state.update(k=k, level=level, dark=is_dark)
    app = QApplication.instance()
    if app is None:
        return True
    if grew:
        f = app.font()
        if not hasattr(app, "_pt0"):
            app._pt0 = f.pointSizeF()
        if app._pt0 > 0:
            f.setPointSizeF(app._pt0 * k); app.setFont(f)
    if turned:                                              # 메뉴·도움말·물어보는 창은 밤에만 꾸밈 (낮엔 윈도우 모양 그대로)
        app.setStyleSheet(convert(APP_QSS) if is_dark else "")
    for w in app.allWidgets():
        try:
            if getattr(w, "_qss0", None):
                _set_qss(w, convert(w._qss0))
            if getattr(w, "_txt0", None) and isinstance(w, QLabel):
                _set_text(w, convert(w._txt0))
            if w.isWindow() and w.isVisible():
                w.update()
        except RuntimeError:
            pass
    bus.changed.emit()
    return True


class ThemeController:
    def theme_boot(self):
        """창이 하나도 없을 때 먼저 부름"""
        from minibuddies.catalog import BUBBLE_PX
        install()
        fresh = self.cfg.get("text_size") is None and self.cfg.get("bubble_px") is not None and level_of(self.cfg) != 1
        lv = level_of(self.cfg)
        if self.cfg.get("text_size") is None:
            self.cfg["text_size"] = lv
        BUBBLE_PX["px"] = bubble_px(lv)
        apply(lv, want_dark(self.cfg))
        self.theme_t = QTimer(timeout=self.theme_tick); self.theme_t.start(30000)
        if fresh:                                            # 쓰던 말풍선 크기에 맞춰 창 글자도 커짐 → 한 번 알리고 되돌리기
            QTimer.singleShot(20000, lambda: self.undo_toast(f"창 글자도 말풍선에 맞춰 ‘{SIZE_NAMES[lv]}’로 바꿨어요", lambda: self.set_text_size(1)))

    def theme_tick(self):
        was = dark()
        if apply(level_of(self.cfg), want_dark(self.cfg)) and dark() and not was and not self.cfg.get("night_told"):
            self.cfg["night_told"] = True; self.save_cfg()

            def back():
                self.cfg["theme"] = "light"; self.save_cfg(); self.theme_tick()
            self.undo_toast("밤이라 창을 어둡게 바꿨어요", back)

    def set_text_size(self, level):
        from minibuddies.catalog import BUBBLE_PX
        self.cfg["text_size"] = max(0, min(3, int(level)))
        BUBBLE_PX["px"] = bubble_px(self.cfg["text_size"])
        self.save_cfg()
        apply(self.cfg["text_size"], dark())
        qp = getattr(self, "quick_panel", None)
        if qp is not None:                                   # 만들어 둔 창은 다음에 열 때 새 크기로
            qp.close(); qp.deleteLater(); self.quick_panel = None
        from minibuddies.ui.widgets import Bubble
        for b in self.buddies:                               # 떠 있는 말풍선도 새 크기로
            if b.bubble:
                old = b.bubble
                b.bubble = Bubble(old.text, old.sticky, old.on_close); b.bubble.note_ids = getattr(old, "note_ids", None)
                old.on_close = None; old.close()
                b.place_bubble(); b.bubble.show()

    def set_theme(self, name):
        self.cfg["theme"] = name if name in ("night", "light", "dark") else "night"
        self.save_cfg(); self.theme_tick()
