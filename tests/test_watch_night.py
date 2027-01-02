"""다 되면 알려 줘(18탄) · 잘 자(13탄)"""
import datetime as dt
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from appkit import Kit, wait
from PyQt5.QtCore import QPoint, QRect

from minibuddies.controllers import night as ng, watch as wt
from minibuddies.controllers.watch import Job, short, title_pct

WIN = {"hwnd": 5, "title": "31% - 그림 뽑기 - ComfyUI", "exe": "python.exe", "pid": 77, "rect": (0, 0, 800, 600)}


class World:
    BROWSER = ("whale.exe",)

    def __init__(self):
        self.files, self.t, self.cpu, self.up, self.hide, self.wins = [], WIN["title"], 0.0, True, False, [WIN]
    downloads = lambda s: list(s.files)
    title = lambda s, h: s.t
    alive = lambda s, h: s.up
    hidden = lambda s, h: s.hide
    pid_alive = lambda s, p: s.up
    cpu_secs = lambda s, p: s.cpu if s.up else None
    windows = lambda s: s.wins
    under = lambda s, x, y: s.wins[0] if s.wins else None
    front = lambda s, h: None


class JobTest(unittest.TestCase):
    def run_job(self, j, W, steps, grab=None):
        """steps = [(초, 바꿀 것)] — 2초마다 보다가 처음 나온 말과 그때"""
        t, out = 1000.0, None
        for secs, change in steps:
            change and change(W)
            for _ in range(int(secs / 2)):
                t += 2; out = j.look(t, W, grab)
                if out:
                    return out, t - 1000
        return None, t - 1000

    def test_names(self):
        self.assertEqual(short(WIN), "그림 뽑기"); self.assertEqual(title_pct("받는 중 (62.5 %) x"), 62.5); self.assertIsNone(title_pct("100일 기념")); self.assertIsNone(title_pct("250%"))

    def test_file_done_when_marker_is_gone(self):
        W = World(); W.files = [("a.crdownload", 100), ("b.part", 5)]; j = Job("file", "받는 것", 1000, files=dict(W.files))
        out, t = self.run_job(j, W, [(20, None), (20, lambda w: w.files.pop(0)), (10, lambda w: w.files.clear()), (60, None)])
        self.assertEqual(out, ("done", True)); self.assertTrue(68 <= t <= 74, t)
        W.files = [("a.crdownload", 100)]; j = Job("file", "x", 1000, files=dict(W.files)); self.assertEqual(self.run_job(j, W, [(700, None)])[0], ("stuck", False))
        W.files = [("other.part", 1)]; self.assertEqual(self.run_job(Job("file", "x", 1000, files={"a.part": 1}), W, [(40, None)])[0], ("done", True))      # 나중에 시작한 것은 상관없음

    def test_title(self):
        W = World(); j = Job("title", "그림", 1000, win=WIN)
        def go(w): w.t = "90% - 그림"
        def end(w): w.t = "ComfyUI"
        out, _t = self.run_job(j, W, [(60, None), (60, go), (60, end)]); self.assertEqual(out, ("done", True)); self.assertEqual(j.pct, 90)

    def test_idle_is_only_maybe(self):
        W = World(); j = Job("idle", "변환", 1000, win=WIN); tick = {"v": 1.5}
        cpu = lambda p: setattr(W, "cpu", W.cpu + tick["v"]) or W.cpu
        W.cpu_secs = cpu
        def rest(w): tick["v"] = .01
        out, t = self.run_job(j, W, [(300, None), (100, rest)]); self.assertEqual(out, ("done", False)); self.assertTrue(355 <= t <= 365, t)
        W.cpu_secs = lambda p: None; self.assertEqual(Job("idle", "x", 1000, win=WIN).look(1002, W), ("done", True))

    def test_area_waits_for_a_change_first(self):
        W = World(); pic = {"v": [0] * 9}; j = Job("area", "대답", 1000, win=WIN, area=QRect(0, 0, 50, 50)); g = lambda r: list(pic["v"])
        self.assertIsNone(self.run_job(j, W, [(120, None)], g)[0])                                      # 처음부터 가만히면 아직 시작 전
        n = {"i": 0}
        def moving(r): n["i"] += 1; return [n["i"] * 20 % 250] * 9
        self.assertIsNone(self.run_job(j, W, [(30, None)], moving)[0])
        W.hide = True; self.assertIsNone(self.run_job(j, W, [(60, None)], g)[0]); self.assertIn("내려가", j.text); W.hide = False
        self.assertEqual(self.run_job(j, W, [(60, None)], g)[0], ("done", False))

    def test_closed_window(self):
        W = World(); W.up = False; self.assertEqual(Job("title", "x", 0, win=WIN).look(2, W), ("closed", False)); self.assertEqual(Job("exit", "x", 0, win=WIN).look(2, W), ("done", True))


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa", "fern"], max_on=2, size=120); cls.app = cls.kit.app; cls.ps = [patch.object(type(cls.app), "idle_seconds", lambda s: cls.idle), patch.object(ng, "power", lambda h: cls.off.append(h))]
        for p in cls.ps:
            p.start()

    @classmethod
    def tearDownClass(cls):
        for p in cls.ps:
            p.stop()
        cls.kit.stop()

    def setUp(self):
        a = self.app; type(self).idle, type(self).off = 5, []; a.W = World(); a.jobs = []; a.night = None; a.cfg.update(watch_asks=0, night=None, attend=None); a.said = []
        self.p = patch.object(type(a), "force_say", lambda s, b, t, *x, **k: (a.said.append(t), b.say(t, 999, force=True))); self.p.start()
        self.q = patch.object(type(a), "say_buttons", lambda s, b, btn, **k: setattr(a, "btn", dict(btn))); self.q.start()
        for b in a.buddies:
            b.drop_rope(); b.stand_on(b.surfaces()[-1]); b.set("idle", 9999)

    def tearDown(self):
        self.p.stop(); self.q.stop(); a = self.app
        if a.night_win is not None:
            try:
                a.night_win.close()
            except RuntimeError:
                pass
        a.nt_.stop(); a.wt_.stop(); a.wb_.stop()

    def test_drop_on_a_window_asks_three_times(self):
        a = self.app; b = a.buddies[0]
        for k in range(5):
            a.watch_drop(b, QPoint(50, 50)); wait(520)
        self.assertEqual(len([t for t in a.said if "끝나면 알려" in t]), 3)
        a.btn["응, 알려 줘"](); self.assertEqual(a.jobs[0].kind, "title"); self.assertEqual(a.watch_row()[1], "지켜보는 중 1")
        a.W.t = "ComfyUI"; a.watch_tick(); a.jobs[0].calm -= 30; a.watch_tick(); self.assertEqual(a.jobs, []); self.assertIn("끝났", a.said[-1]); self.assertIn("창 보기", a.btn); self.assertIsNone(a.watch_row())

    def test_maybe_can_be_sent_back(self):
        a = self.app; j = Job("idle", "변환", time.time(), win=WIN); a.watch_add(j); a.watch_say(j, "done", False)
        self.assertIn("끝난 것 같", a.said[-1]); a.btn["아직이야"](); self.assertEqual((a.jobs, j.need), ([j], 120)); self.assertEqual(a.upd_blocker() and True, True)

    def test_at_most_five(self):
        a = self.app; a.jobs = [Job("exit", str(i), 0, win=WIN) for i in range(5)]; a.watch_offer(WIN, a.buddies[0]); self.assertEqual(len(a.jobs), 5); self.assertNotIn("응, 알려 줘", getattr(a, "btn", {}) if a.said else {})

    def pick(self, how, waits=(), dos=()):
        self.app.night_go(how, list(waits), set(dos))

    def test_waits_counts_and_turns_off(self):
        a = self.app; f = ng.Wait("file", "받는 것 1개", ["a.part"]); now = [time.time()]
        with patch.object(ng.time, "time", lambda: now[0]), patch.object(ng.ww, "downloads", lambda: files):
            files = [("a.part", 1)]; self.pick("off", [f], {"sleep"}); self.assertTrue(a.cfg["sleep_mode"]); type(self).idle = 600
            for _ in range(200): now[0] += 1; a.night_tick()
            self.assertIsNone(a.night["left"]); files.clear()
            for _ in range(80):
                now[0] += 1; a.night_tick()
                if a.night["left"] is not None: break
            self.assertIsNotNone(a.night["left"]); self.assertEqual(self.off, [])
            for _ in range(62):
                now[0] += 1; a.night and a.night_tick()
            self.assertEqual(self.off, ["off"]); self.assertIsNone(a.night); self.assertFalse(a.cfg["sleep_mode"])
            n = a.cfg["night"]["note"]; self.assertEqual(n["done"][0][0], "받는 것 1개"); self.assertTrue(n["off"])
            type(self).idle = 1; now[0] += 8 * 3600; a.night_note(); self.assertTrue(a.night_win.isVisible()); self.assertNotIn("note", a.cfg["night"]); self.assertIn("밤사이", a.inbox_load()[0]["text"])

    def test_touching_the_mouse_stops_it(self):
        a = self.app; self.pick("sleep"); a.night["t0"] -= 20; type(self).idle = 300
        for _ in range(3):
            a.night_tick(); wait(1050) if a.night and a.night["left"] is None else None
        self.assertIsNotNone(a.night["left"]); a.night["count0"] -= 5; type(self).idle = 0; a.night_tick(); self.assertIsNone(a.night); self.assertEqual(self.off, []); self.assertNotIn("note", a.cfg["night"])

    def test_remote_stays_on(self):
        a = self.app; self.pick("off"); a.night["t0"] -= 20; type(self).idle = 300
        with patch.object(ng, "remote", lambda: True):
            for _ in range(3):
                a.night and a.night_tick(); wait(1050) if a.night else None
        self.assertIsNone(a.night); self.assertEqual(self.off, []); self.assertIn("원격", a.cfg["night"]["note"]["why"])

    def test_asks_once_after_two(self):
        a = self.app

        class D(dt.datetime):
            h = 1
            @classmethod
            def now(cls, tz=None): return dt.datetime(2027, 1, 4, cls.h, 10)
        with patch.object(ng.datetime, "datetime", D):
            a._night_busy, a._night_sit = True, 0; a.night_minute(); self.assertEqual(a.said, [])
            D.h = 2; a._night_busy = True; a.night_minute(); a._night_busy = True; a.night_minute(); self.assertEqual(len(a.said), 1); self.assertIn("자러 갈래", a.btn)
            a.cfg["night"]["asked"] = ""; a._night_busy = False; a._night_sit = 0; a.night_minute(); self.assertEqual(len(a.said), 1)       # 막 앉았으면 안 물음
        for d in ("2027-01-02", "2027-01-03", "2027-01-04"):
            with patch.object(ng.datetime, "date", type("X", (), {"today": staticmethod(lambda d=d: dt.date.fromisoformat(d)), "fromisoformat": staticmethod(dt.date.fromisoformat)})):
                a.night_more(SimpleNamespace(close=lambda: None))
        self.assertGreater(a.cfg["night"]["rest"], time.time() + 6 * 86400)

    def test_card_opens(self):
        a = self.app
        with patch.object(ng.ww, "downloads", lambda: [("x.part", 5)]), patch.object(ng.ww, "busy", lambda n=3: [("ffmpeg.exe", 9, 88)]):
            a.night_open()
        self.assertTrue(a.night_win.isVisible())


if __name__ == "__main__":
    unittest.main()
