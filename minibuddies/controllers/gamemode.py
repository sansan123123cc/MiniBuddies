"""게임 모드: 메뉴·Ctrl+Alt+G 한 번에 펫·말풍선·위젯 숨기기 + 배경 멈춤 + 펫 계산 멈춤. 다시 누르면 원래대로.

그동안 온 말풍선(예약 알림·브리핑 등)은 모아 뒀다가 끝날 때 한꺼번에 알려 줌.
자동(전체화면 앱): 게임 중에 다른 창을 잠깐 보는 건 그대로 두고, 2분 넘게 안 돌아오거나 게임을 끄면 그때 나옴.
"""

import time

from PyQt5.QtCore import QTimer

from minibuddies.controllers.games import GamesController
from minibuddies.controllers.gameside import SIDE_KEEP, GameSideController, fmt_mins, tone

# 게임 모드 동안 멈출 타이머 (app.py 에서 만든 이름). 시계·예약 알림(mint)·업데이트·명령 받기(cq)는 그대로 둠
GAME_TIMERS = ("t", "wd", "rt", "gt", "w", "topt", "idlt", "curt", "kanit", "r", "d", "oc")
# 자동 게임 모드 (2초마다 셈). 예전엔 전체화면이 4초만 안 보여도 바로 끝내서, 게임하다 다른 창을 볼 때마다
# 펫·위젯·배경이 나왔다 숨었다 했음 (실제 PC 기록: 하루 100번 안팎, 나와 있던 시간 가운데값 18초)
ENTER, LEAVE_END, LEAVE_AWAY = 2, 2, 60        # 켜기 4초 · 전체화면을 끝냈으면 4초 뒤 · 창만 바꾼 거면 2분 뒤
HELLO_MIN = 10                                 # 자동으로 켜졌던 건 이만큼(분) 넘었을 때만 '다녀왔어~'


class GameModeController(GameSideController, GamesController):
    game_on = False
    game_lock = False        # 잠금 화면 때문에 켜진 것 (게임 아님)
    game_exe = game_title = ""

    def game_toggle(self):
        self.game_mode(not self.game_on)

    # ── 전체화면 게임·동영상이 앞에 오면 알아서 (설정 game_auto, 기본 켬) ──
    def game_auto_start(self):
        self.game_auto_hits = 0; self.game_auto_miss = 0; self.game_auto_skip = 0
        self.gat = QTimer(timeout=self.game_auto_tick); self.gat.start(2000)
        if self.cfg.get("game_auto", True):                    # 게임하는 중에 (다시) 켜졌으면 처음부터 숨음 — 게임 위로 튀어나오지 않게
            try:
                from minibuddies.wallpaper import desktop_win as dw
                mons, hwnd = dw.fullscreen_app()
                if hwnd:
                    self.game_auto_enter(hwnd, mons)
                    for ms in (6000, 12000, 30000):            # 배경 재생기는 나중에 뜨니까 멈춤을 다시 알림
                        QTimer.singleShot(ms, lambda: getattr(self, "wall_paused", False) and self.wall_send(cmd="pause", mon=None, on=True))
            except Exception as e:
                self.ask_log(f"game mode: {type(e).__name__} {e}")

    def game_auto_tick(self):
        if self.game_on:                                       # 숨어 있는 동안 새로 나온 펫·위젯·사용량 창도 숨김
            for b in list(self.buddies):
                if b.isVisible():
                    b.hide()
            for w in list(getattr(self, "widget_wins", {}).values()):
                if w.isVisible():
                    w.hide(); self.game_wins.append(w)
            self.game_usage_hide()
        if not self.cfg.get("game_auto", True):
            if getattr(self, "game_by_auto", 0):               # 켜져 있는 동안 설정에서 끔
                self.game_auto_leave()
            return
        try:
            from minibuddies.wallpaper import desktop_win as dw
            mons, hwnd = dw.fullscreen_app()
        except Exception:
            return
        skip = getattr(self, "game_auto_skip", 0)
        if skip:                                               # 사용자가 이 창에선 직접 끔 → 그 창이 끝날 때까진 안 켬
            if hwnd == skip:
                return
            if not dw.still_full(skip):
                self.game_auto_skip = 0
        if not self.game_busy():
            self.game_auto_hits = self.game_auto_hits + 1 if hwnd else 0
            if self.game_auto_hits >= ENTER:
                self.game_auto_hits = self.game_auto_miss = 0
                self.game_auto_enter(hwnd, mons)
        elif getattr(self, "game_by_auto", 0):
            if hwnd:
                self.game_auto_miss = 0
                if hwnd != self.game_by_auto:                  # 다른 전체화면 창으로 바꿔도 이어짐
                    self.game_by_auto = hwnd
                    self.game_note(hwnd)
                if not self.game_lock and bool(self.game_side) != self.side_wanted(mons):
                    self.game_auto_enter(hwnd, mons)           # 게임을 다른 모니터로 옮겼거나 설정을 바꿈
                elif self.game_side:
                    self.game_side["mons"] = set(mons)
                    self.game_side_sweep()
                return
            self.game_auto_miss += 1
            if self.game_auto_miss >= (LEAVE_AWAY if dw.still_full(self.game_by_auto) else LEAVE_END):
                self.game_auto_miss = 0
                self.game_auto_leave()

    def game_note(self, hwnd):
        """앞에 있는 전체화면 창이 무슨 프로그램인지 기억 (이름·출석·로그용)"""
        try:
            from minibuddies.wallpaper import desktop_win as dw
            self.game_exe, self.game_title = dw.exe_of(hwnd), dw.title_of(hwnd)
        except Exception:
            self.game_exe = self.game_title = ""
        self.game_lock = self.game_exe.lower() == "lockapp.exe"    # 윈도우 잠금 화면도 전체화면 창 — 쉬는 건 같고 말만 다르게

    def game_auto_enter(self, hwnd, mons):
        """알아서 켜기: 게임이 안 덮은 모니터에 친구가 있으면 그 친구는 두고(옆에서 놀기), 아니면 전부 숨김"""
        t0 = self.game_t0 if self.game_busy() else time.time()
        kept = getattr(self, "game_missed", []) if self.game_busy() else []
        if not self.game_busy():
            self.game_played = 0
        self.game_note(hwnd)
        if not self.game_lock and self.side_wanted(mons):
            if self.game_on:
                self.game_mode(False, auto=-2)
            self.game_side_on(hwnd, mons)
            self.game_by_auto = hwnd
            self.ask_log(f"game side: on ({self.game_exe or '전체화면'} · 옆 모니터 {len(self.side_pets(mons))}명)")
        else:
            self.game_mode(True, auto=hwnd)
        self.game_t0, self.game_missed = t0, kept

    def game_auto_leave(self):
        """알아서 끝내기"""
        if self.game_side:
            self.game_side_off()
            self.game_by_auto = 0
            self.ask_log("game side: off")
            self.game_bye(True, side=True)
        elif self.game_on:
            self.game_mode(False, auto=-1)

    def game_mode(self, on, auto=0):
        """auto: 켤 때 = 전체화면 창 hwnd, 끌 때 = -1 (알아서 끝남) · -2 (말없이 넘어감). 0 = 사용자가 직접"""
        on = bool(on)
        if on == self.game_on:
            return
        kept = []
        if on and self.game_side:                              # 옆에서 놀던 중 직접 켜면 전부 숨김 (모아 둔 건 그대로 이어받음)
            kept = list(getattr(self, "game_missed", []))
            self.game_side_off(quiet=True)
        if not on and getattr(self, "game_by_auto", 0) and not auto:
            try:                                               # 자동으로 켜진 걸 사용자가 끄면 그 창 동안은 다시 안 켬
                from minibuddies.wallpaper import desktop_win as dw
                self.game_auto_skip = dw.fullscreen_app()[1] or self.game_by_auto
            except Exception:
                pass
        was_auto = bool(getattr(self, "game_by_auto", 0))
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
            self.game_t0 = time.time()
            if not auto:
                self.game_exe = self.game_title = ""; self.game_lock = False
            self.game_missed = kept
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
            self.game_usage_hide()
            self.game_clear()
            self.game_wall = not getattr(self, "wall_paused", False)
            if self.game_wall:
                self.wall_pause_all(True)
            self.ask_log("game mode: on" + (f" (전체화면이라 자동{': ' + self.game_exe if self.game_exe else ''})" if auto else ""))
            if hasattr(self, "passbar_update"):
                self.passbar_update()                           # 떠 있는 '터치' 버튼도 숨김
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
        self.game_usage_show()
        for b in list(self.buddies):
            b.show()
            if b.bubble:
                b.bubble.show()
        for name in getattr(self, "game_stopped", []):
            t = getattr(self, name, None)
            if t is not None:
                t.start()
        self.game_stopped = []
        self._clock = time.perf_counter(); self._lag = 0      # 멈춘 동안을 한꺼번에 계산하지 않게
        self.ask_log("game mode: off")
        if hasattr(self, "passbar_update"):
            self.passbar_update()
        self._game_tray(None)
        if auto != -2:
            self.game_bye(was_auto)

    def game_bye(self, was_auto, side=False):
        """끝났을 때 한마디: 그동안 온 것 → 처음 보는 게임이면 매일 하는지 → 오래 했을 때만 인사"""
        mins = (time.time() - getattr(self, "game_t0", 0)) / 60
        played = self.game_played if was_auto else 0                 # 진짜로 한 시간 (켜 둔 채 자리 비운 건 빼고)
        missed, self.game_missed = getattr(self, "game_missed", []), []
        b = next((x for x in self.buddies if x.surface and x.isVisible()), (self.buddies or [None])[0])
        if b is None:
            self.game_played = 0
            return
        game = self.game_name() if was_auto else "게임"               # 브라우저·동영상이면 빈 글자
        did = f"{game} {fmt_mins(played)}! " if game and played >= HELLO_MIN else ""
        away = self.game_lock or (was_auto and bool(game) and mins - played > 60)   # 잠가 뒀거나 게임을 켜 둔 채 오래 비움
        ask = was_auto and self.games_should_ask()
        if missed:
            text = did + ("자리 비운 동안" if away else "그동안" if did or not game else "게임하는 동안") + " 온 거야! " + " / ".join(t for t, _ids in missed[-4:])
            ids = [i for _t, x in missed for i in x]
            QTimer.singleShot(600, lambda: b in self.buddies and self.force_say(b, text[:300], None, raw=True, ids=ids))
        elif ask:
            self.games_ask(b)
        elif not away and (did or not was_auto or (mins >= HELLO_MIN and not side)):
            line = did + tone(b.char, "재밌었어?", "재밌었어요?") if did else "다녀왔어~ 재밌었어?"
            QTimer.singleShot(300, lambda: b in self.buddies and b.say(line, 160))
        self.game_played = 0

    def game_keep(self, text, ids=(), log=None):
        """게임 모드면 말풍선 대신 모아 두고 True. ids = 알림함 번호 (끝나고 눌러 닫으면 본 것으로)
        옆에서 노는 중엔 브리핑·업데이트 소식만 (예약 알림·대답은 다른 모니터에 바로)"""
        if not self.game_on and not (self.game_side and log in SIDE_KEEP):
            return False
        self.game_missed = (getattr(self, "game_missed", []) + [(str(text)[:120], list(ids))])[-8:]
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
