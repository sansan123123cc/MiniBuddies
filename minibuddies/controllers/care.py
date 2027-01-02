"""설정 백업·되돌리기 + 문제 보기·진단 묶음.

백업: settings.json 옆 settings_backup/ 에
  day-YYYY-MM-DD.json  — 하루 한 번 (켤 때), 14개까지
  open-YYYYmmdd-HHMM.json — 환경설정 열기 전, 10개까지 (바로 앞 것과 같으면 안 만듦)
  restore-YYYYmmdd-HHMMSS.json — 되돌리기 직전 상태, 5개까지
  talk-YYYYmmdd-HHMMSS.json — 펫한테 말로 설정 바꾸기 전, 10개까지
진단 묶음: 로그·버전·화면 정보·설정(토큰·키는 *** 로 가림)을 zip 하나로. update.json·토큰 파일은 안 넣음.
"""

import datetime
import json
import os
import platform
import re
import shutil
import sys
import zipfile

from minibuddies.runtime import BASE

KEEP = {"day": 14, "open": 10, "restore": 5, "talk": 10}
KIND_NAME = {"day": "하루 백업", "open": "환경설정 열기 전", "restore": "되돌리기 전", "talk": "펫한테 말로 바꾸기 전"}
SECRET_KEY = re.compile(r"(token|key|secret|pass|cookie|auth|cred|session)", re.I)
SECRET_VAL = re.compile(r"^(github_pat_|ghp_|gho_|sk-|sk_|pst-|xox[abp]-|AIza)", re.I)

# 로그 줄 → 사람 말 (위에서부터 처음 맞는 것)
HINTS = (
    (r"authenticat|auth login|401", "Claude 로그인이 끊겼어요 → PowerShell에서 claude auth login 실행 뒤 펫 다시 시작"),
    (r"한도|rate limit|403", "GitHub 요청 한도에 걸렸어요 → 1시간쯤 뒤 알아서 다시 받아요"),
    (r"토큰|token", "업데이트 토큰 문제예요 → 환경설정 › 업데이트 › 접근 토큰 확인"),
    (r"창이 안 떠", "배경 창이 늦게 떴어요 → 대부분 알아서 다시 띄워요. 계속되면 다시 시작"),
    (r"hotkeys: 등록 실패", "이 단축키는 다른 프로그램이 이미 써요 → 환경설정 › 단축키에서 다른 키로"),
    (r"시간 초과|timeout|timed out", "응답이 너무 늦었어요 → 인터넷 확인 뒤 다시"),
    (r"getaddrinfo|urlopen error|connection|네트워크", "인터넷 연결 문제예요"),
    (r"memory|메모리", "메모리가 모자라요 → 친구 수를 줄이거나 다시 시작"),
)
TOKEN_IN_TEXT = re.compile(r"(github_pat_|ghp_|gho_|sk-ant-|sk-|pst-|AIza|Bearer\s+)[A-Za-z0-9_\-\.]{8,}")
ERR = re.compile(r"(error|실패|fail|traceback|exception|못 |안 떠|거절|denied)", re.I)
HARMLESS = re.compile(r"Windows fatal exception: code 0x8001", re.I)      # COM 이 안에서 처리하는 신호 (RPC_E_*) — 이름만 무섭고 꺼진 게 아님
CRASH_DAYS = 14                                                            # crash.log 는 오래 쌓이니 이만큼만
CRASH_HEAD = re.compile(r"^\[(\d{4}-\d\d-\d\d) \d\d:\d\d:\d\d\]")


# 고칠 수 있는 문제 (기획안 4탄 ⑤): 풀이 패턴 → (고치기 키, 버튼 글자). auto = 프로그램이 이미 알아서 다시 하는 것
FIXES = (
    (r"authenticat|auth login|401|로그인이 끊", "claude", "로그인 창 열기", False),
    (r"토큰|token", "token", "토큰 칸 열기", False),
    (r"창이 안 떠", "wall", "배경 다시 켜기", True),
    (r"memory|메모리", "memory", "그림 보관 비우기", False),
)
FIX_TITLE = {"claude": "Claude 로그인이 끊겼어요", "token": "업데이트 토큰 문제예요", "wall": "배경 창이 늦게 떴어요",
             "memory": "메모리가 모자라요", "settings": "설정 파일이 깨져서 백업으로 되돌렸어요"}
FIX_SAY = {"claude": "Claude 로그인이 끊겼어… 다시 이어 줄래?", "token": "업데이트 토큰이 이상해… 한번 봐 줄래?"}


def fix_for(line):
    """(키, 버튼, auto) 또는 None"""
    for pat, key, btn, auto in FIXES:
        if re.search(pat, line, re.I):
            return key, btn, auto
    return None


def hint_for(line):
    for pat, hint in HINTS:
        if re.search(pat, line, re.I):
            return hint
    return ""


HABITS = ("sits", "sit_last", "games", "brief_more", "brief_less", "mail", "errand_rep")       # 생활 기록(언제 앉는지·무슨 게임·메일 주소)은 진단 묶음에 안 넣음


def redact(obj):
    """설정에서 토큰·키·비밀번호처럼 보이는 값은 *** 로"""
    if isinstance(obj, dict):
        return {k: ("***" if SECRET_KEY.search(str(k)) and obj[k] not in ("", None, False, True) and not isinstance(obj[k], (int, float)) else redact(v))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str) and (SECRET_VAL.search(obj) or (len(obj) > 30 and re.fullmatch(r"[A-Za-z0-9_\-\.=]{30,}", obj))):
        return "***"
    return obj


def tail(path, n=400):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.readlines()[-n:]
    except Exception:
        return []


def crash_recent(path, days=CRASH_DAYS):
    """crash.log 에서 최근 며칠 것만. 날짜는 [2027-01-02 03:04:05] 머리줄에만 있어서 그 아래 줄들은 그 날짜로 침.
    (예전엔 두 달 전 오류가 문제 보기에 계속 남아 있었음)"""
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    out, day = [], ""
    for line in tail(path, 100000):
        m = CRASH_HEAD.match(line)
        if m:
            day = m.group(1)
        if day >= since:
            out.append(line)
    return out


def problems(base=BASE, n=30):
    """최근 로그에서 문제 줄만 골라 [(파일, 줄, 풀이)] — 최근 것이 위로, 같은 줄은 한 번만"""
    out, seen = [], set()
    for name in ("ask.log", "wallpaper_host.log", "crash.log"):
        path = os.path.join(base, name)
        for line in reversed(crash_recent(path)[-4000:] if name == "crash.log" else tail(path)):
            s = line.strip()
            if not s or not ERR.search(s) or HARMLESS.search(s):
                continue
            key = re.sub(r"^\d\d:\d\d:\d\d\s*", "", s)[:120]
            if key in seen:
                continue
            seen.add(key)
            out.append((name, TOKEN_IN_TEXT.sub(lambda m: m.group(1) + "***", s)[:240], hint_for(s)))
            if len(out) >= n:
                return out
    return out


class CareController:
    # ── 설정 백업 ─────────────────────────────
    def cfg_backup_dir(self):
        return os.path.join(os.path.dirname(self.cfg_path), "settings_backup")

    def cfg_backup(self, kind="day"):
        """지금 settings.json 을 백업 (같은 내용이 바로 앞에 있으면 안 만듦). 만든 파일 경로 또는 None"""
        try:
            if not os.path.exists(self.cfg_path):
                return None
            d = self.cfg_backup_dir(); os.makedirs(d, exist_ok=True)
            now = datetime.datetime.now()
            name = f"day-{now:%Y-%m-%d}.json" if kind == "day" else f"{kind}-{now:%Y%m%d-%H%M%S}.json"
            dst = os.path.join(d, name)
            if kind == "day" and os.path.exists(dst):
                return None
            cur = open(self.cfg_path, "rb").read()
            same = sorted((f for f in os.listdir(d) if f.startswith(kind + "-")), reverse=True)
            if same and open(os.path.join(d, same[0]), "rb").read() == cur:
                return None
            with open(dst, "wb") as f:
                f.write(cur)
            for old in sorted((f for f in os.listdir(d) if f.startswith(kind + "-")), reverse=True)[KEEP.get(kind, 10):]:
                try:
                    os.remove(os.path.join(d, old))
                except OSError:
                    pass
            return dst
        except Exception as e:
            self.ask_log(f"settings backup error: {e}")
            return None

    def cfg_backups(self):
        """[(경로, 보이는 이름)] 새것부터"""
        d = self.cfg_backup_dir()
        try:
            fs = [f for f in os.listdir(d) if f.endswith(".json")]
        except OSError:
            return []
        out = []
        for f in fs:
            p = os.path.join(d, f)
            kind = f.split("-", 1)[0]
            t = datetime.datetime.fromtimestamp(os.path.getmtime(p))
            out.append((t, p, f"{t.month}월 {t.day}일 {t:%H:%M} · {KIND_NAME.get(kind, kind)}"))
        return [(p, lab) for t, p, lab in sorted(out, reverse=True)]

    def cfg_restore(self, path):
        """백업으로 되돌리고 다시 켜기 (지금 설정은 restore- 로 남겨 둠). 성공하면 True"""
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                raise ValueError("설정 파일 모양이 아니에요")
        except Exception as e:
            self.ask_log(f"settings restore error: {e}")
            return False
        self.cfg_backup("restore")
        self.cfg = data
        if not self.save_cfg():
            return False
        self.ask_log(f"settings restored: {os.path.basename(path)}")
        from PyQt5.QtCore import QTimer
        QTimer.singleShot(300, lambda: self.restart_self("설정 되돌리기"))        # 설정은 켤 때 읽는 게 많아서 다시 켜는 게 확실
        return True

    # ── 스스로 고치기 (4탄) ─────────────────────
    def care_fix(self, key):
        """[고치기] 버튼. 시작했으면 True (로그인처럼 사용자가 마저 해야 하는 것도 True)"""
        import subprocess
        self.ask_log(f"care fix: {key}")
        try:
            if key == "claude":
                if os.name == "nt":
                    exe = getattr(self, "claude_cli", lambda: None)() or "claude"
                    subprocess.Popen(["powershell", "-NoExit", "-Command", f"& '{exe}' auth login"],
                                     creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
                else:
                    return False
                self.care_done.add("claude")
                return True
            if key == "token":
                self.open_settings_search("접근 토큰")
                return True
            if key == "wall":
                self.wall_apply_all()
                self.care_done.add("wall")
                return True
            if key == "memory":
                for name in ("_spix", "_pre", "_pix"):
                    c = getattr(self, name, None)
                    if hasattr(c, "clear"):
                        c.clear()
                self.care_done.add("memory")
                return True
        except Exception as e:
            self.ask_log(f"care fix {key} failed: {e}")
        return False

    def care_startup(self):
        """켤 때 설정을 백업으로 되돌렸으면 저장하고 알려 줌"""
        name = getattr(self, "cfg_auto_restored", None)
        if not name:
            return
        self.save_cfg()
        self.ask_log(f"settings auto-restored from {name} (깨진 건 settings.json.bad)")
        self.care_done.add("settings")
        bs = [b for b in self.buddies if b.surface] or self.buddies
        if bs:
            self.force_say(bs[0], "설정 파일이 깨져 있어서 최근 백업으로 되돌렸어! 혹시 다른 데가 이상하면 환경설정 › 업데이트 › 설정 되돌리기", None, raw=True, log="update")

    @property
    def care_done(self):
        if not hasattr(self, "_care_done"):
            self._care_done = set()
        return self._care_done

    def care_notice(self, key):
        """사용자가 할 일이 있는 문제를 펫이 먼저 알려 줌 (말풍선 + [버튼][나중에]). 나중에 = 하루 동안 안 물어봄"""
        import datetime as _dt
        if key not in FIX_SAY or getattr(self, "game_on", False):
            return
        today = _dt.date.today().isoformat()
        snooze = self.cfg.setdefault("care_snooze", {})
        if snooze.get(key) == today or key in getattr(self, "_care_noticed", set()):
            return
        self._care_noticed = getattr(self, "_care_noticed", set()) | {key}
        bs = [b for b in self.buddies if b.surface] or self.buddies
        if not bs:
            return
        b = bs[0]
        btn = next(x[2] for x in FIXES if x[1] == key)
        self.force_say(b, FIX_SAY[key], 60, raw=True)

        def later():
            snooze[key] = today; self.save_cfg()

        def go():
            if self.care_fix(key) and key == "claude":
                self.force_say(b, "로그인 창 열었어! 로그인 끝나면 바로 다시 돼~", 10, raw=True)
        try:
            from minibuddies.controllers.askbox import ActionBar
            if b.bubble is not None:
                ActionBar(self, b, b.bubble, [(btn, go), ("나중에", later)], life_ms=60000)
        except Exception:
            pass

    # ── 진단 묶음 ─────────────────────────────
    def diag_bundle(self, dest_dir=None):
        """진단 zip 만들기 → 경로. 토큰·키는 가리고, update.json·토큰 파일은 안 넣음"""
        from PyQt5.QtWidgets import QApplication
        from minibuddies.updates import upd_load
        dest_dir = dest_dir or os.path.join(os.path.expanduser("~"), "Downloads")
        if not os.path.isdir(dest_dir):
            dest_dir = os.path.expanduser("~")
        path = os.path.join(dest_dir, f"펫진단_{datetime.datetime.now():%Y%m%d_%H%M}.zip")
        man = upd_load("manifest.json")
        info = {
            "version": man.get("version") or "개발용", "build": man.get("build"),
            "python": sys.version.split()[0], "os": platform.platform(),
            "screens": [{"name": s.name(), "size": [s.size().width(), s.size().height()], "dpr": s.devicePixelRatio()}
                        for s in QApplication.screens()],
            "buddies": [b.char for b in getattr(self, "buddies", [])],
            "game_mode": bool(getattr(self, "game_on", False)),
            "wall_paused": bool(getattr(self, "wall_paused", False)),
        }
        try:
            info["boot_secs"] = getattr(self, "boot_secs", None)
            info["usage"] = self.light_usage()         # 메모리·CPU (펫·배경·사용량 창)
        except Exception:
            pass
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("info.json", json.dumps(info, ensure_ascii=False, indent=1))
            z.writestr("settings_가림.json", json.dumps(redact({k: v for k, v in self.cfg.items() if k not in HABITS}), ensure_ascii=False, indent=1))
            for name in ("ask.log", "wallpaper_host.log", "crash.log", "crash.log.old"):
                lines = tail(os.path.join(BASE, name), 3000)
                if lines:
                    z.writestr(name, "".join(TOKEN_IN_TEXT.sub(lambda m: m.group(1) + "***", l) for l in lines))
            z.writestr("problems.txt", "\n".join(f"[{f}] {l}" + (f"\n   → {h}" if h else "") for f, l, h in problems()))
        self.ask_log(f"diag bundle: {path}")
        return path
