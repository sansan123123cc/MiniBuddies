"""앉으면 브리핑 (기획안 6탄 ②⑤): 대답 나누기 · 날짜 · 앉는 시각 · 한도 · 언제 찾고 언제 보여 주는지"""
import datetime as dt
import json
import os
import time
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from minibuddies.controllers.assistant import briefdata as bd
from minibuddies.controllers.assistant import briefing as br
from minibuddies.controllers.assistant.providers import claude_err_msg

qa = QApplication.instance() or QApplication([])
KEYS = ["크랙, 바베챗 등 캐릭터 AI채팅", "챗지피티, 클로드 등 LLM 소식", "호요버스 게임 관련 소식"]
TODAY = dt.date(2027, 1, 2)
J = lambda **k: json.dumps({"line": "한 줄", "detail": "자세히", "date": "", "until": False, "code": "", "url": "https://www.a.com/x", "official": True, **k}, ensure_ascii=False)


def test_topic_tag():
    assert [bd.topic_tag(k) for k in KEYS] == ["캐릭터 AI채팅", "LLM", "호요버스"] and bd.topic_tag("주식") == "주식"


def test_parse_lines_arrays_and_junk():
    out = "===SHORT===\n**안녕** 소식이에요\n===ITEMS===\n" + "\n".join([
        J(topic=3, title="쿠폰", date="2027-01-03", until=True, code="WITHCECILIA"), "말도 안 되는 줄 {깨짐",
        J(topic=2, title="지난 것", date="2026-12-01"), J(topic=2, title="먼 것", date="2030-01-01"), J(topic=9, title="없는 관심사"),
        J(topic=2, title="주소 이상", url="javascript:alert(1)"), '{"topic":1,"none":true}'])
    r = bd.parse(out, KEYS, TODAY)
    assert r["short"] == "안녕 소식이에요" and [x["title"] for x in r["items"]] == ["쿠폰", "지난 것", "먼 것", "주소 이상"]
    c, old, far, bad = r["items"]
    assert (c["date"], c["until"], c["code"]) == ("2027-01-03", True, "WITHCECILIA") and old["date"] == far["date"] == "" and not old["until"] and bad["url"] == ""
    assert r["quiet"] == [KEYS[0]]
    a = bd.parse("```json\n[" + J(topic=1, title="가") + ",\n" + J(topic=2, title="나").replace(", ", ",\n  ") + "]\n```", KEYS, TODAY)      # 목록·여러 줄로 써도
    assert [x["title"] for x in a["items"]] == ["가", "나"] and a["quiet"] == [KEYS[2]]
    assert bd.parse("그냥 글만 줬어요.\n- 소식", KEYS, TODAY)["items"] == []


def test_due_order_and_labels():
    it = lambda t, d, u: {"id": t, "title": t, "date": d, "until": u, "topic": KEYS[2], "code": ""}
    rec = {"items": [it("픽업", "2027-01-13", False), it("쿠폰", "2027-01-03", True), it("오늘", "2027-01-02", True), it("소식", "", False), it("지남", "2027-01-01", True)]}
    due, news = bd.split(rec, TODAY)
    assert [x["title"] for x in due] == ["오늘", "쿠폰", "픽업"] and [x["title"] for x in news] == ["소식", "지남"]
    assert [bd.due_text(x, TODAY) for x in due] == [("오늘까지", True), ("내일(1월 3일)까지", True), ("1월 13일", False)]


def test_remind_time():
    x = lambda d, u: {"title": "쿠폰", "date": d, "until": u, "code": "ABC"}
    now = dt.datetime(2027, 1, 2, 1, 0); sit = 21 * 60
    assert bd.remind_at(x("2027-01-05", True), now, sit) == dt.datetime(2027, 1, 4, 21, 10)          # 마감은 하루 전
    assert bd.remind_at(x("2027-01-13", False), now, sit) == dt.datetime(2027, 1, 13, 21, 10)        # 시작은 그날
    late = dt.datetime(2027, 1, 2, 22, 0)
    assert bd.remind_at(x("2027-01-03", True), late, sit) == dt.datetime(2027, 1, 3, 21, 10)         # 하루 전이 지났으면 마감 날
    assert bd.remind_at(x("2027-01-02", True), late, sit) == dt.datetime(2027, 1, 2, 23, 0)          # 오늘까지면 한 시간 뒤
    assert bd.remind_text(x("2027-01-05", True), dt.datetime(2027, 1, 4, 21, 10)) == "쿠폰 — 내일까지예요! 코드 ABC"
    assert bd.at_text(dt.datetime(2027, 1, 3, 0, 10), now) == "오늘 밤 12시" and bd.at_text(dt.datetime(2027, 1, 4, 21, 10), now, short=True) == "모레"


def test_learns_sitting_time():
    now = dt.datetime(2027, 1, 2, 12)
    at = lambda d, h, m: dt.datetime(2026, 12, d, h, m).timestamp()
    assert bd.sit_minute([at(30, 20, 56), at(31, 21, 10)], now) is None                                # 사흘 치 미만
    sits = [at(28, 20, 56), at(29, 21, 10), at(30, 1, 5), at(30, 20, 30), at(31, 22, 0), at(1, 9, 0)]     # 새벽 1시는 그 전날 밤에 이어진 것, 12/1 은 2주가 지남
    assert bd.sit_minute(sits, now) == 21 * 60 + 3


def test_limit_text():
    now = dt.datetime(2026, 12, 9, 9, 5)
    assert bd.limit_of("You've hit your weekly limit · resets Dec 12, 3pm (Asia/Seoul)", now) == (dt.datetime(2026, 12, 12, 15), "주간")
    assert bd.limit_of("You've hit your session limit · resets 1:30am", now) == (dt.datetime(2026, 12, 10, 1, 30), "5시간")
    assert bd.limit_of("weekly limit reached", now) == (None, "주간") and bd.limit_of("network error", now) is None
    assert "주간 한도를 다 썼어요" in claude_err_msg("You've hit your weekly limit · resets 3pm")


class Pet(SimpleNamespace):
    def __init__(self, app):
        super().__init__(char="arisa", state="walk", surface=True, drag=None, bubble=None, goal=1, vx=1)
        self.app = app
    isVisible = lambda s: True
    set = lambda s, *a: None
    say = lambda s, t, n=0, **k: s.app.said.append(t)


class App(br.BriefingController):
    def __init__(self, folder, **cfg):
        self.cfg = {"brief_on": True, "brief_keys": KEYS, **cfg}; self.folder = str(folder)
        self.said, self.log, self.ran, self.inbox, self.cards = [], [], [], [], []
        self.buddies = [Pet(self)]; self.chars = {"arisa": {"label": "아리사"}}; self.outfit = {}; self.roster = ["arisa"]
        self.idle, self.game, self.quiet_now, self.group, self.scene = 0, False, None, None, None
        self._brief_prev_idle, self._brief_back = 0.0, (0.0, 0.0)

    brief_dir = lambda self: self.folder
    idle_seconds = lambda self: self.idle
    game_busy = lambda self: self.game
    save_cfg = lambda self: None
    ask_log = lambda self, s: self.log.append(s)
    claude_cli = lambda self: "claude"
    brief_run = lambda self, prompt, cb, what, timeout=0: self.ran.append((prompt, cb)) or True
    force_say = lambda self, b, t, *a, **k: self.said.append(t)
    inbox_add = lambda self, kind, b, t, seen=True: self.inbox.append((kind, t, seen))
    care_notice = lambda self, k: self.said.append("care:" + k)
    add_reminder = lambda self, text, at=None, minutes=None, who=None: self.cfg.setdefault("reminders", []).append({"text": text, "at": dt.datetime.strptime(at, "%Y-%m-%d %H:%M").timestamp()})

    def brief_show(self, b=None, back=False):
        self.cards.append((self.cfg["brief_card"]["day"], back)); self.cfg["brief_card"]["st"] = "open"; return True
    brief_envelope = lambda self, hide=False: None


GOOD = "===SHORT===\n소식\n===ITEMS===\n" + J(topic=3, title="쿠폰", date=(dt.date.today() + dt.timedelta(days=5)).isoformat(), until=True)


def test_when_to_look(tmp_path):
    a = App(tmp_path, brief_time="09:00"); at = lambda h, m=0: dt.datetime(2027, 1, 2, h, m)
    assert not a.brief_due(at(8, 59)) and a.brief_due(at(9))
    a.cfg["sits"] = [dt.datetime(2026, 12, d, 21, 0).timestamp() for d in (29, 30, 31)]
    assert not a.brief_due(at(19, 59)) and a.brief_due(at(20))                                        # 밤 9시에 앉으니 8시에
    a.cfg["brief_when"] = "fix"; assert a.brief_due(at(9))
    a.cfg["brief_last"] = "2027-01-02"; assert not a.brief_due(at(22))


def test_card_waits_for_person(tmp_path):
    a = App(tmp_path); a.idle = 9999; a.brief_tick()
    a.start_briefing(); _p, cb = a.ran[0]; cb(GOOD, "")
    assert a.cards == [] and a.cfg["brief_card"]["st"] == "ready" and a.inbox == [("brief", "소식", True)]
    day = a.cfg["brief_card"]["day"]; assert bd.load(a.folder, day)["items"][0]["title"] == "쿠폰" and "■ " + KEYS[2] in open(tmp_path / f"{day}.txt", encoding="utf-8-sig").read()
    a.brief_tick(); assert a.cards == []
    a.idle = 0; a.game = True; a.brief_tick(); assert a.cards == []                                     # 게임 중이면 끝난 뒤
    a.game = False; a._brief_back = (time.time() - 3, 9999); a.brief_tick(); assert a.cards == [(day, True)]
    a.brief_tick(); assert len(a.cards) == 1


def test_sits_are_recorded(tmp_path):
    a = App(tmp_path); a.brief_tick(); assert not a.cfg.get("sits")                                    # 처음 켠 건 안 셈
    a.cfg["sit_last"] = time.time() - 3600; a.brief_tick(); assert not a.cfg.get("sits")
    a.cfg["sit_last"] = time.time() - 4 * 3600; a.idle = 300; a.brief_tick(); assert not a.cfg.get("sits")
    a.idle = 1; a.brief_tick(); a.brief_tick(); assert len(a.cfg["sits"]) == 1


def test_retry_once_then_tell(tmp_path):
    a = App(tmp_path, brief_time="00:00"); now = dt.datetime.now()
    assert a.brief_due(now); a.start_briefing(); a.ran[0][1]("", "network error")
    assert a.said == [] and not a.brief_due(now)                                                       # 말없이 30분 뒤 한 번 더
    a.cfg["brief_retry"]["at"] = time.time() - 1; assert a.brief_due(now)
    a.start_briefing(); a.ran[1][1]("", "network error"); assert len(a.said) == 1 and not a.brief_due(now)


def test_weekly_limit_waits_and_catches_up(tmp_path):
    a = App(tmp_path, brief_time="00:00"); now = dt.datetime.now(); free = now + dt.timedelta(hours=5)
    a.idle = 9999; a.start_briefing(); a.ran[0][1]("", f"You've hit your weekly limit · resets {free:%b} {free.day}, {free.hour % 12 or 12}:{free:%M}{'am' if free.hour < 12 else 'pm'}")
    assert a.said == [] and not a.brief_due(now) and a.limit_row()[1] == "Claude 주간 한도 다 씀" and "브리핑은 그때" in a.limit_row()[2]
    a.idle = 0; a.brief_tick(); a.brief_tick(); assert len(a.said) == 1 and "밀린 브리핑 찾아 둘게요" in a.said[0]   # 앉으면 한 번만 말함
    a.cfg["limit"]["until"] = time.time() - 1; assert a.limit_row() is None and a.brief_due(now)       # 풀리면 오늘 이미 해 봤어도 바로
    a.start_briefing(); a.ran[1][1](GOOD, ""); assert "limit" not in a.cfg


def test_plain_text_answer_still_works(tmp_path):
    a = App(tmp_path); a.start_briefing(); a.ran[0][1]("===SHORT===\n오늘 소식\n===FULL===\n■ 웹소설\n- 이벤트 소식", "")
    rec = bd.load(a.folder, a.cfg["brief_card"]["day"]); assert rec["items"] == [] and "이벤트 소식" in rec["text"] and a.cfg["brief_card"]["st"] in ("ready", "open")


def test_same_day_again_keeps_marks(tmp_path):
    old = dict(bd.parse(GOOD, KEYS, dt.date.today()), day="d", at=1, keys=KEYS, seen=True, bell={"x": 5})
    new = dict(bd.parse(GOOD + "\n" + J(topic=2, title="새것"), KEYS, dt.date.today()), day="d", at=2, keys=KEYS, seen=False)
    m = bd.merge(old, new)
    assert [x["title"] for x in m["items"]] == ["새것", "쿠폰"] and m["bell"] == {"x": 5} and not m["seen"] and m["items"][0]["new"]


def test_bell_and_like(tmp_path):
    a = App(tmp_path); a.start_briefing(); a.ran[0][1](GOOD, ""); rec = bd.load(a.folder, a.cfg["brief_card"]["day"]); x = rec["items"][0]
    t = a.brief_bell(rec, x); assert t and len(a.cfg["reminders"]) == 1 and bd.load(a.folder, rec["day"])["bell"]
    assert a.brief_bell(rec, x) == "" and a.cfg["reminders"] == [] and not bd.load(a.folder, rec["day"])["bell"]
    assert a.brief_like(rec, x, "more") == "more" and a.cfg["brief_more"] == ["쿠폰"]
    assert a.brief_like(rec, x, "less") == "less" and a.cfg["brief_more"] == [] and a.cfg["brief_less"] == ["쿠폰"]
    assert a.brief_like(rec, x, "less") is None and a.cfg["brief_less"] == []
    a.cfg["brief_more"] = ["쿠폰"]; assert "비슷한 걸 더 찾아 줘): 쿠폰" in a.brief_prompt(KEYS, "arisa", dt.datetime.now())
