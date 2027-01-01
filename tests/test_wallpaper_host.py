"""배경 재생기: 창이 '떴다' 신호를 먼저 보내 버려도 20초 헛기다리지 않는지"""
import importlib.util
import os
import threading
import time
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_host(tmp_path):
    spec = importlib.util.spec_from_file_location("wallpaper_host_t", os.path.join(ROOT, "wallpaper_host.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    m.LOG = str(tmp_path / "wallpaper_host.log")
    return m


class Ev:
    """pywebview 의 Event 와 같은 동작: 신호가 온 순간 달려 있던 함수만 부르고, 늦게 단 함수는 안 부름"""
    def __init__(self):
        self.items, self.flag = [], threading.Event()

    def set(self):
        for f in list(self.items):
            f()
        self.flag.set()

    def wait(self, t=None):
        return self.flag.wait(t)

    def __iadd__(self, f):
        self.items.append(f)
        return self


class Win:
    def __init__(self):
        self.events = SimpleNamespace(shown=Ev(), loaded=Ev())
        self.native = SimpleNamespace(Handle=SimpleNamespace(ToInt64=lambda: 1234))
        self.dead = False

    def destroy(self):
        self.dead = True


class WV:
    def __init__(self, when):
        self.when, self.made = when, []

    def create_window(self, *a, **k):
        w = Win(); self.made.append(w)
        if self.when == "before":                        # 만들자마자(돌려주기 전에) 떠 버림
            w.events.shown.set()
        elif self.when is not None:
            threading.Timer(self.when, w.events.shown.set).start()
        return w


def ready_secs(m, when):
    h = m.Host(WV(when)); t = time.time()
    slot = h.window("M1", (0, 0, 100, 100))
    assert slot["ready"].wait(5)
    assert slot["hwnd"] == 1234
    return time.time() - t


def test_window_shown_before_listening(tmp_path):
    m = load_host(tmp_path)
    assert ready_secs(m, "before") < 1


def test_window_shown_later(tmp_path):
    m = load_host(tmp_path)
    assert 0.25 < ready_secs(m, 0.3) < 2


def test_late_window_of_dropped_slot_is_closed(tmp_path):
    m = load_host(tmp_path)
    wv = WV(0.3); h = m.Host(wv)
    slot = h.window("M1", (0, 0, 100, 100))
    h.wins.pop("M1")                                     # 기다리다 버린 창이
    assert slot["ready"].wait(5); time.sleep(0.1)
    assert wv.made[0].dead                               # 나중에 떠도 숨은 채 남지 않음
