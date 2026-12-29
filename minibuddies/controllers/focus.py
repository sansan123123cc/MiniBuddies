"""집중 모드 (뽀모도로): 정한 시간 동안 펫들이 제자리에서 조용히(수다·단체 놀이 없음) → 끝나면 '쉬자' 알림 → 쉬는 시간 뒤 다시.

끝내기 전까지 집중·쉬기를 되풀이. 그동안 Claude·예약 알림 말풍선(force_say)은 그대로 뜸.
"""

import datetime

from PyQt5.QtCore import QTimer

FOCUS_QUIET_TIMERS = ("gt", "r", "d")          # 단체 놀이·깜짝 놀이·둘이 놀기


class FocusController:
    focus_phase = None                          # None / "work" / "break"

    def focus_start(self, minutes=25, rest=5):
        self.focus_stop(silent=True)
        self.focus_len, self.focus_rest = int(minutes), int(rest)
        self.focus_prev_rest = bool(self.cfg.get("rest_mode", False))
        self.focus_count = 0
        self._focus_phase("work")

    def _focus_phase(self, phase):
        self.focus_phase = phase
        mins = self.focus_len if phase == "work" else self.focus_rest
        self.focus_end = datetime.datetime.now() + datetime.timedelta(minutes=mins)
        if not getattr(self, "focus_t", None):
            self.focus_t = QTimer(singleShot=True, timeout=self._focus_next)
        self.focus_t.start(mins * 60 * 1000)
        b = ([x for x in self.buddies if x.surface] or self.buddies or [None])[0]
        if phase == "work":
            for name in FOCUS_QUIET_TIMERS:
                t = getattr(self, name, None)
                if t is not None:
                    t.stop()
            if not self.cfg.get("rest_mode"):
                self.set_rest(True)                 # 제자리에서 책·게임·뒹굴
            if b:
                self.force_say(b, f"집중 시작! {mins}분 뒤에 부를게. 조용히 있을게~", 6, raw=True)
        else:
            self.focus_count += 1
            if bool(self.cfg.get("rest_mode")) != self.focus_prev_rest:
                self.set_rest(self.focus_prev_rest)
            for name in ("r", "d"):
                t = getattr(self, name, None)
                if t is not None and not t.isActive():
                    t.start()
            done = self.focus_count * self.focus_len
            for i, x in enumerate(list(self.buddies)):
                QTimer.singleShot(i * 300, lambda x=x: x in self.buddies and x.surface and (self.ground(x), x.set("cheer", 120)))
            if b:
                self.force_say(b, f"수고했어! 집중 {self.focus_count}번째 끝 (오늘 {done}분). {mins}분 쉬자~ 스트레칭!", 20, raw=True)
        self._focus_tip()

    def _focus_next(self):
        if self.focus_phase == "work":
            self._focus_phase("break")
        elif self.focus_phase == "break":
            b = ([x for x in self.buddies if x.surface] or self.buddies or [None])[0]
            if b:
                self.force_say(b, "쉬는 시간 끝! 다시 집중하자 💪", 6, raw=True)
            self._focus_phase("work")

    def focus_stop(self, silent=False):
        if self.focus_phase is None:
            return
        was = self.focus_phase
        self.focus_phase = None
        if getattr(self, "focus_t", None):
            self.focus_t.stop()
        if bool(self.cfg.get("rest_mode")) != getattr(self, "focus_prev_rest", False):
            self.set_rest(getattr(self, "focus_prev_rest", False))
        for name in FOCUS_QUIET_TIMERS:
            t = getattr(self, name, None)
            if t is not None and not t.isActive() and not getattr(self, "game_on", False):
                t.start(60000) if name == "gt" else t.start()
        self._focus_tip()
        if not silent and self.buddies:
            n = getattr(self, "focus_count", 0)
            self.force_say(self.buddies[0], f"집중 모드 끝! 오늘 {n}번 했어, 잘했어~" if n else "집중 모드 끝!", 6, raw=True)
        self.ask_log(f"focus: stop ({was})")

    def focus_left(self):
        """남은 분 (없으면 0)"""
        if self.focus_phase is None:
            return 0
        return max(0, int((self.focus_end - datetime.datetime.now()).total_seconds() // 60) + 1)

    def focus_quiet(self):
        return self.focus_phase == "work"

    def focus_label(self):
        if self.focus_phase == "work":
            return f"집중 중 · {self.focus_left()}분 남음"
        if self.focus_phase == "break":
            return f"쉬는 중 · {self.focus_left()}분 남음"
        return ""

    def _focus_tip(self):
        tray = getattr(self, "tray", None)
        if tray is not None and not getattr(self, "game_on", False):
            try:
                from minibuddies.catalog import APP_NAME
                tray.setToolTip(f"{APP_NAME} — {self.focus_label()}" if self.focus_phase else APP_NAME)
            except Exception:
                pass

    def focus_title(self):
        return f"집중 모드 ({self.focus_label()})" if self.focus_phase else "집중 모드 (뽀모도로)"

    def focus_fill(self, fm):
        fm.clear()
        if self.focus_phase:
            fm.addAction("끝내기", self.focus_stop)
            if self.focus_phase == "work":
                fm.addAction("지금 쉬기", lambda: (self.focus_t.stop(), self._focus_phase("break")))
            else:
                fm.addAction("지금 다시 집중", lambda: (self.focus_t.stop(), self._focus_phase("work")))
            fm.addSeparator()
        for w, r in ((25, 5), (50, 10), (90, 15)):
            fm.addAction(f"{w}분 집중 · {r}분 쉬기", lambda w=w, r=r: self.focus_start(w, r))

    def focus_menu(self, parent):
        fm = parent.addMenu(self.focus_title())
        self.focus_fill(fm)
        return fm
