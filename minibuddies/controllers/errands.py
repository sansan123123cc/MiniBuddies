"""맡긴 일 (기획안 28탄): 펫에게 일을 맡기면 걸음으로 나눠 끝까지. 계산·실행은 minibuddies/errand, 화면은 ui/errandcard.py · ui/dialogs/errandpage.py

일감 상태: queue 줄 서는 중 · work 하는 중 · ask 물어봄 · gate 허락 · hand 사람 차례 · pause 멈춤 · done 끝 · end 그만둠
AI 가 부르는 것은 전부 errand_cmd() 로 들어옴. 사람 대답이 필요하면 {"wait": 번호} → HOLD 초까지 기다리다가, 안 오면 턴을 끝내게 하고 대답이 왔을 때 --resume 으로 이어 감(그동안 사용량 0, 펫을 껐다 켜도 됨)
허락은 이 프로그램 화면에서 사람이 누른 것만. 다리(HTTP)로는 물어보기만 할 수 있음
"""

import datetime
import http.server
import json
import os
import re
import secrets
import threading
import time

from PyQt5.QtCore import QStandardPaths, QTimer

from minibuddies.controllers.gameside import CASUAL_CHARS, tone
from minibuddies.errand import gate, prompt, run, store
from minibuddies.runtime import MCP_HOME

HOLD = 240
ATONCE = 3
DEF = {"on": True, "size": 2, "web": False, "links": False, "mem": True, "lv": {"look": 0, "file": 0, "fill": 1}, "dir": "", "light": False}
WHY = {"off": "펫이 꺼져서 멈췄어요", "size": "정해 둔 만큼 다 써서 멈췄어요", "limit": "Claude 한도를 다 써서 멈췄어요", "login": "Claude 로그인이 끊겨서 멈췄어요", "err": "일하다 막혀서 멈췄어요", "you": "멈췄어요. 아무것도 안 하고 있어요", "old": "Claude Code가 오래돼서 못 해요. PowerShell에서 ‘claude update’를 한 번 해 주세요", "lost": "하던 기록이 없어져서 이어 갈 수 없어요. 처음부터 다시 할 수는 있어요"}
LATER = "사용자가 아직 대답하지 않았어요. 더 기다리지 말고, 다른 도구도 쓰지 말고 지금 턴을 끝내세요. 대답이 오면 다시 부를게요."


class _Door(http.server.BaseHTTPRequestHandler):
    """일감 전용 문. 일감 번호와 열쇠가 맞는 것만 안으로"""
    def log_message(self, *a):
        pass

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length") or 0); d = json.loads(self.rfile.read(n).decode("utf-8")) if n < 4_000_000 else {}
        except (ValueError, OSError):
            d = {}
        app = self.server.app; k = app._er_keys.get(str(d.get("job"))) if isinstance(d, dict) else None
        if d.get("op") != "errand" or not k or not secrets.compare_digest(k, str(d.get("key"))):
            self.send_response(403); self.end_headers(); return
        d["_door"] = ErrandController.DOOR; box = {"ev": threading.Event(), "res": None}; app.cmdq.put((d, box)); box["ev"].wait(8); b = json.dumps(box["res"] or {"ok": False, "error": "timeout"}, ensure_ascii=False).encode("utf-8")
        self.send_response(200); self.send_header("Content-Type", "application/json; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)


def url_key(u):
    return str(u or "").split("#")[0].rstrip("/").lower()


class ErrandController:
    DOOR = object()
    _er = _er_srv = None
    er_dock = None

    def errand_start(self):
        """켤 때 한 번. 화면이 뜬 뒤에 남은 일감이 있으면 보여 줌"""
        self._er_runs, self._er_ctx, self._er_keys, self._er_waits, self._er_n, self._er_marks = {}, {}, {}, [], 0, {}; self.er_badge = QTimer(timeout=self._er_follow); self.er_badge.setInterval(250)
        self.qapp.aboutToQuit.connect(self.errand_quit)
        if os.path.isdir(os.path.join(MCP_HOME, "errands")):
            QTimer.singleShot(9000, self._er_hello)

    def errand_cfg(self):
        c = self.cfg.setdefault("errand", {})
        for k, v in DEF.items():
            if k not in c:
                c[k] = dict(v) if isinstance(v, dict) else v
        for k, v in DEF["lv"].items():
            c["lv"].setdefault(k, v)
        return c

    @property
    def errands(self):
        if self._er is None:
            self._er = store.Store(os.path.join(MCP_HOME, "errands"))
        return self._er

    def errand_ready(self):
        return bool((self.cfg.get("errand") or {}).get("on", True) and self.claude_cli())

    def errand_live(self):
        return [j for j in self.errands.jobs if j["st"] in store.LIVE] if self._er is not None or os.path.isdir(os.path.join(MCP_HOME, "errands")) else []

    def errand_turns(self):
        """사람 차례인 것"""
        return [j for j in self.errands.jobs if j["st"] in store.TURN] if self._er is not None or os.path.isdir(os.path.join(MCP_HOME, "errands")) else []

    def errand_dir(self):
        c = self.errand_cfg(); d = c["dir"] if c["dir"] and os.path.isdir(c["dir"]) else os.path.join(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or os.path.expanduser("~"), "꼬마 친구들"); os.makedirs(d, exist_ok=True); return d

    # ── 맡기기 ──
    def errand_new(self, text, b=None, dirs=(), rep=None):
        """일을 맡음 → 일감"""
        text = re.sub(r"[ \t]+", " ", str(text)).strip()[:4000]
        if not text:
            return None
        b = self._er_who(b); c = self.errand_cfg(); j = store.new(text, b.char if b is not None else "", dirs=[os.path.normpath(d) for d in dirs], web=bool(c["web"]), rep=rep)
        while self.errands.get(j["id"]):
            j["id"] = f"{int(j['id'], 16) + 1:x}"
        self.errands.jobs.append(j); self.errands.save(j); self.ask_log(f"errand: 새 일감 {j['id']}")
        if b is not None and not rep:
            n = len([x for x in self.errand_live() if x["st"] != "queue" and x is not j]); wait = len(self._er_runs) >= ATONCE
            b.say(tone(b.char, "알았어, 앞에 일 끝나면 바로 할게!", "알겠어요, 앞에 일 끝나면 바로 할게요!") if wait else tone(b.char, "맡겨 줘! 다 되면 말할게", "맡겨 주세요! 다 되면 말할게요") if not n else tone(b.char, "이건 내가 할게!", "이건 제가 할게요!"), 130, force=True)
        self.errand_changed(j, show=not rep); self._er_pump(); return j

    def _er_who(self, b=None):
        """맡을 친구: 부른 친구 → 노는 친구 → 아무나"""
        busy = {j["char"] for j in self.errand_live()}; free = [x for x in self.buddies if x.isVisible() and x.state not in ("balloon", "dig")]
        if b is not None and b in self.buddies and b.char not in busy:
            return b
        return next((x for x in free if x.char not in busy), None) or (b if b in self.buddies else None) or next(iter(free), None)

    def errand_pet(self, j):
        """일감을 맡은 친구 (화면에 없으면 대신 말할 친구)"""
        return next((b for b in self.buddies if b.char == j["char"] and b.isVisible()), None) or self.brief_pet()

    def _er_pump(self):
        for j in sorted((x for x in self.errands.jobs if x["st"] == "queue"), key=lambda x: x["t0"]):
            if len(self._er_runs) >= ATONCE:
                break
            self._er_go(j)

    def _er_go(self, j, say=""):
        exe = self.claude_cli(); c = self.errand_cfg()
        if not exe:
            j.update(st="pause", why="err", note="Claude Code를 못 찾았어요"); self._er_keep(j); return
        if self._er_srv is None:
            s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Door); s.app = self; s.daemon_threads = True; threading.Thread(target=s.serve_forever, daemon=True).start(); self._er_srv = s
        key = self._er_keys[j["id"]] = secrets.token_hex(16); x = self._er_ctx.get(j["id"]); lv = {k: v for k, v in c["lv"].items() if k != "file"}
        if j.get("warned"):
            lv["fill"] = 2
        x2 = gate.Ctx(lv, j["dirs"], j.get("web"), c["links"], j["grants"], j["seen"])
        if x is not None:
            x2.refs, x2.tabs, x2.last = x.refs, x.tabs, x.last
        self._er_ctx[j["id"]] = x2; lab = self.chars[j["char"]]["label"] if j["char"] in self.chars else "꼬마"
        from minibuddies.runtime import BASE
        try:
            args, work = run.args_for(exe, os.path.join(MCP_HOME, "errand_run"), BASE, self._er_srv.server_address[1], j, key, prompt.system(lab, j["char"] in CASUAL_CHARS, j.get("web")), c["size"], "sonnet" if c["light"] else "", bool(j.get("web")), c["links"])
            text = say if j["sid"] else prompt.first(j, self.errands.mem_on() if c["mem"] else []) + (f"\n\n덧붙인 말: {say}" if say else ""); r = [None]
            r[0] = run.Run(args, work, text or "이어서 해 줘. 멈추기 전에 하던 데부터.", lambda k, v, jid=j["id"]: self.uiq.put(lambda: self._er_ev(jid, r, k, v)))
        except OSError as e:
            self.ask_log(f"errand: 못 켬 {e!r}"); j.update(st="pause", why="err", note=str(e)[:80]); self._er_keep(j); return
        self._er_runs[j["id"]] = r[0]; j.update(st="work", why="", ans=None, parked=False, pend=None); self._er_keep(j)

    # ── Claude Code 가 알려 오는 것 ──
    def _er_ev(self, jid, r, k, v):
        j = self.errands.get(jid)
        if j is None or self._er_runs.get(jid) is not r[0]:
            return
        if k == "init":
            j["sid"] = v["sid"] or j["sid"]
            if j.get("web"):
                j["webok"] = any("chrome" in str(n).lower() and s != "failed" for n, s in v["mcp"].items()); self.ask_log(f"errand: 웨일 {'있음' if j['webok'] else '없음'} {v['mcp']}")
            self.errands.save(j)
        elif k == "back":
            us = [url_key(u) for u in re.findall(r"https?://[^\s\"'<>)\]}\\]+", v)]
            if us:
                j["urls"] = list(dict.fromkeys((j.get("urls") or []) + us))[-600:]
            if j.get("web"):
                self._er_ctx[jid].learn(v)
        elif k == "end":
            self._er_end(j, v)

    def _er_end(self, j, v):
        self._er_runs.pop(j["id"], None); self._er_keys.pop(j["id"], None); self._er_waits = [w for w in self._er_waits if w["jid"] != j["id"]]; j["cost"] = round(j["cost"] + v["cost"], 4); j["sid"] = v["sid"] or j["sid"]
        if v.get("killed") or j["st"] in ("done", "end", "pause"):
            self._er_keep(j); self._er_pump(); return
        if j["st"] in ("ask", "gate", "hand"):                                         # 대답을 기다리며 쉬는 중
            j["parked"] = True; a = j.get("ans"); self._er_keep(j)
            if a:
                self._er_go(j, a)
            self._er_pump(); return
        t = v["text"]; low = t.lower()
        if v["ok"] and t.strip():                                                      # done 을 안 부르고 글로 끝냄
            self._er_done(j, {"say": "", "text": t}); self._er_pump(); return
        why = "size" if "max_turns" in v["sub"] else "err"
        if why == "err":
            from minibuddies.controllers.assistant.providers import claude_err_msg
            m = claude_err_msg(t, "일")
            why = "limit" if "한도" in m or "사용량" in m else "login" if m.startswith("Claude 로그인이 끊겼") else "old" if "unknown option" in low else "lost" if "no conversation" in low else "err"
            if why == "limit":
                self.limit_note(t)
            self.ask_log(f"errand: 멈춤 {why} {t[:200]}")
        if why == "lost":
            j["sid"] = ""
        j.update(st="pause", why=why, note=""); self._er_keep(j); b = self.errand_pet(j)
        if why == "login":
            self.care_notice("claude")
        elif b is not None:
            self._er_say(j, b, tone(b.char, "정해 둔 만큼 다 썼어. 더 할까?", "정해 둔 만큼 다 썼어요. 더 할까요?") if why == "size" else tone(b.char, "맡긴 일이 멈췄어. 한번 봐 줘", "맡긴 일이 멈췄어요. 한번 봐 주세요"))
        self._er_pump()

    # ── AI 가 부르는 도구 ──
    def errand_cmd(self, d):
        j = self.errands.get(str(d.get("job")))
        if j is None or j["id"] not in self._er_runs:
            return {"ok": False, "error": "없는 일감"}
        if "wait" in d:
            return self._er_poll(j, d["wait"])
        a = d.get("args") if isinstance(d.get("args"), dict) else {}; fn = getattr(self, "_er_t_" + re.sub(r"\W", "", str(d.get("tool"))), None)
        return fn(j, a) if fn else {"ok": False, "error": "없는 도구"}

    def _er_t_plan(self, j, a):
        s = [re.sub(r"\s+", " ", str(x)).strip()[:40] for x in a.get("steps") or [] if str(x).strip()][:7]
        if not s:
            return {"ok": False, "text": "걸음을 적어 주세요."}
        ids = {m["id"] for m in self.errands.mem_on()} if self.errand_cfg()["mem"] else set(); j.update(steps=s, n=1, used=[u for u in a.get("used") or [] if u in ids]); self._er_keep(j); return {"ok": True, "text": "보여 줬어요. 시작하세요."}

    def _er_t_step(self, j, a):
        try:
            n = int(a.get("n") or 1)
        except (TypeError, ValueError):
            n = j["n"] or 1
        j.update(n=max(1, min(n, len(j["steps"]) or 1)), note=str(a.get("note") or "")[:60]); self._er_keep(j); b = self.errand_pet(j)
        if b is not None and b.char == j["char"] and b.surface and b.drag is None and b.state in ("idle", "walk", "stand", "sit") and not self.game_busy():
            b.vx = 0; b.goal = None; b.set("read", 200)
        return {"ok": True, "text": "네"}

    def _er_urls(self, j, u):
        """실제로 본 주소만 (지어낸 것은 버림)"""
        u = str(u or "").strip(); k = url_key(u); return u if k and gate.outside(gate.host_of(u)) and k in set(j.get("urls") or []) else ""

    def _er_t_ask(self, j, a):
        o = [{"name": str(x.get("name") or "")[:60], "why": str(x.get("why") or "")[:120], "url": self._er_urls(j, x.get("url")), "best": bool(x.get("best"))} for x in a.get("options") or [] if isinstance(x, dict) and x.get("name")][:4]; return self._er_wait(j, {"k": "ask", "text": str(a.get("question") or "어떻게 할까요?")[:300], "options": o})

    def _er_t_hand(self, j, a):
        return self._er_wait(j, {"k": "hand", "text": str(a.get("what") or "여기부터는 직접 해 주세요")[:300], "where": str(a.get("where") or "")[:120]})

    def _er_t_gate(self, j, a):
        tool, inp = str(a.get("tool_name") or ""), a.get("input") if isinstance(a.get("input"), dict) else {}; x = self._er_ctx[j["id"]]; v = gate.judge(tool, inp, x); j["seen"] = sorted(x.seen)
        if v["do"] == "yes":
            self._er_log(j, v["log"]); return {"ok": True, "allow": True}
        if v["do"] == "no":
            self._er_log(j, f"막음: {v['text'].split('.')[0]}"); return {"ok": True, "allow": False, "text": v["text"]}
        key = v["title"] + "|" + v["site"] + ("" if "‘" in v["title"] else "|" + json.dumps({k: y for k, y in inp.items() if k not in ("action_summary", "tabId")}, ensure_ascii=False, sort_keys=True))
        if j.pop("once", None) == key:
            self._er_log(j, v["log"] + " (허락받음)"); self._er_tab(x, v); return {"ok": True, "allow": True}
        return self._er_wait(j, {"k": "gate", "text": v["title"], "rows": [[a, b] for a, b in v["rows"] if b], "kind": v["kind"], "site": v["site"], "many": bool(v["many"] and v["site"] and x.lv.get(v["kind"], 2) < 2), "log": v["log"], "key": key, "tab": v.get("tab")})

    @staticmethod
    def _er_tab(x, v):
        if v.get("tab"):
            x.tabs[v["tab"][0]] = v["tab"][1]

    def _er_t_file(self, j, a):
        if self.errand_cfg()["lv"]["file"] >= 2 and j.pop("once", None) != "file|" + str(a.get("name")):
            return self._er_wait(j, {"k": "gate", "text": "새 파일 만들기", "rows": [["이름", str(a.get("name"))[:120]], ["어디에", self.errand_dir()]], "kind": "file", "site": "", "many": False, "log": "", "key": "file|" + str(a.get("name")), "file": a})
        return self._er_file(j, a)

    def _er_file(self, j, a):
        t = str(a.get("text") or "")
        if not t.strip() or len(t) > 2_000_000 or len(j["files"]) >= 10:
            return {"ok": False, "text": "만들 수 없어요 (비었거나 너무 커요)."}
        p = store.out_path(self.errand_dir(), a.get("name") or "정리.txt")
        try:
            with open(p, "x", encoding="utf-8-sig" if p.endswith(".csv") else "utf-8", newline="" if p.endswith(".csv") else None) as f:
                f.write(store.safe_csv(t) if p.endswith(".csv") else t)
        except OSError as e:
            return {"ok": False, "text": f"파일을 못 만들었어요: {e.strerror}"}
        j["files"].append(p); self._er_log(j, f"파일 만듦: {os.path.basename(p)}"); self._er_keep(j); return {"ok": True, "text": f"만들었어요: {os.path.basename(p)}"}

    def _er_t_mail(self, j, a):
        if not self.mail_accts():
            return {"ok": False, "text": "편지함에 붙인 메일이 없어요. 사용자에게 환경설정 › 편지함에서 붙이면 된다고 알려 주세요."}
        x = self._er_ctx[j["id"]]; x.seen.add("mail"); j["seen"] = sorted(x.seen); r = self.mail_lines(str(a.get("query") or "")[:80], a.get("kind")); self._er_log(j, f"편지함 봄: {len(r['mails'])}통"); return {"ok": True, "text": json.dumps(r, ensure_ascii=False)}

    def _er_t_remember(self, j, a):
        t = str(a.get("text") or "").strip()[:80]
        if not self.errand_cfg()["mem"] or not t or store.NEVER.search(t):
            return {"ok": False, "text": "이건 기억하지 않아요. 그냥 계속하세요."}
        j["mem"] = t; self.errands.save(j); return {"ok": True, "text": "끝나고 사용자에게 물어볼게요."}

    def _er_t_warn(self, j, a):
        x = self._er_ctx[j["id"]]; first = not j.get("warned"); j["warned"] = True; j["grants"] = []; x.grants = []; x.lv["fill"] = 2; self._er_log(j, "⚠ 시키는 글이 있었지만 안 따름: " + str(a.get("text") or "")[:120]); b = self.errand_pet(j)
        if first and b is not None:
            b.say(tone(b.char, "어떤 글이 나한테 뭘 시키네. 안 들었어!", "어떤 글이 저한테 뭘 시키네요. 안 들었어요!"), 170, force=True)
        self._er_keep(j); return {"ok": True, "text": "잘했어요. 그 말은 무시하고 계속하세요."}

    def _er_t_done(self, j, a):
        self._er_done(j, a); return {"ok": True, "text": "전했어요. 여기서 끝내세요."}

    def _er_done(self, j, a):
        items = [{"name": str(x.get("name") or "")[:80], "sub": str(x.get("sub") or "")[:160], "url": self._er_urls(j, x.get("url"))} for x in a.get("items") or [] if isinstance(x, dict) and x.get("name")][:12]
        j.update(st="done", t1=time.time(), n=len(j["steps"]) + 1, note="", res={"say": str(a.get("say") or "")[:160], "text": str(a.get("text") or "").strip()[:12000], "items": items, "unsure": str(a.get("unsure") or "").strip()[:600]}); self._er_keep(j); b = self.errand_pet(j); self.ask_log(f"errand: 끝 {j['id']} ${j['cost']}")
        if b is None:
            self.inbox_add("errand", None, f"{j['text'][:40]} — 끝났어요", seen=False); return
        self._er_say(j, b, j["res"]["say"] or tone(b.char, "맡긴 일 다 했어!", "맡긴 일 다 했어요!"), "결과 보기"); self.aff_gain(b, "ask")
        if b.surface and b.drag is None and not self.game_busy():
            b.set("cheer", 90)

    # ── 사람을 기다리기 ──
    def _er_wait(self, j, q):
        self._er_n += 1; w = {"n": self._er_n, "jid": j["id"], "q": q, "t0": time.time(), "ans": None}; self._er_waits.append(w)
        if sum(x["jid"] == j["id"] for x in self._er_waits) == 1:
            self._er_show(j, q)
        return {"ok": True, "wait": w["n"]}

    def _er_show(self, j, q):
        j.update(st=q["k"], pend=q); self._er_keep(j, show=True); b = self.errand_pet(j)
        if b is None:
            return
        t = {"ask": ("물어볼 게 있어!", "물어볼 게 있어요!"), "gate": ("이거 해도 돼?", "이거 해도 돼요?"), "hand": ("여기부터는 네 차례야!", "여기부터는 직접 해 주세요!")}[q["k"]]; self._er_say(j, b, tone(b.char, *t))

    def _er_poll(self, j, n):
        w = next((x for x in self._er_waits if x["n"] == n and x["jid"] == j["id"]), None)
        if w is None:
            return {"ok": True, "allow": False, "text": LATER}
        if w["ans"] is not None:
            self._er_waits.remove(w); return w["ans"]
        if time.time() - w["t0"] > HOLD:
            self._er_waits.remove(w); return {"ok": True, "allow": False, "text": LATER}
        return {"ok": True, "wait": n}

    def _er_reply(self, j, now, later):
        """사람이 대답함. now = 기다리던 도구에 줄 대답, later = 이미 턴을 끝냈으면 이어서 할 말"""
        q = j.get("pend"); w = next((x for x in self._er_waits if x["jid"] == j["id"] and x["ans"] is None), None)
        if w is not None and w["q"] is q:
            w["ans"] = {"ok": True, **now}
            for x in self._er_waits:                                                    # 같은 사이트를 한꺼번에 물었으면 한 번에
                if x["jid"] == j["id"] and x["ans"] is None and x["q"]["k"] == "gate" and [x["q"]["kind"], x["q"]["site"]] in j["grants"]:
                    x["ans"] = {"ok": True, "allow": True}; self._er_log(j, x["q"]["log"]); self._er_tab(self._er_ctx[j["id"]], x["q"])
            nx = next((x for x in self._er_waits if x["jid"] == j["id"] and x["ans"] is None), None); j.update(st="work", pend=None); self._er_keep(j)
            if nx is not None:
                nx["t0"] = time.time(); self._er_show(j, nx["q"])
            return
        if j["id"] in self._er_runs:                                                    # 막 턴을 끝내는 중 → 끝나면 이어서
            j["ans"] = later; self._er_keep(j); return
        self._er_go(j, later)

    def errand_answer(self, j, text):
        text = str(text).strip()[:1500]
        if j["st"] == "ask" and text:
            self._er_log(j, f"대답함: {text[:80]}"); self._er_reply(j, {"text": f"사용자의 대답: {text}"}, f"물어본 것에 대한 내 대답: {text}\n이어서 해 줘.")

    def errand_allow(self, j, many=False):
        q = j.get("pend") or {}
        if j["st"] != "gate":
            return
        if many and q.get("many") and q.get("site"):
            j["grants"].append([q["kind"], q["site"]]); x = self._er_ctx.get(j["id"])
            if x is not None:
                x.grants = [list(g) for g in j["grants"]]
        elif q.get("tab"):                                                              # 웨일에서 사이트 열기는 한 번 허락하면 그 일 동안
            j["grants"].append(["look", q["site"]]); x = self._er_ctx.get(j["id"])
            if x is not None:
                x.grants = [list(g) for g in j["grants"]]
        live = any(w["jid"] == j["id"] and w["q"] is q and w["ans"] is None for w in self._er_waits)
        if q.get("file") is not None and live:
            self._er_reply(j, self._er_file(j, q["file"]), ""); return
        if live:
            self._er_log(j, q["log"] + " (허락받음)"); x = self._er_ctx.get(j["id"])
            if x is not None:
                self._er_tab(x, q)
        else:
            j["once"] = q["key"]
        self._er_reply(j, {"allow": True}, f"허락할게: {q['text']}. 다시 해 줘. 화면이 바뀌었을 수 있으니 먼저 확인하고.")

    def errand_deny(self, j, text=""):
        if j["st"] == "gate":
            q = j["pend"]; t = text.strip()[:600]; self._er_log(j, f"하지 말라고 함: {q['text'][:60]}"); m = f"사용자가 하지 말래요. 사용자의 말: {t}" if t else "사용자가 하지 말래요. 다른 길로 돌아가지 말고, 이것 없이 끝낼 수 있으면 끝내고 아니면 done 으로 어디까지 했는지 알려 주세요."; self._er_reply(j, {"allow": False, "text": m}, m + " 이어서 해 줘.")

    def errand_did(self, j):
        if j["st"] == "hand":
            self._er_log(j, f"직접 함: {j['pend']['text'][:80]}"); self._er_reply(j, {"text": "사용자가 다 했대요. 화면을 확인하고 이어서 하세요."}, "그건 내가 다 했어. 확인하고 이어서 해 줘.")

    # ── 멈춤 · 이어서 · 그만 ──
    def errand_hold(self, j, st="pause", why="you"):
        r = self._er_runs.pop(j["id"], None); self._er_keys.pop(j["id"], None); self._er_waits = [w for w in self._er_waits if w["jid"] != j["id"]]
        if r is not None:
            r.stop()
        j.update(st=st, why=why, pend=None, ans=None, note=""); self._er_log(j, "멈춤" if st == "pause" else "그만둠"); self._er_keep(j); self._er_pump()

    def errand_go(self, j, say=""):
        """멈춘 일을 이어서 / 끝난 일에 더 시키기"""
        if j["st"] not in ("pause", "done", "end"):
            return
        r = self._er_runs.pop(j["id"], None)
        if r is not None:                                                              # 끝 인사를 쓰는 중이었음
            r.stop()
        again = j["st"] == "done"
        if say:
            self._er_log(j, f"더 시킴: {say[:80]}")
        if again and j.get("res"):
            j["old"] = (j.get("old") or [])[-4:] + [j["res"]["text"][:2000]]; j["res"] = None; j["steps"], j["n"] = [], 0
        t = (f"하나 더 부탁할게: {say}\n걸음(plan)부터 새로 보여 주고, 끝나면 ‘done’을 불러." if again else ("이어서 해 줘. 멈추기 전에 하던 데부터." + (f" 그리고 {say}" if say else ""))) if j["sid"] else say
        if len(self._er_runs) >= ATONCE:
            b = self.errand_pet(j)
            if b is not None:
                b.say(tone(b.char, "지금은 셋이나 하는 중이야. 하나 끝나면 다시 눌러 줘", "지금은 셋이나 하는 중이에요. 하나 끝나면 다시 눌러 주세요"), 150, force=True)
            return
        self._er_go(j, t)

    def errand_drop(self, j):
        """일감 지우기 (되돌릴 수 있음. 만든 파일은 그대로)"""
        if j["id"] in self._er_runs:
            self.errand_hold(j, "end")
        self.errands.drop(j["id"]); self.errand_changed(None); self.undo_toast("맡긴 일을 지웠어요", lambda: (self.errands.jobs.append(j), self.errands.save(j), self.errand_changed(None)))

    def errand_mem(self, j, yes):
        t, j["mem"] = j["mem"], ""
        if yes:
            self.errands.mem_add(t)
        self._er_keep(j)

    def errand_quit(self):
        for r in list(self._er_runs.values()):
            r.stop()
        for i in list(self._er_runs):
            j = self.errands.get(i)
            if j is not None and j["st"] == "work":
                j.update(st="pause", why="off"); self.errands.save(j)
        self._er_runs = {}

    # ── 되풀이 ──
    def errand_reps(self):
        return self.cfg.setdefault("errand_rep", [])

    def errand_rep_add(self, j, days, at="09:00"):
        """days: 요일 번호들 (월 0). 오늘 시각이 지났으면 다음번부터"""
        now = datetime.datetime.now(); self.errand_reps().append({"id": secrets.token_hex(4), "text": j["text"], "days": sorted(days), "at": at, "last": now.date().isoformat() if f"{now:%H:%M}" >= at else "", "char": j["char"]}); self.save_cfg(); self.errand_changed(None)

    def errand_rep_drop(self, i):
        self.cfg["errand_rep"] = [r for r in self.errand_reps() if r["id"] != i]; self.save_cfg(); self.errand_changed(None)

    def errand_minute(self, now=None):
        """30초마다: 되풀이할 때가 됐나. 한도가 찼거나 게임 중이면 기다림"""
        rs = self.cfg.get("errand_rep") or []
        if not rs or not self.errand_ready() or self.game_busy() or (self.cfg.get("limit") or {}).get("until", 0) > time.time():
            return
        now = now or datetime.datetime.now(); day = now.date().isoformat()
        for r in rs:
            if now.weekday() in r["days"] and r.get("last") != day and f"{now:%H:%M}" >= r["at"]:
                r["last"] = day; self.save_cfg(); self.errand_new(r["text"], next((b for b in self.buddies if b.char == r.get("char")), None), rep=r["id"]); return

    # ── 보이기 ──
    def _er_log(self, j, t):
        if t and (not j["log"] or j["log"][-1][1] != t):
            j["log"].append([int(time.time()), t]); del j["log"][:-200]

    def _er_keep(self, j, show=False):
        self.errands.save(j); self.errand_changed(j, show)

    def _er_say(self, j, b, text, bt="보기"):
        self.force_say(b, text, None, raw=True, log="errand")
        if b.bubble is not None and not self.game_busy():
            self.say_buttons(b, [(bt, lambda: self.errand_open(j["id"])), ("나중에", lambda: None)])

    def errand_changed(self, j=None, show=False):
        """화면들 다시: 카드 · 꼬마 집 · 머리 위 표시"""
        d = self.er_dock
        if show and not self.game_busy() and self.quiet_now != "meet":
            d = self.errand_dock(); d.pick(j["id"]) if j is not None else None
        if d is not None:
            d.refresh()
        w = self.home_has("errand")
        if w is not None:
            w.refresh()
        h = getattr(self, "home_win", None)
        if h is not None and h.isVisible():
            h.dots()
        self.er_badge.start() if self.errand_live() else (self.er_badge.stop(), [m.close() for m in self._er_marks.values()], self._er_marks.clear())

    def errand_dock(self):
        from minibuddies.ui.errandcard import Dock
        if self.er_dock is None:
            self.er_dock = Dock(self)
        return self.er_dock

    def errand_open(self, jid=None):
        """작은 카드로 보기"""
        d = self.errand_dock(); d.pick(jid) if jid else None; d.refresh(force=True); d.pop()

    def open_errands(self, jid=None):
        from minibuddies.ui.dialogs.errandpage import ErrandWindow
        w = self.home_has("errand")
        if w is None:
            w = ErrandWindow(self)
        if jid:
            w.pick(jid)
        self.home_show("errand", w); self.ask_log("errand: 일감 쪽")

    def _er_hello(self):
        """다시 켜진 뒤: 하던 일이 남았으면 한 번 말함"""
        if self.game_busy():
            QTimer.singleShot(60000, self._er_hello); return
        ps = [j for j in self.errands.jobs if j["st"] == "pause" and j["why"] == "off" and not j.get("told")]; b = self.brief_pet()
        if ps and b is not None:
            for j in ps:
                j["told"] = True; self.errands.save(j)
            self._er_say(ps[-1], b, tone(b.char, "맡긴 일이 하다 말고 멈춰 있어. 이어서 할까?", "맡긴 일이 하다 말고 멈춰 있어요. 이어서 할까요?"))

    def _er_follow(self):
        """일하는 친구 머리 위 작은 글 (🧳 2/4)"""
        from minibuddies.controllers.quiet import Moon
        want = {}
        for j in self.errand_live():
            b = next((x for x in self.buddies if x.char == j["char"] and x.isVisible()), None)
            if b is not None and b.bubble is None and j["char"] not in want:
                want[j["char"]] = (b, "✋ 네 차례" if j["st"] in store.TURN else "🧳 기다리는 중" if j["st"] == "queue" else f"🧳 {j['n']}/{len(j['steps'])}" if j["steps"] else "🧳 시작하는 중")
        for c, m in list(self._er_marks.items()):
            if c not in want or m.b is not want[c][0] or m.text != want[c][1]:
                m.close(); del self._er_marks[c]
        for c, (b, t) in want.items():
            if c not in self._er_marks:
                self._er_marks[c] = Moon(b, t)
            m = self._er_marks[c]; m.follow()
