"""사용량 창: 못 읽어도 마지막 값 · 크기 셋 · 펫이 하는 말 셋 (기획안 26탄)"""
import json
import time
from types import SimpleNamespace

import pytest

import claude_usage as cu
from minibuddies.controllers.usage import UsageController

N = time.time()


@pytest.fixture
def box(tmp_path, monkeypatch):
    for k in ("DATA", "ACC_DIR", "NAI_TOK_DIR", "CF_TOK_DIR"):
        monkeypatch.setattr(cu, k, str(tmp_path / k))
    for k in ("OUT", "WIN", "SHOW", "ACCTS", "NAI_ACCTS", "CF_ACCTS", "ALIVE", "HIST", "NAI_TOKEN"):
        monkeypatch.setattr(cu, k, str(tmp_path / (k + ".json")))
    monkeypatch.setattr(cu, "ClaudeSession", lambda *a, **k: SimpleNamespace(shown=False))
    return tmp_path


def rows(p=40):
    return [{"label": "현재 세션", "pct": p, "reset": "3시간 후 초기화"}]


def test_keeps_last_value_when_it_cannot_read(box):
    w = cu.Widget(None); assert w.size == "line"                                              # 처음 쓰는 사람은 한 줄
    w.report("main", rows(), "", False); w.report("main", None, "로그인이 필요해요", True)
    s = w.st["main"]; assert s["rows"][0]["pct"] == 40 and s["need_login"] and s["rows"][0]["fc"]["reset"] > N
    w.set_nai("main", {"pct": 48, "anlas": 3}); w.set_nai("main", {"need_login": True, "status": "연결을 못 했어요"})
    n = w.nst["main"]; assert n["pct"] == 48 and n["need_login"] and n["status"] and n["ts"] and n["fc"]
    w2 = cu.Widget(None); assert w2.size == "card" and w2.st["main"]["rows"][0]["pct"] == 40      # 쓰던 사람은 작은 카드, 다시 켜도 값이 남음
    w2.set_size("full"); w2.set_size("헛것"); assert cu.Widget(None).size == "full"
    w2.st["main"]["ts"] = N - 8 * 86400; w2.report("main", None, None, True); assert w2.st["main"]["rows"] == []


def test_reads_faster_while_using_fast(box):
    w = cu.Widget(None); w.hist = {"Claude|main|현재 세션": [[int(N - 3600), 10]]}
    w.report("main", rows(12), "", False); assert w.every() == cu.EVERY
    w.st["main"]["ts"] = N; w.hist["Claude|main|현재 세션"] = [[int(N - 3600), 10]]; w.report("main", rows(60), "", False); assert w.every() == cu.FAST


class App(UsageController):
    def __init__(self):
        self.cfg = {"usage_widget": True}; self.b = SimpleNamespace(char="arisa", bubble=None)
    brief_pet = lambda self: self.b


def data(p, warn=False, full=None, reset=N + 3 * 3600, ts=N, login=False):
    r = {"label": "현재 세션", "pct": p, "svc": "Claude", "fc": {"warn": warn, "full": full, "reset": reset}}
    return {"ts": ts, "rows": [r], "accounts": {"main": {"ts": ts, "need_login": login, "rows": [r]}}}


def test_three_things_to_say():
    a = App(); say = lambda d, t=N: (a.usage_next(d, t) or (None,))[0]
    assert say(data(80)) is None and say(data(95)) is None                                       # 몇 % 인지로는 말 안 함
    assert say(data(70, True, N + 3000)) == "near" and say(data(75, True, N + 2000)) is None        # 하루 한 번
    m = a.usage_next(data(100, True, N), N); assert m[0] == "out" and "풀려요" in m[1] and say(data(100, True, N)) is None
    assert say(data(97)) is None and say(data(3)) == "free" and say(data(3)) is None
    assert App().usage_next(data(3), N) is None                                                     # 안 막혔던 날은 풀렸다고 안 함


def test_old_numbers_are_not_news():
    assert App().usage_next(data(100, True, N, ts=N - 7200), N) is None and App().usage_next(data(100, True, N, login=True), N) is None


def test_cloudflare_as_before():
    a = App(); d = lambda p: {"ts": N, "rows": [{"label": "D1", "pct": p, "svc": "Cloudflare", "reset_kind": "day", "val": "x"}]}
    assert a.usage_next(d(70), N) is None and a.usage_next(d(82), N)[0] == "cf" and a.usage_next(d(83), N) is None and a.usage_next(d(96), N)[0] == "cf" and a.usage_next(d(82), N) is None


def test_size_by_hand_zoom_and_back_to_auto(box):
    g = lambda s, x, y: cu.grip_box((0, 0, 300, 400), s, x, y, 200, 90)
    assert g("rb", 50, -60) == (0, 0, 350, 340) and g("lt", 30, 40) == (30, 40, 300, 400)
    assert g("l", 280, 0) == (100, 0, 300, 400) and g("t", 0, 390) == (0, 310, 300, 400)          # 더는 못 줄이고, 반대쪽 변은 안 움직임
    w = cu.Widget(None); w.push = lambda *a: None; w.size = "card"
    assert w.want(363, 270) == (270, 363); w.set_zoom(150); assert w.want(500, 405) == (405, 500)
    w.sized(420, 999, "r"); assert w.want(363, 270) == (420, 363)                                # 옆만 끌면 높이는 계속 저절로
    w.sized(420, 600, "rb"); w2 = cu.Widget(None); w2.size = "card"; assert w2.want(363, 270) == (420, 600) and w2.zoom == 150
    w2.push = lambda *a: None; w2.size = "full"; assert w2.want(659, 270)[1] == 659              # 크기마다 따로
    w2.size = "card"; w2.auto_size(); assert w2.want(363, 270) == (405, 363); w2.set_zoom(999); assert w2.zoom == 200
