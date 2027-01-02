"""사용량: 언제까지 쓸 수 있나 (기획안 26탄)"""
import datetime as dt

import usage_cast as uc

T = lambda *a: dt.datetime(2027, 1, 2, *a).timestamp()          # 토요일
S = lambda x: dt.datetime.fromtimestamp(x).strftime("%m-%d %H:%M") if x else None


def test_reset_words():
    n = T(20, 0)
    for t, want in (("3시간 24분 후 초기화", "01-02 23:24"), ("45분 후 초기화", "01-02 20:45"), ("(금) 오후 3:00에 초기화", "01-08 15:00"), ("월요일 오전 9시에 초기화", "01-04 09:00"),
                    ("Resets in 2 hr 5 min", "01-02 22:05"), ("Resets Fri 3:00 PM", "01-08 15:00"), ("resets Jan 5, 3pm", "01-05 15:00"), ("1월 5일 오전 9:00에 초기화", "01-05 09:00"),
                    ("초기화: 오후 11:30", "01-02 23:30"), ("오전 2:00에 초기화", "01-03 02:00"), ("다음 1% 충전까지 12분", None), ("", None), ("초기화", None)):
        assert S(uc.reset_at(t, n)) == want, t


def test_rate_uses_last_hour_and_ignores_reset():
    n = T(20, 0); p = [[T(15), 80], [T(17), 5], [T(19), 20], [T(19, 30), 30], [T(20), 40]]
    assert uc.since_drop(p)[0][1] == 5 and uc.rate(p, n) == 20
    assert uc.rate([[T(19, 50), 10], [T(20), 20]], n) == 40          # 15분보다 짧으면 15분으로 쳐서 튀지 않게
    assert uc.rate([[T(20), 20]], n) == 0
    w = [[n - 86400, 30], [n - 3600, 40], [n, 44]]                   # 주간: 잠깐 몰아 써도 하루 평균으로
    assert uc.span_of(n + 5 * 86400, n) == 86400 and uc.span_of(n + 7200, n) == 3600 and round(uc.rate(w, n, 86400) * 24) == 14


def test_cast():
    n = T(20, 0)
    assert uc.cast(60, 20, T(21), n)["warn"] is False and uc.cast(60, 20, T(23), n) == {"full": T(22), "warn": True}
    assert uc.cast(60, 20, T(22, 10), n)["warn"] is False           # 15분 안 차이면 말 안 함
    assert uc.cast(100, 0, None, n)["warn"] is True and uc.cast(50, 0, None, n)["full"] is None


def test_words():
    n = T(20, 0); c = lambda p, r, rs: uc.say(p, uc.cast(p, r, rs, n), r, rs, n)
    assert c(60, 20, T(23)) == "이 속도면 오후 10시까지" and c(60, 5, T(23)) == "풀릴 때까지 쓸 수 있어요"
    assert c(100, 5, T(23, 5)) == "다 썼어요 · 오후 11:05에 풀려요" and c(30, 0, T(23)) == "지금은 거의 안 쓰는 중"
    assert uc.clock(T(20) + 86400, n) == "내일 오후 8시" and uc.ago(n - 3 * 3600, n) == "3시간 전"


def test_attach_keeps_fourteen_days_and_reads_twice_safely():
    n = T(20, 0); h = {}
    for d in range(20):
        uc.add(h, "Claude|main|세션", d, n - (20 - d) * 86400)
    assert min(p[0] for p in h["Claude|main|세션"]) >= n - 15 * 86400
    r = uc.attach(h, [{"label": "세션", "pct": 50, "reset": "2시간 후 초기화"}], "Claude|main", n, n)[0]; k = len(h["Claude|main|세션"])
    uc.attach(h, [dict(r)], "Claude|main", n, n + 60); assert len(h["Claude|main|세션"]) == k and r["fc"]["reset"] == n + 7200 and r["h"]
    for m in range(5):
        uc.add(h, "x", 7, n + m * 300)
    assert len(h["x"]) == 2
