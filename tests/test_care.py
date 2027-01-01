"""문제 보기: 지난 일·해 없는 신호는 안 보이는지"""
import datetime

from minibuddies.controllers import care


def test_old_and_harmless_crash_lines_are_hidden(tmp_path):
    day = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()
    (tmp_path / "crash.log").write_text(
        "RecursionError: 날짜도 없는 아주 옛날 것\n"
        f"[{day(60)} 01:02:03] 오류 (프로그램은 계속 실행)\nTraceback\n" + '  File "x.py", line 1\n' * 900 + "RecursionError: maximum recursion depth\n"
        f"\n[{day(1)} 03:00:00] 켜짐\nWindows fatal exception: code 0x80010108\n\nThread 0x1 (most recent call first):\n"
        f"[{day(1)} 04:00:00] 오류 (프로그램은 계속 실행)\nValueError: 어제 난 오류\n", encoding="utf-8")
    (tmp_path / "ask.log").write_text("10:00:00 hotkeys: 아직\n10:00:01 hotkeys: 등록 실패 ['lock']\n", encoding="utf-8")
    got = care.problems(str(tmp_path))
    assert [l for f, l, _h in got if f == "crash.log"] == ["ValueError: 어제 난 오류"]
    assert [(l[9:], "단축키" in h) for f, l, h in got if f == "ask.log"] == [("hotkeys: 등록 실패 ['lock']", True)]


def test_access_violation_after_start_mark_is_kept(tmp_path):
    (tmp_path / "crash.log").write_text(f"[{datetime.date.today()} 03:00:00] 켜짐\nWindows fatal exception: access violation\n", encoding="utf-8")
    assert [l for _f, l, _h in care.problems(str(tmp_path))] == ["Windows fatal exception: access violation"]
