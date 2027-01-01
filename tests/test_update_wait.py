"""업데이트는 받아만 두고 자리 비웠을 때 켜기: 가짜 저장소로 받기 → 그대로 → 바꾸기까지"""
import hashlib
import json
import os
import time
from unittest.mock import patch

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication, QDialog

from minibuddies import updates as up
from minibuddies.controllers import updatewait as uw
from minibuddies.controllers.distribution import DistributionController

qa = QApplication.instance() or QApplication([])
sha = lambda b: hashlib.sha256(b).hexdigest()


@pytest.fixture
def home(tmp_path):
    """설치된 펫(build 1) + 저장소(build 2)"""
    old = {"buddies.py": b"old", "minibuddies/a.py": b"a1", "minibuddies/gone.py": b"x", "chars/lize/0.png": b"p"}
    for k, v in old.items():
        p = tmp_path / k; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(v)
    man = lambda build, files: {"build": build, "version": f"27.01.0{build}.1000", "repo": "x/y", "branch": "main", "files": {k: sha(v) for k, v in files.items()}}
    (tmp_path / "manifest.json").write_text(json.dumps(man(1, old)))
    (tmp_path / "update.json").write_text('{"auto": true}')
    new = {"buddies.py": b"new", "minibuddies/a.py": b"a1", "minibuddies/b.py": b"b", "chars/lize/0.png": b"p"}
    repo = {**new, "manifest.json": json.dumps(man(2, new)).encode()}
    with patch.object(up, "BASE", str(tmp_path)), patch.object(up, "upd_get", lambda r, rel, *a, **k: repo[rel]):
        yield tmp_path, repo, man


class App(DistributionController):
    def __init__(self, **cfg):
        import queue
        self.cfg, self.buddies, self.uiq, self.log, self.said = dict(cfg), [], queue.Queue(), [], []
        self.upd_busy = self.upd_restarting = False; self.upd_msg = ""
        self.idle, self.quiet_now, self.game, self.game_lock, self.restarted = 0, None, False, False, []

    ask_log = lambda self, s: self.log.append(s)
    idle_seconds = lambda self: self.idle
    game_busy = lambda self: self.game
    restart_self = lambda self, why="": self.restarted.append(why)
    force_say = lambda self, b, t, *a, **k: self.said.append(t)
    say_buttons = lambda self, b, btn, life_ms=0: setattr(self, "buttons", dict(btn))

    def drain(self, secs=5):
        t = time.time()
        while (self.upd_busy or not self.uiq.empty()) and time.time() - t < secs:
            try:
                self.uiq.get(timeout=0.02)()
            except Exception:
                pass


def read(home, rel):
    p = home / rel
    return p.read_bytes() if p.exists() else None


def test_quiet_check_only_downloads(home):
    d, repo, _ = home
    a = App(); a.update_tick(); a.drain()
    assert read(d, "buddies.py") == b"old" and read(d, "minibuddies/b.py") is None and read(d, "minibuddies/gone.py") == b"x"
    assert up.upd_ready_load()["need"] == ["buddies.py", "minibuddies/b.py"] and a.upd_ready["n"] == 2 and a.restarted == [] and a.said == []
    since = a.upd_ready["since"]
    a.update_tick(); a.drain(); assert a.upd_ready["since"] == since                      # 또 확인해도 그대로
    a.idle = 599; a.upd_ready_tick(); a.drain(); assert read(d, "buddies.py") == b"old"    # 쓰는 중이면 기다림
    a.idle = 601; a.upd_ready_tick(); a.drain()
    assert read(d, "buddies.py") == b"new" and read(d, "minibuddies/b.py") == b"b" and read(d, "minibuddies/gone.py") is None
    assert a.restarted == ["업데이트"] and a.upd_ready is None and not (d / up.UPD_READY).exists() and not (d / "_update_tmp").exists()
    assert json.loads(read(d, "manifest.json"))["build"] == 2


def test_rests_while_gaming(home):
    a = App(); a.game = True
    with patch("minibuddies.controllers.distribution.QTimer") as t:
        a.update_tick(); a.update_tick(); a.drain(); assert a.upd_ready is None and t.singleShot.call_count == 1      # 20분 뒤 한 번만 예약
        a.game = False; t.singleShot.call_args[0][1](); a.drain(); assert a.upd_ready


def test_waits_for_the_right_time(home):
    a = App(); a.update_tick(); a.drain(); a.idle = 2000
    for k, v, why in (("quiet_now", "meet", "회의 중"), ("focus_phase", "work", "집중 모드"), ("music_on", "곡", "노래"),
                      ("_ask_busy", {"one": True}, "하던 일"), ("_brief_busy", True, "하던 일")):
        setattr(a, k, v); assert a.upd_blocker() == why; setattr(a, k, {} if k == "_ask_busy" else None)
    w = QDialog(); w.show(); assert a.upd_blocker() == "열어 둔 창"; w.close()
    a.game = True; assert a.upd_blocker() == "쓰는 중"                                     # 영상 보는 중일 수 있음
    a.idle = 3601; assert a.upd_blocker() == ""
    a.idle, a.game_lock = 601, True; assert a.upd_blocker() == ""                          # 잠금 화면은 확실히 자리 비움


def test_newer_version_replaces_the_waiting_one(home):
    d, repo, man = home
    a = App(); a.update_tick(); a.drain(); since = a.upd_ready["since"]
    new = {"buddies.py": b"newest", "minibuddies/a.py": b"a2", "chars/lize/0.png": b"p"}
    repo.update(new); repo["manifest.json"] = json.dumps(man(3, new)).encode()
    a.update_tick(); a.drain()
    assert a.upd_ready["build"] == 3 and a.upd_ready_ver() == "27.01.03.1000" and a.upd_ready["since"] == since and read(d, "buddies.py") == b"old"
    a.idle = 700; a.upd_ready_tick(); a.drain()
    assert read(d, "buddies.py") == b"newest" and read(d, "minibuddies/a.py") == b"a2" and read(d, "minibuddies/b.py") is None


def test_broken_download_is_not_used(home):
    d, repo, _ = home
    a = App(); a.update_tick(); a.drain()
    (d / "_update_tmp" / "buddies.py").write_bytes(b"\0\0\0")                              # 저장하다 전원이 나간 것
    a.idle = 700; a.upd_ready_tick(); a.drain()
    assert read(d, "buddies.py") == b"old" and a.restarted == [] and a.upd_ready is None
    a.update_tick(); a.drain(); a.upd_ready_tick(); a.drain()                             # 다음 확인 때 다시 받아서 됨
    assert read(d, "buddies.py") == b"new" and a.restarted == ["업데이트"]


def test_old_way_still_immediate(home):
    d, *_ = home
    a = App(upd_when="now"); 
    with patch("PyQt5.QtCore.QTimer.singleShot", lambda ms, fn: fn()), patch("minibuddies.ui.update_progress.UpdateProgress"):
        a.update_tick(); a.drain()
    assert read(d, "buddies.py") == b"new" and a.restarted == ["업데이트"]


def test_restart_menu_installs_what_is_waiting_even_offline(home):
    d, repo, _ = home
    a = App(); a.update_tick(); a.drain()
    with patch.object(up, "upd_get", side_effect=OSError("offline")), patch("minibuddies.controllers.distribution.QTimer"):
        a.restart_with_update(); a.drain()
    assert read(d, "buddies.py") == b"new" and a.restarted == ["업데이트"]


def test_asks_once_after_three_days(home):
    from types import SimpleNamespace
    a = App(); a.update_tick(); a.drain(); a.buddies = [SimpleNamespace(surface=True, isVisible=lambda: True, bubble=None, char="lize")]
    a.upd_ready_tick(); assert a.said == []
    a.upd_ready["since"] -= 3 * 86400 + 5
    a.upd_ready_tick(); a.upd_ready_tick(); assert len(a.said) == 1 and up.upd_ready_load()["asked"]
    a.buttons["지금 켜기"](); a.drain(); assert a.restarted == ["업데이트"]


def test_nothing_to_change_needs_no_restart(home):
    d, repo, man = home
    files = {"buddies.py": b"old", "minibuddies/a.py": b"a1", "minibuddies/gone.py": b"x", "chars/lize/0.png": b"p"}
    repo["manifest.json"] = json.dumps(man(5, files)).encode()
    a = App(); a.update_tick(); a.drain()
    assert a.upd_ready is None and json.loads(read(d, "manifest.json"))["build"] == 5 and a.restarted == []


def test_next_boot_installs_first(home):
    d, *_ = home
    a = App(); a.update_tick(); a.drain()
    b = App(); ran = []
    b.lock = type("L", (), {"close": lambda s: ran.append("unlock")})()
    with patch.object(uw, "upd_path", up.upd_path), patch.object(uw.subprocess, "Popen", lambda cmd, **k: ran.append(k["env"][uw.BOOT_ENV])):
        assert b.upd_boot_install() is True
        assert read(d, "buddies.py") == b"new" and ran == ["unlock", "1"]
        assert b.upd_boot_install() is False                                            # 표식이 없으니 되풀이 안 함
        a2 = App(); os.environ[uw.BOOT_ENV] = "1"; assert a2.upd_boot_install() is False and uw.BOOT_ENV not in os.environ


def test_why_text():
    from minibuddies.controllers import boots as bt
    import datetime
    log = "23:30:00 quit: 프로그램 종료\n23:34:10 update: 업데이트 완료! v26.12.31.2325 (파일 21개)\n00:10:00 update: 업데이트 완료! v26.12.31.2355 (파일 2개)\n"
    now = datetime.datetime(2027, 1, 2, 1, 0)
    s = bt.seed_from_log(log, now)
    assert [datetime.datetime.fromtimestamp(x["at"]).strftime("%m-%d %H:%M") for x in s] == ["12-31 23:34", "01-01 00:10"]
    c = bt.BootsController(); c.cfg = {"boots": s + [{"at": now.timestamp() - 60, "off": 0, "why": "끔"}]}
    t, bad = c.boots_text(now.timestamp())
    assert "3번 다시 켜졌어요" in t and "업데이트 2번" in t and "끈 것 1번" in t and "튕긴 건 0번" in t and not bad


def test_crash_is_told_apart(tmp_path):
    from minibuddies.controllers import boots as bt
    p = tmp_path / "crash.log"
    p.write_text("\n[2027-01-01 10:00:00] 켜짐\nFatal Python error: Segmentation fault\n\n[2027-01-01 10:05:00] 켜짐\n", encoding="utf-8")
    assert bt.crashed_last(str(p))
    p.write_text("\n[2027-01-01 10:00:00] 켜짐\nWindows fatal exception: code 0x8001010d\n\n[2027-01-01 10:05:00] 켜짐\n", encoding="utf-8")
    assert not bt.crashed_last(str(p))
