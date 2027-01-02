"""바로 시키기 (기획안 6탄 ④): 시키는 말만 바로, 묻는 말은 Claude 가 먼저"""
import datetime as dt
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from minibuddies.controllers import quickdo as qd

qa = QApplication.instance() or QApplication([])
NOW = dt.datetime(2027, 1, 2, 1, 43)


class App(qd.QuickDoController):
    def __init__(self):
        self.cfg, self.did, self.log = {"brief_keys": ["a"]}, [], []
        self.chars = {"arisa": {"label": "아리사"}, "lize": {"label": "리제"}, "rang": {"label": "랑"}}
        self.outfits = {"arisa": {"basic": {}, "shin": {}}}; self.outfit = {"arisa": "basic"}
        self.roster = ["arisa", "lize", "rang"]; self.team = ["arisa", "lize"]; self.one_each = True; self.size = 340
        self.buddies = [SimpleNamespace(char=c, state="walk", surface=True, cx=5, bubble=None, isVisible=lambda: True) for c in ("arisa", "lize")]
        self.focus_phase = None; self.music_on = "내 재생목록"; self.w = {"on": True}

    def __getattr__(self, k):                                    # 나머지 앱 기능은 불린 것만 기록
        if k.startswith("__") or k in ("upd_ready",):
            raise AttributeError(k)
        return lambda *a, **kw: self.did.append((k, a)) or None
    ask_log = lambda self, s: self.log.append(s)
    music_list = lambda self: [{"name": "내 재생목록", "url": "http"}]
    outfit_label = lambda self, c, o: {"basic": "기본", "shin": "신의상"}[o]
    wcfg = lambda self: self.w
    hotkey_label = lambda self, k: "Ctrl+Alt+G"
    light_on = lambda self: False
    focus_default = lambda self: (25, 5)
    focus_label = lambda self: "집중 중"
    attend_row = lambda self: ("📅", "출석 0/3", "크랙 남았어요", "가자")
    brief_keys = lambda self: self.cfg["brief_keys"]


def top(q, app=None):
    a = app or App()
    r = qd.QuickDo(a, a.buddies[0], q, NOW).find()
    return (r[0]["id"] if r[0]["sure"] else None, r[0]) if r else (None, None)


@pytest.mark.parametrize("q,want", [
    ("껐다켜", "restart"), ("껐다 켜!", "restart"), ("아리사야 껐다 켜", "restart"), ("펫 좀 껐다가 다시 켜줘", "restart"),
    ("지금 램을 대체 어디서 쓰길래 이렇게 꽉차있지??", "memory"), ("메모리", "memory"), ("컴퓨터 왜 이렇게 느려", "memory"),
    ("자꾸꺼지는이유가뭐야?", "why"), ("왜 꺼졌어?", "why"), ("노래꺼줄래?", "music_off"), ("노래 좀 틀어줄래", "music_on"),
    ("제자리에 가만히있으렴", "stay"), ("가만히 있어", "stay"), ("이제 돌아다녀도 돼", "roam"), ("조용히 해", "quiet"), ("이제 말해도 돼", "talk"),
    ("크게", "size"), ("좀 작아져봐", "size"), ("옷 갈아입어", "outfit"), ("랑 불러줘", "call"), ("리제 보내", "leave"),
    ("배경 바꿔줘", "wall"), ("배경화면 다른거로 바꿔줘", "wall"), ("배경 멈춰", "wall_stop"), ("배경 꺼", "wall_off"),
    ("집중 25분 시작", "focus"), ("집중", "focus"), ("브리핑 보여 줘", "brief"), ("오늘 소식 있어?", "brief"), ("브리핑 다시 찾아줘", "brief_get"),
    ("자러 갈게", "night"), ("나 이제 잔다", "night"), ("잘 자", "night"), ("이거 끝나면 알려 줘", "watch"), ("다 되면 말해 줘", "watch"), ("출석하자", "attend"), ("출석", "attend"), ("오늘 출첵 가자", "attend"), ("숨어", "hide"), ("게임모드", "hide"), ("터치 꺼", "touch"), ("단축키 설정 열어", "settings"), ("업데이트 있어?", "update"),
    ("PM 9:41에 알려줘", "remind"), ("10분 뒤에 빨래 꺼내라고 알려줘", "remind"), ("30분 타이머", "remind"),
])
def test_commands(q, want):
    assert top(q)[0] == want


@pytest.mark.parametrize("q", [
    "오늘 저녁 뭐 먹지?", "안녕", "컴퓨터 껐다 켜는 법 알려줘", "램 16기가 추천해줘", "컴퓨터가 자꾸 꺼지는 이유가 뭐야", "노래 추천해줘", "노래 가사 뜻이 뭐야",
    "노래 그만 듣고 싶은데 뭐하지", "글자 크게", "작게 접는 우산", "숨어 있는 맛집", "조용히 살고 싶다", "시끄러운 이웃 대처법", "가만히 있으면 안 되는 이유",
    "불 다시 켜", "배경 추천해줘", "집중 안 돼 어떡하지", "3시에 뭐 먹지", "내일 날씨 알려줘", "파이썬으로 타이머 만드는 법 알려줘", "5시간 자면 괜찮아?",
    "회의는 3시에 시작한다고 팀장한테 말해야 하는데 뭐라고 하지", "산책 가기 좋은 날씨야?", "소설 첫 문장 써줘", "",
])
def test_questions_go_to_claude(q):
    assert top(q)[0] is None


@pytest.mark.parametrize("q,at,what", [
    ("10분 뒤에 빨래 꺼내라고 알려줘", dt.datetime(2027, 1, 2, 1, 53), "빨래 꺼내기"), ("한 시간 뒤에 라면 불 끄라고 말해줘", dt.datetime(2027, 1, 2, 2, 43), "라면 불 끄기"),
    ("2시간 반 뒤에 알려줘", dt.datetime(2027, 1, 2, 4, 13), ""), ("PM 9:41에 알려줘", dt.datetime(2027, 1, 2, 21, 41), ""),
    ("9시 41분에 알려줘", dt.datetime(2027, 1, 2, 9, 41), ""), ("1시에 알려줘", dt.datetime(2027, 1, 2, 13, 0), ""), ("오후 3시 반에 회의 있다고 알려줘", dt.datetime(2027, 1, 2, 15, 30), "회의 있다"),
    ("내일 아침 9시에 깨워줘", dt.datetime(2027, 1, 3, 9, 0), ""), ("내일 3시에 병원 가라고 알려줘", dt.datetime(2027, 1, 3, 15, 0), "병원 가기"),
    ("밤 12시에 자라고 말해줘", dt.datetime(2027, 1, 3, 0, 0), "자기"), ("1월 5일 저녁 8시에 쿠키 받으라고 알려줘", dt.datetime(2027, 1, 5, 20, 0), "쿠키 받기"),
])
def test_when(q, at, what):
    got = qd.parse_when(q, NOW)
    assert got[0] == at and qd.remind_what(got[1]) == what


def test_running_and_undo():
    a = App(); _i, act = top("크게", a); r = act["run"](); assert a.did[-1] == ("set_size", (424,)) and callable(r["undo"]); r["undo"](); assert a.did[-1] == ("set_size", (340,))
    _i, act = top("랑 불러줘", a); r = act["run"](); assert a.did[-1] == ("set_team", (["arisa", "lize", "rang"],)) and "랑 불렀" in r["say"]
    _i, act = top("리제 불러", a); assert "벌써 와 있" in act["run"]()["say"]
    _i, act = top("껐다 켜", a); act["run"](); assert a.cfg["hello_after"]["char"] == "arisa"
    _i, act = top("신의상 입어줘", a); assert act["sub"] == "신의상"


def test_turned_off():
    a = App(); a.cfg["quick_do"] = False; assert a.quick_match("껐다 켜", a.buddies[0]) == []


def test_memory_groups_by_program():
    from unittest.mock import patch
    from minibuddies import procinfo as pi
    G = 1 << 30
    with patch.object(pi, "names", lambda: {0: "", 10: "whale.exe", 11: "whale.exe", 12: "game.exe", 13: "pythonw.exe", 14: "secret.exe"}), \
            patch.object(pi, "measure", lambda p: None if p == 14 else ({10: 2 * G, 11: 3 * G, 12: 4 * G, 13: G // 2}[p], 0, 0)):
        top_, miss = pi.top_memory({13}, n=2)
    assert top_ == [("whale.exe", 5 * G), ("game.exe", 4 * G), ("", G // 2)] and miss == 1
