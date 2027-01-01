"""자동 게임 모드: 게임하다 잠깐 다른 창을 봐도 펫이 나왔다 숨었다 하지 않는지"""
import os
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from minibuddies.controllers import gamemode as gm
from minibuddies.wallpaper import desktop_win as dw

qa = QApplication.instance() or QApplication([])
GAME, VIDEO = 11, 22


class Pet(SimpleNamespace):
    """화면 이름(mon)만 아는 가짜 펫"""
    def __init__(self, app, mon="D1", char="arisa"):
        super().__init__(bubble=None, surface=True, drag=None, state="walk", goal=1, char=char, mon=mon, shown=True, chose=0)
        self.app = app
    hide = lambda self: setattr(self, "shown", False)
    show = lambda self: setattr(self, "shown", True)
    isVisible = lambda self: self.shown
    say = lambda self, t, n=0, **k: self.app.said.append(t)
    choose = lambda self: setattr(self, "chose", self.chose + 1)
    set = lambda self, *a: None


class App(gm.GameModeController):
    BUSY = ("air",)
    idle = 0

    def __init__(self, mons=("D1",), **cfg):
        self.cfg, self.said, self.log, self.walls, self.bars = dict(cfg), [], [], [], []
        self.buddies = [Pet(self, m) for m in mons]
        self.game_auto_hits = self.game_auto_miss = self.game_auto_skip = 0
        self.front, self.alive, self.exe, self.title, self.cover = 0, set(), "game.exe", "", {"D1"}
        self.game_played = 0; self.buttons = []

    ask_log = lambda self, s: self.log.append(s)
    hotkey_label = lambda self, k: ""
    wall_pause_all = lambda self, on: self.walls.append(on)
    force_say = lambda self, b, t, secs=None, raw=False, log=None, ids=None: self.said.append((t, ids))
    save_cfg = lambda self: None
    idle_seconds = lambda self: self.idle
    pet_mon = lambda self, b: b.mon
    passbar_update = lambda self: self.bars.append(not self.game_busy())
    say_buttons = lambda self, b, btn, life_ms=0: setattr(self, "buttons", btn)
    quiet_now = ""

    def patched(self):
        return [patch.object(dw, "fullscreen_app", lambda: (set(self.cover) if self.front else set(), self.front)),
                patch.object(dw, "still_full", lambda h: h in self.alive), patch.object(dw, "exe_of", lambda h: self.exe),
                patch.object(dw, "title_of", lambda h: self.title)]

    def run(self, secs, front=None):
        if front is not None:
            self.front = front
        ps = self.patched(); [p.start() for p in ps]
        for i in range(secs // 2):
            self.game_auto_tick()
            self.clock = getattr(self, "clock", 0) + 2
            if self.clock % 60 == 0:                     # 1분마다 (friends_minute 가 하는 일)
                self.games_minute()
        [p.stop() for p in ps]

    def user(self, on):
        ps = self.patched(); [p.start() for p in ps]
        self.game_mode(on)
        [p.stop() for p in ps]


def flips(a):
    return sum(s.startswith("game mode: on") for s in a.log)


def test_alt_tab_keeps_game_mode():
    a = App(); a.alive = {GAME}
    a.run(6, GAME); assert a.game_on
    for _ in range(40):                                  # 44초 게임 · 18초 딴 창 (실제 기록 가운데값)
        a.run(18, 0); assert a.game_on
        a.run(44, GAME)
    assert flips(a) == 1 and a.walls == [True]


def test_comes_back_two_minutes_after_leaving():
    a = App(); a.alive = {GAME}
    a.run(6, GAME); a.run(116, 0); assert a.game_on
    a.run(6, 0); assert not a.game_on


def test_closing_game_returns_fast():
    a = App(); a.alive = {GAME}
    a.run(6, GAME); a.run(60, 0); assert a.game_on       # 1분째 딴 창
    a.alive = set(); a.run(4, 0); assert not a.game_on    # 게임 끄면 바로


def test_auto_comes_on_again_after_auto_off():
    a = App(); a.alive = {GAME}
    a.run(6, GAME); a.run(130, 0); assert not a.game_on
    a.run(6, GAME); assert a.game_on                     # 저절로 끝난 건 '직접 끔'이 아니라서 다시 켜짐


def test_user_off_stays_off_for_that_game():
    a = App(); a.alive = {GAME}
    a.run(6, GAME); a.user(False); assert not a.game_on
    a.run(20, GAME); assert not a.game_on
    a.run(20, 0); a.run(20, GAME); assert not a.game_on  # 딴 창 보고 와도 그대로
    a.run(10, VIDEO); assert a.game_on                   # 다른 전체화면은 평소대로
    b = App(); b.alive = {GAME}
    b.run(6, GAME); b.run(10, 0); b.user(False)          # 딴 창 보는 동안 직접 끔
    b.run(20, GAME); assert not b.game_on
    b.alive = set(); b.run(2, 0); b.alive = {GAME}
    b.run(10, GAME); assert b.game_on                    # 게임을 껐다 다시 켜면 평소대로


def test_hello_only_after_long_game():
    a = App(); a.alive = {GAME}; a.exe = "ZenlessZoneZero.exe"; a.cfg["games"] = {"zenlesszonezero.exe": {"name": "젠레스 존 제로", "daily": False}}
    a.run(6, GAME); a.alive = set(); a.run(4, 0); wait(400); assert a.said == []
    a.alive = {GAME}; a.run(80 * 60, GAME); a.alive = set(); a.run(4, 0); wait(400)
    assert a.said == ["젠레스 존 제로 1시간 20분! 재밌었어요?"]
    a.said.clear(); a.user(True); a.user(False); wait(400)
    assert a.said == ["다녀왔어~ 재밌었어?"]             # 직접 켜고 끈 건 짧아도 인사


def test_video_is_not_a_game():
    a = App(); a.alive = {VIDEO}; a.exe, a.title = "whale.exe", "유튜브 - 웨일"
    a.run(50 * 60, VIDEO); assert a.game_on and not a.cfg.get("games")
    a.game_t0 -= 3000; a.alive = set(); a.run(4, 0); wait(400)
    assert a.said == ["다녀왔어~ 재밌었어?"]             # 이름·시간은 게임일 때만
    a.alive = {VIDEO}; a.run(6, VIDEO); a.game_t0 -= 9000; a.game_keep("알림"); a.said.clear(); a.alive = set(); a.run(4, 0); wait(700)
    assert a.said == [("그동안 온 거야! 알림", [])]        # 두 시간짜리 영화를 '자리 비움'이라고 하지 않음


def test_missed_notes_and_lock_screen():
    a = App(); a.alive = {GAME}
    a.run(6, GAME); assert a.game_keep("[브리핑] 소식", [7]) and a.game_keep("둘째")
    a.alive = set(); a.run(4, 0); wait(700)
    assert a.said == [("게임하는 동안 온 거야! [브리핑] 소식 / 둘째", [7])]
    b = App(); b.exe = "LockApp.exe"; b.alive = {GAME}
    b.run(6, GAME); assert b.game_lock
    b.game_keep("알림", [1]); b.alive = set(); b.game_t0 -= 9999; b.run(4, 0); wait(700)
    assert b.said == [("자리 비운 동안 온 거야! 알림", [1])]


# ── 옆에서 놀기: 모니터 두 개, 게임은 D1 ──
def test_pet_on_other_monitor_stays():
    a = App(("D2", "D1")); a.alive = {GAME}; other, here = a.buddies
    a.run(6, GAME)
    assert a.game_side and not a.game_on and other.shown and not here.shown
    assert other.chose == 1 and here.chose == 0           # 옆 모니터 친구만 게임기 꺼냄
    assert a.walls == [True] and a.bars[-1] is False      # 배경은 멈추고 '터치' 버튼은 숨김
    a.run(120, 0); assert not a.game_side and here.shown and a.walls == [True, False] and a.bars[-1] is True


def test_side_keeps_only_news():
    a = App(("D2",)); a.alive = {GAME}; a.run(6, GAME)
    assert a.game_keep("[브리핑] 소식", [1], "brief") and a.game_keep("새 버전", [2], "update")
    assert not a.game_keep("[예약] 빨래", [3], "remind") and not a.game_keep("대답", [4], "claude")


def test_all_hides_when_asked_or_covered():
    a = App(("D2",), game_scope="all"); a.alive = {GAME}; a.run(6, GAME)
    assert a.game_on and not a.game_side and not a.buddies[0].shown
    b = App(("D2",)); b.alive = {GAME}; b.cover = {"D1", "D2"}; b.run(6, GAME)
    assert b.game_on and not b.game_side
    c = App(("D1",)); c.alive = {GAME}; c.run(6, GAME)     # 친구가 게임 모니터에만 있으면
    assert c.game_on and not c.game_side
    d = App(("D2",)); d.exe = "LockApp.exe"; d.alive = {GAME}; d.run(6, GAME)
    assert d.game_on and not d.game_side                   # 잠금 화면은 전부


def test_game_moves_to_the_pets_monitor_and_back():
    a = App(("D2",)); a.alive = {GAME}; a.run(6, GAME); assert a.game_side
    a.game_keep("[브리핑] 소식", [1], "brief")
    a.cover = {"D2"}; a.run(2, GAME)
    assert a.game_on and not a.game_side and not a.buddies[0].shown and a.game_missed == [("[브리핑] 소식", [1])]
    a.cover = {"D1"}; a.run(2, GAME)
    assert a.game_side and not a.game_on and a.buddies[0].shown and a.game_missed == [("[브리핑] 소식", [1])]
    assert a.said == []                                     # 옮길 때 '다녀왔어' 안 함


def test_hotkey_while_beside_hides_all_and_keeps_notes():
    a = App(("D2",)); a.alive = {GAME}; a.run(6, GAME)
    a.game_keep("[브리핑] 소식", [1], "brief"); a.user(True)
    assert a.game_on and not a.game_side and not a.buddies[0].shown and a.game_missed == [("[브리핑] 소식", [1])]
    a.user(False); wait(700)
    assert a.buddies[0].shown and a.said == [("게임하는 동안 온 거야! [브리핑] 소식", [1])]


def test_turning_setting_off_ends_it():
    a = App(("D2",)); a.alive = {GAME}; a.run(6, GAME); a.cfg["game_auto"] = False; a.run(2, GAME)
    assert not a.game_side and not a.game_on


def wait(ms):
    from PyQt5.QtCore import QEventLoop, QTimer
    lo = QEventLoop(); QTimer.singleShot(ms, lo.quit); lo.exec_()
