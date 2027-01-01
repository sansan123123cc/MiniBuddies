"""관심사 브리핑 자료 (기획안 6탄 ②) — 창 없이 계산만: Claude 대답을 칸으로 나누기 · 날짜별 파일 · 앉는 시각 · 한도 풀리는 시각.

브리핑/2027-01-02.json : {"v":1, "day", "at": 찾은 시각, "keys": [관심사], "short": 한 줄, "items": [소식], "quiet": [새 소식 없는 관심사],
                          "seen": 봤는지, "bell": {소식 id: 알림 시각}, "more": {id: 더 찾아본 글}, "like": {id: "more"|"less"}}
  소식 = {"id", "topic": 관심사, "title", "line", "detail", "date": "YYYY-MM-DD"|"", "until": 그날까지인지, "code": 쿠폰, "url", "official", "follow"}
브리핑/2027-01-02.txt  : 사람이 읽는 글 (예전과 같은 모양 — 겹치는 소식 빼기에도 씀)
"""

import datetime
import hashlib
import json
import os
import re
import statistics
from urllib.parse import urlsplit

CUT = 5 * 60                     # 하루를 새벽 5시에 자름 (새벽까지 깨어 있는 사람의 '첫 앉음'이 섞이지 않게)
SIT_DAYS, SIT_MIN = 14, 3        # 2주 치만 · 사흘 치는 모여야 씀


# ── 관심사 ──
def topic_tag(key):
    """'챗지피티, 클로드 등 LLM 소식' → 'LLM', '호요버스 게임 관련 소식' → '호요버스'"""
    s = re.sub(r"\s*(관련)?\s*(소식|뉴스|이야기|정보)\s*$", "", str(key).strip())
    if "등 " in s:
        s = s.split("등 ", 1)[1]
    elif "," in s:
        s = s.split(",", 1)[0]
    return (re.sub(r"\s+게임$", "", s).strip() or str(key).strip())[:12]


def host_of(url):
    try:
        h = urlsplit(url).hostname or ""
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


# ── Claude 대답 읽기 ──
def _clean(v, n):
    return re.sub(r"\s+", " ", re.sub(r"[*`#]", "", str(v or ""))).strip()[:n]


def good_date(v, today):
    """오늘부터 1년 안의 날짜만 (지난 날짜·엉뚱한 해는 버림)"""
    try:
        d = datetime.date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return ""
    return d.isoformat() if 0 <= (d - today).days <= 366 else ""


def _objects(text):
    """글 속의 JSON 물건들 — 한 줄에 하나든, 목록이든, 줄을 나눠 썼든"""
    dec, i = json.JSONDecoder(), 0
    while True:
        i = text.find("{", i)
        if i < 0:
            return
        try:
            obj, i = dec.raw_decode(text, i)
            yield obj
        except ValueError:
            i += 1


def parse(out, keys, today):
    """Claude 가 준 글 → {"short", "items", "quiet"}. 칸이 하나도 없으면 items 가 빔 (그땐 글로 보여 줌)"""
    short, body = "", out
    m = re.search(r"===SHORT===\s*(.*?)\s*===(?:ITEMS|FULL)===\s*(.*)", out, re.S)
    if m:
        short, body = m.group(1), m.group(2)
    items, none, seen = [], set(), set()
    for j in _objects(body):
        if not isinstance(j, dict):
            continue
        try:
            t = keys[int(j.get("topic")) - 1] if int(j.get("topic")) > 0 else None
        except (TypeError, ValueError, IndexError):
            t = next((k for k in keys if str(j.get("topic") or "")[:4] and str(j.get("topic"))[:4] in k), None)
        if t is None:
            continue
        if j.get("none"):
            none.add(t); continue
        title = _clean(j.get("title"), 70)
        url = str(j.get("url") or "").strip()
        url = url if re.match(r"https?://[^\s\"'<>]+$", url) else ""
        if not title:
            continue
        nid = hashlib.sha1((title + url).encode("utf-8")).hexdigest()[:8]
        if nid in seen:
            continue
        seen.add(nid)
        date = good_date(j.get("date"), today)
        items.append({"id": nid, "topic": t, "title": title, "line": _clean(j.get("line"), 140), "detail": _clean(j.get("detail"), 900),
                      "date": date, "until": bool(date and j.get("until")), "code": _clean(j.get("code"), 40) if re.match(r"[\w-]{4,40}$", str(j.get("code") or "").strip()) else "",
                      "url": url, "official": bool(j.get("official", True)), "follow": bool(j.get("follow"))})
    has = {x["topic"] for x in items}
    quiet = [k for k in keys if k not in has] if items or none else []
    return {"short": _clean(short, 260), "items": items, "quiet": quiet}


def to_text(rec):
    """칸으로 나눈 소식 → 예전 모양의 글"""
    out = []
    for k in rec["keys"]:
        rows = [x for x in rec["items"] if x["topic"] == k]
        out.append(f"■ {k}")
        for x in rows:
            d = f" ({x['date']}{'까지' if x['until'] else ''})" if x["date"] else ""
            code = f" 코드: {x['code']}" if x["code"] else ""
            out.append("- " + ("(후속) " if x["follow"] else "") + f"{x['title']}{d}. {x['detail'] or x['line']}{code}" + (f" (출처: {x['url']})" if x["url"] else ""))
        if not rows:
            out.append("- 새 소식 없음")
        out.append("")
    return "\n".join(out).strip()


# ── 날짜별 파일 ──
def load(folder, day):
    """그날 자료. 칸으로 나눈 것이 없으면(예전 것) None"""
    try:
        with open(os.path.join(folder, day + ".json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("items"), list) else None
    except (OSError, ValueError):
        return None


def save(folder, rec):
    p = os.path.join(folder, rec["day"] + ".json")
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(rec, f, ensure_ascii=False, indent=1)
    os.replace(p + ".tmp", p)


def merge(old, new):
    """같은 날 다시 받으면: 예전 것 뒤에 새로 찾은 것만 (눌러 둔 것도 그대로)"""
    if not old:
        return new
    have = {x["id"] for x in old["items"]}
    out = dict(old, **{k: new[k] for k in ("at", "short", "keys") if new.get(k)})
    fresh = [dict(x, new=True) for x in new["items"] if x["id"] not in have]
    out["items"] = fresh + [{k: v for k, v in x.items() if k != "new"} for x in old["items"]]
    got = {x["topic"] for x in out["items"]}
    out["quiet"] = [k for k in new["keys"] if k not in got]
    out["seen"] = False
    return out


def days(folder):
    """브리핑이 있는 날 (새것부터)"""
    try:
        return sorted({f[:10] for f in os.listdir(folder) if re.match(r"\d{4}-\d\d-\d\d\.(txt|json)$", f)}, reverse=True)
    except OSError:
        return []


# ── 보이는 글 ──
def part_of_day(h):
    return "밤" if h == 0 else "새벽" if h < 6 else "아침" if h < 11 else "낮" if h < 13 else "오후" if h < 17 else "저녁" if h < 21 else "밤"


def hour_text(t):
    """20:00 → '저녁 8시', 21:30 → '밤 9시 반'"""
    h12 = t.hour % 12 or 12
    return f"{part_of_day(t.hour)} {h12}시" + (" 반" if t.minute == 30 else f" {t.minute}분" if t.minute else "")


def day_text(d, today):
    n = (d - today).days
    return {0: "오늘", 1: "내일", 2: "모레", -1: "어제"}.get(n, f"{d.month}월 {d.day}일")


def when_day(t, now):
    """그 시각의 날 이름 — 밤 12시는 그 전날 밤으로 ('오늘 밤 12시')"""
    return day_text((t - datetime.timedelta(hours=1)).date() if t.hour == 0 else t.date(), now.date())


def due_text(x, today):
    """(날짜 딱지 글, 급한지)"""
    d = datetime.date.fromisoformat(x["date"]); n = (d - today).days
    w = {0: "오늘", 1: f"내일({d.month}월 {d.day}일)"}.get(n, f"{d.month}월 {d.day}일")
    return w + ("까지" if x["until"] else ""), n <= 1


def split(rec, today):
    """(챙길 것: 날짜 있는 것, 가까운 날부터 · 새 소식: 나머지)"""
    due = [x for x in rec["items"] if x.get("date") and x["date"] >= today.isoformat()]
    return sorted(due, key=lambda x: (x["date"], not x["until"])), [x for x in rec["items"] if x not in due]


def remind_at(x, now, sit=None):
    """'알려 줘' 시각: 시작하는 날은 그날, 마감은 하루 전 — 늘 앉는 시각 조금 뒤에. 이미 지났으면 한 시간 뒤"""
    d = datetime.date.fromisoformat(x["date"])
    clock = (datetime.datetime.min + datetime.timedelta(minutes=(sit if sit is not None else 20 * 60) + 10)).time()
    for day in ((d - datetime.timedelta(days=1), d) if x["until"] else (d,)):
        t = datetime.datetime.combine(day, clock)
        if t > now + datetime.timedelta(minutes=10):
            return t
    return min(now + datetime.timedelta(hours=1), datetime.datetime.combine(now.date(), datetime.time(23, 55))) if now.hour < 23 else now + datetime.timedelta(minutes=20)


def remind_text(x, t):
    """알림이 울릴 때 할 말"""
    d = datetime.date.fromisoformat(x["date"])
    when = day_text(d, t.date()) + ("까지예요!" if x["until"] else "이에요!")
    return f"{x['title']} — {when}" + (f" 코드 {x['code']}" if x["code"] else "")


def josa(w, a, b):
    """받침이 있으면 a, 없으면 b (한글이 아니면 b)"""
    c = ord(w[-1]) - 0xAC00 if w else -1
    return w + (a if 0 <= c < 11172 and c % 28 else b)


def at_text(t, now, short=False):
    """알림이 울릴 때: '오늘 저녁 8시' · '1월 13일 저녁 8시' (short 면 다른 날은 날짜만)"""
    if short and t.date() != now.date():
        return day_text(t.date(), now.date())
    return f"{when_day(t, now)} {hour_text(t.replace(minute=0) if t.minute < 15 else t)}"


# ── 앉는 시각 배우기 ──
def first_sits(sits, now):
    """최근 2주, 날마다 처음 앉은 시각 (새벽 5시부터 센 분)"""
    first = {}
    for s in sorted(sits or []):
        t = datetime.datetime.fromtimestamp(s)
        if not 0 <= (now - t).total_seconds() <= SIT_DAYS * 86400:
            continue
        u = t - datetime.timedelta(minutes=CUT)
        first.setdefault(u.date(), u.hour * 60 + u.minute)
    return list(first.values())


def sit_minute(sits, now):
    """늘 앉는 시각 (자정부터 센 분). 사흘 치가 안 되면 None"""
    f = first_sits(sits, now)
    return (int(statistics.median(f)) + CUT) % 1440 if len(f) >= SIT_MIN else None


# ── Claude 한도 ──
MON = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def limit_of(err, now):
    """Claude 가 '한도를 다 썼다'고 한 글이면 (풀리는 시각 또는 None, '주간'|'5시간'|''), 아니면 None"""
    s = str(err or "")
    if not re.search(r"(usage|weekly|session|5-hour|opus|sonnet|hour|daily)[\w ]*limit|limit reached|hit your [\w -]*limit", s, re.I):
        return None
    what = "주간" if re.search(r"week", s, re.I) else "5시간" if re.search(r"session|5-hour|hour", s, re.I) else ""
    m = re.search(r"\|(\d{10})\b", s)
    if m:
        return datetime.datetime.fromtimestamp(int(m.group(1))), what
    m = re.search(r"resets?\s+(?:at\s+|on\s+)?(?:([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:,)?\s+(?:at\s+)?)?(\d{1,2})(?::(\d\d))?\s*(am|pm)", s, re.I)
    if not m:
        return None, what
    try:
        h = int(m.group(3)) % 12 + (12 if m.group(5).lower() == "pm" else 0)
        t = now.replace(hour=h, minute=int(m.group(4) or 0), second=0, microsecond=0)
        if m.group(1):
            t = t.replace(month=MON[m.group(1).lower()], day=int(m.group(2)))
            if t < now - datetime.timedelta(days=2):
                t = t.replace(year=t.year + 1)
        elif t <= now:
            t += datetime.timedelta(days=1)
    except (KeyError, ValueError):
        return None, what
    return t, what
