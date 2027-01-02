# -*- coding: utf-8 -*-
"""Claude 사용량 위젯 — claude.ai '설정 → 사용량' 화면의 숫자(현재 세션·주간 한도)를 작은 창으로 띄워 둠.

- 펫 메뉴 'Claude 사용량 보기'로 켬 (따로 도는 작은 프로그램)
- 숫자는 공식 통로가 없어서, 위젯 안의 작은 브라우저(Edge WebView2)로 claude.ai 에 한 번 로그인해 두고
  사용량 화면을 10분마다(빨리 쓰고 있으면 3분마다) 열어 글자만 읽음. 로그인은 이 위젯 전용 저장소(%APPDATA%\\DesktopPet\\claude_usage)에만 남음
- 읽은 숫자는 usage.json 에 저장 → 거의 다 썼을 때·다 썼을 때·풀렸을 때 펫이 말풍선으로 알려 줌
- 크기 셋: 한 줄(line) · 작은 카드(card) · 다 보기(full). 못 읽으면 비우지 않고 마지막 값을 흐리게
- Claude 계정 여러 개: 계정마다 로그인 저장소를 따로 둠. 첫 계정('main')은 예전 그대로 이 창의 저장소(web)를 쓰고,
  추가한 계정은 계정별 작은 읽기 프로그램(--acct <id>)이 자기 저장소(accounts/<id>/web)로 따로 돌며 state.json 에 숫자를 남김.
  계정마다 이름·색을 붙여 구분하고, 삭제하면 그 계정의 로그인 정보(저장소 폴더)도 같이 지움
- NovelAI 도 같이: 위젯 전용 브라우저로 novelai.net 에 한 번 로그인해 두면, 그 페이지 안에서 구독 상태
  (V5 같은 최신 모델의 남은 사용량 %, 다음 1% 충전까지 시간, Anlas)만 읽어 옴. 로그인 정보는 페이지 밖으로 안 나감
- NovelAI 계정 여러 개: 첫 계정은 예전처럼(토큰 또는 로그인 창), 추가 계정은 계정별 영구 API 토큰(pst-…)으로 읽음
- ChatGPT·Gemini: 구글 로그인은 위젯 안 브라우저에서 막혀 있어서, 이 PC 의 크롬(엣지)을 위젯 전용 프로필로 따로 띄워
  로그인하고 평소엔 화면 없이 사용량 페이지 글자만 읽음 (usage_browser.py)
"""
import copy, os, sys, json, time, re, threading, datetime

try:
    import usage_cast                      # 언제까지 쓸 수 있나 (26탄)
except Exception:                          # 업데이트 도중이라 아직 없으면 숫자만
    usage_cast = None

USAGE_URL = "https://claude.ai/settings/usage"
DATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "DesktopPet", "claude_usage")
OUT = os.path.join(DATA, "usage.json")
WIN = os.path.join(DATA, "window.json")
SHOW = os.path.join(DATA, "show.json")           # 보일 것 고르기 {claude, nai}
NAI_TOKEN = os.path.join(DATA, "nai_token.txt")   # NovelAI '영구 API 토큰'(pst-…) — 이 PC 에만 저장
NAI_API = ("https://image.novelai.net/user/subscription", "https://api.novelai.net/user/subscription")
EVERY = 600                      # 몇 초마다 새로 읽을지
FAST = 180                       # 빨리 쓰고 있을 때(한 시간에 15% 넘게)
HIST = os.path.join(DATA, "history.json")        # 읽은 값 14일 모음
ACCTS = os.path.join(DATA, "accounts.json")      # Claude 계정 목록 [{id, name, color}]
ACC_DIR = os.path.join(DATA, "accounts")         # 추가 계정별 폴더 (web 저장소·state.json·cmd.json)
ALIVE = os.path.join(DATA, "alive.json")         # 위젯 본체가 살아 있다는 표시 (읽기 프로그램이 보고 스스로 꺼짐)
COLORS = ["#5b8def", "#e0679a", "#2fb380", "#f09a30", "#8b6cf0", "#1fb5c9", "#c9792f", "#7a8aa0"]
MAIN = "main"
NAI_ACCTS = os.path.join(DATA, "nai_accounts.json")   # NovelAI 계정 목록 [{id, name, color}]
NAI_TOK_DIR = os.path.join(DATA, "nai_tokens")         # 추가 NovelAI 계정 토큰 (<id>.txt)
CF_ACCTS = os.path.join(DATA, "cf_accounts.json")      # Cloudflare 계정 목록 [{id, name, color, acct}]
CF_TOK_DIR = os.path.join(DATA, "cf_tokens")           # Cloudflare '분석 읽기' API 토큰 (<id>.txt) — 이 PC 에만 저장
CF_API = "https://api.cloudflare.com/client/v4"
CF_EVERY = 600                   # 클라우드플레어는 10분마다
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from usage_browser import RealBrowser, SITES as AI_SITES
except Exception:                                      # 파일이 아직 없으면 ChatGPT·Gemini 칸만 안 됨
    RealBrowser, AI_SITES = None, {"gpt": {"name": "ChatGPT"}, "gem": {"name": "Gemini"}}

# 숫자 줄: 예전 'NN% 사용됨' / 지금 'NN%' 만 한 줄 (본문 속 '…30% 할인' 같은 건 안 잡게 줄 전체가 숫자여야 함)
PCT = re.compile(r"^(\d{1,3})\s*%(\s*(사용|used)\S*)?$", re.I)
RESET = re.compile(r"(초기화|reset)", re.I)
WEEK = re.compile(r"^(주간\s*한도|이번\s*주|weekly(\s*limits?)?|this\s*week)\s*$", re.I)
WORD = re.compile(r"[가-힣A-Za-z]")
DIGIT = re.compile(r"\d")
GUIDE = re.compile(r"(현재|중|분|시간|남음|current|of|left|min|hour)", re.I)   # '현재: 5시간 중 24분' 같은 안내 줄
NAI_URL = "https://novelai.net/image"
NAI_HOME = re.compile(r"^https://novelai\.net/", re.I)
# novelai.net 페이지 안에서만 실행: 그 페이지의 로그인으로 구독 상태를 물어보고 결과만 window.__nai 에 남김
# '로그인 상태 유지'를 안 켜면 NovelAI 는 로그인 정보를 sessionStorage 에만 둠 → 거기서도 찾고, 위젯 전용 창이니 localStorage 로 옮겨 다음 실행에도 유지
NAI_JS = r"""(function(){try{var s=JSON.parse(localStorage.getItem('session')||'null');
if(!s||!s.auth_token){s=JSON.parse(sessionStorage.getItem('session')||'null');if(s&&s.auth_token){try{localStorage.setItem('session',JSON.stringify(s))}catch(e){}}}
if(!s||!s.auth_token){window.__nai={login:true};return 'login'}
window.__nai=null;
fetch('https://image.novelai.net/user/subscription',{headers:{Authorization:'Bearer '+s.auth_token}})
.then(function(r){return r.json()}).then(function(j){window.__nai={ok:true,j:j}})
.catch(function(e){window.__nai={err:String(e)}});return 'started'}catch(e){window.__nai={err:String(e)};return 'err'}})()"""



def _sweep_others(script_name, keep=()):
    """같은 스크립트로 떠 있는 다른 파이썬(예전 펫이 남긴 것)을 자식(WebView2)째 끔 — 재시작마다 쌓이지 않게"""
    if sys.platform != "win32" and os.name != "nt":
        return 0
    import subprocess
    ps = ("Get-CimInstance Win32_Process | ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.ParentProcessId, "
          "[int](($_.Name -like 'python*') -and ($_.CommandLine -like '*%s*')) }" % script_name)
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except Exception:
        return 0
    parent, match = {}, set()
    for line in out.splitlines():
        p = line.strip().split("|")
        if len(p) == 3 and p[0].isdigit() and p[1].isdigit():
            parent[int(p[0])] = int(p[1])
            if p[2] == "1":
                match.add(int(p[0]))
    keep_ids = {int(k) for k in (keep() if callable(keep) else keep) if k} | {os.getpid()}
    safe = set()
    for k in keep_ids:                       # 지킬 것: 나·지금 것 + 그 윗대(파이썬 실행기)와 아랫대(WebView2 등)
        x, seen = k, set()
        while x and x not in seen:
            seen.add(x); safe.add(x); x = parent.get(x)
    kids = {}
    for c, p in parent.items():
        kids.setdefault(p, []).append(c)
    stack = list(keep_ids)
    while stack:
        x = stack.pop()
        for c in kids.get(x, []):
            if c not in safe:
                safe.add(c); stack.append(c)
    n = 0
    for pid in sorted(match - safe):
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            n += 1
        except Exception:
            pass
    return n


def _pid_alive(pid):
    """그 프로그램이 아직 살아 있나 (윈도우: 핸들로 확인 · 그 밖: 신호 0)"""
    try:
        pid = int(pid)
    except Exception:
        return True
    if pid <= 0:
        return True
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000 | 0x1000, False, pid)      # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 0x102          # WAIT_TIMEOUT = 아직 안 끝남
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

def dur(sec):
    """초 → '1시간 40분' / '40분'"""
    try:
        m = max(0, int(sec)) // 60
    except Exception:
        return ""
    h, m = divmod(m, 60)
    d, h = divmod(h, 24)
    return ((f"{d}일 " if d else "") + (f"{h}시간 " if h else "") + (f"{m}분" if m or not (d or h) else "")).strip()


# 남은 장수: API 는 %만 줌. NovelAI 화면의 '12% remaining (~208 images)'·'14.3% (~247 images)' 로 맞춘 비율
# (보통 해상도·28스텝 V5 기준 1% ≈ 17.34장)
NAI_IMG_PER_PCT = 17.34


def nai_parse(j):
    """구독 상태 JSON → {pct, anlas, next} / 로그인 필요면 None"""
    if not isinstance(j, dict) or j.get("statusCode"):
        return None
    u = j.get("usage") or {}
    t = j.get("trainingStepsLeft") or {}
    anlas = int(t.get("fixedTrainingStepsLeft") or 0) + int(t.get("purchasedTrainingSteps") or 0)
    pct = max(0, min(100, int(u.get("percent") or 0)))
    nxt = "가득 찼어요" if pct >= 100 else ("다음 1% 충전까지 " + dur(u.get("timeUntilNextPercent"))
                                       if u.get("timeUntilNextPercent") is not None else "")
    if u.get("isNegative"):
        nxt = "한도를 넘겨서 지금은 Anlas가 들어가요"
    extra = max(0, int(u.get("purchasedPercent") or 0))     # 추가 구매(Extra Usage)한 양
    return {"pct": pct, "imgs": int(pct * NAI_IMG_PER_PCT), "extra": extra, "extra_imgs": int(extra * NAI_IMG_PER_PCT),
            "anlas": anlas, "next": nxt, "opus": j.get("tier") == 3}


HOME = re.compile(r"^https://claude\.ai/(new|recents|chats?|projects?|$)", re.I)
# claude.ai 페이지 안에서만: 지금 로그인된 계정의 이메일·이름을 물어봐서 window.__who 에 남김 (계정 구분 표시용)
WHO_JS = r"""(function(){window.__who=null;fetch('/api/account',{credentials:'include'}).then(function(r){return r.ok?r.json():null})
.then(function(j){j=j||{};var a=j.account||j;window.__who={e:a.email_address||a.email||'',n:a.full_name||a.display_name||a.name||''}})
.catch(function(){window.__who={e:'',n:''}});return 1})()"""


def nai_tok_path(aid=MAIN):
    return NAI_TOKEN if aid == MAIN else os.path.join(NAI_TOK_DIR, re.sub(r"[^A-Za-z0-9_-]", "", aid) + ".txt")


def nai_token(aid=MAIN):
    try:
        with open(nai_tok_path(aid), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def set_nai_token(aid, tok):
    p = nai_tok_path(aid)
    try:
        if tok:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(tok)
        elif os.path.exists(p):
            os.remove(p)
    except Exception:
        pass


def nai_fetch(token):
    """영구 API 토큰으로 구독 상태를 직접 물어봄 → (결과 dict 또는 None, 상태 글자)"""
    import urllib.request, urllib.error
    last = "NovelAI에 연결을 못 했어요"
    for url in NAI_API:
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "Accept": "application/json",
                                                   "User-Agent": "Mozilla/5.0 (DesktopPet usage widget)"})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                n = nai_parse(json.loads(r.read().decode("utf-8")))
                if n:
                    return n, ""
                last = "NovelAI 응답을 못 읽었어요"
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                return None, "토큰이 맞지 않아요 — 다시 붙여 넣어 주세요"
            last = "NovelAI 응답 오류 (%s)" % e.code
        except Exception:
            pass
    return None, last


# ── Cloudflare 무료 한도 사용량 (GraphQL 분석 API, 'Account Analytics 읽기' 토큰) ──
CF_DAY = "하루 한도 · 매일 오전 9시 초기화"
CF_MON = "한 달 한도 · 매달 1일 오전 9시 초기화"


def cf_tok_path(aid):
    return os.path.join(CF_TOK_DIR, re.sub(r"[^A-Za-z0-9_-]", "", aid) + ".txt")


def cf_token(aid):
    try:
        with open(cf_tok_path(aid), encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def set_cf_token(aid, tok):
    p = cf_tok_path(aid)
    try:
        if tok:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(tok)
        elif os.path.exists(p):
            os.remove(p)
    except Exception:
        pass


def load_cf_accounts():
    a = load_json(CF_ACCTS)
    lst = a.get("list") if isinstance(a, dict) else None
    out, seen = [], set()
    for i, x in enumerate(lst if isinstance(lst, list) else []):
        if not isinstance(x, dict) or not x.get("id") or x["id"] in seen:
            continue
        seen.add(x["id"])
        out.append({"id": str(x["id"]), "name": str(x.get("name") or "")[:16], "acct": str(x.get("acct") or "")[:64],
                    "color": x.get("color") if x.get("color") in COLORS else COLORS[(i + 3) % len(COLORS)],
                    "plan": x.get("plan") if x.get("plan") in ("auto", "paid", "free") else "auto",
                    "bill_day": int(x["bill_day"]) if str(x.get("bill_day") or "").isdigit() and 1 <= int(x["bill_day"]) <= 31 else 0})
    return out


class CFAuth(Exception):
    pass


CF_ERR = {"msg": ""}                 # 마지막으로 받은 클라우드플레어 오류 (화면에 짧게 보여 줌)


def cf_req(token, path, body=None):
    import urllib.request, urllib.error
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(CF_API + path, data=data, headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (DesktopPet usage widget)"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode("utf-8", "ignore")
            msg = "; ".join(x.get("message", "") for x in (json.loads(body).get("errors") or []))
        except Exception:
            msg = ""
        CF_ERR["msg"] = "HTTP %s %s" % (e.code, msg[:120])
        if e.code in (401, 403):
            raise CFAuth()
        raise


def cf_account_id(token):
    """계정 ID 를 안 넣었으면 토큰으로 볼 수 있는 첫 계정"""
    try:
        j = cf_req(token, "/accounts?per_page=5")
        for a in j.get("result") or []:
            if a.get("id"):
                return a["id"]
    except Exception:
        pass
    return ""


def cf_q(token, acct, ds, fields, start, end, extra=""):
    """한 데이터셋 묻기 — 필터 이름이 데이터셋마다 달라서(datetime/date) 차례로 시도. 못 읽으면 None"""
    tries = [("datetime_geq", "datetime_leq", start.strftime("%Y-%m-%dT%H:%M:%SZ"), end.strftime("%Y-%m-%dT%H:%M:%SZ")),
             ("date_geq", "date_leq", start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))]
    for a, b, s, e in tries:
        q = ('query{viewer{accounts(filter:{accountTag:"%s"}){%s(limit:10000,filter:{%s:"%s",%s:"%s"}%s){%s}}}}'
             % (acct, ds, a, s, b, e, extra, fields))
        try:
            j = cf_req(token, "/graphql", {"query": q})
        except CFAuth:
            raise
        except Exception:
            return None
        if j.get("errors"):
            CF_ERR["msg"] = "; ".join(str(x.get("message", "")) for x in j["errors"])[:160]
            msg = json.dumps(j["errors"])[:300].lower()
            if "authz" in msg or "not authorized" in msg or "permission" in msg:
                if ds in ("workersInvocationsAdaptive",):
                    raise CFAuth()
                return None
            continue
        try:
            return j["data"]["viewer"]["accounts"][0][ds] or []
        except Exception:
            return []
    return None


def cf_num(v, unit=""):
    v = float(v or 0)
    if unit == "B":
        for u, k in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
            if v >= k:
                return ("%.1f" % (v / k)).rstrip("0").rstrip(".") + u
        return "%dB" % v
    if v >= 1e8:
        return ("%.1f" % (v / 1e8)).rstrip("0").rstrip(".") + "억"
    if v >= 1e4:
        return ("%.1f" % (v / 1e4)).rstrip("0").rstrip(".") + "만"
    return "{:,}".format(int(v))


# 넘은 양 요금 (USD, Cloudflare 문서 2026-12 기준): 라벨 → (단위당 가격, 단위, 무료 계획에서도 청구?, 저장 용량?)
CF_PRICE = {
    "Workers 요청": (0.30, 1e6, False, False), "KV 읽기": (0.50, 1e6, False, False), "KV 쓰기": (5.0, 1e6, False, False),
    "KV 지우기": (5.0, 1e6, False, False), "KV 목록": (5.0, 1e6, False, False),
    "D1 읽은 줄": (0.001, 1e6, False, False), "D1 쓴 줄": (1.0, 1e6, False, False), "D1 저장 용량": (0.75, 1e9, False, True),
    "DO 요청": (0.15, 1e6, False, False),
    "R2 저장 용량": (None, 1e9, True, True), "R2 쓰기": (4.50, 1e6, True, False), "R2 읽기": (0.36, 1e6, True, False),
}
CF_BASE = 5.0                                     # Workers Paid 한 달 기본


def cf_r2_price(now=None):
    """R2 저장 1GB·월: 2027-01-01 전에 시작한 구독은 2027-03-15 까지 $0.015, 그 뒤 $0.0185"""
    now = now or datetime.datetime.utcnow()
    return 0.015 if now < datetime.datetime(2027, 3, 15) else 0.0185


def cf_row(label, used, limit, reset, unit="", always=False):
    if not used and not always:
        return None
    pct = int(round(100.0 * float(used or 0) / limit)) if limit else 0
    return {"label": label, "pct": pct, "reset_kind": "day" if reset == CF_DAY else "paid" if reset == CF_PAID_RESET else "", "val": "%s/%s" % (cf_num(used, unit), cf_num(limit, unit)), "reset": reset,
            "used": float(used or 0), "limit": float(limit or 0)}


def cf_period(since, bill_day, now=None):
    """이번 결제 주기 (시작, 다음 결제일) — Cloudflare 가 알려 준 시작일, 아니면 카드에 적은 결제일(한국 시간 기준). 둘 다 없으면 (None, None)"""
    now = now or datetime.datetime.utcnow()
    def add_month(d):
        y, m = (d.year + (d.month == 12), d.month % 12 + 1)
        last = (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).day
        return d.replace(year=y, month=m, day=min(d.day, last))
    if since:
        start = since
    elif bill_day:
        kst = now + datetime.timedelta(hours=9)
        def on(y, m):
            last = (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).day
            return datetime.datetime(y, m, min(bill_day, last)) - datetime.timedelta(hours=9)
        start = on(kst.year, kst.month)
        if start > now:
            py, pm = (kst.year - (kst.month == 1), (kst.month - 2) % 12 + 1)
            start = on(py, pm)
    else:
        return None, None
    nxt = add_month(start)
    while nxt <= now:                               # 주기가 지났는데 아직 새 시작일을 못 받은 경우
        start, nxt = nxt, add_month(nxt)
    return start, nxt


def cf_estimate(rows, paid, start, nxt, now=None):
    """줄마다 넘은 양 요금(지금 속도로 결제일까지 늘려 잡음)을 넣고 (합계, 넘은 양 요금) 돌려줌. 저장 용량은 지금 크기가 한 달 내내 간다고 봄"""
    now = now or datetime.datetime.utcnow()
    scale = 1.0
    if start and nxt and now > start:
        scale = max(1.0, (nxt - start).total_seconds() / max(3600.0, (now - start).total_seconds()))
    over = 0.0
    for r in rows:
        pr = CF_PRICE.get(r.get("label"))
        if not pr or not (paid or pr[2]):
            continue
        price, per, _, storage = pr
        if price is None:
            price = cf_r2_price(now)
        used = r.get("used", 0.0) * (1.0 if storage or r.get("reset_kind") == "day" else scale)
        c = max(0.0, used - r.get("limit", 0.0)) / per * price
        if c > 0:
            r["cost"] = round(c, 2)
        over += c
    return round((CF_BASE if paid else 0.0) + over, 2), round(over, 2)


CF_PAID_RESET = "한 달 포함량 · 넘으면 그만큼 요금"


def cf_plan(token, acct):
    """Workers Paid 구독인지 → (True/False/None 모름, 이번 결제 주기 시작 datetime 또는 None).
    구독 목록은 토큰에 '결제(Billing) 읽기' 권한이 있어야 보임 — 없으면 None (그땐 카드의 '무료/유료' 버튼으로 정함)"""
    try:
        j = cf_req(token, "/accounts/%s/subscriptions" % acct)
    except Exception:
        return None, None
    if not j.get("success", True):
        return None, None
    for x in j.get("result") or []:
        rp = x.get("rate_plan") or {}
        name = ("%s %s" % (rp.get("id") or "", rp.get("public_name") or "")).lower()
        if "workers" in name and ("paid" in name or "bundled" in name or "unbound" in name or "standard" in name):
            st = None
            try:
                st = datetime.datetime.strptime(str(x.get("current_period_start") or "")[:19], "%Y-%m-%dT%H:%M:%S")
            except Exception:
                pass
            return True, st
    return False, None


def cf_fetch(acct, token, paid=False, since=None):
    """→ (rows, 상태 글자, 계정ID). 한도 대비 사용량.
    무료: 하루 한도(오늘)·한 달 한도(이번 달)·저장 용량 / 유료(Workers Paid): 한 달 포함량 (결제 주기 시작일부터, 모르면 1일부터)"""
    CF_ERR["msg"] = ""
    now = datetime.datetime.utcnow().replace(microsecond=0)
    day = now.replace(hour=0, minute=0, second=0)
    mon = day.replace(day=1)
    if paid:
        if since and since <= now:
            mon = since
        day = mon                                   # 유료는 하루 한도 없이 한 달 포함량
    W = (lambda free, pay: pay if paid else free)
    RD = CF_PAID_RESET if paid else CF_DAY
    try:
        if not acct:
            acct = cf_account_id(token)
            if not acct:
                return [], "계정 ID를 넣어 주세요 — 대시보드 주소 dash.cloudflare.com/ 뒤의 32글자", ""
        sm = lambda rs, k: sum(float((r.get("sum") or {}).get(k) or 0) for r in (rs or []))
        rows = []
        w = cf_q(token, acct, "workersInvocationsAdaptive", "sum{requests}", day, now)
        p = cf_q(token, acct, "pagesFunctionsInvocationsAdaptiveGroups", "sum{requests}", day, now)
        if w is None and p is None:
            return [], "분석 정보를 못 읽었어요 — 토큰 권한(계정 분석 읽기)을 확인해 주세요", acct
        rows.append(cf_row("Workers 요청", sm(w, "requests") + sm(p, "requests"), W(100000, 10e6), RD, always=True))
        kv = cf_q(token, acct, "kvOperationsAdaptiveGroups", "sum{requests}dimensions{actionType}", day, now)
        if kv:
            by = {}
            for r in kv:
                t = ((r.get("dimensions") or {}).get("actionType") or "").lower()
                by[t] = by.get(t, 0) + float((r.get("sum") or {}).get("requests") or 0)
            rows.append(cf_row("KV 읽기", by.get("read", 0), W(100000, 10e6), RD))
            rows.append(cf_row("KV 쓰기", by.get("write", 0), W(1000, 1e6), RD))
            rows.append(cf_row("KV 지우기", by.get("delete", 0), W(1000, 1e6), RD))
            rows.append(cf_row("KV 목록", by.get("list", 0), W(1000, 1e6), RD))
        d1 = cf_q(token, acct, "d1AnalyticsAdaptiveGroups", "sum{rowsRead rowsWritten}", day, now)
        if d1:
            rows.append(cf_row("D1 읽은 줄", sm(d1, "rowsRead"), W(5e6, 25e9), RD))
            rows.append(cf_row("D1 쓴 줄", sm(d1, "rowsWritten"), W(100000, 50e6), RD))
        d1s = cf_q(token, acct, "d1StorageAdaptiveGroups", "max{databaseSizeBytes}dimensions{databaseId}", now - datetime.timedelta(days=2), now)
        if d1s:
            by = {}
            for r in d1s:
                k = (r.get("dimensions") or {}).get("databaseId")
                by[k] = max(by.get(k, 0), float((r.get("max") or {}).get("databaseSizeBytes") or 0))
            rows.append(cf_row("D1 저장 용량", sum(by.values()), 5e9, "저장 포함량 · 넘으면 그만큼 요금" if paid else "저장 한도", "B"))
        do = cf_q(token, acct, "durableObjectsInvocationsAdaptiveGroups", "sum{requests}", day, now)
        rows.append(cf_row("DO 요청", sm(do, "requests"), W(100000, 1e6), RD))
        r2s = cf_q(token, acct, "r2StorageAdaptiveGroups", "max{payloadSize metadataSize}dimensions{bucketName}",
                   now - datetime.timedelta(days=2), now)
        if r2s is not None:
            by = {}
            for r in r2s:
                k = (r.get("dimensions") or {}).get("bucketName")
                m = r.get("max") or {}
                by[k] = max(by.get(k, 0), float(m.get("payloadSize") or 0) + float(m.get("metadataSize") or 0))
            rows.append(cf_row("R2 저장 용량", sum(by.values()), 10e9, "저장 한도 · 넘으면 그만큼 요금", "B", always=bool(r2s)))
        r2o = cf_q(token, acct, "r2OperationsAdaptiveGroups", "sum{requests}dimensions{actionType}", mon, now)
        if r2o:
            a = b = 0.0
            for r in r2o:
                t = (r.get("dimensions") or {}).get("actionType") or ""
                n = float((r.get("sum") or {}).get("requests") or 0)
                if t.startswith(("Delete", "Abort")):
                    continue
                if t.startswith(("Get", "Head")) or t == "UsageSummary":
                    b += n
                else:
                    a += n
            rows.append(cf_row("R2 쓰기", a, 1e6, CF_MON))
            rows.append(cf_row("R2 읽기", b, 1e7, CF_MON))
        return [r for r in rows if r], "", acct
    except CFAuth:
        e = CF_ERR["msg"].lower()
        if "account" in e and ("authoriz" in e or "access" in e or "not found" in e):
            return [], "이 토큰으로 이 계정을 못 봐요 — 계정 ID가 맞는지, 토큰에 그 계정이 들어 있는지 확인해 주세요 (%s)" % CF_ERR["msg"][:80], acct
        return [], "토큰이 맞지 않아요 — '계정 분석 읽기' 권한 토큰을 다시 넣어 주세요 (%s)" % CF_ERR["msg"][:80], acct
    except Exception:
        return [], "Cloudflare에 연결을 못 했어요", acct


def parse(text):
    """사용량 화면 글자 → [{label, pct, reset}]
    화면 순서: 이름 줄 → (초기화 시각 줄) → (현재: 5시간 중 24분 같은 안내 줄) → 'NN%' 줄.
    '이번 주'/'주간 한도' 제목 아래 줄은 '주간 · ' 를 붙이고, 제목 바로 아래 숫자는 이름이 '주간'"""
    lines = [l.strip() for l in str(text or "").splitlines() if l.strip()]
    rows, sec, unknown = [], "", False
    for i, l in enumerate(lines):
        if WEEK.match(l):
            sec = "주간"
            continue
        m = PCT.match(l)
        if not m:
            continue
        j, reset, label, spare = i - 1, "", "?", ""
        for _ in range(5):                     # 위로 올라가며 초기화 줄·이름 줄 찾기. 아이콘(글자 없는 줄)·숫자 섞인 안내 줄은 건너뜀
            if j < 0 or PCT.match(lines[j]):
                break
            t = lines[j]
            if WEEK.match(t):
                label = "주간"
                break
            if not reset and RESET.search(t):
                reset = t
            elif WORD.search(t) and not DIGIT.search(t):
                label = t
                break
            elif WORD.search(t) and not RESET.search(t) and not GUIDE.search(t) and not spare:
                spare = t                      # 숫자 섞인 이름(예: 모델 이름·버전) — 맞는 이름이 없을 때만 씀
            j -= 1
        if label == "?" and spare:
            label = spare
        if label == "?":
            unknown = True
        if sec and label != "주간" and not label.startswith(("현재", "Current")):
            label = sec + " · " + label
        rows.append({"label": label[:28], "pct": max(0, min(100, int(m.group(1)))), "reset": reset[:40]})
    if unknown:                                 # 이름을 못 찾은 칸이 있으면 화면 글자를 남겨 둠 (화면이 또 바뀌면 이걸 보고 고침)
        try:
            os.makedirs(DATA, exist_ok=True)
            with open(os.path.join(DATA, "last_usage_unknown.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        except Exception:
            pass
    return rows


def save_json(path, d):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        pass


def load_json(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return {}


def load_accounts(path=ACCTS):
    """계정 목록 (Claude·NovelAI 같은 모양). 처음엔 예전 로그인을 쓰는 'main' 하나"""
    a = load_json(path)
    lst = a.get("list") if isinstance(a, dict) else None
    if not isinstance(lst, list):
        lst = [{"id": MAIN, "name": "", "color": COLORS[0]}]
    out, seen = [], set()
    for i, x in enumerate(lst):
        if not isinstance(x, dict) or not x.get("id") or x["id"] in seen:
            continue
        seen.add(x["id"])
        out.append({"id": str(x["id"]), "name": str(x.get("name") or "")[:16],
                    "color": x.get("color") if x.get("color") in COLORS else COLORS[i % len(COLORS)]})
    return out


def save_accounts(lst, path=ACCTS):
    save_json(path, {"list": lst})


def acc_dir(aid):
    return os.path.join(ACC_DIR, re.sub(r"[^A-Za-z0-9_-]", "", aid))


class ClaudeSession:
    """claude.ai 사용량 화면을 여는 숨은 브라우저 창 하나 = Claude 계정 하나.
    report(rows=None, status=None, need_login=None, who=None) 로 읽은 결과를 알려 줌"""

    def __init__(self, wv, title, report):
        self.wv = wv
        self.title = title
        self.report = report
        self.cw = None
        self.shown = False
        self.alive = True
        self.who = None                 # {"e": 이메일, "n": 이름}
        self.who_tried = False

    def make(self):
        self.cw = self.wv.create_window(self.title, USAGE_URL, width=980, height=780, hidden=True)
        self.shown = False
        self.cw.events.closed += self._closed

    def _closed(self):
        self.cw = None
        self.shown = False
        self.report()

    def show(self, on):
        if self.cw is None:
            self.make()
        try:
            if on and (self.cw.get_current_url() or "about:blank").startswith("about:"):   # 빈 페이지로 바꿔 둔 상태면 다시 열고 보여 줌
                self.cw.load_url(USAGE_URL)
            (self.cw.show if on else self.cw.hide)()
            self.shown = on
        except Exception:
            pass
        self.report()

    def page(self):
        try:
            url = self.cw.get_current_url() or ""
            txt = self.cw.evaluate_js("document.body ? document.body.innerText : ''") or ""
            return url, txt
        except Exception:
            return "", ""

    def ask_who(self):
        """로그인된 계정 이메일 (구분 표시용). 못 읽어도 괜찮음"""
        try:
            self.cw.evaluate_js(WHO_JS)
            for _ in range(8):
                time.sleep(0.8)
                r = json.loads(self.cw.evaluate_js("JSON.stringify(window.__who||null)") or "null")
                if r is not None:
                    if r.get("e") or r.get("n"):
                        self.who = {"e": str(r.get("e") or "")[:60], "n": str(r.get("n") or "")[:30]}
                    return
        except Exception:
            pass

    def got(self, rows):
        if self.who is None and not self.who_tried:
            self.who_tried = True
            self.ask_who()
        self.report(rows, "", False, self.who)
        if self.shown:
            self.show(False)

    def read_once(self):
        """사용량 페이지를 열어 읽고, 다 읽으면 빈 페이지로 바꿔 둠 — claude.ai 화면을 숨겨서 계속 띄워 두면 수백 MB 를 잡아먹음"""
        try:
            self._read_once()
        finally:
            self.idle_blank()

    def idle_blank(self):
        if self.cw is not None and not self.shown and self.alive:
            try:
                self.cw.load_url("about:blank")
            except Exception:
                pass

    def _read_once(self):
        if self.cw is None:
            self.make()
            time.sleep(2)
        try:
            self.cw.load_url(USAGE_URL)
        except Exception:
            pass
        for _ in range(24):                       # 최대 약 36초 기다리며 글자가 그려지길 기다림
            time.sleep(1.5)
            if not self.alive:
                return
            url, txt = self.page()
            rows = parse(txt)
            if rows:
                self.got(rows)
                return
            if "/login" in url or "/logout" in url:
                self.who, self.who_tried = None, False
                self.report(None, "로그인이 필요해요 — '로그인' 버튼", True)
                return
        try:                                      # 원인 확인용: 마지막으로 본 화면 글자를 남겨 둠 (이 PC 에만)
            with open(os.path.join(DATA, "last_usage_page.txt"), "w", encoding="utf-8") as f:
                f.write(url + "\n\n" + txt)
        except Exception:
            pass
        self.report(None, "숫자를 못 읽었어요 (화면이 바뀌었을 수 있어요)")

    def watch_login(self):
        """로그인 창이 열려 있는 동안: 로그인이 끝나 claude.ai 첫 화면으로 가면 사용량 화면으로 데려감"""
        url, txt = self.page()
        rows = parse(txt)
        if rows:
            self.who, self.who_tried = None, False       # 방금 (다른 계정으로) 로그인했을 수 있음
            self.got(rows)
            return True
        if HOME.match(url):
            try:
                self.cw.load_url(USAGE_URL)
            except Exception:
                pass
        return False

    def logout(self):
        """이 창의 Claude 로그인 지우기 (main 계정 삭제용 — main 저장소는 NovelAI 로그인과 같이 쓰니 폴더째 못 지움)"""
        try:
            if self.cw is None:
                self.make()
                time.sleep(2)
            try:
                self.cw.clear_cookies()
            except Exception:
                pass
            self.cw.load_url("https://claude.ai/logout")
            time.sleep(4)
        except Exception:
            pass


UI_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
:root{--bg:rgba(255,247,250,.97);--fg:#4a3a44;--sub:#9a8592;--bar:#eadde4;--ok:#5b8def;--warn:#f0a030;--hot:#e5484d;--pk:#c23f72;--ln:#f3c6d8}
*{box-sizing:border-box}[hidden]{display:none!important}html,body{margin:0;overflow:hidden;background:#FFF7FA;font:13px 'Malgun Gothic',sans-serif;color:var(--fg)}
#w{max-height:100vh;overflow-y:auto;overflow-x:hidden}#w::-webkit-scrollbar{width:7px}#w::-webkit-scrollbar-thumb{background:#e3b9cb;border-radius:4px}
#p{zoom:var(--z,1);margin:0;background:var(--bg);border:1px solid var(--ln);border-radius:12px;padding:8px 12px 8px;display:flex;flex-direction:column;gap:8px}
#h{display:flex;align-items:center;gap:5px;color:var(--sub);font-size:11px}
#h span{flex:1}
body.man #p{min-height:calc(100vh / var(--z,1))}body:not(.line):not(.card) #h{position:sticky;top:0;z-index:5;background:#fff7fa;margin:-8px -12px -4px;padding:8px 12px 4px;border-radius:12px 12px 0 0}
.gp{position:fixed;z-index:20}body.line .gp{display:none}.gp[data-g=l],.gp[data-g=r]{top:12px;bottom:12px;width:6px;cursor:ew-resize}.gp[data-g=t],.gp[data-g=b]{left:12px;right:12px;height:6px;cursor:ns-resize}
.gp[data-g=l]{left:0}.gp[data-g=r]{right:0}.gp[data-g=t]{top:0}.gp[data-g=b]{bottom:0}.gp[data-g=tl],.gp[data-g=br]{width:14px;height:14px;cursor:nwse-resize}.gp[data-g=tr],.gp[data-g=bl]{width:14px;height:14px;cursor:nesw-resize}
.gp[data-g=tl]{left:0;top:0}.gp[data-g=tr]{right:0;top:0;width:8px;height:8px}.gp[data-g=bl]{left:0;bottom:0}.gp[data-g=br]{right:0;bottom:0;width:18px;height:18px}
.gp[data-g=br]::after{content:"";position:absolute;right:4px;bottom:4px;width:9px;height:9px;border-right:2px solid #d48fae;border-bottom:2px solid #d48fae;border-radius:0 0 4px 0}.gp[data-g=br]:hover::after{border-color:#a83b65}
#set .tz{display:flex;align-items:center;gap:5px;margin-top:6px}#set .tz span{flex:1}
button{white-space:nowrap;flex:none;border:0;background:#fbe3ee;color:#a83b65;border-radius:7px;padding:2px 7px;font:12px 'Malgun Gothic',sans-serif;cursor:pointer}
button:hover{background:#f7cfe0}
button.no{background:#f1ecef;color:#7a6872}button.no:hover{background:#e7dfe4}
button.del{background:#fde2e3;color:#c0353b}button.del:hover{background:#fbcfd1}
button.ic{padding:2px 5px;background:transparent;color:var(--sub)}button.ic:hover{background:#f6e6ee;color:#a83b65}
.sec{display:flex;flex-direction:column;gap:7px}
.col{display:flex;flex-direction:column;gap:7px}
.sec+.sec{border-top:1px dashed var(--ln);padding-top:8px}
.st{display:flex;align-items:center;gap:6px;font-weight:700;color:var(--pk);font-size:13px}.st span{flex:1}
.r{display:flex;flex-direction:column;gap:2px}
.t{display:flex;justify-content:space-between;gap:8px}.t b{font-weight:600}
.k{height:7px;border-radius:4px;background:var(--bar);overflow:hidden}.k i{display:block;height:100%;border-radius:4px;background:var(--ok)}
.s{color:var(--sub);font-size:11px}
#set{display:flex;flex-direction:column;gap:4px;background:#fff;border:1px solid var(--ln);border-radius:8px;padding:6px 8px}
#set label{display:flex;align-items:center;gap:6px;cursor:pointer}
#set input{accent-color:var(--pk);margin:0}
#f{color:var(--sub);font-size:11px}
input.tx{flex:1;min-width:0;border:1px solid var(--ln);border-radius:6px;padding:2px 5px;font:12px 'Malgun Gothic',sans-serif}
.acc{position:relative;background:#fff;border:1px solid #f1e3ea;border-left:5px solid var(--c);border-radius:9px;padding:6px 8px 7px;display:flex;flex-direction:column;gap:5px}
.acc .k i{background:var(--c)}
.ah{display:flex;align-items:center;gap:5px}
.tag{display:inline-flex;align-items:center;gap:5px;min-width:0;flex:1;font-weight:700;font-size:13px;color:var(--c)}
.tag u{text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dot{flex:none;width:14px;height:14px;border-radius:50%;background:var(--c);border:2px solid #fff;box-shadow:0 0 0 1px var(--c);cursor:pointer;padding:0}
.no2{flex:none;font-size:10px;font-weight:700;color:#fff;background:var(--c);border-radius:5px;padding:0 4px}
.em{color:var(--sub);font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:-3px}
.warn{color:#c0353b;font-size:11px}
.ask{display:flex;flex-direction:column;gap:4px;background:#fff4f5;border:1px solid #f6c9cc;border-radius:7px;padding:5px 7px}
.ask .t{justify-content:flex-end;gap:4px}
.row{display:flex;gap:4px;align-items:center}
.tt{cursor:pointer;user-select:none;display:flex;align-items:center;gap:4px;min-width:0}.tt:hover{color:#a83b65}
.tt i{font-style:normal;font-size:10px;width:10px;color:var(--sub)}.tt em{font-style:normal;font-weight:400;font-size:11px;color:var(--sub);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.old{opacity:.5}.wn{color:#b3261e;font-weight:600}
body.line #w{overflow:hidden}body.line #p{padding:6px 11px;gap:0;cursor:pointer}body.line #h,body.card #h,body.line #set,body.card #set,body.line #f,body.card #f{display:none!important}
#mini{display:flex;flex-direction:column;gap:8px}#mini .ln{width:max-content;max-width:374px;display:flex;align-items:center;gap:7px;white-space:nowrap;font-weight:600;pointer-events:none}#mini .ln i{width:8px;height:8px;border-radius:50%;flex:none}#mini .ln span{color:var(--sub);font-weight:400;overflow:hidden;text-overflow:ellipsis}
#mini .mh{display:flex;align-items:center;gap:4px;color:var(--sub);font-size:11px}#mini .mh span{flex:1}#mini .r{cursor:pointer}#mini svg{display:block;width:100%;margin-top:4px}
.sec.cl>:not(.st){display:none!important}.sec.cl .st button{display:none}
.tip{font-size:11px;line-height:1.45;color:#6b5560;background:#fff8e6;border:1px solid #f3dfa8;border-radius:7px;padding:4px 6px}.tip b{color:#9a6a00}
</style></head><body><i class="gp" data-g="l"></i><i class="gp" data-g="r"></i><i class="gp" data-g="t"></i><i class="gp" data-g="b"></i><i class="gp" data-g="tl"></i><i class="gp" data-g="tr"></i><i class="gp" data-g="bl"></i><i class="gp" data-g="br"></i><div id="w"><div id="p" class="drg">
<div id="mini" hidden></div>
<div id="h"><span class="drg">사용량</span><button onclick="pywebview.api.refresh()" title="지금 새로 읽기">↻</button><button id="gb" onclick="togSet()" title="보일 것 고르기">⚙</button><button onclick="pywebview.api.set_size('card')" title="작게 접기">–</button><button onclick="pywebview.api.close()" title="닫기">×</button></div>
<div id="set" hidden><div class="s">보일 것 고르기</div>
<label><input type="checkbox" id="oc" onchange="setShow('claude',this.checked)">Claude 사용량</label>
<label><input type="checkbox" id="on" onchange="setShow('nai',this.checked)">NovelAI 사용량</label>
<label><input type="checkbox" id="og" onchange="setShow('gpt',this.checked)">ChatGPT 사용량 <span class="s">(크롬 필요)</span></label>
<label><input type="checkbox" id="om" onchange="setShow('gem',this.checked)">Gemini 사용량 <span class="s">(크롬 필요)</span></label>
<label><input type="checkbox" id="of" onchange="setShow('cf',this.checked)">Cloudflare 무료 한도</label>
<div class="s" style="margin-top:6px">창 진하기 <b id="opv">100%</b></div>
<input type="range" id="op" min="30" max="100" step="5" value="100" style="width:100%" oninput="opSet(this.value,false)" onchange="opSet(this.value,true)">
<label><input type="checkbox" id="oh" checked onchange="opSet(document.getElementById('op').value,true)">마우스를 올리면 잠깐 진하게</label>
<div class="s tz"><span>글자 크기 <b id="zv">100%</b></span><button onclick="zm(-1)" title="작게 (Ctrl+휠)">가−</button><button onclick="zm(1)" title="크게 (Ctrl+휠)">가＋</button></div>
<div class="s tz"><span>창 크기는 가장자리를 끌어서 바꿔요</span><button onclick="pywebview.api.auto_size()" title="내용에 맞춰 저절로">저절로</button></div></div>
<div class="sec" id="sc"><div class="st"><span class="tt" onclick="tog('sc')" title="눌러서 접기/펴기"><i id="ar_sc">▾</i>Claude 사용량<em id="sm_sc"></em></span><button id="ab" onclick="addOpen()" title="Claude 계정 하나 더">＋ 계정</button></div>
<div id="add" class="row" hidden><input class="tx" id="an" maxlength="16" placeholder="이 계정 이름 (예: 회사·개인)"><button onclick="addGo()">더하기</button><button class="no" onclick="addOpen(false)">취소</button></div>
<div id="accs" class="col"><div class="s">불러오는 중…</div></div></div>
<div class="sec" id="sn"><div class="st"><span class="tt" onclick="tog('sn')" title="눌러서 접기/펴기"><i id="ar_sn">▾</i>NovelAI 사용량<em id="sm_sn"></em></span><button onclick="naddOpen()" title="NovelAI 계정 하나 더 (API 토큰으로)">＋ 계정</button></div>
<div id="nadd" class="col" hidden><div class="row"><input class="tx" id="nan" maxlength="16" placeholder="이 계정 이름 (예: 회사·개인)"></div>
<div class="row"><input class="tx" id="nat" type="password" placeholder="pst-… 영구 API 토큰"><button onclick="naddGo()">더하기</button><button class="no" onclick="naddOpen(false)">취소</button></div>
<div class="s">토큰: NovelAI → 설정(⚙) → Account → Get Persistent API Token</div></div>
<div id="nai" class="col"></div></div>
<div class="sec" id="sf"><div class="st"><span class="tt" onclick="tog('sf')" title="눌러서 접기/펴기"><i id="ar_sf">▾</i>Cloudflare 한도<em id="sm_sf"></em></span><button onclick="caddOpen()" title="Cloudflare 계정 더하기 (분석 읽기 토큰으로)">＋ 계정</button></div>
<div id="cadd" class="col" hidden><div class="row"><input class="tx" id="can" maxlength="16" placeholder="이 계정 이름 (예: 챗봇·펫)"></div>
<div class="row"><input class="tx" id="caa" placeholder="계정 ID (비워 두면 토큰으로 찾아요)"></div>
<div class="row"><input class="tx" id="cat" type="password" placeholder="API 토큰"><button onclick="caddGo()">더하기</button><button class="no" onclick="caddOpen(false)">취소</button></div>
<div class="s">토큰: Cloudflare → 내 프로필 → API 토큰 → 토큰 만들기 → 사용자 지정 토큰 → 권한 <b>계정 · 계정 분석 · 읽기</b></div></div>
<div id="cf" class="col"></div></div>
<div class="sec" id="sx"><div class="st"><span class="tt" onclick="tog('sx')" title="눌러서 접기/펴기"><i id="ar_sx">▾</i>ChatGPT · Gemini<em id="sm_sx"></em></span></div><div id="ai" class="col"></div></div>
<div id="f"></div></div></div>
<script>
var D={},SH={claude:true,nai:true,gpt:false,gem:false,cf:true},UI={del:null,ren:null,ndel:null,nren:null,cdel:null,cren:null,cday:null};
function esc(s){return String(s||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function bar(label,val,pct,c,sub){return '<div class="r"><div class="t"><b>'+esc(label)+'</b><span>'+val+'</span></div><div class="k"><i style="width:'+pct+'%'+(c?';background:'+c:'')+'"></i></div>'+(sub?'<div class="s">'+esc(sub)+'</div>':'')+'</div>'}
function fit(){clearTimeout(fit.t);fit.t=setTimeout(function(){try{var ln=SZ==='line';pywebview.api.fit(document.getElementById('w').scrollHeight,ln?Math.ceil(document.getElementById('mini').firstChild.getBoundingClientRect().width+26*ZM):270)}catch(e){}},30)}
var ZM=1,ZS=[90,100,115,130,150,175,200];
function zset(z){ZM=(z||100)/100;document.documentElement.style.setProperty('--z',ZM);document.getElementById('zv').textContent=Math.round(ZM*100)+'%'}
function zm(d){var z=Math.round(ZM*100),i=ZS.indexOf(z);if(i<0)i=1;z=ZS[Math.max(0,Math.min(ZS.length-1,i+d))];if(z===Math.round(ZM*100))return;zset(z);D.zoom=z;pywebview.api.set_zoom(z);fit()}
addEventListener('wheel',function(e){if(e.ctrlKey){e.preventDefault();var n=Date.now();if(n-(zm.n||0)>120){zm.n=n;zm(e.deltaY<0?1:-1)}}},{passive:false});
addEventListener('resize',function(){if(!fit.g)fit()});
document.addEventListener('mousedown',function(e){var g=e.target.dataset&&e.target.dataset.g;if(e.button!==0||!g)return;e.preventDefault();e.stopPropagation();fit.g=true;var done=function(){fit.g=false;pywebview.api.sized(innerWidth,innerHeight,g)};try{pywebview.api.grip(g).then(function(ok){if(ok)done();else fit.g=false})}catch(x){fit.g=false}},true);
document.addEventListener('dblclick',function(e){if(e.target.dataset&&e.target.dataset.g)pywebview.api.auto_size()});
var SZ='full',OPEN=null;
function ago(ts){var m=Math.floor((Date.now()/1000-ts)/60);return m<60?m+'분 전':m<1440?Math.floor(m/60)+'시간 전':Math.floor(m/1440)+'일 전'}
function isOld(a){return !!(a.ts&&(a.need_login||Date.now()/1000-a.ts>1800))}
function oldTx(a){var d=Date.now()/1000-a.ts;return d>86400?'하루 넘게 못 읽었어요 · '+ago(a.ts)+' 값':ago(a.ts)+' 값이에요'}
function list(){var o=[],d=D,many=(d.accounts||[]).length>1,mn=(d.nais||[]).length>1;
  if(SH.claude)(d.accounts||[]).forEach(function(a,i){(a.rows||[]).forEach(function(r){o.push({k:'c'+a.id+r.label,n:(many?(a.name||'계정 '+(i+1))+' · ':'Claude ')+r.label,p:r.pct,fc:r.fc,h:r.h,c:a.color,old:isOld(a)?oldTx(a):'',rs:r.reset})})});
  if(SH.nai)(d.nais||[]).forEach(function(a,i){if(a.pct!=null)o.push({k:'n'+a.id,n:mn?(a.name||'NovelAI '+(i+1)):'NovelAI V5',p:100-a.pct,v:a.pct+'% 남음',fc:a.fc,h:a.h,c:a.color,old:isOld(a)?oldTx(a):'',rs:a.next})});
  ['gpt','gem'].forEach(function(k){var a=(d.ai||{})[k]||{};if(SH[k])(a.rows||[]).forEach(function(r){o.push({k:k+r.label,n:AIN[k]+' '+r.label,p:r.pct,fc:r.fc,h:r.h,c:AIC[k],old:isOld(a)?oldTx(a):'',rs:r.reset})})});
  if(SH.cf)(d.cfs||[]).forEach(function(a){var m=null;(a.rows||[]).forEach(function(r){if(!m||r.pct>m.pct)m=r});if(m)o.push({k:'f'+a.id,n:'Cloudflare '+m.label,p:m.pct,c:a.color,rs:m.reset,old:''})});
  return o}
function warn(x){return !x.old&&((x.fc&&x.fc.warn)||x.p>=95)}
function worst(o){return o.slice().sort(function(a,b){var w=(warn(b)?1:0)-(warn(a)?1:0);if(w)return w;if(warn(a)&&a.fc&&b.fc&&a.fc.full&&b.fc.full)return a.fc.full-b.fc.full;return b.p-a.p})[0]}
function graph(x){var h=x.h||[],fc=x.fc||{};if(h.length<2)return '<div class="s">조금 더 읽으면 그림이 나와요</div>';
  var now=Date.now()/1000,t0=Math.max(h[0][0],now-6*3600),W=240,H=64,end=Math.max(now+1800,Math.min(now+12*3600,fc.reset||fc.full||now+3600)),X=function(t){return (t-t0)/(end-t0)*W},Y=function(p){return H-4-Math.min(100,p)*(H-12)/100},last=h[h.length-1],pts=h.filter(function(p){return p[0]>=t0});
  if(pts.length<2)pts=[[t0,last[1]],last];
  var s='<svg viewBox="0 0 '+W+' '+H+'" height="'+H+'"><line x1="0" x2="'+W+'" y1="'+Y(100)+'" y2="'+Y(100)+'" stroke="#b3261e" stroke-dasharray="2 3" stroke-width="1"/><polyline fill="none" stroke="'+x.c+'" stroke-width="2" points="'+pts.map(function(p){return X(p[0]).toFixed(1)+','+Y(p[1]).toFixed(1)}).join(' ')+'"/>';
  if(fc.rate>0){var te=fc.full&&fc.full<end?fc.full:end,pe=Math.min(100,last[1]+fc.rate*(te-last[0])/3600);s+='<line x1="'+X(last[0])+'" y1="'+Y(last[1])+'" x2="'+X(te)+'" y2="'+Y(pe)+'" stroke="'+x.c+'" stroke-width="2" stroke-dasharray="3 3"/>'}
  if(fc.reset&&fc.reset<=end)s+='<line x1="'+(X(fc.reset)-1)+'" x2="'+(X(fc.reset)-1)+'" y1="4" y2="'+H+'" stroke="#2e9d5b" stroke-width="1.5"/><text x="'+(X(fc.reset)-4)+'" y="'+(H-4)+'" text-anchor="end" font-size="9" fill="#2a7f4b">풀림</text>';
  return s+'</svg><div class="s">이어진 줄 = 쓴 것 · 점선 = 이 속도면 · '+(fc.day?'하루에 '+Math.round((fc.rate||0)*24):'한 시간에 '+Math.round(fc.rate||0))+'%</div>'}
function mini(){var o=list(),m=document.getElementById('mini'),h='';
  if(SZ==='line'){var x=worst(o);h='<div class="ln" title="누르면 커져요 · 끌면 옮겨져요">'+(x?'<i style="background:'+(warn(x)?'#b3261e':x.c)+'"></i>'+(warn(x)?'⚠ ':'')+esc(x.n)+' '+(x.v||x.p+'%')+'<span>'+esc(x.old||(x.fc?x.fc.say:''))+'</span>':'<i style="background:#c9a9b8"></i>사용량 <span>읽는 중…</span>')+'</div>'}
  else{h='<div class="mh drg"><span class="drg">사용량</span><button onclick="pywebview.api.refresh()" title="지금 새로 읽기">↻</button><button onclick="pywebview.api.set_size(\\'full\\')">더 보기</button><button onclick="pywebview.api.set_size(\\'line\\')" title="한 줄로 접기">–</button><button onclick="pywebview.api.close()" title="닫기">×</button></div>';
    o.forEach(function(x,i){var w=warn(x);h+='<div class="r'+(x.old?' old':'')+'" onclick="OPEN=OPEN===\\''+i+'\\'?null:\\''+i+'\\';mini()" title="'+esc(x.rs||'')+'"><div class="t"><b>'+esc(x.n)+'</b><span>'+(x.v||x.p+'%')+'</span></div><div class="k"><i style="width:'+Math.min(100,x.p)+'%;background:'+(w?'#b3261e':x.c)+'"></i></div><div class="s'+(w?' wn':'')+'">'+(w?'⚠ ':'')+esc(x.old||(x.fc?x.fc.say:x.rs||''))+'</div>'+(OPEN===String(i)&&x.fc?graph(x):'')+'</div>'});
    if(!o.length)h+='<div class="s">아직 숫자가 없어요. [더 보기]에서 로그인해 주세요</div>'}
  m.innerHTML=h;m.className=SZ==='line'?'drg':'';fit()}
var CL={};try{CL=JSON.parse(localStorage.getItem('cl')||'{}')||{}}catch(e){}
function tog(id){CL[id]=!CL[id];try{localStorage.setItem('cl',JSON.stringify(CL))}catch(e){}paint()}
function pc(rows){return (rows&&rows.length)?rows[0].pct+'%':'–'}
function sums(d){var a=(d.accounts||[]).map(function(x){return pc(x.rows)}).join(' · ');
  var n=(d.nais||[]).map(function(x){return (x.need_login||x.pct==null)?'–':x.pct+'% 남음'+(x.extra?' +'+x.extra+'%':'')}).join(' · ');
  var ai=d.ai||{},x=[];if(SH.gpt)x.push('GPT '+pc(ai.gpt&&ai.gpt.rows));if(SH.gem)x.push('Gemini '+pc(ai.gem&&ai.gem.rows));
  var f=(d.cfs||[]).map(function(x){var m=null;(x.rows||[]).forEach(function(r){if(m==null||r.pct>m)m=r.pct});return m==null?'–':'최고 '+m+'%'}).join(' · ');
  return {sc:a,sn:n,sx:x.join(' · '),sf:f}}
function opSet(v,save){document.getElementById('opv').textContent=v+'%';try{pywebview.api.set_opacity(parseInt(v),document.getElementById('oh').checked)}catch(e){}}
document.addEventListener('mouseenter',function(){try{pywebview.api.hover(true)}catch(e){}});
document.addEventListener('mouseleave',function(){try{pywebview.api.hover(false)}catch(e){}});
document.addEventListener('mousedown',function(e){if(e.button===0&&e.target.classList&&e.target.classList.contains('drg')){e.preventDefault();try{pywebview.api.drag()}catch(x){}}});
function togSet(){var e=document.getElementById('set');e.hidden=!e.hidden;fit()}
function setShow(k,on){SH[k]=on;if(!SH.claude&&!SH.nai&&!SH.gpt&&!SH.gem&&!SH.cf){SH.claude=true}D.show={claude:SH.claude,nai:SH.nai,gpt:SH.gpt,gem:SH.gem,cf:SH.cf};pywebview.api.set_show(D.show);paint()}
function caddOpen(on){var e=document.getElementById('cadd');e.hidden=(on===false)?true:!e.hidden;if(!e.hidden){['can','caa','cat'].forEach(function(i){document.getElementById(i).value=''});document.getElementById('can').focus()}fit()}
function caddGo(){var n=document.getElementById('can'),c=document.getElementById('caa'),t=document.getElementById('cat');if(!(t.value||'').trim()){t.focus();return}
  pywebview.api.cf_add((n.value||'').trim(),(c.value||'').trim(),(t.value||'').trim());n.value=c.value=t.value='';document.getElementById('cadd').hidden=true;fit()}
function cfTok(id){var i=document.getElementById('ct_'+id);var v=(i&&i.value||'').trim();if(!v)return;i.value='';pywebview.api.cf_token(id,v)}
function cfHtml(a,i,n){
  var nm=a.name||('계정 '+(i+1)),q="\\'"+a.id+"\\'",rows=a.rows||[],h='<div class="acc" style="--c:'+a.color+'"><div class="ah">';
  h+='<button class="dot" title="색 바꾸기" onclick="pywebview.api.cf_color('+q+')"></button>';
  if(UI.cren===a.id){
    h+='<input class="tx" id="crn" maxlength="16" value="'+esc(a.name)+'" placeholder="계정 '+(i+1)+'" onkeydown="if(event.key===\\'Enter\\'){pywebview.api.cf_rename('+q+',this.value.trim());UI.cren=null}if(event.key===\\'Escape\\')cancel()"><button onclick="pywebview.api.cf_rename('+q+',document.getElementById(\\'crn\\').value.trim());UI.cren=null">저장</button><button class="no" onclick="cancel()">취소</button></div>';
  }else{
    h+='<span class="tag">'+(n>1?'<span class="no2">'+(i+1)+'</span>':'')+'<u title="'+esc(nm)+'">'+esc(nm)+'</u></span>';
    var pl=a.plan||'auto',pd=!!a.paid,nx=pd?'free':'paid';
    var unk=pl==='auto'&&a.det==null&&a.rows&&a.rows.length;
    h+='<button class="ic" style="width:auto;padding:0 5px;font-size:11px" title="'+(unk?'결제 정보를 못 봐요(토큰에 결제 읽기 권한 없음) · ':pl==='auto'?'자동으로 알아냄 · ':'')+'누르면 '+(pd?'무료':'유료(Workers Paid)')+' 한도로 봐요" onclick="pywebview.api.cf_plan('+q+',\\''+nx+'\\')">'+(pd?'유료':unk?'무료?':'무료')+'</button>';
    h+='<button class="ic" title="이름 바꾸기" onclick="UI.cren=\\''+a.id+'\\';UI.cdel=null;paint()">✎</button>';
    h+='<button class="ic" title="계정 지우기" onclick="UI.cdel=\\''+a.id+'\\';UI.cren=null;paint()">🗑</button></div>';
  }
  if(UI.cdel===a.id)h+='<div class="ask"><div class="s" style="color:#a0474b">「'+esc(nm)+'」 계정을 지울까요? 저장한 토큰도 같이 지워져요.</div><div class="t"><button class="del" onclick="UI.cdel=null;pywebview.api.cf_delete('+q+')">지우기</button><button class="no" onclick="cancel()">취소</button></div></div>';
  rows.forEach(function(r){var p=r.pct;h+='<div title="'+esc(r.reset||'')+(r.cost?' · 결제일까지 이 속도면 넘은 양 약 $'+r.cost.toFixed(2):'')+'">'+bar(r.label+(r.reset_kind==='day'?' · 오늘':r.reset_kind==='paid'?' · 이번 달':/한 달/.test(r.reset||'')?' · 이번 달':''),esc(r.val)+' <b>'+p+'%</b>'+(r.cost?' <span style="color:var(--hot)">+$'+r.cost.toFixed(2)+'</span>':''),Math.min(100,p),p>=95?'var(--hot)':p>=80?'var(--warn)':'','')+'</div>'});
  if(rows.length&&(a.paid||a.over)){
    var bd=a.bill_day||0;
    if(UI.cday===a.id){
      h+='<div class="t"><span class="s">결제일 매달</span><input class="tx" id="cbd" style="width:46px" maxlength="2" value="'+(bd||'')+'" placeholder="26" onkeydown="if(event.key===\\'Enter\\'){pywebview.api.cf_billday('+q+',this.value);UI.cday=null}if(event.key===\\'Escape\\')cancel()"><span class="s">일</span><button onclick="pywebview.api.cf_billday('+q+',document.getElementById(\\'cbd\\').value);UI.cday=null">저장</button><button class="no" onclick="cancel()">취소</button></div>';
    }else{
      var nx2=a.next?('다음 결제 '+esc(a.next)):(a.paid?'결제일 모름':'');
      h+='<div class="s" title="지금까지 쓴 속도로 결제일까지 늘려 잡은 값 · 세금·환율 빼고 · 저장 용량은 지금 크기가 한 달 간다고 봄">'+nx2+(a.paid&&!a.bday_auto?' <a href="#" onclick="UI.cday=\\''+a.id+'\\';paint();return false">('+(bd?bd+'일 ✎':'결제일 넣기')+')</a>':'')+' · 예상 <b>$'+(a.est||0).toFixed(2)+'</b>'+(a.paid?' (기본 $5'+(a.over?' + 넘은 양 $'+a.over.toFixed(2):'')+')':' (넘은 양)')+'</div>';
    }
  }
  if(rows.length)h+='<div class="s">'+(a.paid?'유료(Workers Paid) 한 달 포함량 기준 · 이번 달 = 결제일부터 · 넘으면 그만큼 요금':'오늘 = 매일 오전 9시 · 이번 달 = 매달 1일 초기화 · 저장 용량은 넘으면 요금')+'</div>';
  if(!rows.length)h+='<div class="s">'+esc(a.status||'읽는 중…')+'</div>';
  else if(a.status)h+='<div class="warn">'+esc(a.status)+'</div>';
  if(!a.acct||/계정 ID|이 계정을 못/.test(a.status||''))h+='<div class="row"><input id="ca_'+a.id+'" class="tx" placeholder="계정 ID (32글자)" value="'+esc(a.acct||'')+'" onkeydown="if(event.key===\\'Enter\\'&&this.value.trim())pywebview.api.cf_acct('+q+',this.value.trim())"><button onclick="var v=document.getElementById(\\'ca_'+a.id+'\\').value.trim();if(v)pywebview.api.cf_acct('+q+',v)">저장</button></div>';
  if(a.need||!a.tok)h+='<div class="row"><input id="ct_'+a.id+'" class="tx" type="password" placeholder="API 토큰 다시 붙여넣기" onkeydown="if(event.key===\\'Enter\\')cfTok('+q+')"><button onclick="cfTok('+q+')">저장</button></div>';
  if(a.time)h+='<div class="s" style="text-align:right;margin-top:-3px">갱신 '+esc(a.time)+' · 10분마다</div>';
  return h+'</div>';
}
function renderCf(list){
  var x=document.activeElement;if(x&&((/^(ct_|ca_|crn|can|caa|cat)/.test(x.id||'')&&x.value)||(x.tagName==='BUTTON'&&x.closest&&x.closest('#cf'))))return;
  list=list||[];var h='';list.forEach(function(a,i){h+=cfHtml(a,i,list.length)});
  if(!list.length)h='<div class="s">＋ 계정으로 추가하면 Workers·R2·KV·D1 무료 한도를 몇 % 썼는지 보여 줘요. 80% 넘으면 펫이 알려 줘요.</div>';
  document.getElementById('cf').innerHTML=h;
}
function naddOpen(on){var e=document.getElementById('nadd');e.hidden=(on===false)?true:!e.hidden;if(!e.hidden){document.getElementById('nan').value='';document.getElementById('nat').value='';document.getElementById('nan').focus()}fit()}
function naddGo(){var n=document.getElementById('nan'),t=document.getElementById('nat');pywebview.api.nai_add((n.value||'').trim(),(t.value||'').trim());n.value=t.value='';document.getElementById('nadd').hidden=true;fit()}
function nrenOpen(id){UI.nren=id;UI.ndel=null;paint();var i=document.getElementById('nrn');if(i){i.focus();i.select()}}
function nrenGo(id){var i=document.getElementById('nrn');pywebview.api.nai_rename(id,(i&&i.value||'').trim());UI.nren=null}
function ndelOpen(id){UI.ndel=id;UI.nren=null;paint()}
function ndelGo(id){UI.ndel=null;pywebview.api.nai_delete(id)}
function addOpen(on){var e=document.getElementById('add');e.hidden=(on===false)?true:!e.hidden;if(!e.hidden){var i=document.getElementById('an');i.value='';i.focus()}fit()}
function addGo(){var i=document.getElementById('an');pywebview.api.acc_add((i.value||'').trim());i.value='';document.getElementById('add').hidden=true;fit()}
function renOpen(id){UI.ren=id;UI.del=null;paint();var i=document.getElementById('rn');if(i){i.focus();i.select()}}
function renGo(id){var i=document.getElementById('rn');pywebview.api.acc_rename(id,(i&&i.value||'').trim());UI.ren=null}
function delOpen(id){UI.del=id;UI.ren=null;paint()}
function delGo(id){UI.del=null;pywebview.api.acc_delete(id)}
function cancel(){UI.del=UI.ren=UI.ndel=UI.nren=UI.cdel=UI.cren=UI.cday=null;paint()}
function accHtml(a,i,n,dup){
  var nm=a.name||('계정 '+(i+1)),rows=a.rows||[],h='';
  h+='<div class="acc" style="--c:'+a.color+'"><div class="ah">';
  h+='<button class="dot" title="색 바꾸기" onclick="pywebview.api.acc_color(\\''+a.id+'\\')"></button>';
  if(UI.ren===a.id){
    h+='<input class="tx" id="rn" maxlength="16" value="'+esc(a.name)+'" placeholder="계정 '+(i+1)+'" onkeydown="if(event.key===\\'Enter\\')renGo(\\''+a.id+'\\');if(event.key===\\'Escape\\')cancel()"><button onclick="renGo(\\''+a.id+'\\')">저장</button><button class="no" onclick="cancel()">취소</button></div>';
  }else{
    h+='<span class="tag">'+(n>1?'<span class="no2">'+(i+1)+'</span>':'')+'<u title="'+esc(nm)+'">'+esc(nm)+'</u></span>';
    if(a.need_login||!rows.length||a.cw)h+='<button onclick="pywebview.api.acc_login(\\''+a.id+'\\')" title="이 계정 로그인 창 열기/닫기">'+(a.cw?'창 닫기':'로그인')+'</button>';
    h+='<button class="ic" title="이름 바꾸기" onclick="renOpen(\\''+a.id+'\\')">✎</button>';
    h+='<button class="ic" title="계정 지우기" onclick="delOpen(\\''+a.id+'\\')">🗑</button></div>';
  }
  if(a.email||a.who_name)h+='<div class="em" title="'+esc(a.email)+'">'+esc(a.email||a.who_name)+'</div>';
  if(dup)h+='<div class="warn">⚠ 위의 다른 칸과 같은 계정이에요 — 다른 계정으로 로그인해 주세요</div>';
  if(a.cw)h+='<div class="tip">💡 위젯 창에선 <b>Google로 계속</b>이 안 돼요(구글 창이 평소 브라우저로 열려서 끊김). 이메일 칸에 <b>구글 주소를 그대로</b> 넣고 <b>이메일로 계속</b> → 메일로 온 <b>코드</b>를 넣어 주세요.</div>';
  if(UI.del===a.id){
    h+='<div class="ask"><div class="s" style="color:#a0474b">「'+esc(nm)+'」 계정을 지울까요? 이 위젯에 저장된 로그인도 같이 지워져요.</div><div class="t"><button class="del" onclick="delGo(\\''+a.id+'\\')">지우기</button><button class="no" onclick="cancel()">취소</button></div></div>';
  }
  if(isOld(a)&&rows.length)h+='<div class="s wn">'+oldTx(a)+'</div><div class="col old">';
  rows.forEach(function(r){h+=bar(r.label,r.pct+'%',r.pct,r.fc&&r.fc.warn?'var(--hot)':'',(r.fc?(r.fc.warn?'⚠ ':'')+r.fc.say+(r.reset?' · ':''):'')+r.reset)});
  if(isOld(a)&&rows.length)h+='</div>';
  if(!rows.length)h+='<div class="s">'+esc(a.status||'아직 숫자가 없어요')+'</div>';
  else if(a.status)h+='<div class="s">'+esc(a.status)+'</div>';
  if(a.time)h+='<div class="s" style="text-align:right;margin-top:-3px">갱신 '+esc(a.time)+'</div>';
  return h+'</div>';
}
function naiHtml(a,i,n){
  var nm=a.name||(n>1?'계정 '+(i+1):'NovelAI'),h='<div class="acc" style="--c:'+a.color+'"><div class="ah">',q="\\'"+a.id+"\\'";
  h+='<button class="dot" title="색 바꾸기" onclick="pywebview.api.nai_color('+q+')"></button>';
  var need=a.pct==null,ask=need||a.need_login;
  if(UI.nren===a.id){
    h+='<input class="tx" id="nrn" maxlength="16" value="'+esc(a.name)+'" placeholder="계정 '+(i+1)+'" onkeydown="if(event.key===\\'Enter\\')nrenGo('+q+');if(event.key===\\'Escape\\')cancel()"><button onclick="nrenGo('+q+')">저장</button><button class="no" onclick="cancel()">취소</button></div>';
  }else{
    h+='<span class="tag">'+(n>1?'<span class="no2">'+(i+1)+'</span>':'')+'<u title="'+esc(nm)+'">'+esc(nm)+'</u></span>';
    if(a.id==='main'&&(ask||a.shown))h+='<button onclick="pywebview.api.nai_login()" title="이메일 계정 로그인 창 열기/닫기">'+(a.shown?'창 닫기':'로그인')+'</button>';
    h+='<button class="ic" title="이름 바꾸기" onclick="nrenOpen('+q+')">✎</button>';
    h+='<button class="ic" title="계정 지우기" onclick="ndelOpen('+q+')">🗑</button></div>';
  }
  if(UI.ndel===a.id)h+='<div class="ask"><div class="s" style="color:#a0474b">「'+esc(nm)+'」 계정을 지울까요? 이 위젯에 저장한 토큰'+(a.id==='main'?'·로그인':'')+'도 같이 지워져요.</div><div class="t"><button class="del" onclick="ndelGo('+q+')">지우기</button><button class="no" onclick="cancel()">취소</button></div></div>';
  if(!need&&isOld(a))h+='<div class="s wn">'+oldTx(a)+(a.status?' · '+esc(a.status):'')+'</div>';
  if(ask){
    if(need)h+='<div class="s">'+esc(a.status||(a.id==='main'?'API 토큰을 넣거나 로그인하면 V5 남은 양·Anlas가 보여요':'이 계정의 API 토큰(pst-…)을 넣어 주세요'))+'</div>';
    h+='<div class="row"><input id="nt_'+a.id+'" class="tx" type="password" placeholder="pst-… 토큰 붙여넣기" onkeydown="if(event.key===\\'Enter\\')saveTok('+q+')"><button onclick="saveTok('+q+')">저장</button></div>';
  }
  if(!need){
    var p=a.pct,c=p<=5?'var(--hot)':p<=20?'var(--warn)':'';
    h+=bar('V5 남은 양',p+'%'+(a.imgs!=null?' · 약 '+Number(a.imgs).toLocaleString()+'장':''),p,c,a.next);
    if(a.extra)h+='<div class="t"><b>추가 구매</b><span>+'+a.extra+'%'+(a.extra_imgs!=null?' · 약 '+Number(a.extra_imgs).toLocaleString()+'장':'')+'</span></div>';
    h+='<div class="t"><b>Anlas</b><span>'+Number(a.anlas||0).toLocaleString()+'</span></div>';
  }
  if(a.time||(a.tok&&!need))h+='<div class="t s" style="align-items:center">'+(a.tok&&!need?'<button class="no" style="font-size:11px;padding:0 6px" onclick="pywebview.api.nai_token('+q+',\\'\\')" title="저장한 토큰 지우기">토큰 지우기</button>':'<span></span>')+'<span>'+(a.time?'갱신 '+esc(a.time):'')+'</span></div>';
  return h+'</div>';
}
function renderNai(list){
  var a=document.activeElement;if(a&&/^(nt_|nrn|nan|nat)/.test(a.id||'')&&a.value)return;
  list=list||[];var h='';
  list.forEach(function(x,i){h+=naiHtml(x,i,list.length)});
  if(!list.length)h='<div class="s">등록된 계정이 없어요 — ＋ 계정으로 추가해 주세요</div>';
  document.getElementById('nai').innerHTML=h;
}
var AIC={gpt:'#10a37f',gem:'#4f7cf0'},AIN={gpt:'ChatGPT',gem:'Gemini'};
function aiHtml(k,a){
  a=a||{};var rows=a.rows||[],h='<div class="acc" style="--c:'+AIC[k]+'"><div class="ah"><span class="dot" style="cursor:default"></span>';
  h+='<span class="tag"><u>'+AIN[k]+'</u></span>';
  if(a.need_login||!rows.length||a.login)h+='<button onclick="pywebview.api.ai_login(\\''+k+'\\')" title="'+esc(D.browser||'크롬')+' 로그인 창 열기/닫기">'+(a.login?'창 닫기':'로그인')+'</button>';
  h+='</div>';
  if(a.login&&!a.lopen)h+='<div class="tip">⏳ '+esc(D.browser||'크롬')+' 로그인 창을 여는 중이에요… (몇 초 걸려요)</div>';
  if(a.lopen)h+='<div class="tip">💡 따로 열린 <b>'+esc(D.browser||'크롬')+' 창</b>에서 로그인해 주세요 — <b>구글 로그인도 돼요</b>. 사용량 화면이 보이면 <b>그 창을 닫아 주세요</b> → 위젯이 바로 읽어 와요.</div>';
  rows.forEach(function(r){h+=bar(r.label,r.pct+'%',r.pct,r.pct>=95?'var(--hot)':r.pct>=80?'var(--warn)':'',r.reset)});
  if(k==='gpt'&&rows.length)h+='<div class="s">Codex·Work 공용 한도예요 (일반 채팅 한도는 안 보여 줘요)</div>';
  if(!rows.length)h+='<div class="s">'+esc(a.status||'아직 숫자가 없어요')+'</div>';
  else if(a.status)h+='<div class="s">'+esc(a.status)+'</div>';
  if(a.time)h+='<div class="s" style="text-align:right;margin-top:-3px">갱신 '+esc(a.time)+'</div>';
  return h+'</div>';
}
function saveTok(id){var i=document.getElementById('nt_'+id);var v=(i&&i.value||'').trim();if(!v)return;i.value='';pywebview.api.nai_token(id,v)}
function paint(){
  var d=D,accs=d.accounts||[];
  if(d.show)takeShow(d.show);
  SZ=d.size||'full';document.body.className=(SZ==='full'?'':SZ)+(SZ!=='line'&&d.man?' man':'');zset(d.zoom);var mm=document.getElementById('mini');mm.hidden=SZ==='full';
  ['sc','sn','sf','sx'].forEach(function(i){document.getElementById(i).style.display=SZ==='full'?'':'none'});
  if(SZ!=='full'){mini();return}
  document.getElementById('oc').checked=SH.claude;document.getElementById('on').checked=SH.nai;
  document.getElementById('og').checked=SH.gpt;document.getElementById('om').checked=SH.gem;document.getElementById('of').checked=SH.cf;
  document.getElementById('sf').hidden=!SH.cf;
  document.getElementById('sc').hidden=!SH.claude;document.getElementById('sn').hidden=!SH.nai;
  document.getElementById('sx').hidden=!(SH.gpt||SH.gem);
  var sm=sums(d);['sc','sn','sx','sf'].forEach(function(id){var c=!!CL[id];document.getElementById(id).classList.toggle('cl',c);
    document.getElementById('ar_'+id).textContent=c?'▸':'▾';document.getElementById('sm_'+id).textContent=c&&sm[id]?' '+sm[id]:''});
  var seen={},h='';
  accs.forEach(function(a,i){var e=(a.email||'').toLowerCase(),dup=!!(e&&seen[e]);if(e)seen[e]=1;h+=accHtml(a,i,accs.length,dup)});
  if(!accs.length)h='<div class="s">등록된 계정이 없어요 — ＋ 계정으로 추가해 주세요</div>';
  document.getElementById('accs').innerHTML=h;
  renderNai(d.nais);
  renderCf(d.cfs);
  var ai=d.ai||{},x='';['gpt','gem'].forEach(function(k){if(SH[k])x+=aiHtml(k,ai[k])});
  document.getElementById('ai').innerHTML=x;
  fit();
}
function takeShow(s){SH.claude=s.claude!==false;SH.nai=s.nai!==false;SH.gpt=!!s.gpt;SH.gem=!!s.gem;SH.cf=s.cf!==false}
function render(d){D=d;if(d.show)takeShow(d.show);
  if(d.opacity!=null&&document.activeElement!==document.getElementById('op')){document.getElementById('op').value=d.opacity;document.getElementById('opv').textContent=d.opacity+'%';document.getElementById('oh').checked=d.hover_full!==false}
  var a=document.activeElement;if(a&&(a.id==='rn'||a.id==='an')){renderNai(d.nais);renderCf(d.cfs);return}paint()}
</script></body></html>"""


MIN_W, MIN_H = 200, 90            # 끌어서 줄일 수 있는 데까지


def grip_box(box, side, dx, dy, mw, mh):
    """네모 (왼, 위, 오른, 아래) 의 side 쪽 변을 (dx, dy) 만큼. 반대쪽 변은 그대로"""
    a, b, c, d = box
    a = min(a + dx, c - mw) if "l" in side else a; c = max(c + dx, a + mw) if "r" in side else c
    b = min(b + dy, d - mh) if "t" in side else b; d = max(d + dy, b + mh) if "b" in side else d
    return a, b, c, d


def blank_state():
    return {"rows": [], "status": "", "time": "", "need_login": False, "email": "", "who_name": "", "ts": 0}


class Widget:
    def __init__(self, webview):
        self.wv = webview
        self.ui = None
        self.nw = None                # novelai.net 을 여는 브라우저 창 (평소엔 숨김)
        self.nw_shown = False
        self.data = load_json(OUT) or {}
        sh = load_json(SHOW) or {}
        self.show = {"claude": sh.get("claude", True) is not False, "nai": sh.get("nai", True) is not False,
                     "gpt": sh.get("gpt") is True, "gem": sh.get("gem") is True, "cf": sh.get("cf", True) is not False}
        self.size = sh.get("size") if sh.get("size") in ("line", "card", "full") else ("card" if self.data else "line")     # 쓰던 사람은 작은 카드, 처음이면 한 줄
        self.dims = {k: [int(v[0] or 0), int(v[1] or 0)] for k, v in (sh.get("dims") or {}).items() if k in ("card", "full") and isinstance(v, list) and len(v) == 2}   # 끌어서 정한 크기 [너비, 높이] (0 = 저절로)
        self.zoom = max(90, min(200, int(sh.get("zoom") or 100)))  # 글자 크기 %
        self.hist = load_json(HIST) or {}
        self._src = {}
        self.opacity = int(sh.get("opacity", 100) or 100)          # 창 진하기 % (30~100)
        self.hover_full = sh.get("hover_full", True) is not False  # 마우스 올리면 잠깐 진하게
        self.kick = threading.Event()
        self.alive = True
        self.lock = threading.RLock()
        self.accounts = load_accounts()
        save_accounts(self.accounts)
        # 계정별 화면 상태. 예전 usage.json(계정 하나) 의 숫자는 main 으로 이어받음
        old = self.data.get("accounts") if isinstance(self.data.get("accounts"), dict) else {}
        self.st = {}
        for a in self.accounts:
            s = dict(blank_state(), **(old.get(a["id"]) or {}))
            if a["id"] == MAIN and not old and self.data.get("rows"):
                s.update(rows=self.data.get("rows") or [], time=self.data.get("time", ""), ts=self.data.get("ts", 0))
            self.st[a["id"]] = s
        self.main = None              # main 계정 = 이 프로그램의 claude.ai 창
        if any(a["id"] == MAIN for a in self.accounts):
            self.main = ClaudeSession(webview, self.login_title(MAIN), lambda *a, **k: self.report(MAIN, *a, **k))
        self.procs = {}               # 추가 계정 읽기 프로그램 {id: Popen}
        self.restarts = {}
        self.cmd_seq = 0
        # NovelAI 계정들. 예전 usage.json 의 nai(계정 하나)는 main 으로 이어받음
        self.naccs = load_accounts(NAI_ACCTS)
        save_accounts(self.naccs, NAI_ACCTS)
        oldn = self.data.get("nai_accts") if isinstance(self.data.get("nai_accts"), dict) else {}
        self.nst = {}
        for a in self.naccs:
            n = oldn.get(a["id"])
            if a["id"] == MAIN and not oldn and isinstance(self.data.get("nai"), dict):
                n = self.data.get("nai")
            self.nst[a["id"]] = dict(n) if isinstance(n, dict) and n else {"need_login": True}
        # Cloudflare 계정들 (무료 한도 대비 사용량)
        self.caccs = load_cf_accounts()
        oldc = self.data.get("cf") if isinstance(self.data.get("cf"), dict) else {}
        self.cst = {a["id"]: dict(oldc.get(a["id"]) or {}) for a in self.caccs}
        self.cf_kick = threading.Event()
        # ChatGPT·Gemini (진짜 브라우저로 읽음)
        olda = self.data.get("ai") if isinstance(self.data.get("ai"), dict) else {}
        self.ai = {k: dict(blank_state(), **(olda.get(k) or {})) for k in AI_SITES}
        self.rb = None                # usage_browser.RealBrowser
        self.ai_kick = threading.Event()
        self.ai_now = True            # 다음 바퀴에 바로 읽기
        self.ai_lg = None             # 지금 로그인 창을 띄운 사이트 ('gpt'/'gem')
        self.ai_first = set()         # 방금 켠 사이트 — 로그인이 필요하면 로그인 창을 바로 띄움

    def login_title(self, aid):
        a = self.acc(aid)
        nm = (a and a["name"]) or "계정 %d" % (self.index(aid) + 1)
        return "Claude 로그인 — %s (사용량 위젯 전용)" % nm

    def acc(self, aid):
        for a in self.accounts:
            if a["id"] == aid:
                return a
        return None

    def index(self, aid):
        for i, a in enumerate(self.accounts):
            if a["id"] == aid:
                return i
        return len(self.accounts)

    # ── 창 ─────────────────────────────
    def make_ui(self):
        pos = load_json(WIN)
        if pos.get("x") is None:                      # 처음: 오른쪽 아래 (작업 표시줄 위)
            try:
                import ctypes, ctypes.wintypes as wt
                r = wt.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
                    pos = {"x": r.right - 290, "y": r.bottom - self.height() - 24}
            except Exception:
                pass
        self.ui = self.wv.create_window("사용량", html=UI_HTML, js_api=Api(self), width=270, height=self.height(), min_size=(120, 28),
                                        x=pos.get("x"), y=pos.get("y"), frameless=True, easy_drag=False,
                                        on_top=True, resizable=False, background_color="#FFF7FA")
        self.ui.events.loaded += lambda: (self.push(), self.apply_opacity())
        self.ui.events.shown += lambda: self.apply_opacity()
        self.ui.events.moved += self._moved
        self.ui.events.closed += self.quit

    def _moved(self, x, y):
        """창 위치는 다 옮긴 뒤 한 번만 저장 (옮기는 동안 매번 파일 쓰면 버벅임)"""
        self._pos = {"x": x, "y": y}
        t = getattr(self, "_pos_t", None)
        if t:
            t.cancel()
        self._pos_t = threading.Timer(0.8, lambda: save_json(WIN, self._pos))
        self._pos_t.daemon = True
        self._pos_t.start()

    def drag(self):
        """창 끌기 — 마우스 왼쪽 버튼을 뗄 때까지 커서를 따라 창을 직접 옮김 (웹 화면을 거치지 않아 부드러움)"""
        if getattr(self, "_dragging", False):
            return
        try:
            import ctypes, ctypes.wintypes as wt
            u = ctypes.windll.user32
            h = self.hwnd()
            if not h:
                return
            r, c = wt.RECT(), wt.POINT()
            u.GetWindowRect(h, ctypes.byref(r))
            u.GetCursorPos(ctypes.byref(c))
            dx, dy = c.x - r.left, c.y - r.top
        except Exception:
            return
        self._dragging = True
        try:
            last = first = (r.left, r.top)
            while u.GetAsyncKeyState(0x01) & 0x8000:          # VK_LBUTTON 누르고 있는 동안
                u.GetCursorPos(ctypes.byref(c))
                pos = (c.x - dx, c.y - dy)
                if pos != last:
                    u.SetWindowPos(h, 0, pos[0], pos[1], 0, 0, 0x0001 | 0x0004 | 0x0010)   # NOSIZE|NOZORDER|NOACTIVATE
                    last = pos
                time.sleep(0.008)
            if last == first and self.size == "line":             # 안 끌고 누르기만 함 → 크게
                self.set_size("card")
        finally:
            self._dragging = False

    def dpi(self):
        """화면 배율 (1.0 = 100%). pywebview 의 너비·높이는 배율을 뺀 값"""
        try:
            import ctypes
            return max(1.0, ctypes.windll.user32.GetDpiForWindow(self.hwnd()) / 96)
        except Exception:
            return 1.0

    def grip(self, side):
        """가장자리 끌기 — 버튼을 뗄 때까지 커서를 따라 크기를 바꿈. side = l·r·t·b 를 이은 것. 바뀌었으면 True"""
        if getattr(self, "_dragging", False) or self.size == "line":
            return False
        try:
            import ctypes, ctypes.wintypes as wt
            u = ctypes.windll.user32; h = self.hwnd(); r, c = wt.RECT(), wt.POINT()
            if not h or not u.GetWindowRect(h, ctypes.byref(r)):
                return False
            u.GetCursorPos(ctypes.byref(c)); x0, y0 = c.x, c.y; box = (r.left, r.top, r.right, r.bottom); k = self.dpi()
        except Exception:
            return False
        self._dragging = True; last = box
        try:
            while u.GetAsyncKeyState(0x01) & 0x8000:
                u.GetCursorPos(ctypes.byref(c)); b = grip_box(box, side, c.x - x0, c.y - y0, int(MIN_W * k), int(MIN_H * k))
                if b != last:
                    u.SetWindowPos(h, 0, b[0], b[1], b[2] - b[0], b[3] - b[1], 0x0004 | 0x0010); last = b       # NOZORDER|NOACTIVATE
                time.sleep(0.012)
        finally:
            self._dragging = False
        self._h = None
        return last != box

    def sized(self, w, h, side):
        """끌기가 끝난 크기를 기억. 옆만 끌었으면 높이는 계속 저절로"""
        d = self.dims.setdefault(self.size, [0, 0])
        if set(side) & set("lr"):
            d[0] = int(w)
        if set(side) & set("tb"):
            d[1] = int(h)
        self._h = None; self.save_look(); self.push()

    def auto_size(self):
        self.dims.pop(self.size, None); self._h = None; self.save_look(); self.push()

    def set_zoom(self, z):
        self.zoom = max(90, min(200, int(z or 100))); self.save_look()

    def save_look(self):
        sh = load_json(SHOW) or {}
        sh.update(dims=self.dims, zoom=self.zoom)
        save_json(SHOW, sh)

    def want(self, h, w, cap=1000):
        """창 크기: 사람이 정한 것 > 내용에 맞춘 것"""
        if self.size == "line":
            return max(120, min(int(400 * self.zoom / 100), int(w))), max(28, min(cap, int(h)))
        d = self.dims.get(self.size) or [0, 0]
        return d[0] or int(270 * self.zoom / 100), max(28, min(cap, d[1] or int(h)))

    def keep_in(self):
        """커지면서 화면 밖으로 나간 만큼 안으로 (작업 표시줄에 안 가리게)"""
        try:
            import ctypes, ctypes.wintypes as wt

            class MI(ctypes.Structure):
                _fields_ = [("cb", wt.DWORD), ("mon", wt.RECT), ("work", wt.RECT), ("fl", wt.DWORD)]
            u = ctypes.windll.user32; h = self.hwnd(); r = wt.RECT(); m = MI(); m.cb = ctypes.sizeof(MI)
            u.MonitorFromWindow.restype = ctypes.c_void_p; u.MonitorFromWindow.argtypes = [ctypes.c_void_p, wt.DWORD]; u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            if not h or not u.GetWindowRect(h, ctypes.byref(r)) or not u.GetMonitorInfoW(u.MonitorFromWindow(h, 2), ctypes.byref(m)):
                return
            k = m.work; x = max(k.left + 4, min(r.left, k.right - (r.right - r.left) - 4)); y = max(k.top + 4, min(r.top, k.bottom - (r.bottom - r.top) - 4))
            if (x, y) != (r.left, r.top):
                u.SetWindowPos(h, 0, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010)
        except Exception:
            pass

    def hwnd(self):
        """사용량 창의 윈도우 핸들 (윈도우에서만)"""
        try:
            h = self.ui.native.Handle
            return int(h.ToInt64()) if hasattr(h, "ToInt64") else int(h)
        except Exception:
            pass
        try:
            import ctypes
            return ctypes.windll.user32.FindWindowW(None, "사용량") or 0
        except Exception:
            return 0

    def apply_opacity(self, pct=None):
        """창 전체 투명도 (윈도우 계층 창 알파). pct 를 안 주면 저장된 값"""
        pct = self.opacity if pct is None else pct
        pct = max(30, min(100, int(pct)))
        try:
            import ctypes
            u = ctypes.windll.user32
            h = self.hwnd()
            if not h:
                return
            GWL_EXSTYLE, WS_EX_LAYERED, LWA_ALPHA = -20, 0x80000, 0x2
            WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = 0x80, 0x40000
            ex = u.GetWindowLongW(h, GWL_EXSTYLE)
            want = ex | WS_EX_TOOLWINDOW                       # 작업표시줄에 안 나오게 (도구 창)
            want &= ~WS_EX_APPWINDOW
            # 계층 창(알파)은 투명도를 쓸 때만 — 웹뷰 창이 계층 창이면 그리기·옮기기가 무척 느려짐
            want = (want | WS_EX_LAYERED) if pct < 100 else (want & ~WS_EX_LAYERED)
            if want != ex:
                u.SetWindowLongW(h, GWL_EXSTYLE, want)
                if (ex ^ want) & (WS_EX_TOOLWINDOW | WS_EX_APPWINDOW) and u.IsWindowVisible(h):
                    u.ShowWindow(h, 0)                          # 숨겼다 다시 보여야 작업표시줄에서 빠짐
                    u.ShowWindow(h, 4)                          # SW_SHOWNOACTIVATE
            if pct < 100:
                u.SetLayeredWindowAttributes(h, 0, int(255 * pct / 100), LWA_ALPHA)
        except Exception:
            pass

    def make_nw(self):
        self.nw = self.wv.create_window("NovelAI 로그인 (사용량 위젯 전용)", NAI_URL, width=980, height=780, hidden=True)
        self.nw_shown = False
        self.nw.events.closed += self._nw_closed

    def _nw_closed(self):
        self.nw = None
        self.nw_shown = False
        self.push()

    def show_nw(self, on):
        if self.nw is None:
            self.make_nw()
        try:
            if on and (self.nw.get_current_url() or "about:blank").startswith("about:"):
                self.nw.load_url(NAI_URL)
            (self.nw.show if on else self.nw.hide)()
            self.nw_shown = on
        except Exception:
            pass
        self.push()

    def read_nai(self, aid=MAIN, wait=24):
        try:
            return self._read_nai(aid, wait)
        finally:                                  # 창으로 읽었으면 다 읽고 빈 페이지로 (메모리)
            if self.nw is not None and not self.nw_shown and not (self.nst.get(MAIN) or {}).get("need_login"):
                try:
                    if (self.nw.get_current_url() or "") != "about:blank":
                        self.nw.load_url("about:blank")
                except Exception:
                    pass

    def _read_nai(self, aid=MAIN, wait=24):
        """구독 상태를 물어봄 → nst[aid]. 성공하면 True
        1) 저장한 영구 API 토큰이 있으면 그걸로 직접 (구글 로그인 계정도 됨)
        2) 없으면(첫 계정만) 위젯 전용 창의 novelai.net 로그인으로 (이메일·비밀번호 로그인만 됨)"""
        if aid not in self.nst:
            return False
        tok = nai_token(aid)
        if tok:
            n, st = nai_fetch(tok)
            if n:
                self.set_nai(aid, n)
                if aid == MAIN and self.nw_shown:
                    self.show_nw(False)
                return True
            self.set_nai(aid, {"need_login": True, "status": st})
            return False
        if aid != MAIN:
            self.set_nai(aid, {"need_login": True})
            return False
        if self.nw is None:
            self.make_nw()
            time.sleep(4)
        try:
            url = self.nw.get_current_url() or ""
            if not NAI_HOME.match(url):
                self.nw.load_url(NAI_URL)
                time.sleep(4)
            st = self.nw.evaluate_js(NAI_JS)
        except Exception:
            return False
        if st == "login":
            self.set_nai(MAIN, {"need_login": True})
            return False
        for _ in range(wait):
            time.sleep(1.0)
            if not self.alive:
                return False
            try:
                r = json.loads(self.nw.evaluate_js("JSON.stringify(window.__nai||null)") or "null")
            except Exception:
                r = None
            if not r:
                continue
            if r.get("ok"):
                n = nai_parse(r.get("j"))
                if n is None:
                    self.set_nai(MAIN, {"need_login": True})
                    return False
                self.set_nai(MAIN, n)
                if self.nw_shown:
                    self.show_nw(False)
                return True
            if r.get("login"):
                self.set_nai(MAIN, {"need_login": True})
                return False
            self.set_nai(MAIN, dict(self.nst.get(MAIN) or {}, status="NovelAI를 못 읽었어요"))
            return False
        return False

    def set_nai(self, aid, n):
        n = dict(n)
        n["time"] = datetime.datetime.now().strftime("%H:%M")
        with self.lock:
            if aid not in self.nst:
                return
            old = self.nst.get(aid) or {}
            if n.get("pct") is not None and not n.get("status"):
                n["ts"] = time.time()
            elif old.get("pct") is not None and time.time() - float(old.get("ts") or 0) < 7 * 86400:       # 못 읽음: 마지막 값을 남김
                n = dict(old, need_login=bool(n.get("need_login")), status=n.get("status") or "")
            self.nst[aid] = n
        self.save()
        self.push()

    def quit(self):
        self.alive = False
        self.kick.set()
        self.ai_kick.set()
        for aid in list(self.procs):
            self.send(aid, "quit")
        if self.rb is not None:
            try:
                self.rb.stop()
            except Exception:
                pass
        for w in list(self.wv.windows):
            try:
                w.destroy()
            except Exception:
                pass

    # ── 계정 상태 ────────────────────────
    def report(self, aid, rows=None, status=None, need_login=None, who=None):
        with self.lock:
            s = self.st.get(aid)
            if s is None:
                return
            if rows is not None:
                s["rows"] = rows
                s["need_login"] = False     # 숫자를 읽었으면 로그인된 것 → 로그인 버튼 숨김
                s["ts"] = time.time()
                s["time"] = datetime.datetime.now().strftime("%H:%M")
            if need_login is not None:
                s["need_login"] = need_login
                if need_login and time.time() - float(s.get("ts") or 0) > 7 * 86400:      # 로그인이 풀려도 마지막 값은 남김 (언제 값인지 같이 보여 줌)
                    s["rows"] = []
            if status is not None:
                s["status"] = status
            if who:
                s["email"], s["who_name"] = who.get("e", ""), who.get("n", "")
            if rows is not None or status is not None or need_login is not None:
                self.save()
        self.push()

    def save(self):
        """usage.json: 펫이 읽는 rows(계정이 여럿이면 '이름 · 항목'으로 합침) + 계정별 상태 + NovelAI"""
        with self.lock:
            self.cast()
            rows, ts = [], 0
            many = len(self.accounts) > 1
            for i, a in enumerate(self.accounts):
                s = self.st.get(a["id"]) or {}
                nm = a["name"] or "계정 %d" % (i + 1)
                for r in s.get("rows") or []:
                    rows.append(dict(r, label=(nm + " · " + r["label"]) if many else r["label"], svc="Claude"))
                ts = max(ts, float(s.get("ts") or 0))
            for k, s in self.ai.items():
                if not self.show.get(k):
                    continue
                for r in s.get("rows") or []:
                    rows.append(dict(r, svc=AI_SITES[k]["name"]))
                ts = max(ts, float(s.get("ts") or 0))
            if self.show.get("cf", True):
                many_c = len(self.caccs) > 1
                for i, a in enumerate(self.caccs):
                    c = self.cst.get(a["id"]) or {}
                    nm = a["name"] or "계정 %d" % (i + 1)
                    for r in c.get("rows") or []:
                        rows.append(dict(r, label=(nm + " · " + r["label"]) if many_c else r["label"], svc="Cloudflare"))
                    ts = max(ts, float(c.get("ts") or 0))
            first = self.nst.get(MAIN) or (self.nst.get(self.naccs[0]["id"]) if self.naccs else None)
            out = dict(self.data, rows=rows, ts=ts or self.data.get("ts", 0),
                       accounts={a["id"]: self.st.get(a["id"]) or {} for a in self.accounts},
                       nai=first, nai_accts={a["id"]: self.nst.get(a["id"]) or {} for a in self.naccs},
                       ai={k: {x: v for x, v in s.items() if x != "login"} for k, s in self.ai.items()},
                       cf={a["id"]: self.cst.get(a["id"]) or {} for a in self.caccs})
            out.pop("cw", None)
            self.data = out
            save_json(OUT, out)

    def cast(self):
        """줄마다 '언제까지'를 붙이고 읽은 값을 모음"""
        if usage_cast is None:
            return
        now = time.time(); n0 = sum(len(v) for v in self.hist.values()); self.fast = False
        try:
            for a in self.accounts:
                s = self.st.get(a["id"]) or {}
                if s.get("rows") and s.get("ts"):
                    usage_cast.attach(self.hist, s["rows"], "Claude|" + a["id"], float(s["ts"]), now)
                    self.fast = self.fast or any(r["fc"]["rate"] > 15 for r in s["rows"] if now - float(s["ts"]) < 1800)
            for k, s in self.ai.items():
                if s.get("rows") and s.get("ts"):
                    usage_cast.attach(self.hist, s["rows"], k, float(s["ts"]), now)
            for a in self.naccs:
                n = self.nst.get(a["id"]) or {}
                if n.get("pct") is not None and n.get("ts"):
                    r = usage_cast.attach(self.hist, [{"label": "V5", "pct": 100 - int(n["pct"])}], "NovelAI|" + a["id"], float(n["ts"]), now)[0]
                    n["fc"], n["h"] = r["fc"], r["h"]
        except Exception as e:
            self.data["cast_err"] = "%s %s" % (type(e).__name__, e)
        if sum(len(v) for v in self.hist.values()) != n0:
            save_json(HIST, self.hist)

    def every(self):
        return FAST if getattr(self, "fast", False) else EVERY

    def set_size(self, k):
        if k not in ("line", "card", "full"):
            return
        self.size = k
        sh = load_json(SHOW) or {}
        sh["size"] = k
        save_json(SHOW, sh)
        self._h = None
        self.push()

    def height(self):
        if self.size == "line":
            return 36
        if self.size == "card":
            return 220
        n = sum(max(1, len((self.st.get(a["id"]) or {}).get("rows") or [])) for a in self.accounts) or 1
        extra = 0
        if self.show.get("nai"):
            extra += 40 + 110 * max(1, len(self.naccs))
        if self.show.get("cf", True):
            extra += 40 + sum(60 + 46 * max(1, len((self.cst.get(a["id"]) or {}).get("rows") or [])) for a in self.caccs)
        for k in AI_SITES:
            if self.show.get(k):
                extra += 40 + 46 * max(1, len(self.ai[k].get("rows") or []))
        return min(900, 70 + 46 * n + 46 * len(self.accounts) + extra)

    def push(self):
        try:
            if self.ui:
                with self.lock:
                    accs = []
                    for a in self.accounts:
                        s = dict(self.st.get(a["id"]) or blank_state())
                        s.update(a)
                        if a["id"] == MAIN:
                            s["cw"] = bool(self.main and self.main.shown)
                        else:
                            s["cw"] = bool(s.get("shown"))
                        accs.append(s)
                    nais = []
                    for a in self.naccs:
                        n = dict(self.nst.get(a["id"]) or {"need_login": True})
                        n.update(a)
                        n["tok"] = bool(nai_token(a["id"]))
                        n["shown"] = a["id"] == MAIN and self.nw_shown
                        nais.append(n)
                    opened = self.rb is not None and self.rb.mode == "login"
                    ai = {k: dict(s, login=self.ai_lg == k, lopen=self.ai_lg == k and opened) for k, s in self.ai.items()}
                    bn = self.rb.name if self.rb is not None else "크롬"
                    cfs = []
                    for a in self.caccs:
                        c = dict(self.cst.get(a["id"]) or {})
                        c.update(a)
                        c["tok"] = bool(cf_token(a["id"]))
                        cfs.append(c)
                    payload = {"accounts": accs, "nais": nais, "ai": ai, "cfs": cfs, "show": self.show, "browser": bn,
                               "opacity": self.opacity, "hover_full": self.hover_full, "size": self.size, "zoom": self.zoom, "man": bool((self.dims.get(self.size) or [0, 0])[1])}
                ok = self.ui.evaluate_js("(typeof render==='function'&&document.body&&document.body.children.length>0)?render(%s)||1:0"
                                         % json.dumps(payload, ensure_ascii=False))
                if ok in (0, None, False):      # 창이 하얗게 비었으면 (렌더 프로그램이 죽었다 살아난 경우 등) 화면을 다시 불러옴
                    self._blank = getattr(self, "_blank", 0) + 1
                    if self._blank >= 2:
                        self._blank = 0
                        self.ui.load_html(UI_HTML)
                else:
                    self._blank = 0
        except Exception:
            self._blank = getattr(self, "_blank", 0) + 1
            if self._blank >= 3:
                self._blank = 0
                try:
                    self.ui.load_html(UI_HTML)
                except Exception:
                    pass

    # ── 추가 계정 읽기 프로그램 ──────────────
    def send(self, aid, cmd):
        self.cmd_seq += 1
        save_json(os.path.join(acc_dir(aid), "cmd.json"), {"seq": time.time() + self.cmd_seq / 1000.0, "cmd": cmd,
                                                            "title": self.login_title(aid)})

    def spawn(self, aid, login=False):
        import subprocess
        p = self.procs.get(aid)
        if p is not None and p.poll() is None:
            if login:
                self.send(aid, "login")
            return
        d = acc_dir(aid)
        os.makedirs(d, exist_ok=True)
        if login:
            self.send(aid, "login")
        exe = sys.executable
        try:
            self.procs[aid] = subprocess.Popen([exe, os.path.abspath(__file__), "--acct", aid, self.login_title(aid)],
                                               cwd=os.path.dirname(os.path.abspath(__file__)),
                                               env=dict(os.environ, MB_WIDGET_PID=str(os.getpid())),
                                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            self.report(aid, status="읽기 프로그램을 못 켰어요 (%s)" % e)

    def poll_procs(self):
        """추가 계정들의 state.json 을 모아 오고, 꺼진 읽기 프로그램은 다시 켬"""
        changed = False
        for a in list(self.accounts):
            aid = a["id"]
            if aid == MAIN:
                continue
            p = self.procs.get(aid)
            if self.show["claude"] and (p is None or p.poll() is not None):
                hist = [t for t in self.restarts.get(aid, []) if time.time() - t < 120]
                if len(hist) < 5:
                    hist.append(time.time())
                    self.restarts[aid] = hist
                    self.spawn(aid)
                elif (self.st.get(aid) or {}).get("status") != "읽기 프로그램이 자꾸 꺼져요 — 위젯을 다시 켜 주세요":
                    self.report(aid, status="읽기 프로그램이 자꾸 꺼져요 — 위젯을 다시 켜 주세요")
            s = load_json(os.path.join(acc_dir(aid), "state.json"))
            if not s:
                continue
            with self.lock:
                cur = self.st.setdefault(aid, blank_state())
                keep = {k: s.get(k) for k in ("rows", "status", "time", "need_login", "email", "who_name", "ts", "shown")
                        if k in s}
                if self._src.get(aid) != keep:
                    self._src[aid] = copy.deepcopy(keep)
                    cur.update(keep)
                    changed = True
        if changed:
            self.save()
            self.push()

    # ── 계정 추가·이름·색·삭제 ────────────────
    def add_account(self, name):
        with self.lock:
            used = {a["color"] for a in self.accounts}
            color = next((c for c in COLORS if c not in used), COLORS[len(self.accounts) % len(COLORS)])
            aid = "a%d" % int(time.time() * 1000)
            self.accounts.append({"id": aid, "name": (name or "")[:16], "color": color})
            self.st[aid] = dict(blank_state(), status="로그인 창이 열리면 이 계정으로 로그인해 주세요", need_login=True)
            save_accounts(self.accounts)
        self.save()
        self.push()
        self.spawn(aid, login=True)

    def rename(self, aid, name):
        with self.lock:
            a = self.acc(aid)
            if not a:
                return
            a["name"] = (name or "")[:16]
            save_accounts(self.accounts)
        if aid == MAIN and self.main:
            try:
                self.main.title = self.login_title(MAIN)
                if self.main.cw:
                    self.main.cw.set_title(self.main.title)
            except Exception:
                pass
        elif aid in self.procs:
            self.send(aid, "title")
        self.save()
        self.push()

    def recolor(self, aid):
        with self.lock:
            a = self.acc(aid)
            if not a:
                return
            i = COLORS.index(a["color"]) if a["color"] in COLORS else -1
            a["color"] = COLORS[(i + 1) % len(COLORS)]
            save_accounts(self.accounts)
        self.push()

    def delete_account(self, aid):
        """목록에서 빼고 그 계정 로그인도 지움. 추가 계정은 저장소 폴더째, main 은 claude.ai 로그아웃"""
        with self.lock:
            if not self.acc(aid):
                return
            self.accounts = [a for a in self.accounts if a["id"] != aid]
            self.st.pop(aid, None)
            save_accounts(self.accounts)
        self.save()
        self.push()
        if aid == MAIN:
            m, self.main = self.main, None
            if m:
                m.alive = False
                m.logout()
                try:
                    if m.cw:
                        m.cw.destroy()
                except Exception:
                    pass
            return
        p = self.procs.pop(aid, None)
        self.send(aid, "quit")
        for _ in range(40):
            if p is None or p.poll() is not None:
                break
            time.sleep(0.25)
        if p is not None and p.poll() is None:
            try:
                p.kill()
            except Exception:
                pass
        import shutil
        for _ in range(20):                         # 브라우저 파일이 잠깐 잠겨 있을 수 있어 몇 번 다시 시도
            shutil.rmtree(acc_dir(aid), ignore_errors=True)
            if not os.path.exists(acc_dir(aid)):
                break
            time.sleep(1)

    # ── NovelAI 계정 추가·이름·색·삭제 ─────────
    def nai_add(self, name, tok):
        with self.lock:
            used = {a["color"] for a in self.naccs}
            color = next((c for c in COLORS if c not in used), COLORS[len(self.naccs) % len(COLORS)])
            ids = {a["id"] for a in self.naccs}
            aid = MAIN if MAIN not in ids else "n%d" % int(time.time() * 1000)   # 첫 계정 자리가 비면 로그인 창도 쓰는 main
            self.naccs.append({"id": aid, "name": (name or "")[:16], "color": color})
            self.nst[aid] = {"need_login": True, "status": "토큰 확인 중…" if tok else ""}
            save_accounts(self.naccs, NAI_ACCTS)
            set_nai_token(aid, tok)
        self.save()
        self.push()
        if tok:
            self.read_nai(aid)

    def nai_rename(self, aid, name):
        with self.lock:
            for a in self.naccs:
                if a["id"] == aid:
                    a["name"] = (name or "")[:16]
            save_accounts(self.naccs, NAI_ACCTS)
        self.save()
        self.push()

    def nai_recolor(self, aid):
        with self.lock:
            for a in self.naccs:
                if a["id"] == aid:
                    i = COLORS.index(a["color"]) if a["color"] in COLORS else -1
                    a["color"] = COLORS[(i + 1) % len(COLORS)]
            save_accounts(self.naccs, NAI_ACCTS)
        self.push()

    def nai_delete(self, aid):
        """목록에서 빼고 저장한 토큰도 지움. 첫 계정은 위젯 창의 novelai.net 로그인도 지움"""
        with self.lock:
            self.naccs = [a for a in self.naccs if a["id"] != aid]
            self.nst.pop(aid, None)
            save_accounts(self.naccs, NAI_ACCTS)
        set_nai_token(aid, "")
        self.save()
        self.push()
        if aid == MAIN and self.nw is not None:
            try:
                self.nw.evaluate_js("try{localStorage.removeItem('session');sessionStorage.removeItem('session')}catch(e){}")
                self.nw.load_url(NAI_URL)
            except Exception:
                pass
            if self.nw_shown:
                self.show_nw(False)

    # ── ChatGPT·Gemini (진짜 브라우저) ─────────
    def ai_report(self, k, rows=None, status=None, need_login=None):
        with self.lock:
            s = self.ai.get(k)
            if s is None:
                return
            if rows is not None:
                s.update(rows=rows, need_login=False, status="", ts=time.time(),
                         time=datetime.datetime.now().strftime("%H:%M"))
            if need_login is not None:
                s["need_login"] = need_login
            if status is not None:
                s["status"] = status
        self.save()
        self.push()

    def ai_wait(self, sec):
        self.ai_kick.wait(sec)
        self.ai_kick.clear()

    # ── Cloudflare ─────────────────────────
    def cf_loop(self):
        """클라우드플레어 계정들을 10분마다 (토큰으로 직접 물어봄 — 브라우저 안 씀)"""
        last = 0
        while self.alive:
            if self.show.get("cf", True) and (time.time() - last >= CF_EVERY or self.cf_kick.is_set()):
                self.cf_kick.clear()
                last = time.time()
                for a in list(self.caccs):
                    self.read_cf(a["id"])
            self.cf_kick.wait(20)

    def read_cf(self, aid):
        a = next((x for x in self.caccs if x["id"] == aid), None)
        if not a:
            return
        tok = cf_token(aid)
        if not tok:
            self.set_cf(aid, {"rows": [], "need": True, "status": "'계정 분석 읽기' API 토큰을 넣어 주세요"})
            return
        plan = a.get("plan") or "auto"
        det, since = (None, None)
        if a.get("acct") and plan != "free":
            det, since = cf_plan(tok, a["acct"])     # 구독 못 보면 None
        paid = plan == "paid" or (plan == "auto" and det is True)
        start, nxt = cf_period(since, a.get("bill_day") or 0) if paid else (None, None)
        rows, st, acct = cf_fetch(a.get("acct") or "", tok, paid, start or since)
        if acct and acct != a.get("acct"):
            with self.lock:
                a["acct"] = acct
                save_json(CF_ACCTS, {"list": self.caccs})
        if rows or not st:
            total, over = cf_estimate(rows, paid, start, nxt)
            kst = (nxt + datetime.timedelta(hours=9)) if nxt else None
            self.set_cf(aid, {"rows": rows, "status": st, "ts": time.time(), "paid": paid, "det": det,
                              "est": total, "over": over, "next": ("%d월 %d일" % (kst.month, kst.day)) if kst else "",
                              "bday_auto": bool(since)})
        else:
            old = self.cst.get(aid) or {}
            self.set_cf(aid, {"rows": old.get("rows") or [], "status": st, "need": "토큰" in st, "ts": old.get("ts", 0)})

    def set_cf(self, aid, c):
        c = dict(c)
        c["time"] = datetime.datetime.now().strftime("%H:%M")
        with self.lock:
            if not any(a["id"] == aid for a in self.caccs):
                return
            self.cst[aid] = c
        self.save()
        self.push()

    def cf_add(self, name, acct, tok):
        with self.lock:
            used = {a["color"] for a in self.caccs}
            color = next((c for c in COLORS[3:] + COLORS[:3] if c not in used), COLORS[len(self.caccs) % len(COLORS)])
            aid = "c%d" % int(time.time() * 1000)
            self.caccs.append({"id": aid, "name": (name or "")[:16],
                               "acct": re.sub(r"[^0-9a-fA-F]", "", acct or "")[:64], "color": color})
            self.cst[aid] = {"rows": [], "status": "확인 중…"}
            save_json(CF_ACCTS, {"list": self.caccs})
            set_cf_token(aid, tok)
        self.save()
        self.push()
        self.read_cf(aid)

    def cf_edit(self, aid, key, val):
        with self.lock:
            for a in self.caccs:
                if a["id"] == aid:
                    if key == "name":
                        a["name"] = (val or "")[:16]
                    elif key == "acct":
                        a["acct"] = re.sub(r"[^0-9a-fA-F]", "", val or "")[:64]
                    elif key == "bill_day":
                        a["bill_day"] = int(val) if str(val).isdigit() and 1 <= int(val) <= 31 else 0
                    elif key == "plan":
                        a["plan"] = val if val in ("auto", "paid", "free") else "auto"
                        c = self.cst.get(aid)
                        if c is not None and a["plan"] != "auto":
                            c["paid"] = a["plan"] == "paid"      # 버튼 글자는 바로 바꾸고, 숫자는 아래에서 바로 다시 읽음
                    elif key == "color":
                        j = COLORS.index(a["color"]) if a["color"] in COLORS else -1
                        a["color"] = COLORS[(j + 1) % len(COLORS)]
            save_json(CF_ACCTS, {"list": self.caccs})
        self.save()
        self.push()
        if key in ("plan", "acct", "bill_day"):
            self.cf_kick.set()                     # 10분 기다리지 않고 새 한도로 다시 읽기 (예전엔 버튼을 눌러도 다음 읽기 때까지 그대로였음)

    def cf_delete(self, aid):
        with self.lock:
            self.caccs = [a for a in self.caccs if a["id"] != aid]
            self.cst.pop(aid, None)
            save_json(CF_ACCTS, {"list": self.caccs})
        set_cf_token(aid, "")
        self.save()
        self.push()

    def ai_loop(self):
        """ChatGPT·Gemini 만 따로 도는 줄 (브라우저 띄우고 읽는 동안 Claude·NovelAI 읽기가 안 막히게)"""
        last, nudged, opened = 0, {}, None
        while self.alive:
            want = [k for k in AI_SITES if self.show.get(k)]
            rb = self.rb
            if not want or RealBrowser is None:
                if rb is not None and rb.running():
                    rb.stop()
                self.ai_lg = None
                if want and RealBrowser is None:
                    for k in want:
                        if self.ai[k].get("status") != "업데이트를 한 번 더 받아 주세요":
                            self.ai_report(k, status="업데이트를 한 번 더 받아 주세요")
                self.ai_wait(5)
                continue
            if rb is None:
                rb = self.rb = RealBrowser(DATA)
                self.push()
            if not rb.exe:
                for k in want:
                    if self.ai[k].get("status") != "크롬이나 엣지가 있어야 해요 (못 찾았어요)":
                        self.ai_report(k, status="크롬이나 엣지가 있어야 해요 (못 찾았어요)")
                self.ai_wait(60)
                continue
            lg = self.ai_lg if self.ai_lg in want else None
            if lg:                                    # 로그인 창 모드 (통로 없는 보통 창 — 사용자가 닫으면 바로 읽음)
                if rb.mode != "login":
                    err = rb.start("login", [AI_SITES[lg]["url"]])
                    if err:
                        self.ai_lg = None
                        self.ai_report(lg, status=err)
                        continue
                    self.push()
                elif not rb.running():                # 사용자가 창을 닫음 → 바로 읽기
                    rb.stop()
                    self.ai_lg, self.ai_now = None, True
                    self.ai_report(lg, status="읽는 중…")
                    continue
                self.ai_wait(2)
                continue
            if rb.mode == "login":                    # 로그인 창을 위젯에서 닫음
                rb.stop()
                self.ai_now = True
            if not (self.ai_now or time.time() - last >= EVERY):
                self.ai_wait(3)
                continue
            self.ai_now, last = False, time.time()
            err = rb.start(rb.quiet, ["about:blank"])
            if err:
                for k in want:
                    self.ai_report(k, status=err)
                continue
            for k in want:
                if self.ai_lg or not self.alive:
                    break
                if not self.ai[k].get("rows"):
                    self.ai_report(k, status="읽는 중…")
                rows, st = rb.read(k, cancel=lambda: bool(self.ai_lg) or not self.alive)
                if st == "cancel":
                    break
                if st == "blocked" and rb.quiet == "hidden":
                    rb.quiet = "offscreen"            # 화면 없는 모드를 막는 사이트 → 화면 밖 창으로 바꿔 기억
                    rb.save_cfg(quiet="offscreen")
                    if not rb.start("offscreen", ["about:blank"]):
                        rows, st = rb.read(k)
                if st == "ok":
                    self.ai_report(k, rows=rows)
                elif st == "login":
                    self.ai_report(k, need_login=True, status="로그인이 필요해요 — '로그인' 버튼")
                    if k in self.ai_first and not self.ai_lg:
                        self.ai_lg = k                # 방금 켰으면 로그인 창을 바로 띄움
                elif st == "blocked":
                    self.ai_report(k, status="사이트가 숨은 창을 막았어요 — 잠시 뒤 다시 읽을게요")
                else:
                    self.ai_report(k, status="숫자를 못 읽었어요 (화면이 바뀌었을 수 있어요)")
                self.ai_first.discard(k)
            if rb.mode != "login":
                rb.stop()
            self.push()

    # ── 읽기 ─────────────────────────────
    def beat(self):
        """위젯 본체가 살아 있다는 표시를 5초마다 (긴 읽기 중에도 끊기지 않게 따로 돎)"""
        while self.alive:
            save_json(ALIVE, {"ts": time.time()})
            time.sleep(5)

    def loop(self):
        threading.Thread(target=self.beat, daemon=True).start()
        threading.Thread(target=self.ai_loop, daemon=True).start()
        threading.Thread(target=self.cf_loop, daemon=True).start()
        time.sleep(1.0)
        self.push()
        last = 0
        pet = os.environ.get("MB_PET_PID", "0")
        while self.alive:
            if not _pid_alive(pet):                   # 펫이 꺼졌는데 나만 남으면 끔 (재시작마다 쌓이지 않게)
                self.quit()
                return
            self.poll_procs()
            m = self.main
            if m and m.shown:
                m.watch_login()
                self.kick.wait(3)
                self.kick.clear()
                continue
            if self.nw_shown:                         # NovelAI 로그인 창이 열려 있는 동안: 로그인되면 바로 읽고 창 닫기
                self.read_nai(MAIN, wait=4)
                self.kick.wait(3)
                self.kick.clear()
                continue
            if time.time() - last >= self.every() or self.kick.is_set():
                self.kick.clear()
                last = time.time()
                if self.show["claude"] and m:
                    st = self.st.get(MAIN) or {}
                    m.read_once()
                    st = self.st.get(MAIN) or {}
                    if st.get("need_login") and not st.get("rows") and not st.get("ts") and m.alive:
                        m.show(True)                  # 처음이면 로그인 창을 바로 보여 줌
                if self.show["nai"]:
                    for a in list(self.naccs):
                        self.read_nai(a["id"])
                continue
            self.kick.wait(3)


class Api:
    def __init__(self, w):
        self._w = w

    def refresh(self):
        w = self._w
        for a in w.accounts:
            w.report(a["id"], status="읽는 중…")
            if a["id"] != MAIN:
                w.send(a["id"], "refresh")
        if w.main and w.main.shown:
            try:
                w.main.cw.load_url(USAGE_URL)
            except Exception:
                pass
        w.kick.set()
        w.ai_now = True
        w.ai_kick.set()
        w.cf_kick.set()

    def acc_login(self, aid):
        w = self._w
        if aid == MAIN:
            if w.main:
                w.main.show(not w.main.shown)
        else:
            s = w.st.get(aid) or {}
            if s.get("shown"):
                w.send(aid, "hide")
            else:
                w.spawn(aid, login=True)
        w.kick.set()

    def acc_add(self, name):
        threading.Thread(target=self._w.add_account, args=(name,), daemon=True).start()

    def acc_rename(self, aid, name):
        self._w.rename(aid, name)

    def acc_color(self, aid):
        self._w.recolor(aid)

    def acc_delete(self, aid):
        threading.Thread(target=self._w.delete_account, args=(aid,), daemon=True).start()

    def nai_login(self):
        self._w.show_nw(not self._w.nw_shown)
        self._w.kick.set()

    def set_size(self, k):
        self._w.set_size(str(k))

    def fit(self, h, w=270):
        """화면 내용 높이에 맞춰 창 크기 조절 (켠 항목·줄 수에 따라 달라짐). 끌어서 정한 크기가 있으면 그대로"""
        try:
            if getattr(self._w, "_dragging", False):
                return
            cap = 1000
            try:                                    # 화면(작업 표시줄 뺀) 높이보다 크면 창 안에서 스크롤
                import ctypes, ctypes.wintypes as wt
                r = wt.RECT()
                if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
                    cap = min(4000 if self._w.dims.get(self._w.size) else 1000, int((r.bottom - r.top) / self._w.dpi()) - 16)
            except Exception:
                pass
            w, h = self._w.want(h, w or 270, cap)
            if getattr(self._w, "_h", None) != (w, h):
                self._w._h = (w, h)
                self._w.ui.resize(w, h)
                self._w.keep_in()
        except Exception:
            pass

    def set_opacity(self, pct, hover_full=None):
        w = self._w
        w.opacity = max(30, min(100, int(pct or 100)))
        if hover_full is not None:
            w.hover_full = bool(hover_full)
        sh = load_json(SHOW) or {}
        sh.update(opacity=w.opacity, hover_full=w.hover_full)
        save_json(SHOW, sh)
        w.apply_opacity()

    def drag(self):
        threading.Thread(target=self._w.drag, daemon=True).start()

    def grip(self, side):
        return bool(self._w.grip("".join(c for c in str(side) if c in "lrtb")))

    def sized(self, w, h, side):
        self._w.sized(w, h, str(side))

    def auto_size(self):
        self._w.auto_size()

    def set_zoom(self, z):
        self._w.set_zoom(z)

    def hover(self, on):
        w = self._w
        if w.opacity < 100 and w.hover_full:
            w.apply_opacity(100 if on else None)

    def set_show(self, sh):
        w = self._w
        sh = sh if isinstance(sh, dict) else {}
        new = {k: bool(sh.get(k, w.show.get(k))) for k in ("claude", "nai", "gpt", "gem", "cf")}
        if not any(new.values()):
            new["claude"] = True
        for k in AI_SITES:
            if new.get(k) and not w.show.get(k):
                w.ai_first.add(k)
                w.ai_now = True
        w.show = new
        save_json(SHOW, dict(w.show, opacity=w.opacity, hover_full=w.hover_full, size=w.size, dims=w.dims, zoom=w.zoom))
        w.ai_kick.set()
        w.cf_kick.set()
        if not w.show["claude"]:
            if w.main and w.main.shown:
                w.main.show(False)
            for aid in list(w.procs):                 # Claude 를 끄면 추가 계정 읽기 프로그램도 쉼
                w.send(aid, "quit")
            w.procs.clear()
        if not w.show["nai"] and w.nw_shown:
            w.show_nw(False)
        w.push()
        w.kick.set()                                  # 새로 켠 항목은 바로 읽기

    def nai_token(self, aid, tok):
        tok = (tok or "").strip().strip('"').strip()
        w = self._w
        set_nai_token(aid, tok)
        if tok:
            w.set_nai(aid, {"need_login": True, "status": "토큰 확인 중…"})
            threading.Thread(target=w.read_nai, args=(aid,), daemon=True).start()
        else:
            w.set_nai(aid, {"need_login": True})

    def nai_add(self, name, tok):
        tok = (tok or "").strip().strip('"').strip()
        threading.Thread(target=self._w.nai_add, args=(name, tok), daemon=True).start()

    def nai_rename(self, aid, name):
        self._w.nai_rename(aid, name)

    def nai_color(self, aid):
        self._w.nai_recolor(aid)

    def nai_delete(self, aid):
        threading.Thread(target=self._w.nai_delete, args=(aid,), daemon=True).start()

    def cf_add(self, name, acct, tok):
        tok = (tok or "").strip().strip('"').strip()
        if tok:
            threading.Thread(target=self._w.cf_add, args=(name, acct, tok), daemon=True).start()

    def cf_token(self, aid, tok):
        tok = (tok or "").strip().strip('"').strip()
        set_cf_token(aid, tok)
        self._w.set_cf(aid, {"rows": (self._w.cst.get(aid) or {}).get("rows") or [], "status": "확인 중…" if tok else ""})
        threading.Thread(target=self._w.read_cf, args=(aid,), daemon=True).start()

    def cf_billday(self, aid, day):
        self._w.cf_edit(aid, "bill_day", str(day or "").strip())

    def cf_rename(self, aid, name):
        self._w.cf_edit(aid, "name", name)

    def cf_acct(self, aid, acct):
        self._w.cf_edit(aid, "acct", acct)
        threading.Thread(target=self._w.read_cf, args=(aid,), daemon=True).start()

    def cf_color(self, aid):
        self._w.cf_edit(aid, "color", None)

    def cf_plan(self, aid, plan):
        self._w.cf_edit(aid, "plan", plan)
        threading.Thread(target=self._w.read_cf, args=(aid,), daemon=True).start()

    def cf_delete(self, aid):
        threading.Thread(target=self._w.cf_delete, args=(aid,), daemon=True).start()

    def ai_login(self, k):
        w = self._w
        w.ai_lg = None if w.ai_lg == k else k
        w.push()
        w.ai_kick.set()

    def close(self):
        threading.Thread(target=self._w.quit, daemon=True).start()


class Reader:
    """추가 계정 하나만 읽는 작은 프로그램 (claude_usage.py --acct <id> <창 제목>).
    자기 저장소에 로그인해 두고 숫자를 state.json 에 씀. 위젯 본체가 cmd.json 으로 login/hide/refresh/quit 를 시킴"""

    def __init__(self, webview, aid, title):
        self.wv = webview
        self.aid = aid
        self.dir = acc_dir(aid)
        self.state = dict(blank_state(), **(load_json(os.path.join(self.dir, "state.json")) or {}))
        self.state["shown"] = False
        self.sess = ClaudeSession(webview, title, self.report)
        self.seq = (load_json(os.path.join(self.dir, "cmd.json")) or {}).get("seq", 0)
        self.want_login = False
        c = load_json(os.path.join(self.dir, "cmd.json"))
        if c.get("cmd") == "login" and time.time() - float(c.get("seq") or 0) < 30:
            self.want_login = True                    # 방금 '추가'·'로그인'을 눌러서 켜진 것
        self.alive = True
        self.started = time.time()

    def report(self, rows=None, status=None, need_login=None, who=None):
        s = self.state
        if rows is not None:
            s.update(rows=rows, need_login=False, ts=time.time(), time=datetime.datetime.now().strftime("%H:%M"))
        if need_login is not None:
            s["need_login"] = need_login
            if need_login:
                s.update(rows=s.get("rows") or [] if time.time() - float(s.get("ts") or 0) < 7 * 86400 else [])
        if status is not None:
            s["status"] = status
        if who:
            s["email"], s["who_name"] = who.get("e", ""), who.get("n", "")
        s["shown"] = self.sess.shown
        save_json(os.path.join(self.dir, "state.json"), s)

    def parent_alive(self):
        if not _pid_alive(os.environ.get("MB_WIDGET_PID", "0")):     # 나를 띄운 위젯이 꺼졌으면 나도 끔
            return False
        a = load_json(ALIVE)
        ts = float(a.get("ts") or 0)
        return time.time() - ts < 90 or time.time() - self.started < 90

    def command(self):
        c = load_json(os.path.join(self.dir, "cmd.json"))
        if not c or float(c.get("seq") or 0) <= float(self.seq or 0):
            return None
        self.seq = c.get("seq")
        if c.get("title"):
            self.sess.title = c["title"]
            try:
                if self.sess.cw:
                    self.sess.cw.set_title(c["title"])
            except Exception:
                pass
        return c.get("cmd")

    def quit(self):
        self.alive = False
        self.sess.alive = False
        for w in list(self.wv.windows):
            try:
                w.destroy()
            except Exception:
                pass

    def loop(self):
        time.sleep(1.0)
        if self.want_login:
            self.sess.show(True)
        last = 0
        while self.alive:
            if not self.parent_alive() or not os.path.isdir(self.dir):
                self.quit()
                return
            cmd = self.command()
            if cmd == "quit":
                self.quit()
                return
            if cmd == "login":
                self.sess.show(True)
            elif cmd == "hide":
                self.sess.show(False)
            elif cmd == "refresh":
                last = 0
            if self.sess.shown:
                self.sess.watch_login()
                self.report()
                time.sleep(2)
                continue
            if time.time() - last >= EVERY:
                last = time.time()
                self.sess.read_once()
                continue
            time.sleep(2)



# 사용량 창 안의 WebView2(크롬) 캐시 한도. 숫자만 읽으니 크게 들고 있을 필요 없음 (그냥 두면 1GB 가까이 쌓임)
WEB_CACHE_MB = 50


def trim_web_cache(web):
    """켜기 전에: 스크립트 번역 캐시(Code Cache)는 비우고, 일반 캐시가 한도를 넘었으면 그것도 비움. 로그인·설정은 그대로"""
    import shutil
    for prof in ("Default",):
        base = os.path.join(web, "EBWebView", prof)
        for name in ("Code Cache", "Cache"):
            d = os.path.join(base, name)
            if not os.path.isdir(d):
                continue
            if name == "Cache":
                size = 0
                for root, _, files in os.walk(d):
                    for f in files:
                        try:
                            size += os.path.getsize(os.path.join(root, f))
                        except OSError:
                            pass
                if size <= WEB_CACHE_MB * 2 * 1024 * 1024:
                    continue
            shutil.rmtree(d, ignore_errors=True)


def web_start(webview, loop, web):
    """WebView2 띄우기: 캐시 정리 + 디스크 캐시 한도"""
    try:
        trim_web_cache(web)
    except Exception:
        pass
    args = "--disable-features=ElasticOverscroll --disk-cache-size=%d" % (WEB_CACHE_MB * 1024 * 1024)
    old = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
    if "--disk-cache-size" not in old:
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (old + " " + args).strip()
    kw = dict(private_mode=False, storage_path=web)
    if sys.platform == "win32":
        kw["gui"] = "edgechromium"
    webview.start(loop, **kw)

def reader_main(aid, title):
    import webview
    r = Reader(webview, aid, title)
    os.makedirs(r.dir, exist_ok=True)
    r.sess.make()
    web_start(webview, r.loop, os.path.join(r.dir, "web"))


def main():
    import webview
    if len(sys.argv) >= 3 and sys.argv[1] == "--acct":
        reader_main(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "Claude 로그인 (사용량 위젯 전용)")
        return
    os.makedirs(DATA, exist_ok=True)
    _sweep_others("claude_usage.py")                  # 예전 위젯·계정 읽기 프로그램이 남아 있으면 정리
    w = Widget(webview)
    w.make_ui()
    if w.main:
        w.main.make()
    w.make_nw()
    web_start(webview, w.loop, os.path.join(DATA, "web"))


if __name__ == "__main__":
    main()
