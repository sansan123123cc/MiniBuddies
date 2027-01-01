"""매일 하는 게임 출석 (기획안 6탄 ③)"""
import datetime as dt
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from minibuddies.controllers import games as gm


class App(gm.GamesController):
    def __init__(self, **g):
        self.cfg = {"games": {"zenlesszonezero.exe": {"name": "젠레스 존 제로", "reset": "05:00", "daily": True, "log": {}, **g}}}
        self.said, self.buttons, self.log = [], {}, []; self.idle, self.game_on, self.quiet_now, self.focus_phase, self.game_lock = 10, False, None, None, False
        self.game_exe = self.game_title = ""
        self.buddies = [SimpleNamespace(char="arisa", surface=True, isVisible=lambda: True, bubble=None, set=lambda *a: None)]
    save_cfg = lambda self: None
    idle_seconds = lambda self: self.idle
    ask_log = lambda self, s: self.log.append(s)
    force_say = lambda self, b, t, *a, **k: self.said.append(t)
    say_buttons = lambda self, b, btn, life_ms=0: setattr(self, "buttons", dict(btn))


def test_day_starts_at_reset():
    d = lambda *a: dt.datetime(2027, 1, 2, *a)
    assert gm.game_day("05:00", d(4, 59)) == "2027-01-01" and gm.game_day("05:00", d(5, 0)) == "2027-01-02"
    assert gm.next_reset("05:00", d(4, 0)) == d(5, 0) and gm.next_reset("05:00", d(5, 0)) == dt.datetime(2027, 1, 3, 5, 0)


def test_only_before_reset_and_only_when_not_played():
    a = App(); at = lambda h, m=0: dt.datetime(2027, 1, 2, h, m); k = "zenlesszonezero.exe"
    assert a.games_due(at(3, 20)) == [] and a.games_due(at(3, 31)) == [(k, 89)]
    a.cfg["games"][k]["log"] = {"2027-01-01": 3}; assert a.games_due(at(3, 31)) == []                  # 3분이면 했음
    a.cfg["games"][k]["log"] = {"2026-12-31": 90}; assert a.games_due(at(3, 31)) == [(k, 89)]           # 어제 한 건 오늘 것이 아님
    a.cfg["games"][k]["told"] = "2027-01-01"; assert a.games_due(at(3, 40)) == []
    b = App(daily=None); assert b.games_due(at(3, 31)) == []                                            # 물어보기 전이면 안 챙김


def test_tells_once_and_snoozes_once(monkeypatch):
    now = [dt.datetime(2027, 1, 2, 3, 31)]

    class D(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return now[0]
    monkeypatch.setattr(gm.datetime, "datetime", D); monkeypatch.setattr(gm.time, "time", lambda: now[0].timestamp())
    a = App(); a.idle = 900; a._games_check(); assert a.said == []                                      # 자리에 없으면 말 안 함
    a.idle = 5; a._games_check(); a._games_check()
    assert a.said == ["오늘 젠레스 존 제로 안 켰어요! 5시에 초기화예요 (1시간 29분 남음)"] and list(a.buttons) == ["30분 뒤에 다시", "오늘은 됐어"]
    a.buttons["30분 뒤에 다시"](); now[0] += dt.timedelta(minutes=20); a._games_check(); assert len(a.said) == 1
    now[0] += dt.timedelta(minutes=11); a._games_check(); assert len(a.said) == 2 and list(a.buttons) == ["오늘은 됐어"]
    now[0] += dt.timedelta(minutes=20); a._games_check(); assert len(a.said) == 2


def test_asks_about_new_game_once():
    a = App(daily=None); a.game_exe = "ZenlessZoneZero.exe"; a.game_played = 9; assert not a.games_should_ask()
    a.game_played = 72; assert a.games_should_ask(); a.games_ask(a.buddies[0])
    assert a.said == ["젠레스 존 제로 1시간 12분! 매일 하는 게임이에요? 안 한 날 새벽 5시 초기화 전에 알려 줄까요?"]
    a.buddies[0].say = lambda *x, **k: None
    a.buttons["아니"](); assert a.cfg["games"]["zenlesszonezero.exe"]["daily"] is False and not a.games_should_ask()


def test_names():
    a = App(); a.cfg = {}
    assert a.game_name("ZenlessZoneZero.exe", "ZenlessZoneZero") == "젠레스 존 제로" and a.game_name("whale.exe", "유튜브") == "" and a.game_name("LockApp.exe", "x") == ""
    assert a.game_name("Client-Win64-Shipping.exe", "명조：워더링 웨이브") == "명조：워더링 웨이브" and a.game_name("foo.exe", "") == "foo"
