"""수다스러운 정도 · 방해 금지 (기획안 4탄 ①).

- cfg.chat 0~3: 조용히(사용자가 건드렸을 때만) · 가끔(1/3) · 보통(지금) · 수다쟁이(가끔 혼잣말 더)
- 밤에는 조용히 (cfg.quiet_night, quiet_from~quiet_to 시)
- 회의 중이면 (마이크·카메라를 쓰는 앱이 있으면) 조용히 또는 펫 숨기기 (cfg.quiet_meet, quiet_meet_how)
  회의 중에 온 예약 알림·브리핑·업데이트 소식은 모아 뒀다가 끝나면 한 번에 (게임 모드와 같은 방식)

force 말풍선(예약 알림·물어보기 대답·집중 끝)은 몇 단계든 그대로 옴. 조용할 땐 펫 머리 위에 🌙.
"""

import datetime
import os
import random
import sys
import time

from PyQt5.QtCore import QRect, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath
from PyQt5.QtWidgets import QWidget

CHAT_NAMES = ["조용히", "가끔", "보통", "수다쟁이"]
USER_RECENT = 4.0          # 사용자가 이 펫을 건드리고 이만큼(초) 안에 하는 말은 단계와 상관없이
MEET_KEEP = ("remind", "brief", "update", "mail")
_CAP = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"


def meeting_apps(skip=()):
    """마이크·카메라를 지금 쓰는 앱 이름들 (Windows 개인 정보 › 앱 권한 기록). 다른 OS·오류면 []"""
    if sys.platform != "win32":
        return []
    try:
        import winreg
    except Exception:
        return []
    me = {os.path.basename(sys.executable).lower(), "pythonw.exe", "python.exe"}
    skip = {s.lower() for s in skip}
    out = []

    def in_use(k):
        try:
            stop, _ = winreg.QueryValueEx(k, "LastUsedTimeStop")
            start, _ = winreg.QueryValueEx(k, "LastUsedTimeStart")
            return stop == 0 and start != 0
        except OSError:
            return False

    def walk(path, nonpackaged):
        try:
            root = winreg.OpenKey(winreg.HKEY_CURRENT_USER, path)
        except OSError:
            return
        i = 0
        while True:
            try:
                name = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            if name == "NonPackaged":
                continue
            try:
                with winreg.OpenKey(root, name) as k:
                    if not in_use(k):
                        continue
            except OSError:
                continue
            app = name.replace("#", "\\").split("\\")[-1] if nonpackaged else name.split("_")[0]
            if app.lower() in me or app.lower() in skip:
                continue
            out.append(app)
        winreg.CloseKey(root)

    for dev in ("microphone", "webcam"):
        walk(f"{_CAP}\\{dev}", False)
        walk(f"{_CAP}\\{dev}\\NonPackaged", True)
    return sorted(set(out))


def _hour_in(h, a, b):
    return a <= h < b if a < b else (h >= a or h < b)


class Moon(QWidget):
    """조용할 때 펫 머리 위 작은 표시 (클릭 통과)"""
    def __init__(self, b, text):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.b, self.text = b, text
        f = QFont(); f.setPointSizeF(8.5); f.setBold(True); self.setFont(f)
        w = self.fontMetrics().horizontalAdvance(text) + 18
        self.resize(max(26, w), 20)

    def follow(self):
        b = self.b
        try:
            if not b.isVisible():
                self.hide(); return
            self.move(int(b.cx - self.width() / 2), int(b.y() + b.height() * 0.18))
            if not self.isVisible():
                self.show()
        except RuntimeError:
            self.hide()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath(); path.addRoundedRect(0.5, 0.5, self.width() - 1, self.height() - 1, 9, 9)
        p.fillPath(path, QColor(58, 49, 80, 225))
        p.setPen(QColor("white")); p.drawText(QRect(0, 0, self.width(), self.height()), Qt.AlignCenter, self.text)


class QuietController:
    quiet_now = None          # None | "night" | "meet"
    meet_hidden = False

    def quiet_start(self):
        self.quiet_moons = {}
        self.quiet_apps = []
        self.qt_ = QTimer(timeout=self.quiet_tick); self.qt_.start(2000)
        self.qm_ = QTimer(timeout=self.quiet_follow); self.qm_.start(250)
        self.qc_ = QTimer(timeout=self.quiet_chatter); self.qc_.start(75000)
        QTimer.singleShot(1500, self.quiet_tick)

    # ── 지금 조용해야 하나 ──
    def quiet_state(self):
        c = self.cfg
        if c.get("quiet_meet", True) and self.quiet_apps:
            return "meet"
        if c.get("quiet_night", True):
            try:
                a, b = int(c.get("quiet_from", 23)), int(c.get("quiet_to", 7))
            except (TypeError, ValueError):
                a, b = 23, 7
            if a != b and _hour_in(datetime.datetime.now().hour, a, b):
                return "night"
        return None

    def chat_level(self):
        try:
            lv = int(self.cfg.get("chat", 2))
        except (TypeError, ValueError):
            lv = 2
        return max(0, min(3, lv))

    def chat_ok(self, b):
        """Buddy.say(force 아님) 가 물어봄: 이 말을 띄워도 되나"""
        if time.monotonic() - getattr(b, "user_t", -99) < USER_RECENT:
            return True                       # 사용자가 방금 건드린 반응은 언제나
        if self.quiet_now or getattr(self, "game_side", None):      # 게임하는 동안 옆에서는 말 안 걺
            return False
        lv = self.chat_level()
        if lv == 0:
            return False
        if lv == 1:
            return random.random() < 0.33
        return True

    def quiet_tick(self):
        try:
            self.quiet_apps = meeting_apps(self.cfg.get("quiet_meet_skip", [])) if self.cfg.get("quiet_meet", True) else []
        except Exception:
            self.quiet_apps = []
        st = self.quiet_state()
        if st != self.quiet_now:
            old, self.quiet_now = self.quiet_now, st
            self.ask_log(f"quiet: {old} → {st}" + (f" ({', '.join(self.quiet_apps)})" if st == "meet" else ""))
            if old == "meet":
                self.quiet_meet_end()
            if st == "meet" and self.cfg.get("quiet_meet_how", "quiet") == "hide":
                self.quiet_hide(True)
        self.quiet_moons_sync()

    # ── 🌙 표시 ──
    def quiet_moons_sync(self):
        want = self.quiet_now and not self.meet_hidden and not getattr(self, "game_on", False)
        moons = getattr(self, "quiet_moons", {})
        live = [b for b in self.buddies if b.isVisible()] if want else []
        for b in list(moons):
            if b not in live:
                try:
                    moons.pop(b).close()
                except RuntimeError:
                    moons.pop(b, None)
        for i, b in enumerate(live):
            if b not in moons:
                txt = ("🌙 조용히" + (" (회의 중)" if self.quiet_now == "meet" else "")) if i == 0 else "🌙"
                moons[b] = Moon(b, txt)

    def quiet_follow(self):
        for m in list(getattr(self, "quiet_moons", {}).values()):
            m.follow()

    # ── 회의 중: 숨기기 · 알림 모아 두기 ──
    def quiet_hide(self, on):
        from minibuddies.controllers.gamemode import GAME_TIMERS
        if on == self.meet_hidden or getattr(self, "game_on", False):
            return
        if on:
            self.meet_hidden = True
            self.meet_stopped = []
            for name in GAME_TIMERS:
                t = getattr(self, name, None)
                if t is not None and t.isActive():
                    t.stop(); self.meet_stopped.append(name)
            for b in list(self.buddies):
                b.hide()
                if b.bubble:
                    b.bubble.hide()
            return
        self.meet_hidden = False
        for b in list(self.buddies):
            b.show()
            if b.bubble:
                b.bubble.show()
        for name in getattr(self, "meet_stopped", []):
            t = getattr(self, name, None)
            if t is not None:
                t.start()
        self.meet_stopped = []
        self._clock = time.perf_counter(); self._lag = 0

    def meet_keep(self, text, log, ids=()):
        """force_say 가 물어봄: 회의 중이면 예약 알림·브리핑·업데이트 소식은 모아 두고 True"""
        if self.quiet_now != "meet" or log not in MEET_KEEP:
            return False
        self.meet_missed = (getattr(self, "meet_missed", []) + [(str(text)[:120], list(ids))])[-8:]
        return True

    def quiet_meet_end(self):
        self.quiet_hide(False)
        missed, self.meet_missed = getattr(self, "meet_missed", []), []
        if missed and self.buddies:
            b = ([x for x in self.buddies if x.surface] or self.buddies)[0]
            text = "회의하는 동안 온 거야! " + " / ".join(t for t, _ids in missed[-4:])
            ids = [i for _t, x in missed for i in x]
            QTimer.singleShot(800, lambda: b in self.buddies and self.force_say(b, text[:300], None, raw=True, ids=ids))

    # ── 수다쟁이: 가끔 혼잣말 하나 더 ──
    def quiet_chatter(self):
        if self.chat_level() < 3 or self.quiet_now or getattr(self, "game_on", False) \
                or getattr(self, "focus_phase", None) == "work" or getattr(self, "scene", None):
            return
        free = [b for b in self.buddies if b.isVisible() and not b.bubble and b.surface
                and (self.chars.get(b.char) or {}).get("persona")]
        if not free or random.random() < 0.4:
            return
        b = random.choice(free)
        lines = [ln for it in self.chars[b.char]["persona"] for ln in (it[5] or [])]
        if lines:
            b.say(random.choice(lines), 120)
