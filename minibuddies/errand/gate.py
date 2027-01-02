"""도구를 쓰기 전에 펫이 판단하는 곳. judge() 하나가 전부 정함 → {"do": "yes"|"ask"|"no", ...}

갈래: look 찾아보기 · fill 칸 채우기 · post 예약/보내기/올리기 · link 내 연결(캘린더 등)에 쓰기. 얼마나 맡길지(0 알아서, 1 처음만, 2 매번)는 설정
사람이 직접: 결제, 비밀번호·카드·인증번호 칸, 영영 지우기 → 늘 막고 hand 로 넘기게 함
메일을 본 일감은 인터넷을 못 씀. 내 파일·내 연결을 읽은 일감은 어디로 무엇을 보내는지 물어봄 (남의 글에 속아서 내 것이 새어 나가지 않게)
AI 가 한 말(action_summary)은 보여 주기만 하고 믿지 않음. 누르는 것의 이름은 화면에서 읽은 것(ctx.refs)으로 봄. 모르면 물어봄
"""

import ipaddress
import json
import re
import urllib.parse

PAY = re.compile(r"결제|구매|주문하기|주문 ?완료|바로 ?사기|송금|이체|입금|충전|후원|구독 ?(?:하기|시작)|\bpay\b|\bbuy\b|purchase|checkout|place order|subscribe|donate", re.I)
PAY_HOST = re.compile(r"(^|\.)(pay\.naver\.com|order\.pay\.naver\.com|kakaopay\.com|toss\.im|tosspayments\.com|payco\.com|inicis\.com|nicepay\.co\.kr|kcp\.co\.kr|paypal\.com|stripe\.com|samsungpay\.com)$|^(pay|payment|payments|checkout|billing)\.", re.I)
SECRET = re.compile(r"비밀 ?번호|패스워드|암호|인증 ?번호|카드 ?번호|유효 ?기간|주민|계좌|보안 ?코드|password|passcode|\bpin\b|\bcvc\b|\bcvv\b|\botp\b|one.?time|card ?number|\bssn\b", re.I)
WIPE = re.compile(r"영구|완전히 ?삭제|삭제|지우기|탈퇴|해지|초기화|휴지통 ?비우기|\bdelete\b|\bremove\b|deactivate|unsubscribe", re.I)
POST = re.compile(r"예약|신청|제출|보내기|전송|등록|올리기|게시|발행|작성 ?완료|저장|동의|확인|완료|초대|공유|팔로우|좋아요|댓글|submit|send|post|publish|book|reserve|confirm|agree|accept|share|invite|follow|save|sign ?up|register|log ?in|로그인|가입", re.I)
FIND = re.compile(r"검색|찾기|search|query", re.I)
SEE = {"screenshot", "scroll", "wait", "zoom", "hover", "scroll_to"}
READS = {"tabs_context_mcp", "tabs_create_mcp", "tabs_close_mcp", "read_page", "get_page_text", "find"}
SAFE_KEYS = {"tab", "escape", "esc", "up", "down", "left", "right", "arrowup", "arrowdown", "arrowleft", "arrowright", "home", "end", "pageup", "pagedown", "backspace", "delete", "ctrl+a"}
LOOKISH = re.compile(r"^(?:get|list|search|find|read|fetch|query|lookup|suggest|check)|(?:_|-)(?:get|list|search|find|read|fetch|query|lookup|suggest)(?:_|-|$)", re.I)
TWO = {"co.kr", "or.kr", "go.kr", "ac.kr", "ne.kr", "re.kr", "pe.kr", "co.jp", "or.jp", "co.uk", "com.au", "com.cn", "com.tw"}
SHARED = {"github.io", "workers.dev", "pages.dev", "web.app", "firebaseapp.com", "netlify.app", "vercel.app", "herokuapp.com", "blogspot.com", "tistory.com", "ngrok.io", "ngrok-free.app", "glitch.me", "wixsite.com", "wordpress.com", "amazonaws.com", "cloudfront.net", "azurewebsites.net", "replit.app", "r2.dev"}      # 주인이 저마다 다른 곳: 앞 이름까지 봐야 같은 곳


def host_of(url):
    try:
        u = urllib.parse.urlsplit(url if "//" in str(url) else "https://" + str(url)); return (u.hostname or "").lower() if u.scheme in ("http", "https") else ""
    except ValueError:
        return ""


def site_of(host):
    p = host.split("."); two = ".".join(p[-2:]); return host if two in SHARED or re.fullmatch(r"[\d.]+", host) else ".".join(p[-3 if two in TWO else -2:])


def outside(host):
    """인터넷에 있는 곳인가 (내 컴퓨터·공유기 안쪽은 안 됨)"""
    if not host or "." not in host or host.endswith((".local", ".lan", ".home", ".internal", ".localhost")):
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return bool(re.fullmatch(r"[a-z]{2,}|xn--[a-z0-9-]+", host.rstrip(".").split(".")[-1]))


def card_no(t):
    """카드 번호·주민번호처럼 보이는 숫자"""
    for m in re.finditer(r"(?:\d[ -]?){13,19}", t):
        d = [int(c) for c in re.sub(r"\D", "", m.group())]
        if sum(x if i % 2 == 0 else (x * 2 - 9 if x > 4 else x * 2) for i, x in enumerate(reversed(d))) % 10 == 0:
            return True
    return bool(re.search(r"\b\d{6}-?[1-4]\d{6}\b", t))


def yes(log=""):
    return {"do": "yes", "log": log}


def no(why, log=""):
    return {"do": "no", "text": why, "log": log}


def ask(kind, title, rows, site="", many=True, log=""):
    """many=False 면 '이 일 동안은 알아서'를 안 줌"""
    return {"do": "ask", "kind": kind, "title": title, "rows": rows, "site": site, "many": many, "log": log or title}


class Ctx:
    """일감 하나의 사정. refs/tabs 는 화면에서 읽은 것을 learn() 이 채움"""

    def __init__(self, lv=None, dirs=(), browser=False, links=False, grants=(), seen=()):
        self.lv = {"look": 0, "fill": 1, "post": 2, "link": 2, **(lv or {})}; self.dirs = list(dirs); self.browser, self.links = browser, links; self.grants = [list(g) for g in grants]; self.seen = set(seen); self.refs, self.tabs, self.last = {}, {}, {}

    def ok(self, kind, site):
        return self.lv.get(kind, 2) == 0 or [kind, site] in self.grants

    def learn(self, text):
        """브라우저 도구가 돌려준 글에서 [ref_12] 가 무엇인지, 탭마다 어느 사이트인지"""
        for line in str(text).splitlines():
            for r in re.findall(r"\bref_\d+\b", line):
                self.refs[r] = re.sub(r"\s+", " ", line).strip()[:300]
        for a, u in re.findall(r'"?tabId"?\s*:?\s*(\d+)[^\n{}]*?(https?://[^\s")}\]]+)', str(text)):
            self.tabs[int(a)] = host_of(u)
        for a, u in re.findall(r'"id"\s*:\s*(\d+)[^{}]*?"url"\s*:\s*"(https?://[^"]+)"', str(text)):
            self.tabs[int(a)] = host_of(u)


def judge(tool, inp, c):
    if tool == "WebSearch":
        q = str(inp.get("query") or ""); return web(c, "검색", "", [("검색할 말", q)], f"검색: {q[:60]}")
    if tool == "WebFetch":
        u = str(inp.get("url") or ""); h = host_of(u)
        return web(c, "쪽 열기", h, [("주소", u[:300])], f"열어 봄: {h}") if outside(h) else no("인터넷 주소만 열 수 있어요.")
    if tool in ("Read", "Glob", "Grep"):
        return mine(tool, inp, c)
    if tool == "ToolSearch":
        return yes()
    if tool.startswith("mcp__claude-in-chrome__"):
        return page(tool.split("__", 2)[2], inp, c) if c.browser else no("이 일감에서는 웨일을 쓰지 않기로 했어요.")
    if tool.startswith("mcp__") and c.links:
        return link(tool, inp, c)
    return no("이 일감에서는 쓸 수 없는 도구예요.")


def web(c, what, host, rows, log):
    if "mail" in c.seen:
        return no("메일을 본 일감이라 인터넷은 쓸 수 없어요. 지금까지 본 것으로 끝내세요.")
    c.seen.add("web"); s = site_of(host)
    if "mine" in c.seen and ["look", s] not in c.grants:
        return ask("look", f"{s or '인터넷'}에서 {what}", rows + [("왜 묻나", "이 일감은 내 것을 읽었어요. 밖으로 나가는 말을 한 번 봐 주세요")], s, log=log)
    return yes(log)


def mine(tool, inp, c):
    import os
    p = str(inp.get("file_path") or inp.get("path") or ""); r = os.path.normcase(os.path.realpath(p)) if p else ""
    for d in c.dirs:
        x = os.path.normcase(os.path.realpath(d))
        if r == x or (os.path.isdir(x) and r.startswith(x.rstrip("\\/") + os.sep)):
            c.seen.add("mine"); return yes(f"파일 봄: {os.path.basename(p)}" if tool == "Read" else "")
    return no("맡길 때 준 파일만 볼 수 있어요.")


def link(tool, inp, c):
    """내 Claude 에 연결해 둔 것 (캘린더·드라이브 등)"""
    _m, srv, name = (tool.split("__", 2) + [""])[:3]; who = srv.replace("claude_ai_", "").replace("_", " "); rows = [(str(k)[:20], short(v)) for k, v in list(inp.items())[:8]]
    if LOOKISH.search(name):
        if "web" in c.seen and ["link", srv] not in c.grants:                # 남의 글을 읽은 뒤에 내 것을 열 때
            c.seen.add("mine"); return ask("link", f"{who} 보기", rows or [("무엇", name)], srv, log=f"{who} 봄")
        c.seen.add("mine"); return yes(f"{who} 봄")
    if WIPE.search(name.replace("_", " ")) or PAY.search(name.replace("_", " ")):
        return no("지우는 일과 돈 드는 일은 사람이 해요. hand 로 넘기세요.")
    return ask("link", f"{who}에 적기", rows or [("무엇", name)], srv, many=False)


def short(v):
    t = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False); return t if len(t) <= 300 else t[:299] + "…"


def page(name, inp, c):
    """웨일에서"""
    if "mail" in c.seen:
        return no("메일을 본 일감이라 인터넷은 쓸 수 없어요.")
    if name in READS:
        c.seen.update(("web",)); return yes()
    tab = inp.get("tabId"); h = c.tabs.get(tab, ""); s = site_of(h)
    if name == "navigate":
        u = str(inp.get("url") or "")
        if u in ("back", "forward"):
            return yes()
        h = host_of(u); s = site_of(h)
        if not outside(h):
            return no("인터넷 주소만 열 수 있어요.")
        c.seen.add("web")
        if not any(g[1] == s for g in c.grants if g[0] in ("look", "fill")):           # 로그인된 웨일이라 사이트마다 한 번은 물어봄
            return {**ask("look", f"웨일에서 {s} 열기", [("주소", u[:300])], s, many=False, log=f"웨일에서 엶: {h}"), "tab": (tab, h)}
        c.tabs[tab] = h; return yes(f"웨일에서 엶: {h}")
    act = str(inp.get("action") or "") if name == "computer" else name
    if act in SEE:
        return yes()
    if name not in ("computer", "form_input"):
        return no("이 도구는 안 써요. 클릭과 입력은 computer, form_input 으로 하나씩 하세요." if name == "browser_batch" else "이 도구는 안 써요.")
    ref = str(inp.get("ref") or ""); el = c.refs.get(ref, ""); said = str(inp.get("action_summary") or "")[:160]; where = ("어디", h or "모르는 사이트"); hint = f"{el} {said}"
    if PAY_HOST.search(h):
        return no("여기는 결제 화면이라 사람이 해요. hand 로 넘기세요.")
    if act in ("type", "form_input", "key"):
        t = str(inp.get("value") if act == "form_input" else inp.get("text") or ""); box = el or c.last.get(tab, "")
        if SECRET.search(box) or card_no(t):
            return no("비밀번호, 카드, 인증번호 칸은 사람이 채워요. hand 로 넘기세요.")
        if act == "key":
            ks = t.lower().split(); enter = any(k in ("enter", "return", "space") for k in ks)
            if not enter:
                return fill(c, s, [where, ("키", t[:60])], f"{h}: 키 누름", said) if all(k in SAFE_KEYS for k in ks) else ask("post", "키 누르기", [where, ("키", t[:60]), ("펫의 말", said)], s, many=False)
            return fill(c, s, [where, ("찾을 것", box[:80])], f"{h}: 검색", said) if FIND.search(box) else ask("post", "엔터 누르기", [where, ("칸", box[:120] or "모름"), ("펫의 말", said)], s, many=False)
        if "\n" in t and act == "type" and not FIND.search(box):
            return ask("post", "쓰고 엔터 누르기", [where, ("쓸 말", t[:300]), ("펫의 말", said)], s, many=False)
        return fill(c, s, [where, ("칸", label(box) or "모름"), ("쓸 말", t[:300])], f"{h}: ‘{t[:40]}’ 씀", said)
    if act in ("left_click", "double_click", "triple_click", "right_click"):
        if PAY.search(hint):
            return no("결제와 구매 단추는 사람이 눌러요. hand 로 넘기세요.")
        if WIPE.search(hint):
            return no("지우거나 그만두는 단추는 사람이 눌러요. hand 로 넘기세요.")
        nm = label(el); rows = [where, ("누를 것", nm or "이름을 몰라요"), ("펫의 말", said)]
        if el:
            c.last[tab] = el
        if not el or not nm or not h:                                                    # 좌표만 있음 = 무엇인지 모름
            return ask("post", "웨일에서 누르기", rows, s, many=False, log=f"{h}: {said or '누름'}")
        if POST.search(hint):
            return ask("post", f"‘{nm[:30]}’ 누르기", rows, s, many=False, log=f"{h}: ‘{nm[:30]}’ 누름")
        return fill(c, s, rows, f"{h}: ‘{nm[:30]}’ 누름", said)
    return ask("post", "끌어서 옮기기", [where, ("펫의 말", said)], s, many=False)


def fill(c, s, rows, log, said=""):
    return yes(log) if s and c.ok("fill", s) else ask("fill", f"{s or '웨일'}에서 누르고 칸 채우기", rows + ([("펫의 말", said)] if said and ("펫의 말", said) not in rows else []), s, many=bool(s), log=log)


def label(line):
    """'button "예약하기" [ref_12]' → 예약하기"""
    m = re.search(r"[\"“']([^\"”']{1,120})[\"”']", line or ""); return m.group(1).strip() if m else ""
