"""맡긴 일과 기억을 파일에. %APPDATA%\\DesktopPet\\errands\\<번호>.json (30일) · memory.json. 진단 묶음·백업에는 안 들어감"""

import json
import os
import re
import time

KEEP = 30 * 86400
LIVE = ("work", "ask", "gate", "hand", "queue")          # 아직 안 끝난 것
TURN = ("ask", "gate", "hand", "pause")                 # 사람 차례
NEVER = re.compile(r"비밀 ?번호|패스워드|암호는|카드 ?번호|계좌|주민|인증 ?번호|여권|password|병원|진단|우울|약을|복용|임신|질환|혈압|전화번호|\d{2,4}-\d{3,4}-\d{4}|\d{7,}|@\w+\.", re.I)


def new(text, char, now=None, **k):
    now = now or time.time()
    return {"id": f"{int(now * 1000):x}", "text": text, "char": char, "st": "queue", "t0": now, "t": now, "steps": [], "n": 0, "note": "", "log": [], "files": [], "used": [], "sid": "", "grants": [], "seen": [], "dirs": [], "q": None, "res": None, "mem": "", "why": "", "cost": 0.0, **k}


class Store:
    def __init__(self, root):
        self.root = root; self.jobs = []; self.mem = []; os.makedirs(root, exist_ok=True); self.load()

    def _read(self, name, kind):
        try:
            d = json.load(open(os.path.join(self.root, name), encoding="utf-8")); return d if isinstance(d, kind) else None
        except (OSError, ValueError):
            return None

    def _write(self, name, d):
        p = os.path.join(self.root, name)
        try:
            with open(p + ".tmp", "w", encoding="utf-8") as f:
                json.dump(d, f, ensure_ascii=False)
            os.replace(p + ".tmp", p); return True
        except OSError:
            return False

    def load(self):
        now = time.time(); self.jobs = []
        for f in sorted(os.listdir(self.root)):
            if not f.endswith(".json") or f == "memory.json":
                continue
            j = self._read(f, dict)
            if not j or "text" not in j or j.get("id") != f[:-5]:
                continue
            if now - j.get("t", 0) > KEEP:
                self.drop(j["id"]); continue
            j = {**new("", ""), **j}
            if j["st"] in ("work", "queue"):                                 # 펫이 꺼져서 멈춘 것
                j.update(st="pause", why="off")
            self.jobs.append(j)
        self.mem = [m for m in self._read("memory.json", list) or [] if isinstance(m, dict) and m.get("text")]

    def save(self, j):
        j["t"] = time.time(); return self._write(j["id"] + ".json", j)

    def drop(self, jid):
        self.jobs = [j for j in self.jobs if j["id"] != jid]
        try:
            os.remove(os.path.join(self.root, jid + ".json"))
        except OSError:
            pass

    def get(self, jid):
        return next((j for j in self.jobs if j["id"] == jid), None)

    # ── 기억 ──
    def mem_save(self):
        return self._write("memory.json", self.mem)

    def mem_add(self, text, src="네가 말함"):
        text = re.sub(r"\s+", " ", str(text)).strip()[:80]
        if not text or NEVER.search(text) or any(m["text"] == text for m in self.mem):
            return False
        self.mem.append({"id": max([m.get("id", 0) for m in self.mem] + [0]) + 1, "text": text, "t": time.time(), "src": src, "on": True}); del self.mem[:-60]; self.mem_save(); return True

    def mem_on(self):
        return [m for m in self.mem if m.get("on")]


def out_path(folder, name):
    """새 파일 자리 (있던 파일은 절대 안 덮어씀). 글과 표만"""
    b, e = os.path.splitext(re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", str(name)).strip(" .")[:80]); e = e.lower() if e.lower() in (".txt", ".md", ".csv") else ".txt"; b = b.strip(" .") or "정리"
    if re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", b):
        b = "_" + b
    n = 1
    while True:
        p = os.path.join(folder, b + (f" ({n})" if n > 1 else "") + e)
        if not os.path.exists(p):
            return p
        n += 1


def safe_csv(text):
    """엑셀이 셀을 계산식으로 읽지 않게 (웹에서 온 글이 들어갈 수 있음)"""
    import csv
    import io
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error:
        return text
    f = io.StringIO(); csv.writer(f, lineterminator="\r\n").writerows([[("'" + c) if c[:1] in "=@\t\r" or (c[:1] in "+-" and not re.fullmatch(r"[+-]?[\d.,%\s]+[^\d+\-*/=@(|]{0,3}", c)) else c for c in r] for r in rows]); return f.getvalue()
