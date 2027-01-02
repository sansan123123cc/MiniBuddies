"""네이버·지메일에 붙기. 늘 읽기 전용(EXAMINE)으로 열고 BODY.PEEK 로만 읽어서, 펫이 봐도 '안 읽음'이 그대로 남음"""

import datetime
import imaplib
import re
import socket
import ssl

from minibuddies.mail import letter

HOSTS = {"naver": "imap.naver.com", "gmail": "imap.gmail.com"}
FIRST_DAYS, FIRST_MAX, HEAD = 14, 200, 24576        # 처음 붙일 때 2주 치 · 많아도 200통 · 한 통의 앞 24KB 만
SKIP = re.compile(r"\\(?:Sent|Drafts|Trash|Junk|All|Flagged|Important|Noselect|NonExistent|Archive)\b", re.I)
SKIP_NAME = re.compile(r"sent|draft|trash|deleted|junk|spam|outbox|보낸|임시|휴지통|스팸|내게\s*쓴", re.I)
MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class MailError(Exception):
    """kind: pw 비밀번호 · off IMAP 꺼짐 · block 관리자가 막음 · net 인터넷 · busy 잠깐 막힘"""
    def __init__(self, kind, text=""):
        super().__init__(text or kind); self.kind = kind


def why(e):
    """서버가 한 말 → kind. 네이버는 IMAP 을 꺼 둬도 비밀번호가 틀린 것과 똑같이 말할 수 있어서 화면에서는 둘 다 알려 줌"""
    t = str(e.args[0].decode("utf-8", "replace") if e.args and isinstance(e.args[0], bytes) else e)
    if re.search(r"imap.{0,40}(?:disabled|not enabled|off|not allowed|사용)|(?:enable|turn on).{0,20}imap", t, re.I):
        return "block" if re.search(r"admin|domain|policy", t, re.I) else "off"
    if re.search(r"too many|try again|temporar|throttl|exceeded|UNAVAILABLE|rate", t, re.I):
        return "busy"
    return "pw"


def utf7(s):
    """폴더 이름 (&vPSwuA- 같은 것) 풀기"""
    import base64

    def f(m):
        return "&" if not m.group(1) else base64.b64decode(m.group(1).replace(",", "/") + "=" * (-len(m.group(1)) % 4)).decode("utf-16-be", "replace")
    return re.sub(r"&([^-]*)-", f, s)


def chunks(x, n):
    return [x[i:i + n] for i in range(0, len(x), n)]


class Box:
    """메일함 하나에 붙은 줄. with Box(계정, 비밀번호) as b:"""

    def __init__(self, acct, pw, make=None):
        host = acct.get("host") or HOSTS[acct["kind"]]
        try:
            self.c = (make or (lambda h: imaplib.IMAP4_SSL(h, 993, ssl_context=ssl.create_default_context(), timeout=25)))(host)
        except (OSError, socket.timeout, imaplib.IMAP4.error) as e:
            raise MailError("net", str(e)) from None
        try:
            self.c.login(acct["addr"], re.sub(r"\s+", "", pw))           # 구글은 네 글자씩 띄워서 보여 줌
        except imaplib.IMAP4.error as e:
            self.bye(); raise MailError(why(e)) from None                     # 서버 말에는 주소가 섞일 수 있어서 안 들고 다님
        except OSError as e:
            self.bye(); raise MailError("net", str(e)) from None
        self.kind = acct["kind"]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.bye()

    def bye(self):
        try:
            self.c.logout()
        except Exception:
            pass

    def ask(self, *a):
        try:
            ok, d = self.c.uid(*a)
        except (OSError, imaplib.IMAP4.error) as e:
            raise MailError("net", str(e)) from None
        if ok != "OK":
            raise MailError("busy", str(d)[:80])
        return d

    def folders(self):
        """→ ([볼 폴더], 보낸 메일함 또는 None). 지메일은 받은편지함만, 네이버는 갈래별로 나눠 담은 것까지"""
        ok, d = self.c.list(); see, sent = [], None
        for x in d if ok == "OK" else []:
            m = re.match(rb'\(([^)]*)\)\s+(?:"[^"]*"|NIL)\s+("(?:[^"\\]|\\.)*"|\S+)', x if isinstance(x, bytes) else b"")
            if not m:
                continue
            fl, raw = m.group(1).decode("ascii", "replace"), m.group(2).decode("ascii", "replace"); name = utf7(raw.strip('"'))
            if "\\sent" in fl.lower() or (sent is None and re.search(r"^(?:sent|보낸)", name, re.I)):
                sent = raw
            elif name.upper() != "INBOX" and self.kind != "gmail" and not SKIP.search(fl) and not SKIP_NAME.search(name):
                see.append(raw)
        return ["INBOX"] + see[:15], sent

    def open(self, f):
        try:
            ok, _d = self.c.select(f, readonly=True)
        except (OSError, imaplib.IMAP4.error) as e:
            raise MailError("net", str(e)) from None
        if ok != "OK":
            return None
        v = self.c.response("UIDVALIDITY")[1]
        return (v or [b"0"])[0].decode("ascii", "replace") if v and v[0] else "0"

    def find(self, *crit):
        d = self.ask("SEARCH", None, *crit); return [int(x) for x in (d[0] or b"").split()] if d else []

    def heads(self, uids, part=f"BODY.PEEK[]<0.{HEAD}>"):
        """→ [(uid, 바이트, 온 때, 표시들)]"""
        out = []
        for g in chunks(uids, 20):
            d = self.ask("FETCH", ",".join(map(str, g)), f"(UID FLAGS INTERNALDATE {part})")
            for i, x in enumerate(d):
                if isinstance(x, tuple):
                    meta = x[0] + (d[i + 1] if i + 1 < len(d) and isinstance(d[i + 1], bytes) else b""); u = re.search(rb"UID (\d+)", meta); t = re.search(rb'INTERNALDATE "([^"]+)"', meta)
                    if u:
                        out.append((int(u.group(1)), x[1], t.group(1).decode("ascii", "replace").strip() if t else None, [f.decode() for f in imaplib.ParseFlags(meta)]))
        return out

    def flags(self, uids):
        """→ {uid: 표시들} (없어진 메일은 안 나옴)"""
        out = {}
        for g in chunks(uids, 200):
            for x in self.ask("FETCH", ",".join(map(str, g)), "(UID FLAGS)"):
                x = x[0] if isinstance(x, tuple) else x; u = re.search(rb"UID (\d+)", x or b"")
                if u:
                    out[int(u.group(1))] = [f.decode() for f in imaplib.ParseFlags(x)]
        return out


def since(days, now):
    d = now.date() - datetime.timedelta(days=days); return f"{d.day}-{MON[d.month - 1]}-{d.year}"


def look(acct, pw, state, watch=None, now=None, make=None):
    """새 메일 보기. state = {폴더: [UIDVALIDITY, 마지막 UID]} (고쳐 씀), watch = {폴더: [uid]} 챙길 것으로 있던 메일
    → {"new": [메일], "known": 내가 쓴 적 있는 주소들 또는 None, "flags": {(폴더, uid): 표시들}, "gone": [(폴더, uid)]}"""
    now = now or datetime.datetime.now(); out = {"new": [], "known": None, "flags": {}, "gone": []}
    with Box(acct, pw, make) as b:
        see, sent = b.folders(); day = now.date().isoformat()
        if sent and state.get("#sent") != day and b.open(sent) is not None:               # 하루 한 번: 내가 누구에게 썼는지 (받는 사람 줄만)
            u = b.find("SINCE", since(180, now))[-400:]; out["known"] = letter.to_addrs([h for _u, h, _t, _f in b.heads(u, "BODY.PEEK[HEADER.FIELDS (TO CC)]")]); state["#sent"] = day
        for f in see:
            v = b.open(f)
            if v is None:
                continue
            old = state.get(f); fresh = not old or old[0] != v
            uids = b.find("SINCE", since(FIRST_DAYS, now))[-FIRST_MAX:] if fresh else [u for u in b.find("UID", f"{old[1] + 1}:*") if u > old[1]][-FIRST_MAX:]
            for u, raw, t, fl in b.heads(uids):
                m = letter.read(raw, t, fl); m["at"] = [[acct["id"], f, u]]; out["new"].append(m)
            state[f] = [v, max(uids + [old[1] if old and not fresh else 0])]
            if fresh and not uids:                                                      # 2주 동안 온 게 없으면 지금 끝번호부터
                last = b.find("ALL"); state[f] = [v, last[-1] if last else 0]
            w = (watch or {}).get(f) if not fresh else None
            if w:
                got = b.flags(w); out["flags"].update({(f, u): x for u, x in got.items()}); out["gone"] += [(f, u) for u in w if u not in got]
    return out


def whole(acct, pw, folder, uid, make=None, most=3_000_000):
    """본문: 볼 때만 가져오고 안 남김 → (글, 링크들, 첨부들, 답장할 때 쓸 머리)"""
    import email
    import email.policy
    with Box(acct, pw, make) as b:
        if b.open(folder) is None:
            raise MailError("gone")
        d = b.heads([uid], f"BODY.PEEK[]<0.{most}>")
        if not d:
            raise MailError("gone")
        msg = email.message_from_bytes(d[0][1], policy=email.policy.compat32); return (*letter.body_of(msg), letter.head_of(msg))
