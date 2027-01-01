import os
import subprocess
import sys
import time
from types import SimpleNamespace

from minibuddies import procinfo
from minibuddies.controllers.light import LightController, grade


def test_measure_self_and_child_tree():
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
    try:
        time.sleep(0.3)
        mem, cpu, born = procinfo.measure(os.getpid())
        assert mem > 1_000_000 and cpu > 0 and born <= time.time() + 2
        assert p.pid in procinfo.tree(os.getpid(), procinfo.parents())
    finally:
        p.kill(); p.wait()
    assert procinfo.measure(2 ** 30) is None


def test_tree_survives_cycle():
    assert sorted(procinfo.tree(1, {1: 2, 2: 1, 3: 2})) == [1, 2, 3]


def test_grade():
    assert [grade(500, 5), grade(1000, 5), grade(2000, 1), grade(300, 50), grade(300, None)] == ["ok", "mid", "bad", "bad", "ok"]


class Fake(LightController):
    def __init__(self, fps=1, wall=30):
        self.cfg, self.w, self.substeps, self.sent = {"fps": fps}, {"fps": wall}, fps, []
        self.t = SimpleNamespace(setInterval=lambda ms: None)
        self._spix = {"a": 1}

    wcfg = lambda self: self.w
    save_cfg = ask_log = lambda self, *a: None
    wall_set_fps = lambda self, fps: self.sent.append(fps)


def test_light_on_off_restores():
    a = Fake()
    a.light_set(True)
    assert (a.substeps, a.w["fps"], a._spix, a.light_on()) == (2, 15, {}, True)
    a.light_set(True)                                 # 두 번 눌러도 원래 값을 잃지 않음
    a.light_set(False)
    assert (a.substeps, a.w["fps"], a.light_on(), a.sent) == (1, 30, False, [])


def test_light_keeps_lower_and_user_changes():
    a = Fake(fps=3, wall=15)
    a.light_set(True); assert (a.substeps, a.w["fps"]) == (3, 15)
    a.light_set(False); assert (a.substeps, a.w["fps"]) == (3, 15)
    b = Fake()
    b.light_set(True); b.w["fps"] = 60; b.substeps = 3
    b.light_set(False); assert (b.substeps, b.w["fps"]) == (3, 60)
    c = Fake(wall=0)
    c.light_set(True); assert c.w["fps"] == 15
    c.light_set(False); assert c.w["fps"] == 0
