"""이 PC 에 남기는 것: 누가 · 제목 · 한 줄 · 갈래. 30일. 본문과 앞 두 줄은 파일에 안 씀"""

import json
import os
import time

from minibuddies.mail import secret

DAYS = 30
SAVE = ("id", "mid", "name", "adr", "subj", "ts", "k", "code", "till", "man", "bulk", "att", "one", "at", "done", "ans", "told", "sent")


class Store:
    def __init__(self):
        self.m, self.state, self.known, self.seen_at, self.err, self.rules, self.drafts = {}, {}, set(), {}, {}, {}, {}
        try:
            with open(self.path(), encoding="utf-8") as f:
                d = json.load(f)
            self.m = {x["id"]: x for x in d.get("m", []) if isinstance(x, dict) and x.get("id") and x.get("at")}; self.state = d.get("state") or {}; self.known = set(d.get("known") or []); self.seen_at = d.get("seen_at") or {}; self.err = d.get("err") or {}; self.rules = d.get("rules") or {}; self.drafts = d.get("drafts") or {}
        except FileNotFoundError:
            pass
        except Exception:
            try:
                os.replace(self.path(), self.path() + ".bad")
            except OSError:
                pass

    @staticmethod
    def path():
        return os.path.join(secret.folder(), "box.json")

    def save(self, now=None):
        old = (now or time.time()) - DAYS * 86400; self.m = {k: x for k, x in self.m.items() if x["ts"] > old}
        os.makedirs(secret.folder(), exist_ok=True); tmp = self.path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"m": [{k: x[k] for k in SAVE if x.get(k) not in (None, False, "")} for x in self.m.values()], "state": self.state, "known": sorted(self.known)[:3000], "seen_at": self.seen_at, "err": self.err, "rules": self.rules, "drafts": {k: t for k, t in self.drafts.items() if k in self.m and t.strip()}}, f, ensure_ascii=False)
        os.replace(tmp, self.path())

    def add(self, ms):
        """새 메일 넣기. 두 계정으로 온 같은 메일은 하나로. → 정말 새로 온 것들"""
        out = []
        for x in ms:
            o = self.m.get(x["id"])
            if o is None:
                self.m[x["id"]] = x; out.append(x)
            elif x["at"][0] not in o["at"]:
                o["at"] = [a for a in o["at"] if a[:2] != x["at"][0][:2]] + x["at"]
        return out

    def drop_acct(self, a):
        for k, x in list(self.m.items()):
            x["at"] = [p for p in x["at"] if p[0] != a]
            if not x["at"]:
                del self.m[k]
        for d in (self.state, self.seen_at, self.err):
            d.pop(a, None)

    def watch(self, a):
        """챙길 것으로 있는 메일의 자리 → {폴더: [uid]} (다른 데서 답장했거나 지웠는지 보려고)"""
        out = {}
        for x in self.m.values():
            if x.get("k") == "do" and not x.get("done"):
                for p in x["at"]:
                    if p[0] == a:
                        out.setdefault(p[1], []).append(p[2])
        return out

    def marks(self, a, flags, gone):
        pos = {(p[1], p[2]): x for x in self.m.values() for p in x["at"] if p[0] == a}
        for k, fl in flags.items():
            if k in pos and "\\Answered" in fl:
                pos[k].update(ans=True, done=True)
        for k in gone:
            x = pos.get(tuple(k))
            if x is not None:
                x["at"] = [p for p in x["at"] if (p[0], p[1], p[2]) != (a, *k)]
                if not x["at"]:
                    self.m.pop(x["id"], None)

    def items(self, kind=None, off=(), done=False):
        return sorted((x for x in self.m.values() if (kind is None or x.get("k") == kind) and (done or not x.get("done")) and any(p[0] not in off for p in x["at"])), key=lambda x: -x["ts"])
