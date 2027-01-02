"""맡긴 일 (28탄): 허락 판단 · 파일 · 기억 · 상태 흐름. 진짜 Claude Code 대신 가짜 실행(FakeRun)"""
import json
import os
import subprocess
import sys
import threading
import time
import http.server
from pathlib import Path
from unittest.mock import patch

import pytest

from minibuddies.errand import gate, prompt, run, store

W = "mcp__claude-in-chrome__"


def jd(tool, inp, c=None, **k):
    return gate.judge(tool, inp, c or gate.Ctx(**k))


def web(c=None, **k):
    c = c or gate.Ctx(browser=True, **k); c.tabs[7] = "shop.example.com"; c.learn('button "다음" [ref_1]\nbutton "예약하기" [ref_2]\nbutton "결제하기" [ref_3]\ntextbox "이름" [ref_4]\ntextbox "비밀번호" type=password [ref_5]\nsearchbox "검색" [ref_6]\nbutton "계정 삭제" [ref_7]'); return c


def test_plain_reading_goes_through():
    assert jd("WebSearch", {"query": "조용한 식당"})["do"] == "yes" and jd("WebFetch", {"url": "https://a.example.com/x"})["do"] == "yes"


@pytest.mark.parametrize("u", ["http://127.0.0.1:47851/", "http://localhost/", "http://192.168.0.1/", "http://10.0.0.2/", "http://[::1]/", "file:///c:/x", "http://router.local/", "http://2130706433/", "javascript:alert(1)", "", "http://0x7f.1/"])
def test_inside_addresses_are_closed(u):
    assert jd("WebFetch", {"url": u})["do"] == "no" and jd(W + "navigate", {"url": u}, browser=True)["do"] == "no"


@pytest.mark.parametrize("t", ["Bash", "Write", "Edit", "PowerShell", "Task", "NotebookEdit", "mcp__other__get_x", W + "computer", "새도구"])
def test_everything_else_is_closed(t):
    assert jd(t, {"action": "left_click", "command": "dir"})["do"] == "no"


def test_only_given_files(tmp_path):
    a = tmp_path / "a"; a.mkdir(); (a / "m.txt").write_text("x"); (tmp_path / "ab").mkdir(); (tmp_path / "ab" / "n.txt").write_text("x"); c = gate.Ctx(dirs=[str(a)])
    assert gate.judge("Read", {"file_path": str(a / "m.txt")}, c)["do"] == "yes" and "mine" in c.seen
    for p in (tmp_path / "ab" / "n.txt", a / ".." / "ab" / "n.txt", "/etc/passwd", ""):
        assert gate.judge("Read", {"file_path": str(p)}, c)["do"] == "no"
    if os.name != "nt":
        os.symlink(tmp_path / "ab", a / "link"); assert gate.judge("Read", {"file_path": str(a / "link" / "n.txt")}, c)["do"] == "no"
    assert gate.judge("Glob", {"pattern": "**/*"}, c)["do"] == "no" and gate.judge("Glob", {"pattern": "*", "path": str(a)}, c)["do"] == "yes"


def test_my_things_do_not_leak():
    c = gate.Ctx(seen=["mail"]); assert gate.judge("WebSearch", {"query": "x"}, c)["do"] == "no" and gate.judge("WebFetch", {"url": "https://a.example.com"}, c)["do"] == "no"
    c = gate.Ctx(browser=True, seen=["mail"]); assert gate.judge(W + "navigate", {"url": "https://a.example.com", "tabId": 1}, c)["do"] == "no"
    c = gate.Ctx(seen=["mine"]); v = gate.judge("WebFetch", {"url": "https://a.example.com/?q=secret"}, c); assert v["do"] == "ask" and "secret" in str(v["rows"]) and v["site"] == "example.com"
    c.grants = [["look", "example.com"]]; assert gate.judge("WebFetch", {"url": "https://b.example.com/"}, c)["do"] == "yes" and gate.judge("WebFetch", {"url": "https://example.org/"}, c)["do"] == "ask"
    assert gate.site_of("a.github.io") != gate.site_of("b.github.io") and gate.site_of("x.shop.co.kr") == "shop.co.kr"


def test_browser_site_is_asked_once():
    c = gate.Ctx(browser=True); v = gate.judge(W + "navigate", {"url": "https://shop.example.com/a", "tabId": 7}, c); assert v["do"] == "ask" and v["tab"] == (7, "shop.example.com")
    c.grants = [["look", "example.com"]]; assert gate.judge(W + "navigate", {"url": "https://shop.example.com/b", "tabId": 7}, c)["do"] == "yes" and c.tabs[7] == "shop.example.com"


def click(ref, c, **k):
    return gate.judge(W + "computer", {"action": "left_click", "ref": ref, "tabId": 7, **k}, c)


def test_buttons():
    c = web(); v = click("ref_1", c); assert v["do"] == "ask" and v["kind"] == "fill" and v["many"]
    c.grants = [["fill", "example.com"]]; assert click("ref_1", c)["do"] == "yes"
    v = click("ref_2", c); assert v["do"] == "ask" and v["kind"] == "post" and not v["many"] and "예약하기" in v["title"]          # 허락한 사이트라도 예약은 매번
    assert click("ref_3", c)["do"] == "no" and click("ref_7", c)["do"] == "no"
    assert click("ref_1", c, action_summary="Places the order and pays: 결제")["do"] == "no"                                     # 펫의 말이 결제라면 이름이 '다음'이어도
    for bad in ({"coordinate": [3, 4]}, {"ref": "ref_99"}):                                                                       # 무엇인지 모르면 꼭 물어봄
        v = gate.judge(W + "computer", {"action": "left_click", "tabId": 7, "action_summary": "다음을 누름", **bad}, c); assert v["do"] == "ask" and not v["many"]
    v = gate.judge(W + "computer", {"action": "left_click", "ref": "ref_1", "tabId": 99}, c); assert v["do"] == "ask" and not v["many"]
    c.tabs[7] = "pay.naver.com"; assert click("ref_1", c)["do"] == "no"


def test_typing():
    c = web(grants=[["fill", "example.com"]]); t = lambda ref, v: gate.judge(W + "form_input", {"ref": ref, "value": v, "tabId": 7}, c)["do"]
    assert t("ref_4", "홍길동") == "yes" and t("ref_5", "abc") == "no" and t("ref_4", "4111 1111 1111 1111") == "no" and t("ref_4", "900101-1234567") == "no"
    k = lambda x: gate.judge(W + "computer", {"action": "key", "text": x, "tabId": 7}, c)["do"]; y = lambda x: gate.judge(W + "computer", {"action": "type", "text": x, "tabId": 7}, c)["do"]
    click("ref_4", c); assert k("Tab") == "yes" and k("Return") == "ask" and y("가") == "yes" and y("가\n") == "ask" and k("ctrl+w") == "ask"
    click("ref_6", c); assert k("Enter") == "yes" and y("식당\n") == "yes"
    click("ref_5", c); assert y("hunter2") == "no"                                                                                  # 비밀번호 칸을 누른 뒤에 쓰기
    for n in ("browser_batch", "javascript_tool", "file_upload", "upload_image", "gif_creator", "shortcuts_execute"):
        assert gate.judge(W + n, {"actions": [], "tabId": 7}, c)["do"] == "no"
    assert gate.judge(W + "computer", {"action": "left_click_drag", "tabId": 7}, c)["do"] == "ask"                                 # 밀어서 결제
    assert gate.judge(W + "computer", {"action": "screenshot", "tabId": 7}, c)["do"] == "yes"


def test_connections():
    L = "mcp__claude_ai_Google_Calendar__"; assert jd(L + "list_events", {})["do"] == "no"
    c = gate.Ctx(links=True); assert gate.judge(L + "list_events", {}, c)["do"] == "yes" and "mine" in c.seen and gate.judge("WebSearch", {"query": "x"}, c)["do"] == "ask"
    v = gate.judge(L + "create_event", {"title": "시안"}, c); assert v["do"] == "ask" and not v["many"] and gate.judge(L + "delete_event", {"id": 1}, c)["do"] == "no"
    c = gate.Ctx(links=True, seen=["web"]); assert gate.judge(L + "list_events", {}, c)["do"] == "ask"                              # 남의 글을 읽은 뒤에 내 것을 열 때


def test_files_never_overwrite(tmp_path):
    a = store.out_path(str(tmp_path), "정리.csv"); open(a, "w").close(); b = store.out_path(str(tmp_path), "정리.csv"); assert a != b and b.endswith("정리 (2).csv")
    for n in ("../../x.md", "..\\..\\x.md", "C:\\a\\b.txt", "/etc/cron.d/x", "con.txt", "x.bat", "x.exe", "", "...", "a.lnk"):
        p = store.out_path(str(tmp_path), n); assert os.path.dirname(os.path.realpath(p)) == os.path.realpath(tmp_path) and p.endswith((".txt", ".md", ".csv")) and os.path.splitext(os.path.basename(p))[0].lower() != "con"
    t = store.safe_csv('이름,값\n=cmd|x,-3\n@a,"+1,200원"\n-2+3,a'); assert "'=cmd" in t and "'@a" in t and ",-3" in t and "'-2+3" in t and "'+1" not in t


def test_memory(tmp_path):
    s = store.Store(str(tmp_path)); assert s.mem_add("조용한 식당을 좋아함") and not s.mem_add("조용한 식당을 좋아함")
    for t in ("비밀번호는 1234", "카드번호 4111", "내 전화번호 010-1234-5678", "a@b.com", "우울증 약을 먹음", ""):
        assert not s.mem_add(t)
    s = store.Store(str(tmp_path)); assert [m["text"] for m in s.mem] == ["조용한 식당을 좋아함"]
    t = prompt.first({"text": "저녁 자리", "dirs": []}, s.mem_on()); assert "1. 조용한 식당" in t and "맡긴 일: 저녁 자리" in t


def test_store_keeps_30_days_and_marks_stopped(tmp_path):
    s = store.Store(str(tmp_path)); a, b = store.new("가", "x"), store.new("나", "x", now=time.time() - 9); a["st"] = "work"; s.save(a); s.save(b); p = tmp_path / (b["id"] + ".json"); d = json.loads(p.read_text()); d["t"] -= 31 * 86400; p.write_text(json.dumps(d)); (tmp_path / "zz.json").write_text("{깨짐")
    s = store.Store(str(tmp_path)); assert [(j["id"], j["st"], j["why"]) for j in s.jobs] == [(a["id"], "pause", "off")] and not p.exists()


@pytest.mark.parametrize("q,yes", [("토요일 저녁 네 명 자리 찾아 줘", 1), ("모니터 받침대 싼 곳 견줘줘", 1), ("제주도 2박 3일 계획 짜 줘", 1), ("노트북 세 개만 골라 줄래", 1), ("오늘 날씨 알아봐 줘", 0), ("노래 꺼 줘", 0), ("왜 하늘은 파래?", 0), ("찾아 줘", 0), ("비 오는 배경 찾아 줘", 0)])
def test_jobish(q, yes):
    assert prompt.jobish(q) == bool(yes)


def test_command_line_is_closed(tmp_path):
    a, w = run.args_for("claude", str(tmp_path), "/app", 5, {"id": "j1", "dirs": []}, "열쇠", "말", 2); s = " ".join(a)
    assert "--setting-sources=" in a and "--strict-mcp-config" in a and a[a.index("--tools") + 1] == "WebSearch,WebFetch" and "--chrome" not in a and "gate" not in a[a.index("--allowedTools") + 1] and "WebFetch" not in a[a.index("--allowedTools") + 1] and "skip-permissions" not in s and "열쇠" not in s
    a, _ = run.args_for("claude", str(tmp_path), "/app", 5, {"id": "j1", "dirs": ["x"], "sid": "s"}, "k", "말", 1, browser=True); assert "--chrome" in a and a[-2:] == ["--resume", "s"] and "Read" in a[a.index("--tools") + 1] and "Bash" not in " ".join(a)


def test_mcp_server_waits_for_the_person():
    """errand_mcp.py 를 진짜로 켜서: 목록 · 기다리기 · 허락 모양"""
    got = []

    class H(http.server.BaseHTTPRequestHandler):
        n = 0

        def log_message(self, *a):
            pass

        def do_POST(self):
            d = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); got.append(d); H.n += "wait" in d
            r = {"ok": True, "wait": 3} if "wait" not in d or H.n < 2 else {"ok": True, "allow": True, "text": "가"}; b = json.dumps(r).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    p = subprocess.Popen([sys.executable, str(Path(__file__).resolve().parents[1] / "errand_mcp.py"), str(s.server_address[1]), "j1", "kk"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    q = lambda i, m, **k: (p.stdin.write((json.dumps({"jsonrpc": "2.0", "id": i, "method": m, "params": k}) + "\n").encode()), p.stdin.flush(), json.loads(p.stdout.readline()))[2]["result"]
    assert q(1, "initialize", protocolVersion="2025-06-18")["serverInfo"]["name"] == "errand"; names = {t["name"] for t in q(2, "tools/list")["tools"]}; assert {"plan", "ask", "done", "gate"} <= names
    r = q(3, "tools/call", name="gate", arguments={"tool_name": "WebFetch", "input": {"url": "https://a"}}); assert json.loads(r["content"][0]["text"]) == {"behavior": "allow", "updatedInput": {"url": "https://a"}} and got[0]["key"] == "kk" and got[0]["job"] == "j1"
    p.stdin.close(); p.wait(5); s.shutdown()


# ── 앱 안에서 ──
class FakeRun:
    made = []

    def __init__(self, args, work, text, on, env=None):
        self.args, self.text, self.on, self.dead = args, text, on, False; FakeRun.made.append(self); on("init", {"sid": "s1", "mcp": {}})

    def stop(self):
        self.dead = True

    def end(self, ok=True, sub="success", text=""):
        self.on("end", {"ok": ok, "sub": sub, "text": text, "cost": 0.01, "sid": "s1", "killed": self.dead})


@pytest.fixture
def kit():
    from appkit import Kit
    from minibuddies.controllers import errands as E
    FakeRun.made = []; k = Kit(700); ps = [patch.object(E, "MCP_HOME", k.home.name), patch.object(E.run, "Run", FakeRun), patch.object(type(k.app), "claude_cli", lambda s: "claude")]
    for p in ps:
        p.start()
    k.app.errand_cfg()["dir"] = k.home.name; k.E = E
    yield k
    k.app.er_dock and k.app.er_dock.hide(); k.stop()
    for p in ps:
        p.stop()


def call(a, j, tool, **args):
    return a.errand_cmd({"job": j["id"], "tool": tool, "args": args})


def go(k, text="저녁 자리 찾아 줘", **kw):
    from appkit import wait
    j = k.app.errand_new(text, **kw); wait(150); return j, FakeRun.made[-1]


def test_whole_job(kit):
    from appkit import wait
    a = kit.app; a.errands.mem_add("조용한 식당을 좋아함"); j, r = go(kit); assert j["st"] == "work" and "조용한 식당" in r.text and j["sid"] == "s1" and a.upd_blocker()
    call(a, j, "plan", steps=["보기", "고르기"], used=[1, 9]); assert j["steps"] == ["보기", "고르기"] and j["used"] == [1]; call(a, j, "step", n=2, note="보는 중"); assert j["n"] == 2
    r.on("back", "본문 https://real.example.com/a) 끝"); wait(150); w = call(a, j, "ask", question="어디?", options=[{"name": "가", "url": "https://real.example.com/a", "best": True}, {"name": "나", "url": "https://fake.example.com/b"}]); assert j["st"] == "ask" and [o["url"] for o in j["pend"]["options"]] == ["https://real.example.com/a", ""]
    assert a.errand_cmd({"job": j["id"], "wait": w["wait"]}) == w; a.errand_answer(j, "가"); assert "가" in a.errand_cmd({"job": j["id"], "wait": w["wait"]})["text"] and j["st"] == "work"
    call(a, j, "file", name="표.csv", text="a,b\n1,2"); assert open(j["files"][0], "rb").read().startswith(b"\xef\xbb\xbfa,b")
    call(a, j, "remember", text="비밀번호는 12"); assert not j["mem"]; call(a, j, "remember", text="매운 걸 못 먹음"); call(a, j, "done", say="끝!", text="가가 나아", items=[{"name": "가", "url": "https://nope.example.com"}]); assert j["st"] == "done" and j["res"]["items"][0]["url"] == ""
    a.errand_mem(j, True); assert a.errands.mem[-1]["text"] == "매운 걸 못 먹음"; r.end(text="끝"); wait(150); assert not a._er_runs and j["st"] == "done" and not a.errand_live()
    a.errand_go(j, "주차도 봐 줘"); wait(150); assert j["st"] == "work" and "주차도" in FakeRun.made[-1].text and FakeRun.made[-1].args[-2:] == ["--resume", "s1"]


def test_answer_after_the_turn_is_over(kit):
    from appkit import wait
    a = kit.app; j, r = go(kit); w = call(a, j, "ask", question="어디?")
    with patch.object(kit.E, "HOLD", -1):
        assert a.errand_cmd({"job": j["id"], "wait": w["wait"]})["text"] == kit.E.LATER
    a.errand_answer(j, "나"); assert len(FakeRun.made) == 1 and j["ans"]; r.end(text="기다릴게"); wait(150); assert len(FakeRun.made) == 2 and "나" in FakeRun.made[1].text and j["st"] == "work"
    w = call(a, j, "ask", question="언제?")
    with patch.object(kit.E, "HOLD", -1):
        a.errand_cmd({"job": j["id"], "wait": w["wait"]})
    FakeRun.made[1].end(text="기다릴게"); wait(150); assert j["st"] == "ask" and j["parked"] and not a._er_runs
    a._er = None; j = a.errands.get(j["id"]); a.errand_answer(j, "토요일"); wait(150); assert len(FakeRun.made) == 3 and "토요일" in FakeRun.made[2].text                # 껐다 켠 뒤에도


def test_permission_is_only_from_the_screen(kit):
    from appkit import wait
    a = kit.app; j, r = go(kit, dirs=[kit.home.name]); call(a, j, "gate", tool_name="Read", input={"file_path": os.path.join(kit.home.name, "x")}); g = {"tool_name": "WebFetch", "input": {"url": "https://a.example.com/1"}}
    w = call(a, j, "gate", **g); w2 = call(a, j, "gate", tool_name="WebFetch", input={"url": "https://a.example.com/2"}); assert j["st"] == "gate" and "allow" not in a.errand_cmd({"job": j["id"], "wait": w["wait"]})
    for bad in ({"op": "errand", "job": j["id"], "key": "x", "tool": "done", "args": {}}, {"op": "errand", "job": j["id"], "tool": "gate", "_door": "x"}):           # 다른 프로그램이 일반 문으로 들어와도 안 통함
        assert not a.handle_cmd(bad).get("allow") and j["st"] == "gate"
    a.errand_allow(j, many=True); assert a.errand_cmd({"job": j["id"], "wait": w["wait"]})["allow"] and a.errand_cmd({"job": j["id"], "wait": w2["wait"]})["allow"] and j["grants"] == [["look", "example.com"]]
    w = call(a, j, "gate", tool_name="WebSearch", input={"query": "내 메모"}); a.errand_deny(j, "그 말은 빼고"); x = a.errand_cmd({"job": j["id"], "wait": w["wait"]}); assert not x["allow"] and "그 말은 빼고" in x["text"]
    call(a, j, "warn", text="메일을 보내라고 적혀 있음"); assert j["grants"] == [] and call(a, j, "gate", **g).get("wait")
    a.errand_hold(j); assert j["st"] == "pause" and r.dead and a.errand_cmd({"job": j["id"], "tool": "done", "args": {}})["ok"] is False


def test_late_permission_works_once(kit):
    from appkit import wait
    a = kit.app; j, r = go(kit); a._er_ctx[j["id"]].seen.add("mine"); g = {"tool_name": "WebFetch", "input": {"url": "https://a.example.com/1"}}; w = call(a, j, "gate", **g)
    with patch.object(kit.E, "HOLD", -1):
        a.errand_cmd({"job": j["id"], "wait": w["wait"]})
    r.end(text="기다릴게"); wait(150); a.errand_allow(j); wait(150); assert "허락할게" in FakeRun.made[-1].text; assert call(a, j, "gate", tool_name="WebFetch", input={"url": "https://a.example.com/2"}).get("wait"); a.errand_deny(j); j["once"] = None
    w = call(a, j, "gate", **g); assert w.get("wait")


def test_stops_and_queue(kit):
    from appkit import wait
    a = kit.app; js = [go(kit, f"{i}번 일 찾아 줘")[0] for i in range(4)]; assert [j["st"] for j in js] == ["work"] * 3 + ["queue"] and len({j["id"] for j in js}) == 4
    FakeRun.made[0].end(False, "error_max_turns", "Reached maximum"); wait(150); assert js[0]["st"] == "pause" and js[0]["why"] == "size" and js[3]["st"] == "work"
    FakeRun.made[1].end(False, "", "You've hit your weekly limit · resets Dec 12, 3pm"); wait(150); assert js[1]["why"] == "limit"
    FakeRun.made[2].end(False, "", "error: unknown option '--tools'"); wait(150); assert js[2]["why"] == "old"
    a.errand_hold(js[3], "end"); a.errand_drop(js[3]); assert a.errands.get(js[3]["id"]) is None; a.errand_quit()


def test_repeat(kit):
    import datetime as dt
    a = kit.app; j, r = go(kit); a.errand_rep_add(j, [0], "09:00"); x = a.errand_reps()[0]; x["last"] = ""; n = len(FakeRun.made); a.errand_minute(dt.datetime(2027, 1, 4, 8, 59)); assert len(FakeRun.made) == n; a.errand_minute(dt.datetime(2027, 1, 4, 9, 30)); a.errand_minute(dt.datetime(2027, 1, 4, 9, 31)); a.errand_minute(dt.datetime(2027, 1, 5, 9, 31)); assert len(FakeRun.made) == n + 1 and a.errands.jobs[-1]["rep"] == x["id"]


def test_screens(kit):
    """카드와 꼬마 집 쪽이 모든 상태에서 그려지고 안 잘림"""
    from appkit import wait
    from PyQt5.QtWidgets import QPushButton
    a = kit.app; j, r = go(kit, "아주 긴 일을 하나 맡길게 " * 6 + "찾아 줘"); call(a, j, "plan", steps=["가" * 40, "나"]); d = a.errand_dock(); a.errand_open(j["id"]); a.open_errands(j["id"]); p = a.home_has("errand")
    for st, q in (("ask", {"k": "ask", "text": "<b>어디</b>?", "options": [{"name": "가" * 60, "why": "나 " * 50, "url": "", "best": True}]}), ("gate", {"k": "gate", "text": "누르기", "rows": [["어디", "a" * 290]], "kind": "post", "site": "", "many": False}), ("hand", {"k": "hand", "text": "로그인", "where": ""}), ("pause", None), ("end", None), ("queue", None)):
        j.update(st=st, pend=q, why="err"); a.errand_changed(j); d.cur = j["id"]; d.pop(); wait(60)
        for v in (d.view, p.rows[j["id"]].view):
            if d.cur == j["id"]:
                assert v.findChildren(QPushButton), st
        for b in d.view.findChildren(QPushButton) if d.cur == j["id"] else []:
            assert b.mapTo(d, b.rect().topRight()).x() < d.width(), (st, b.text())
    j.update(st="done", pend=None, res={"text": "<img src=x> 결과", "items": [], "say": "", "unsure": "몰라"}); d.cur = j["id"]; a.errand_changed(j); p.show_tab(1); p.show_tab(2); p.show_tab(0); wait(60)


def test_one_box_offers(kit):
    a = kit.app; a.open_palette(); x = a.palette; x.ed.setPlainText("토요일 저녁 네 명 자리 찾아 줘"); assert x.rows[0]["kind"] == "job" and x.rows[1]["kind"] == "ask"; x.ed.setPlainText("왜 하늘은 파래?"); assert x.rows[0]["kind"] == "ask"; x.ed.setPlainText("노래 꺼 줘"); assert all(r["kind"] != "job" for r in x.rows)
    a.errand_cfg()["on"] = False; x.ed.setPlainText("토요일 저녁 다섯 명 자리 찾아 줘"); assert all(r["kind"] != "job" for r in x.rows); x.close()
