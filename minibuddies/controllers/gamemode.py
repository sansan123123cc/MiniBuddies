"""게임 모드: 메뉴·Ctrl+Alt+G 한 번에 펫·말풍선·위젯 숨기기 + 배경 멈춤 + 펫 계산 멈춤. 다시 누르면 원래대로.

그동안 온 말풍선(예약 알림·브리핑 등)은 모아 뒀다가 끝날 때 한꺼번에 알려 줌.
"""

from PyQt5.QtCore import QTimer

# 게임 모드 동안 멈출 타이머 (app.py 에서 만든 이름). 시계·예약 알림(mint)·업데이트·명령 받기(cq)는 그대로 둠
GAME_TIMERS = ("t", "wd", "rt", "gt", "w", "topt", "idlt", "curt", "kanit", "r", "d", "oc")


class GameModeController:
    game_on = False

    def game_toggle(self):
        self.game_mode(not self.game_on)

    # ── 전체화면 게임·동영상이 앞에 오면 알아서 (설정 game_auto, 기본 켬) ──
    def game_auto_start(self):
        self.game_auto_hits = 0; self.game_auto_miss = 0; self.game_auto_skip = 0
        self.gat = QTimer(timeout=self.game_auto_tick); self.gat.start(2000)

    def game_auto_tick(self):
        if not self.cfg.get("game_auto", True):
            return
        try:
            from minibuddies.wallpaper import desktop_win as dw
            mons, hwnd = dw.fullscreen_app()
        except Exception:
            return
        if hwnd and hwnd == getattr(self, "game_auto_skip", 0):    # 사용자가 이 창에선 직접 끔 → 그 창이 끝날 때까진 안 켬
            return
        if not hwnd:
            self.game_auto_skip = 0
        if not self.game_on:
            self.game_auto_hits = self.game_auto_hits + 1 if hwnd else 0
            if self.game_auto_hits >= 2:                       # 4초 넘게 계속 전체화면이면
                self.game_auto_hits = 0
                self.game_mode(True, auto=hwnd)
        elif getattr(self, "game_by_auto", 0):
            self.game_auto_miss = 0 if hwnd else self.game_auto_miss + 1
            if self.game_auto_miss >= 2:                       # 전체화면이 4초 넘게 없으면 돌아옴
                self.game_auto_miss = 0
                self.game_mode(False)

    def game_mode(self, on, auto=0):
        on = bool(on)
        if on == self.game_on:
            return
        if not on and getattr(self, "game_by_auto", 0) and not auto:
            try:                                               # 자동으로 켜진 걸 사용자가 끄면 그 창 동안은 다시 안 켬
                from minibuddies.wallpaper import desktop_win as dw
                self.game_auto_skip = dw.fullscreen_app()[1]
            except Exception:
                pass
        self.game_by_auto = auto if on else 0
        if on:
            if getattr(self, "meet_hidden", False):   # 회의 중 숨김은 풀고 게임 모드가 이어받음
                self.quiet_hide(False)
            if getattr(self, "scene", None):         # 합동 장면은 끝내고 숨김 (장면 창이 남지 않게)
                try:
                    self.scene_end()
                except Exception:
                    pass
            self.game_on = True
            self.game_missed = []
            self.game_stopped = []
            for name in GAME_TIMERS:                 # 펫 움직임 계산을 멈춰서 CPU 도 쉼
                t = getattr(self, name, None)
                if t is not None and t.isActive():
                    t.stop(); self.game_stopped.append(name)
            for b in list(self.buddies):
                b.hide()
                if b.bubble:
                    b.bubble.hide()
            self.game_wins = [w for w in list(getattr(self, "widget_wins", {}).values()) if w.isVisible()]
            for w in self.game_wins:
                w.hide()
            self.game_wall = not getattr(self, "wall_paused", False)
            if self.game_wall:
                self.wall_pause_all(True)
            self.ask_log("game mode: on" + (" (전체화면 앱이라 자동)" if auto else ""))
            self._game_tray(f"게임 모드 중 — {self.hotkey_label('game') or '트레이 아이콘'} 또는 트레이 메뉴로 끝내기", toast=not auto)   # 게임 위에 알림 안 띄움
            return
        self.game_on = False
        if getattr(self, "game_wall", False):
            self.wall_pause_all(False)
            self.wall_state = None                   # 가려진 모니터 멈춤을 다시 계산하게
        for w in getattr(self, "game_wins", []):
            try:
                w.show()
            except Exception:
                pass
        self.game_wins = []
        for b in list(self.buddies):
            b.show()
            if b.bubble:
                b.bubble.show()
        for name in getattr(self, "game_stopped", []):
            t = getattr(self, name, None)
            if t is not None:
                t.start()
        self.game_stopped = []
        import time
        self._clock = time.perf_counter(); self._lag = 0      # 멈춘 동안을 한꺼번에 계산하지 않게
        self.ask_log("game mode: off")
        self._game_tray(None)
        missed = getattr(self, "game_missed", [])
        self.game_missed = []
        if missed and self.buddies:
            b = ([x for x in self.buddies if x.surface] or self.buddies)[0]
            text = "게임하는 동안 온 거야! " + " / ".join(missed[-4:])
            QTimer.singleShot(600, lambda: b in self.buddies and self.force_say(b, text[:300], None, raw=True))
        elif self.buddies:
            b = self.buddies[0]
            QTimer.singleShot(300, lambda: b in self.buddies and b.say("다녀왔어~ 재밌었어?", 120))

    def game_keep(self, text):
        """게임 모드면 말풍선 대신 모아 두고 True"""
        if not self.game_on:
            return False
        self.game_missed = (getattr(self, "game_missed", []) + [str(text)[:120]])[-8:]
        return True

    def _game_tray(self, tip, toast=True):
        tray = getattr(self, "tray", None)
        if tray is None:
            return
        try:
            from minibuddies.catalog import APP_NAME
            tray.setToolTip(tip or APP_NAME)
            if tip and toast:
                tray.showMessage(APP_NAME, "게임 모드 켰어요. 펫·위젯은 숨고 배경은 멈춰요.\n" + (f"{self.hotkey_label('game')} 를 다시 누르면 돌아와요." if self.hotkey_label("game") else "트레이 아이콘을 누르면 돌아와요."))
        except Exception:
            pass
