"""달력 위젯용 일정 가져오기 — iCal(.ics) 주소 (구글·네이버 캘린더 둘 다 됨, 읽기만).

구글 캘린더: 설정 › (내 캘린더) › 캘린더 통합 › 'iCal 형식의 비공개 주소'
네이버 캘린더: 환경설정 › 캘린더 관리 › (캘린더) › 'iCal 주소' (또는 '캘린더 구독 주소')
주소는 이 PC 설정 파일에만 저장, 공유용(배포)에는 안 담김.

반복 일정은 매일·매주·매월·매년(INTERVAL·COUNT·UNTIL·BYDAY 일부)만 펼침.
"""

import datetime as dt
import re
import ssl
import urllib.request

WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def fetch(url, timeout=15):
    url = url.strip()
    if url.startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    req = urllib.request.Request(url, headers={"User-Agent": "MiniBuddies/1.0"})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
        return r.read().decode("utf-8", "replace")


def _unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text).splitlines()


def _parse_dt(val, params):
    """→ (datetime 현지 시각, 하루 종일 여부)"""
    val = val.strip()
    if "VALUE=DATE" in params and len(val) == 8 or re.fullmatch(r"\d{8}", val):
        return dt.datetime.strptime(val[:8], "%Y%m%d"), True
    z = val.endswith("Z")
    t = dt.datetime.strptime(val.rstrip("Z")[:15], "%Y%m%dT%H%M%S")
    if z:
        t = t.replace(tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
    return t, False


def parse(text):
    """→ [{"title", "start", "end", "allday", "rrule", "exdates"}]"""
    out, cur = [], None
    for line in _unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {"title": "", "start": None, "end": None, "allday": False, "rrule": "", "exdates": set()}
        elif line == "END:VEVENT":
            if cur and cur["start"]:
                out.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            head, val = line.split(":", 1)
            name, _, params = head.partition(";")
            name = name.upper()
            try:
                if name == "SUMMARY":
                    cur["title"] = val.replace("\\,", ",").replace("\\n", " ").replace("\\;", ";")
                elif name == "DTSTART":
                    cur["start"], cur["allday"] = _parse_dt(val, params)
                elif name == "DTEND":
                    cur["end"], _ = _parse_dt(val, params)
                elif name == "RRULE":
                    cur["rrule"] = val
                elif name == "EXDATE":
                    for v in val.split(","):
                        cur["exdates"].add(_parse_dt(v, params)[0].date())
            except ValueError:
                pass
    return out


def _add_months(d, n):
    m = d.month - 1 + n
    y = d.year + m // 12
    m = m % 12 + 1
    try:
        return d.replace(year=y, month=m)
    except ValueError:
        return None


def expand(events, start, end):
    """[start, end) 안에 드는 일정 (반복 펼침) → [(시작, 제목, 하루 종일)] 시간순"""
    res = []
    for e in events:
        s = e["start"]
        dur = (e["end"] - s) if e["end"] else dt.timedelta(0)
        r = dict(kv.split("=", 1) for kv in e["rrule"].split(";") if "=" in kv) if e["rrule"] else {}
        freq = r.get("FREQ")
        if not freq:
            if s < end and s + dur >= start:
                res.append((s, e["title"], e["allday"]))
            continue
        step = int(r.get("INTERVAL", "1") or 1)
        count = int(r["COUNT"]) if r.get("COUNT", "").isdigit() else None
        until = None
        if r.get("UNTIL"):
            try:
                until = _parse_dt(r["UNTIL"], "")[0]
            except ValueError:
                pass
        byday = [WD[x[-2:]] for x in r.get("BYDAY", "").split(",") if x[-2:] in WD] if freq == "WEEKLY" else []
        n, k, t = 0, 0, s
        while k < 2000:
            k += 1
            cands = [t]
            if byday:
                monday = t - dt.timedelta(days=t.weekday())
                cands = sorted(monday + dt.timedelta(days=d) for d in byday)
                cands = [c for c in cands if c >= s]
            stop = False
            for c in cands:
                if until and c > until or count is not None and n >= count:
                    stop = True; break
                n += 1
                if c.date() not in e["exdates"] and c < end and c + dur >= start:
                    res.append((c, e["title"], e["allday"]))
            if stop or t >= end:
                break
            if freq == "DAILY":
                t = t + dt.timedelta(days=step)
            elif freq == "WEEKLY":
                t = t + dt.timedelta(weeks=step)
            elif freq == "MONTHLY":
                t = _add_months(t, step) or t + dt.timedelta(days=31 * step)
            elif freq == "YEARLY":
                t = _add_months(t, 12 * step) or t + dt.timedelta(days=365 * step)
            else:
                break
    res.sort(key=lambda x: x[0])
    return res
