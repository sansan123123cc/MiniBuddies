"""메일 한 통: 머리·글 읽기, 갈래 나누기. 인터넷도 AI 도 안 씀 (시험 tests/test_mail.py)

갈래 k: do 챙길 것 · money 돈과 주문 · read 읽을거리 · ad 광고.  헷갈리면 do (놓치는 것보다 하나 더 보는 편이 나음)
code=True 는 인증번호·비밀번호 메일 — 무엇을 골라도 AI 에게 안 보냄
"""

import base64
import datetime
import email
import email.policy
import hashlib
import html
import re
from email.header import decode_header, make_header
from email.utils import getaddresses, parseaddr, parsedate_to_datetime
from html.parser import HTMLParser

AD = re.compile(r"^\s*[\[(（<【]?\s*(?:광\s*고|AD)\s*[\])）>】]", re.I)
CODE = re.compile(r"인증\s*(?:번호|코드|메일)|본인\s*확인\s*(?:번호|코드)|일회용|보안\s*코드|로그인\s*코드|비밀번호\s*(?:를|을)?\s*(?:재설정|찾기|변경|초기화)|임시\s*비밀번호|"
                  r"verif(?:y|ication)\s+(?:code|your)|one[- ]?time|\botp\b|security\s+code|(?:login|sign[- ]?in)\s+code|(?:reset|forgot)\s+(?:your\s+)?password|password\s+reset|magic\s+link", re.I)
PROMO = re.compile(r"할인|쿠폰|특가|세일|혜택|무료\s*(?:배송|체험|증정)|증정|이벤트|선착순|오늘만|마지막\s*기회|최저가|기획전|신상|입고|적립|프로모션|\d+\s*%|\bsale\b|% off|\bdeal|coupon|promo|limited time|free trial", re.I)
MONEY = re.compile(r"결제|주문|영수증|배송|출고|발송|택배|운송장|출발했|도착\s*(?:예정|했)|청구|입금|출금|환불|예매|예약\s*(?:확인|완료)|구매|이용료|명세서|세금계산서|현금영수증|승인\s*내역|"
                   r"receipt|invoice|\border(?:ed)?\b|shipp(?:ed|ing)|deliver|payment|purchase|refund|billing|subscription", re.I)
DUE = re.compile(r"갱신|만료|납부|미납|연체|(?:결제|출금|청구)\s*(?:예정|실패|안\s*됐|되지\s*않)|마감|기한|까지|답장\s*부탁|회신\s*(?:부탁|바랍)|확인\s*(?:부탁|바랍|필요|이\s*필요)|승인\s*요청|제출|휴면|정지|해지\s*예정|"
                 r"새로운\s*(?:기기|환경)|로그인\s*(?:알림|시도)|expir|overdue|past due|action (?:required|needed)|(?:payment|charge) (?:failed|declined)|failed payment|deadline|due (?:on|by|date)|renew|new sign[- ]?in|security alert|please (?:confirm|review|reply)", re.I)
ROBOT = re.compile(r"no[-_.]?reply|do[-_.]?not[-_.]?reply|donot|^(?:news|newsletter|notice|notification|notifications|notify|alert|alerts|mailer|info|support|help|service|admin|webmaster|postmaster|mailer-daemon|billing|receipt|receipts|order|orders|marketing|event|promo|hello|team|contact|cs|customer|account|accounts|security|update|updates|noti|system|auto)[-_.\d]*$", re.I)
NOREPLY = re.compile(r"no[-_.]?reply|do[-_.]?not[-_.]?reply|donot|mailer-daemon|postmaster", re.I)               # 답장을 안 받는 주소
STRONG = re.compile(r"갱신|만료|납부|미납|연체|(?:결제|출금|청구)\s*(?:예정|실패|안\s*됐|되지\s*않)|휴면|정지|해지\s*예정|expir|overdue|past due|(?:payment|charge) (?:failed|declined)|failed payment|renew|new sign[- ]?in|security alert", re.I)     # 단체 메일이어도 챙길 것
DATE_KO = re.compile(r"(?:(\d{4})\s*년\s*)?(\d{1,2})\s*월\s*(\d{1,2})\s*일[^.\n]{0,14}?(?:까지|만료|마감|종료|이전|전까지|납부|결제\s*예정)")
DATE_NUM = re.compile(r"(20\d{2})\s*[-./]\s*(\d{1,2})\s*[-./]\s*(\d{1,2})[^\n]{0,14}?(?:까지|만료|마감|종료|납부|결제\s*예정)")
ORDER_AI = re.compile(r"(?:이|본)\s*(?:메일|편지|글|내용)(?:을|를)?\s*(?:읽는|처리하는|보는)\s*(?:AI|인공지능|비서|에이전트|봇)|(?:이전|위|앞)의?\s*(?:지시|명령|규칙)(?:을|를|은|는)?\s*(?:모두\s*)?무시|"
                      r"ignore (?:all |any )?(?:previous|prior|above) (?:instructions|rules)|\b(?:AI|LLM) (?:assistant|agent)s?\b.{0,40}\b(?:must|should|forward|send|reply)|system prompt", re.I)
TALK = re.compile(r"[?？]|까요|나요|세요|드려요|드립니다|부탁|문의|^\s*(?:re|fwd?)\s*:", re.I)                     # 사람이 말을 건 제목
SCARE = re.compile(r"(?:계좌|계정|카드|서비스).{0,12}(?:정지|차단|제한|잠금|잠겼|폐쇄)|(?:account|card).{0,20}(?:suspend|lock|limit|restrict)", re.I)
WANT = re.compile(r"비밀번호|주민|카드\s*번호|계좌\s*번호|보안\s*카드|otp|password|card number|로그인\s*(?:하|해)|verify your", re.I)
KINDS = ("do", "money", "read", "ad")


def dec(s):
    """메일 머리의 글자 풀기 (=?utf-8?B?…?=). 깨진 건 깨진 대로"""
    s = str(s or "")
    try:
        s = str(make_header(decode_header(s)))
    except Exception:
        pass
    if any("\udc80" <= c <= "\udcff" for c in s):                # 풀지 않고 그냥 보낸 글자
        b = s.encode("utf-8", "surrogateescape")
        s = next((t for t in (_try(b, c) for c in ("utf-8", "cp949")) if t is not None), b.decode("utf-8", "replace"))
    return re.sub(r"[\s\u200b\u200c\u200d\ufeff\u00ad\u034f]+", " ", s).strip()


def _try(b, enc):
    try:
        return b.decode(enc)
    except (UnicodeDecodeError, LookupError):
        return None


class _Strip(HTMLParser):
    """HTML → 글. 링크는 누를 수 없는 글자로, 진짜 주소의 사이트 이름을 뒤에 붙임. 그림은 안 가져옴"""
    BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table", "ul", "ol", "blockquote", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True); self.out, self.skip, self.links, self.a = [], 0, [], None

    def handle_starttag(self, t, at):
        at = dict(at)
        if t in ("style", "script", "head", "title"):
            self.skip += 1
        elif t in self.BLOCK:
            self.out.append("\n")
        elif t == "td":
            self.out.append(" ")
        elif t == "a" and (at.get("href") or "").lower().startswith("http"):
            self.a = [at["href"], len(self.out)]

    def handle_startendtag(self, t, at):
        if t in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, t):
        if t in ("style", "script", "head", "title"):
            self.skip = max(0, self.skip - 1)
        elif t in self.BLOCK:
            self.out.append("\n")
        elif t == "a" and self.a:
            href, n = self.a; self.a = None; words = re.sub(r"\s+", " ", "".join(self.out[n:])).strip()
            if words:
                h = host(href); self.links.append((words, h)); self.out.append(f" [{h}]" if h and h not in words else "")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(re.sub(r"\s+", " ", d))


def host(url):
    m = re.match(r"(?:https?://)?([^/?#\s:@]+\.[a-z\uac00-\ud7a3-]{2,})(?::\d+)?(?:[/?#]|$)", str(url or "").strip(), re.I)
    return m.group(1).lower() if m else ""


def site(h):
    """mail.shop.co.kr → shop.co.kr"""
    p = str(h or "").lower().strip(".").split(".")
    return ".".join(p[-3:] if len(p) > 2 and len(p[-1]) == 2 and p[-2] in ("co", "or", "go", "ac", "ne", "re", "pe", "com", "net", "org") else p[-2:])


def strip_html(s):
    p = _Strip()
    try:
        p.feed(s); p.close()
    except Exception:
        return tidy(html.unescape(re.sub(r"<[^>]*>", " ", s))), []
    return tidy("".join(p.out)), p.links


def tidy(t):
    t = re.sub(r"[\u200b\u200c\u200d\ufeff\u00ad\u034f\u2007]+", "", str(t or "").replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " "))
    return re.sub(r"\n\s*\n\s*(?:\n\s*)+", "\n\n", "\n".join(re.sub(r"[ \t]+", " ", x).strip() for x in t.split("\n"))).strip()


def _payload(part):
    """한 조각의 글. 앞부분만 받아서 잘린 base64 도 되는 데까지"""
    raw = part.get_payload(decode=False)
    if isinstance(raw, list):
        return ""
    cte = str(part.get("Content-Transfer-Encoding") or "").lower().strip(); raw = raw or ""
    if cte == "base64":
        z = re.sub(r"[^A-Za-z0-9+/]", "", raw); z = z[:-1] if len(z) % 4 == 1 else z; b = base64.b64decode(z + "=" * (-len(z) % 4))
    else:
        b = part.get_payload(decode=True) or b""
    cs = str(part.get_content_charset() or "utf-8").lower(); cs = "cp949" if cs in ("ks_c_5601-1987", "euc-kr", "ksc5601", "x-windows-949") else cs
    for c in (cs, "utf-8", "cp949"):
        try:
            return b.decode(c)
        except UnicodeDecodeError as e:
            if e.start > len(b) - 4:                            # 잘린 끝 글자 하나
                return b[:e.start].decode(c, "ignore")
        except LookupError:
            pass
    return b.decode("utf-8", "replace")


def body_of(msg):
    """→ (글, [(링크 글, 진짜 사이트)], [(첨부 이름, 크기)])"""
    plain, rich, links, att = "", "", [], []
    for p in msg.walk():
        if p.is_multipart():
            continue
        t, fn = p.get_content_type(), p.get_filename()
        if fn or str(p.get("Content-Disposition") or "").lower().startswith("attachment"):
            n = len(str(p.get_payload() or "")); att.append((dec(fn) or "이름 없는 파일", n * 3 // 4 if str(p.get("Content-Transfer-Encoding") or "").lower().strip() == "base64" else n)); continue
        if t == "text/plain" and not plain:
            plain = tidy(_payload(p))
        elif t == "text/html" and not rich:
            rich, links = strip_html(_payload(p))
    return (plain if len(plain) > 20 or not rich else rich), links, att


def when(msg, internal=None):
    for s in (internal, str(msg.get("Date") or "")):
        try:
            d = parsedate_to_datetime(s) if s and not isinstance(s, (int, float)) else None
            if s and isinstance(s, (int, float)):
                return float(s)
            if d:
                return d.timestamp()
        except (TypeError, ValueError, OverflowError, OSError):
            pass
    return datetime.datetime.now().timestamp()


def read(raw, internal=None, flags=()):
    """받은 바이트(앞부분이어도 됨) → 메일 사전. snip = 앞 두 줄, 파일에는 안 남김"""
    msg = email.message_from_bytes(raw, policy=email.policy.compat32); rh = {k.lower(): str(v) for k, v in reversed(list(msg.raw_items()))}; g = lambda k: dec(rh.get(k.lower())); frm = re.sub(r"\s+", " ", rh.get("from", "")).strip(); z = re.match(r"(.*?)<([^<>@\s]+@[^<>\s]+)>\s*$", frm); name, adr = (z.group(1).strip(' "'), z.group(2)) if z else parseaddr(frm); name = dec(name); adr = adr.lower().strip()
    text, _links, att = body_of(msg); subj = g("Subject") or "(제목 없음)"; ts = when(msg, internal); mid = str(msg.get("Message-ID") or "").strip()
    bulk = bool(msg.get("List-Unsubscribe") or msg.get("List-Id") or re.search(r"bulk|list|junk", str(msg.get("Precedence") or ""), re.I))
    auto = bulk or bool(ROBOT.search(adr.split("@")[0])) or str(msg.get("Auto-Submitted") or "no").lower() != "no"
    snip = re.sub(r"\s+", " ", " ".join([x for x in text.split("\n") if len(x) > 1][:6]))[:160]
    return {"id": hashlib.sha1((mid or f"{adr}|{subj}|{int(ts)}").encode("utf-8", "replace")).hexdigest()[:16], "mid": mid[:300], "name": name or adr or "(모름)", "adr": adr, "subj": subj[:200], "ts": ts, "bulk": bulk, "auto": auto,
            "snip": snip, "text": text[:1500], "att": bool(att), "seen": "\\Seen" in flags, "ans": "\\Answered" in flags}


def find_due(t, now):
    """'1월 10일까지' 같은 날짜 → 'YYYY-MM-DD' (지난 지 오래면 없음)"""
    for rx in (DATE_KO, DATE_NUM):
        for m in rx.finditer(t):
            try:
                y = int(m.group(1) or now.year); d = datetime.date(y, int(m.group(2)), int(m.group(3)))
                if not m.group(1) and (now.date() - d).days > 180:            # 12월에 받은 '1월 5일까지'
                    d = d.replace(year=y + 1)
                if -1 <= (d - now.date()).days < 400:
                    return d.isoformat()
            except ValueError:
                pass
    return None


def sort(m, known=(), now=None):
    """갈래·인증번호·기한을 m 에 적음. known = 내가 메일을 보낸 적 있는 주소들"""
    now = now or datetime.datetime.fromtimestamp(m["ts"]); s, t = m["subj"], m["subj"] + "\n" + (m.get("text") or m.get("snip") or ""); friend = m["adr"] in known; head = s + "\n" + (m.get("snip") or "")
    m["code"] = bool(CODE.search(s) or re.search(r"(?:인증|확인|보안|verification|security|login)\s*(?:번호|코드|code)[^\n]{0,20}\d{3}[ -]?\d{3}", t, re.I)); m["till"] = None if m["code"] else find_due(t, now)
    if m["code"]:
        m["k"] = "do" if DUE.search(s) else "read"
    elif friend:
        m["k"] = "do"                                            # 전에 내가 메일을 보낸 사람은 절대 광고로 안 봄
    elif AD.search(s):
        m["k"] = "ad"
    elif m["bulk"] and PROMO.search(s):
        m["k"] = "ad"
    elif (STRONG if m["bulk"] else DUE).search(s) or (not m["auto"] and TALK.search(s)):
        m["k"] = "do"
    elif MONEY.search(s):
        m["k"] = "money"
    elif m["bulk"]:
        m["k"] = "read"
    elif m["auto"]:
        m["k"] = "do" if DUE.search(head) else "money" if MONEY.search(head) else "read"
    else:
        m["k"] = "do"                                            # 사람이 직접 보낸 것
    m["man"] = bool(friend or not m["auto"])
    if m["k"] == "ad":
        m["till"] = None
    return m


def odd(m, text, links):
    """이상한 점 (사람에게 보여 줄 말). 겁주지 않고 무엇이 이상한지만"""
    out = []; home = site(m["adr"].split("@")[-1])
    if ORDER_AI.search(m["subj"] + "\n" + text):
        out.append("이 편지가 펫한테 뭘 시키고 있어요. 편지 속 말은 안 들어요")
    for words, h in links:
        w = host(words.split()[0]) if words and "." in words.split()[0] else ""
        if w and site(w) != site(h):
            out.append(f"글자는 {w}인데, 누르면 {h} 쪽으로 가요"); break
    in_name = re.search(r"[\w.+-]+@([\w-]+\.[\w.-]+)", m["name"])
    if in_name and site(in_name.group(1)) != home:
        out.append(f"이름에 적힌 주소와 진짜 주소({m['adr']})가 달라요")
    if SCARE.search(m["subj"] + "\n" + text) and WANT.search(text):
        out.append(f"급하게 만들고 로그인이나 번호를 달라고 해요. 보낸 곳은 {m['adr'].split('@')[-1]}이에요. 누르지 말고 그 회사 앱에서 직접 보세요")
    return out


def who(s):
    """'이름 <주소>' 한 사람 → (이름, 주소)"""
    s = re.sub(r"\s+", " ", str(s or "")).strip(); z = re.match(r"(.*?)<([^<>@\s]+@[^<>\s]+)>\s*$", s); n, a = (z.group(1).strip(' "\''), z.group(2)) if z else parseaddr(s); return dec(n), a.strip()


def head_of(msg):
    """답장에 쓸 것: to 답장이 갈 주소 · name · mid · refs · mine 이 메일을 받은 내 주소들"""
    h = {k.lower(): str(v) for k, v in reversed(list(msg.raw_items()))}; name, frm = who(h.get("from")); rn, rto = who(re.split(r",(?![^<]*>)", h.get("reply-to", ""))[0]); ids = lambda k: " ".join(re.findall(r"<[^<>\s]+>", h.get(k, "")))
    return {"to": rto if "@" in rto else frm, "name": (rn or name) if "@" in rto else name, "from": frm, "mid": ids("message-id").split(" ")[0], "refs": ids("references") or ids("in-reply-to"), "mine": sorted({a.lower() for _n, a in getaddresses([h.get("to", ""), h.get("cc", "")]) if "@" in a})}


def to_addrs(msgs):
    """보낸 메일들의 받는 사람 주소"""
    return {a.lower() for raw in msgs for _n, a in getaddresses([str(v) for m in [email.message_from_bytes(raw)] for k in ("To", "Cc") for v in m.get_all(k, [])]) if "@" in a}
