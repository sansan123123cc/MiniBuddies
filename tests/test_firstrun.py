"""처음 5분 (기획안 20탄)"""
import datetime as dt
import hashlib
import json
import os
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from appkit import Kit, wait

from minibuddies import updates as up
from minibuddies.controllers import daily
from minibuddies.ui import firstrun as fr

ROOT = Path(__file__).parents[1]


class FirstRunTest(unittest.TestCase):
    def setUp(self):
        self.td = TemporaryDirectory(); self.base = Path(self.td.name); (self.base / "update.json").write_text("{}"); self.p = [patch.object(up, "BASE", str(self.base)), patch.object(up, "upd_get", self.get)]
        for x in self.p:
            x.start()
        self.net = True; self.ws = []; files = {}
        for c, _n in fr.SIX[:3] + (("usagi", ""),):
            for n in (0, 1, 2, 3, 11, 12, 31, 20, 21):
                f = ROOT / "chars" / c / f"{n}.png"
                if f.exists():
                    files[f"chars/{c}/{n}.png"] = hashlib.sha256(f.read_bytes()).hexdigest()
            files[f"chars/{c}/name.txt"] = hashlib.sha256((ROOT / "chars" / c / "name.txt").read_bytes()).hexdigest()
        for f in ("buddies.py", "minibuddies/app.py"):                 # 온전한 목록이어야 받음 (updates.upd_sane)
            files[f] = hashlib.sha256((ROOT / f).read_bytes()).hexdigest()
        self.remote = {"version": "27.1", "repo": "x/y", "branch": "main", "files": files}

    def tearDown(self):
        for w in self.ws:                                              # 뒤에서 받던 것이 끝난 뒤에 길을 되돌림 — 안 그러면 진짜 저장소를 정리해 버림 (실제로 그랬음)
            w.retry = lambda: None; w.t.stop()
            for _i in range(200):
                if not w.st["run"]:
                    break
                wait(30)
            assert not w.st["run"]
        for x in self.p:
            x.stop()
        self.td.cleanup()

    def first(self, remote):
        w = fr.FirstRun(remote, self.get); self.ws.append(w); w.show(); return w

    def get(self, repo, rel, token, ref="main", timeout=30):
        if not self.net:
            raise OSError("no net")
        return (ROOT / rel).read_bytes()

    def test_four_steps(self):
        w = self.first(self.remote); wait(400); self.assertEqual(len(w.tb), 4); self.assertFalse(w.nx.isEnabled()); self.assertFalse(w.tb["arisa"].icon().isNull())
        w.tb["arisa"].click(); w.tb["lize"].click(); wait(600); self.assertEqual(set(w.walkers), {"arisa", "lize"}); w.tb["lize"].click(); self.assertEqual(set(w.walkers), {"arisa"}); self.assertEqual(json.loads((self.base / "update.json").read_text())["chars"], ["arisa"])
        w.next(); w.pick_chat(3, "안녕"); w.next(); w.choice["auto"] = False; w.next(); a = w.walkers["arisa"]; a.grab(); c = QPoint(150, 150)
        QTest.mouseClick(a, Qt.LeftButton, pos=c); wait(320); self.assertEqual(w.learn, {"tap"}); QTest.mouseDClick(a, Qt.LeftButton, pos=c); wait(300); self.assertEqual(w.learn, {"tap", "dbl"}); QTest.mouseRelease(a, Qt.LeftButton, pos=c); self.assertFalse(int(QApplication.mouseButtons())); w.did("drag"); self.assertIn("다 배웠어요", w.sb.text())
        w.next()
        for _i in range(100):
            if w.result == "ok":
                break
            wait(60)
        self.assertEqual(w.result, "ok"); self.assertTrue((self.base / "chars/arisa/20.png").exists()); self.assertFalse((self.base / "chars/lize").exists()); c = json.loads((self.base / "settings.json").read_text()); self.assertEqual((c["team"], c["chat"], c["first"]["auto"], c["seen_version"]), (["arisa"], 3, False, "27.1")); w.close()

    def test_offline_then_online(self):
        (self.base / "first").mkdir(); shutil.copytree(ROOT / "first/arisa", self.base / "first/arisa"); w = self.first(None); self.assertIn("arisa", w.walkers); self.assertFalse(w.nx.isVisible()); w._got = self.remote; w.online(); self.assertTrue(w.nx.isVisible()); self.assertEqual(len(w.tb), 4); w.close(); self.assertEqual(w.result, "quit")

    def test_broken_download_goes_on_later(self):
        w = self.first(self.remote); wait(200); w.tb["arisa"].click(); wait(300); self.net = False
        with patch.object(up.time, "sleep", lambda s: None):
            w.next(); wait(600); self.assertIn("이어서", w.pt.text())
        self.net = True; w.fetch_all(); wait(900); self.assertTrue(w.st["end"]); w.close()

    def test_half_a_list_never_wipes_the_app(self):
        (self.base / "keep.py").write_text("x"); old = {"files": {**{f"minibuddies/m{i}.py": "0" for i in range(40)}, "keep.py": "0"}}; (self.base / "manifest.json").write_text(json.dumps(old))
        for bad in ({"files": {"chars/arisa/0.png": "0"}}, {"files": {"buddies.py": "0", "minibuddies/app.py": "0"}}):
            for fn in (lambda: up.upd_fetch(bad), lambda: up.upd_swap(bad, [])):
                with self.assertRaises(RuntimeError):
                    fn()
        self.assertTrue((self.base / "keep.py").exists())

    def test_bundled_friend_is_light(self):
        self.assertTrue((ROOT / "first/arisa/0.png").exists()); self.assertLess(sum(f.stat().st_size for f in (ROOT / "first").rglob("*.png")), 600_000)


class DailyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa"], max_on=1, size=120); cls.app = cls.kit.app; b = cls.app.buddies[0]; b.drop_rope(); b.stand_on(b.surfaces()[-1]); b.set("idle", 9999)

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def setUp(self):
        a = self.app; a.idle_seconds = lambda: 0; a.quiet_now = None; a.group = a.scene = None; self.said = []; a.force_say = lambda b, t, *k, **kw: self.said.append(t); a.say_buttons = lambda b, bs, **k: self.said.append([x[0] for x in bs]); a.cfg.update(one_recent=[], ask_hist={}, daily={}); a.cfg.pop("first", None)

    def test_old_users_never_see_it(self):
        self.assertFalse(self.app.daily_minute()); self.assertEqual(self.said, [])

    def test_one_a_day_and_skip_what_was_used(self):
        a = self.app; d = dt.date(2027, 1, 3); a.cfg["first"] = {"day": "2027-01-02"}; self.assertFalse(a.daily_minute(dt.date(2027, 1, 2))); self.assertTrue(a.daily_minute(d)); self.assertFalse(a.daily_minute(d)); self.assertIn("두 번 눌러", self.said[0]); self.assertEqual(self.said[1], ["해 볼래", "나중에", "그만 알려 줘"])
        a.cfg["widgets"] = {"on": True, "items": [{"id": "x", "type": "clock"}]}; a.cfg["outfit_recent"] = {}; self.assertTrue(a.daily_minute(dt.date(2027, 1, 4))); self.assertIn("옷", self.said[2]); a.daily_stop(); self.assertFalse(a.daily_minute(dt.date(2027, 1, 5)))

    def test_ends_by_itself(self):
        a = self.app; a.cfg["first"] = {"day": "x"}; n = sum(a.daily_minute(dt.date(2027, 2, k)) for k in range(1, 20)); self.assertLessEqual(n, len(daily.DAYS)); self.assertTrue(a.cfg["daily"]["off"])

    def test_autostart_is_set_once(self):
        a = self.app; got = []; a.autostart_on = lambda: False; a.set_autostart = got.append; a.cfg["first"] = {"day": "x", "auto": True}; a.first_boot(); a.first_boot(); self.assertEqual(got, [True])

    def test_guide_again(self):
        a = self.app; a.guide_again(); self.assertTrue(a.gest_learning()); self.assertTrue(a.daily_left())


if __name__ == "__main__":
    unittest.main()
