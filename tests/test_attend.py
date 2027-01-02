"""출석 한 바퀴 (기획안 7탄)"""
import datetime as dt
import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from minibuddies.controllers import attend as at

qa = QApplication.instance() or QApplication([])
D = lambda *a: dt.datetime(2027, 1, 3, *a)


class App(at.AttendController):
    def __init__(self, names="크랙, 바베챗, 챗플"):
        self.cfg = {}; self.attend_cfg()["sites"] = at.parse_sites(names)
        self.said, self.buttons, self.log, self.opened, self.box = [], {}, [], [], []
        self.idle, self.busy, self.quiet_now, self.focus_phase = 5, False, None, None
        self.buddies = [SimpleNamespace(char="arisa", surface=True, isVisible=lambda: True, bubble=None, set=lambda *a: None, say=lambda t, *a, **k: self.said.append(t))]
    save_cfg = lambda self: None
    idle_seconds = lambda self: self.idle
    game_busy = lambda self: self.busy
    ask_log = lambda self, s: self.log.append(s)
    force_say = lambda self, b, t, *a, **k: self.said.append(t)
    say_buttons = lambda self, b, btn: setattr(self, "buttons", dict(btn))
    brief_pet = lambda self: self.buddies[0]
    inbox_add = lambda self, k, b, t: self.box.append((k, t))
    attend_open = lambda self, u: self.opened.append(u)


def clock(monkeypatch, now):
    class C(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return now[0]
    monkeypatch.setattr(at.datetime, "datetime", C); monkeypatch.setattr(at.time, "time", lambda: now[0].timestamp())


def test_parse():
    s = at.parse_sites("크랙, babechat\nexample.com/daily?x=1, 헛소리")
    assert [x["name"] for x in s] == ["크랙", "바베챗", "example.com"] and s[2]["url"] == "https://example.com/daily?x=1" and len({x["id"] for x in s}) == 3
    assert at.parse_sites("https://chatple.live/attendance")[0]["reward"] == "플링 500" and at.parse_sites("javascript:alert(1)") == []


def test_streak():
    log = ["2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02"]
    assert at.streak(log, D(1)) == 4 and at.streak(log + ["2027-01-03"], D(1)) == 5 and at.streak(log, D(1) + dt.timedelta(days=1)) == 0


def test_empty_list_is_silent():
    a = App(""); assert a.attend_due(D(12)) == "" and a.attend_row() is None


def test_asks_at_most_three_times(monkeypatch):
    now = [D(0, 3)]; clock(monkeypatch, now); a = App(); a._attend_check(); assert a.said == []
    now[0] = D(0, 6)
    for k, v in (("idle", 900), ("busy", True), ("quiet_now", "meet"), ("focus_phase", "work")):
        old = getattr(a, k); setattr(a, k, v); a._attend_check(); assert a.said == [], k; setattr(a, k, old)
    a._attend_check(); a._attend_check(); assert a.said == ["출석하러 갈까요? 3곳이에요"] and list(a.buttons) == ["가자", "30분 뒤에", "오늘은 쉴래"]
    a.buttons["30분 뒤에"](); now[0] = D(0, 20); a._attend_check(); assert len(a.said) == 1
    now[0] = D(0, 37); a._attend_check(); assert len(a.said) == 2 and "30분 뒤에" not in a.buttons
    now[0] = D(22); a._attend_check(); assert len(a.said) == 2
    now[0] = D(23, 31); a._attend_check(); a._attend_check(); assert len(a.said) == 3 and "곧 자정" in a.said[2]
    now[0] = D(0, 10) + dt.timedelta(days=1); a._attend_check(); assert len(a.said) == 4
    a.buttons["오늘은 쉴래"](); n = len(a.said); now[0] += dt.timedelta(hours=23, minutes=25); a._attend_check(); assert len(a.said) == n


def test_round(monkeypatch):
    now = [D(0, 10)]; clock(monkeypatch, now); a = App(); a._attend_check(); a.buttons["가자"]()
    assert a.opened == ["https://crack.wrtn.ai/cracker?tab=free"]                                        # 한 곳씩
    a.attend_next(True); a.attend_next(False); assert len(a.opened) == 3
    a.attend_next(True)
    assert a.box == [("attend", "출석: 크랙 1일째, 챗플 1일째")] and a.attend_run is None and a.attend_row()[1] == "출석 2/3"
    assert a.attend_due(D(23, 40)) == ""                                                                # 일부러 건너뛴 곳은 다시 안 물음
    a.attend_start(); assert a.opened[-1].startswith("https://babechat"); a.attend_next(True); assert a.attend_row() is None and a.attend_start() is False


def test_all_tabs_and_game_in_the_middle(monkeypatch):
    now = [D(0, 10)]; clock(monkeypatch, now); a = App(); a.attend_start(); a.attend_next(True)
    a.busy = True; a._attend_check(); assert a.attend_run is None and len(a.attend_day()["left"]) == 2
    a.busy = False; a._attend_check(); a._attend_check(); assert a.said == ["아까 하던 출석 2곳 남았어요. 이어서 갈까요?"]
    a.buttons["가자"](); assert a.attend_run["n"] == 2
