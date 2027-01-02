"""사용량: 언제까지 쓸 수 있나 (기획안 26탄). 사용량 창(claude_usage.py)과 펫이 같이 씀 — 계산만, 화면은 없음.

- 읽은 값을 서비스·항목마다 14일 모음(history.json, 이 PC 에만)
- 빠르기 = 최근 한 시간에 늘어난 양(초기화로 떨어진 뒤부터만). 한 시간이 안 됐으면 그때까지의 평균.
  풀리는 때가 12시간 넘게 남은 것(주간)·조금씩 차는 것(NovelAI)은 하루 동안의 빠르기로 — 잠깐 몰아 쓴 걸로 겁주지 않게
- '다 써요' 는 풀리는 시각보다 15분 넘게 먼저 닿을 때만
"""

import datetime
import re

KEEP = 14 * 86400
EARLY = 15 * 60
UNIT = ((r"일|days?|d", 86400), (r"시간|hours?|hrs?|hr|h", 3600), (r"분|minutes?|mins?|min|m", 60))
WD = {**{c: i for i, c in enumerate("월화수목금토일")}, **{c: i for i, c in enumerate(("mon", "tue", "wed", "thu", "fri", "sat", "sun"))}}
MON = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"))}


def reset_at(text, now):
    """'3시간 24분 후 초기화' · '(금) 오후 3:00에 초기화' · '1월 5일 오전 9시' · 'Resets in 2 hr 5 min' · 'Resets Fri 3:00 PM' → 그 시각(초). 모르면 None"""
    t = str(text or "").strip().lower()
    if not t:
        return None
    base = datetime.datetime.fromtimestamp(now)
    if re.search(r"후|뒤|\bin\b|남음|left", t):
        sec = 0
        for pat, k in UNIT:
            m = re.search(r"(\d+)\s*(?:%s)(?![a-z])" % pat, t)
            if m:
                sec += int(m.group(1)) * k
        if sec:
            return now + sec
    h = mi = None
    m = re.search(r"(오전|오후|am|pm)?\s*(\d{1,2})(?::(\d\d)|시(?:\s*(\d{1,2})\s*분)?)?\s*(am|pm)?", re.sub(r"\d+\s*월\s*\d+\s*일|(?:%s)[a-z]*\.?\s+\d{1,2},?" % "|".join(MON), " ", t))
    if m and (m.group(1) or m.group(5) or m.group(3) or "시" in m.group(0)):
        h, mi = int(m.group(2)), int(m.group(3) or m.group(4) or 0)
        ap = m.group(1) or m.group(5)
        if ap in ("오후", "pm") and h < 12:
            h += 12
        elif ap in ("오전", "am") and h == 12:
            h = 0
        if h > 23 or mi > 59:
            return None
    day = None
    m = re.search(r"(\d{1,2})\s*월\s*(\d{1,2})\s*일", t) or re.search(r"(%s)[a-z]*\.?\s+(\d{1,2})" % "|".join(MON), t)
    if m:
        try:
            day = datetime.date(base.year, MON.get(m.group(1)) or int(m.group(1)), int(m.group(2)))
            if day < base.date():
                day = day.replace(year=day.year + 1)
        except ValueError:
            return None
    else:
        m = re.search(r"\(?([월화수목금토일])(?:요일|\))", t) or re.search(r"\b(mon|tue|wed|thu|fri|sat|sun)", t)
        if m:
            day = base.date() + datetime.timedelta(days=(WD[m.group(1)] - base.weekday()) % 7)
        elif "내일" in t or "tomorrow" in t:
            day = base.date() + datetime.timedelta(days=1)
    if day is None and h is None:
        return None
    at = datetime.datetime.combine(day or base.date(), datetime.time(h or 0, mi or 0))
    if at <= base:
        at += datetime.timedelta(days=7 if day is not None and "월" not in t[:3] else 1)
    return at.timestamp()


def add(hist, key, pct, ts):
    """읽은 값 하나 모으기. 같은 값이 이어지면 처음과 끝만"""
    h = hist.setdefault(key, [])
    if h and ts <= h[-1][0]:
        return
    if len(h) >= 2 and h[-1][1] == h[-2][1] == pct and ts - h[-2][0] < 1800:
        h[-1][0] = int(ts)
    else:
        h.append([int(ts), pct])
    while h and h[0][0] < ts - KEEP:
        h.pop(0)


def since_drop(pts):
    """마지막으로 떨어진(초기화된) 뒤부터"""
    i = len(pts) - 1
    while i > 0 and pts[i - 1][1] <= pts[i][1]:
        i -= 1
    return pts[max(0, i):]


LONG = 12 * 3600


def span_of(reset, now):
    return 3600 if reset and reset - now <= LONG else 86400


def rate(pts, now, span=3600):
    """한 시간에 몇 % 늘고 있나 (최근 span 초 동안의 평균)"""
    p = since_drop(pts)
    if len(p) < 2:
        return 0.0
    t0 = max(p[0][0], now - span); v0 = p[0][1]
    for a, b in zip(p, p[1:]):                       # 한 시간 전의 값(사이는 이어서 봄)
        if a[0] <= t0 <= b[0]:
            v0 = a[1] + (b[1] - a[1]) * (t0 - a[0]) / max(1, b[0] - a[0])
    took = max(900 if span <= 3600 else 6 * 3600, now - t0)
    return max(0.0, (p[-1][1] - v0) * 3600 / took)


def cast(pct, r, reset, now):
    """{"full": 다 쓰는 시각 또는 None, "warn": 풀리기 15분 넘게 전에 다 씀}"""
    if pct >= 100:
        return {"full": now, "warn": True}
    if r < .02:
        return {"full": None, "warn": False}
    full = now + (100 - pct) / r * 3600
    return {"full": full, "warn": full < (reset - EARLY if reset else now + 7 * 86400)}


def clock(ts, now):
    """오후 9:40 · 내일 오전 2:10 · 화요일 오후 3시"""
    a, b = datetime.datetime.fromtimestamp(ts), datetime.datetime.fromtimestamp(now)
    h = a.hour; t = f"{'오전' if h < 12 else '오후'} {h % 12 or 12}" + (f":{a.minute:02d}" if a.minute else "시")
    d = (a.date() - b.date()).days
    return t if d == 0 else f"내일 {t}" if d == 1 else f"{'월화수목금토일'[a.weekday()]}요일 {t}" if 0 < d < 7 else f"{a.month}월 {a.day}일"


def say(pct, c, r, reset, now, long=False):
    """한 줄 말"""
    if pct >= 100:
        return f"다 썼어요 · {clock(reset, now)}에 풀려요" if reset and reset > now else "다 썼어요"
    if c["warn"]:
        return f"이 속도면 {clock(c['full'], now)}까지"
    if r < (.02 if long else .3):
        return "지금은 거의 안 쓰는 중"
    return "풀릴 때까지 쓸 수 있어요"


def ago(ts, now):
    m = int((now - ts) / 60)
    return f"{m}분 전" if m < 60 else f"{m // 60}시간 전" if m < 1440 else f"{m // 1440}일 전"


def thin(pts, n=36):
    """그림용으로 점 줄이기"""
    return pts if len(pts) <= n else [pts[int(i * (len(pts) - 1) / (n - 1))] for i in range(n)]


def attach(hist, rows, name, ts, now):
    """줄마다 cast 를 붙임. name = '서비스|계정' """
    for r in rows:
        key = f"{name}|{r.get('label')}"
        add(hist, key, int(r.get("pct") or 0), ts)
        pts = hist.get(key, []); rs = reset_at(r.get("reset"), ts)
        if rs is not None and rs < now:
            rs = None
        sp = span_of(rs, now); v = rate(pts, now, sp)
        c = cast(int(r.get("pct") or 0), v, rs, now)
        r["fc"] = {"rate": round(v, 2), "day": sp > 3600, "full": c["full"], "warn": c["warn"], "reset": rs, "say": say(int(r.get("pct") or 0), c, v, rs, now, sp > 3600)}
        r["h"] = thin([p for p in since_drop(pts) if p[0] > now - 7 * 86400])
    return rows
