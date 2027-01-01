"""Assistant selection and provider command execution."""

import json
import os
import shutil


def claude_err_msg(err, what="대답"):
    """Claude Code 가 돌려준 에러를 사람 말로 (영어 에러 그대로 말풍선에 띄우지 않게)"""
    low = (err or "").lower()
    import datetime
    from minibuddies.controllers.assistant import briefdata as bd
    now = datetime.datetime.now(); lim = bd.limit_of(err, now)
    if lim:                                              # "You've hit your weekly limit · resets Dec 12, 3pm"
        t, w = lim
        return f"Claude {w + ' ' if w else ''}한도를 다 썼어요… " + (f"{bd.when_day(t, now)} {bd.hour_text(t)}에 풀려요!" if t else "조금 뒤에 다시 해 주세요!")
    if any(k in low for k in ("authenticat", "login", "log in", "401", "oauth", "token")) or "credit" in low:
        return ("Claude 로그인이 끊겼어요! PowerShell 에서  claude auth login  을 한 번 실행해서 다시 로그인한 뒤, "
                "펫을 다시 시작해 주세요.")
    if any(k in low for k in ("429", "rate limit", "usage limit", "quota", "overloaded", "529")):
        return "Claude 사용량이 잠깐 다 찼어요… 조금 뒤에 다시 해 주세요!"
    if "시간 초과" in (err or "") or "timeout" in low:
        return f"{what}이 너무 오래 걸려서 멈췄어요… 다시 해 주세요!"
    if "enoent" in low or "not found" in low or "찾을 수 없" in (err or ""):
        return "Claude Code 를 못 찾았어요. 설치돼 있는지 확인해 주세요! (환경설정 → AI 연결)"
    return f"앗, {what}을 못 받았어요… ({(err or '')[:60]})"


class AssistantProviders:
    def claude_cli(self):
        """설치된 Claude Code(claude.exe) 찾기"""
        cand = [shutil.which("claude"), shutil.which("claude.exe"),
                os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "claude", "claude.exe"),
                os.path.join(os.environ.get("APPDATA", ""), "npm", "claude.cmd")]
        return next((c for c in cand if c and os.path.exists(c)), None)

    def codex_cli(self):
        """설치된 ChatGPT Codex CLI(codex) 찾기"""
        cand = [shutil.which("codex"), shutil.which("codex.cmd"), shutil.which("codex.exe"),
                os.path.join(os.environ.get("APPDATA", ""), "npm", "codex.cmd"),
                os.path.join(os.path.expanduser("~"), ".local", "bin", "codex.exe")]
        return next((c for c in cand if c and os.path.exists(c)), None)

    def ask_engine(self):
        """물어보기에 쓸 AI: 고른 게 있으면 그것, 없으면 깔린 것 중에서"""
        e = self.cfg.get("ask_engine")
        if e in ("claude", "codex", "gemini"):
            return e
        if self.claude_cli():
            return "claude"
        if self.codex_cli():
            return "codex"
        return "gemini" if self.cfg.get("gemini_key") else "claude"

    def ask_ready(self):
        e = self.ask_engine()
        return bool(self.claude_cli() if e == "claude" else self.codex_cli() if e == "codex" else self.cfg.get("gemini_key"))

    def run_codex(self, prompt, work):
        """ChatGPT Codex CLI 를 창 없이 실행 → (대답, 오류)"""
        import subprocess
        exe = self.codex_cli()
        if not exe:
            return "", "codex 없음"
        last = os.path.join(work, "codex_last.txt")
        try:
            os.remove(last)
        except Exception:
            pass
        args = [exe, "exec", "--skip-git-repo-check", "--sandbox", "read-only", "-o", last, "-"]
        r = subprocess.run(args, input=prompt.encode("utf-8"), capture_output=True, cwd=work, timeout=300,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = ""
        try:
            out = open(last, encoding="utf-8", errors="replace").read().strip()
        except Exception:
            out = r.stdout.decode("utf-8", "replace").strip()
        err = "" if out else (r.stderr.decode("utf-8", "replace").strip()[-300:] or f"exit {r.returncode}")
        return out, err

    def run_gemini(self, prompt):
        """Gemini API(구글 AI 스튜디오 키)로 대답 받기 → (대답, 오류). 무료 키는 검색이 안 되면 검색 없이 다시"""
        import urllib.request, urllib.error
        key = (self.cfg.get("gemini_key") or "").strip()
        if not key:
            return "", "Gemini API 키 없음"
        models = [m for m in [self.cfg.get("gemini_model"), "gemini-3.5-flash", "gemini-3-flash-preview", "gemini-2.5-flash"] if m]
        err = ""
        for m in models:
            for web in ([True, False] if self.cfg.get("ask_web") else [False]):
                body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
                if web:
                    body["tools"] = [{"google_search": {}}]
                req = urllib.request.Request(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent",
                    data=json.dumps(body).encode("utf-8"),
                    headers={"Content-Type": "application/json", "x-goog-api-key": key})
                try:
                    with urllib.request.urlopen(req, timeout=120) as r:
                        j = json.loads(r.read().decode("utf-8"))
                    parts = ((j.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
                    out = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                    if out:
                        return out, ""
                    err = "빈 대답"
                except urllib.error.HTTPError as e:
                    try:
                        msg = json.loads(e.read().decode("utf-8")).get("error", {}).get("message", "")
                    except Exception:
                        msg = ""
                    err = f"{e.code} {msg}"[:200]
                    if e.code in (401, 403) and "API key" in msg:
                        return "", "API 키가 맞지 않아요"
                    if e.code == 404:
                        break                                    # 없는 모델 → 다음 모델
                except Exception as e:
                    err = str(e)[:200]
        return "", err
