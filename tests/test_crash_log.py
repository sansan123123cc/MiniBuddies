"""오류 기록(crash.log): 꽉 차도 계속 적히는지 · 끝없이 도는 오류 하나가 다 차지하지 않는지 · 그런 오류를 내던 옷 갈아입기"""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from minibuddies import runtime
from minibuddies.controllers import boots
from minibuddies.controllers.outfits import OutfitController

ROOT = Path(__file__).resolve().parents[1]


def locked(*_):
    raise PermissionError(32, "다른 프로세스가 파일을 쓰고 있음")          # 윈도우: 누가 열어 둔 파일은 이름을 못 바꿈


def test_full_log_still_records(tmp_path):
    p = tmp_path / "crash.log"
    p.write_bytes(b"old line\n" * 70000)
    with patch.object(runtime, "CRASH_LOG", str(p)), patch.object(os, "replace", locked), open(p, "a", encoding="utf-8") as fault:
        runtime._crash_write("\n[2027-01-02 05:36:00] 켜짐\n")
        fault.write("Fatal Python error: Segmentation fault\n"); fault.flush()       # 튕김 기록은 먼저 열어 둔 쪽으로 들어옴
        runtime._crash_write("\n[2027-01-02 06:00:00] 켜짐\n")
    assert p.read_text(encoding="utf-8").endswith("old line\n\n[2027-01-02 05:36:00] 켜짐\nFatal Python error: Segmentation fault\n"
                                                  "\n[2027-01-02 06:00:00] 켜짐\n")
    assert p.stat().st_size < runtime.CRASH_KEEP + 1024
    assert (tmp_path / "crash.log.old").stat().st_size == 630000                     # 줄이기 전 것은 통째로 남음
    assert boots.crashed_last(str(p))


def test_records_even_if_it_cannot_shrink(tmp_path):
    p = tmp_path / "crash.log"
    p.write_bytes(b"old line\n" * 70000)
    (tmp_path / "crash.log.old").mkdir()                                             # 옛 기록을 둘 수 없음
    with patch.object(runtime, "CRASH_LOG", str(p)):
        runtime._crash_write("새 오류\n")
    assert p.read_text(encoding="utf-8").endswith("old line\n새 오류\n") and p.stat().st_size > 630000


def test_endless_loop_is_kept_short(tmp_path):
    def ping(n):
        return pong(n)

    def pong(n):
        return ping(n)
    p = tmp_path / "crash.log"
    with patch.object(runtime, "CRASH_LOG", str(p)), patch.object(runtime, "_crash_seen", {}):
        try:
            ping(1)
        except RecursionError as e:
            runtime._excepthook(type(e), e, e.__traceback__)
        try:
            {}["짧은 오류"]
        except KeyError as e:
            runtime._excepthook(type(e), e, e.__traceback__)
    t = p.read_text(encoding="utf-8")
    assert "in ping" in t and "줄 뺌" in t and "RecursionError" in t and len(t) < 20000
    assert t.rstrip().endswith("KeyError: '짧은 오류'") and t.count("줄 뺌") == 1


def test_real_crash_lands_in_a_full_log(tmp_path):
    """진짜 프로세스: 꽉 찬 기록 → 켜짐 → 튕김 → 다시 켜짐. 튕긴 걸 알아보는지"""
    p = tmp_path / "crash.log"
    p.write_bytes(b"old line\n" * 70000)
    code = ("import sys, faulthandler; sys.path.insert(0, %r)\nfrom minibuddies import runtime as r\nr.CRASH_LOG = %r\n"
            "r.install_crash_handlers()\n" % (str(ROOT), str(p)))
    assert subprocess.run([sys.executable, "-c", code + "faulthandler._sigabrt()"], capture_output=True).returncode != 0
    subprocess.run([sys.executable, "-c", code], check=True)
    assert boots.crashed_last(str(p)) and p.read_text(encoding="utf-8").count("켜짐") == 2


def wardrobe(state, surface=True):
    a = OutfitController()
    b = SimpleNamespace(char="scarlet", state=state, surface=surface, cx=0, fy=0, S=100, said=[], update=lambda: None)
    b.say = lambda t, *_: b.said.append(t)
    a.outfits = {"scarlet": {"basic": {"dir": ""}, "hongbuk": {"dir": ""}}}
    a.chars = {"scarlet": {"dir": str(ROOT / "chars" / "scarlet")}}
    a.outfit, a.cfg, a.buddies, a.save_cfg = {"scarlet": "basic"}, {}, [b], lambda: None
    a.apply_outfit = lambda base, of: a.outfit.update({base: of})
    return a, b


def test_changing_clothes_during_group_play_does_not_loop():
    for state in ("group", "gather", "train"):
        a, b = wardrobe(state)
        a.set_outfit("scarlet", "hongbuk")                                           # 옷 메뉴·알아서 갈아입기
        assert a.outfit["scarlet"] == "hongbuk" == a.cfg["outfit"]["scarlet"] and len(b.said) == 1
        assert a.transform("scarlet") and a.outfit["scarlet"] == "basic"             # 메뉴의 '변신 풀기'


def test_transform_without_frames_does_not_loop():
    a, _b = wardrobe("idle")
    a.chars["scarlet"]["dir"] = str(ROOT / "없는 폴더")
    a.set_outfit("scarlet", "hongbuk")
    assert a.outfit["scarlet"] == "hongbuk"
