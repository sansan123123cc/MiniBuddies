"""Claude Code 를 일감 하나에 하나씩. 걸음을 줄로 받아(stream-json) 밖으로 넘김. 멈추면 죽이고, 이어서는 --resume

설정 파일은 하나도 안 읽음(--setting-sources=): 사용자가 평소에 '늘 허락' 해 둔 것이 여기로 새지 않게. 기본 도구도 정한 것만(--tools)
"""

import json
import os
import subprocess
import sys
import threading

TURNS = {1: 18, 2: 40, 3: 90}                              # 얼마나 오래 할지 (작게·보통·크게)


def python_exe():
    exe = sys.executable; con = exe[:-11] + "python.exe"; return con if exe.lower().endswith("pythonw.exe") and os.path.exists(con) else exe


def args_for(exe, home, base, port, job, key, system, size=2, model="", browser=False, links=False):
    """→ (명령, 일하는 폴더). home = DesktopPet\\errand_run"""
    d = os.path.join(home, job["id"]); work = os.path.join(home, "work"); os.makedirs(d, exist_ok=True); os.makedirs(work, exist_ok=True); mc, sy = os.path.join(d, "mcp.json"), os.path.join(d, "system.txt")
    with open(mc, "w", encoding="utf-8") as f:
        json.dump({"mcpServers": {"errand": {"command": python_exe(), "args": [os.path.join(base, "errand_mcp.py"), str(port), job["id"], key]}}}, f)
    with open(sy, "w", encoding="utf-8") as f:
        f.write(system)
    a = [exe, "-p", "--output-format", "stream-json", "--verbose", "--permission-mode", "default", "--permission-prompt-tool", "mcp__errand__gate", "--setting-sources=", "--mcp-config", mc, "--allowedTools",
         ",".join("mcp__errand__" + n for n in ("plan", "step", "ask", "hand", "file", "mail", "remember", "warn", "done")), "--tools", "WebSearch,WebFetch" + (",Read,Glob,Grep" if job.get("dirs") else ""), "--system-prompt-file", sy, "--max-turns", str(TURNS.get(size, 40))]
    if not links:
        a.append("--strict-mcp-config")
    if browser:
        a.append("--chrome")
    if model:
        a += ["--model", model]
    if job.get("sid"):
        a += ["--resume", job["sid"]]
    return a, work


def read_event(j):
    """stream-json 한 줄 → [(무슨 일, 값)]"""
    t = j.get("type")
    if t == "system" and j.get("subtype") == "init":
        return [("init", {"sid": j.get("session_id"), "mcp": {m.get("name"): m.get("status") for m in j.get("mcp_servers") or []}})]
    c = (j.get("message") or {}).get("content") if t in ("assistant", "user") else None
    if t == "assistant" and isinstance(c, list):
        return [("tool", {"name": x.get("name"), "input": x.get("input") or {}}) for x in c if x.get("type") == "tool_use"]
    if t == "user" and isinstance(c, list):
        out = []
        for x in c:
            if isinstance(x, dict) and x.get("type") == "tool_result":
                b = x.get("content"); out.append(("back", b if isinstance(b, str) else "\n".join(str(y.get("text") or "") for y in b or [] if isinstance(y, dict))))
        return out
    if t == "result":
        return [("end", {"ok": not j.get("is_error"), "sub": j.get("subtype") or "", "text": str(j.get("result") or "") or "; ".join(map(str, j.get("errors") or [])), "cost": float(j.get("total_cost_usd") or 0), "sid": j.get("session_id")})]
    return []


class Run:
    """한 번 실행. on(무슨 일, 값) 은 다른 스레드에서 불림. 끝에는 꼭 ("end", …) 이 한 번"""

    def __init__(self, args, work, text, on, env=None):
        self.on, self.killed, self.ended = on, False, False; e = {**os.environ, "MCP_TOOL_TIMEOUT": "900000", "MCP_TIMEOUT": "30000", "ENABLE_TOOL_SEARCH": "false", **(env or {})}
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=work, env=e, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)); self.err = b""
        threading.Thread(target=self._err, daemon=True).start(); threading.Thread(target=self._go, args=(text,), daemon=True).start()

    def _err(self):
        for line in self.p.stderr:
            self.err = (self.err + line)[-4000:]

    def _go(self, text):
        try:
            self.p.stdin.write(text.encode("utf-8")); self.p.stdin.close()
        except OSError:
            pass
        for line in self.p.stdout:
            try:
                evs = read_event(json.loads(line.decode("utf-8", "replace")))
            except (ValueError, AttributeError, TypeError):
                continue
            for k, v in evs:
                if k == "end":
                    if self.ended:
                        continue
                    self.ended = True; self.last = v
                else:
                    self.on(k, v)
        code = self.p.wait(); v = getattr(self, "last", None) or {"ok": False, "sub": "", "text": self.err.decode("utf-8", "replace").strip()[-400:] or f"exit {code}", "cost": 0.0, "sid": None}
        self.on("end", {**v, "killed": self.killed})

    def stop(self):
        self.killed = True
        if os.name == "nt":                                                   # claude.cmd 로 깔린 경우 자식까지
            try:
                subprocess.Popen(["taskkill", "/F", "/T", "/PID", str(self.p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)); return
            except OSError:
                pass
        try:
            self.p.kill()
        except OSError:
            pass
