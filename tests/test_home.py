"""꼬마 집 (기획안 9탄)"""
import datetime as dt
import unittest
from unittest.mock import patch

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

from appkit import Kit, wait

from minibuddies.ui.dialogs import home as hm


class HomeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa", "fern"], max_on=2, size=120, affinity={"arisa": 640}); cls.app = cls.kit.app

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def tearDown(self):
        h = getattr(self.app, "home_win", None)
        if h is not None:
            h.close(); wait(20)

    def test_everything_opens_in_one_window(self):
        a = self.app; a.open_home(); h = a.home_win
        for k, fn in (("inbox", a.open_inbox), ("diary", a.open_diary), ("friends", a.open_dex), ("brief", a.open_briefing), ("talk", a.open_claude_history), ("new", a.whatsnew_open)):
            fn(); wait(10); self.assertIs(a.home_win, h); self.assertEqual(h.cur, k); self.assertEqual(list(h.pages), [k], "떠난 쪽은 치움")
        self.assertEqual(h.back[-1], "talk")
        h.go_back(); wait(10); self.assertEqual((h.cur, h.fwd), ("talk", ["new"])); h.go_fwd(); self.assertEqual(h.cur, "new"); h.go("today"); self.assertEqual(h.fwd, [])

    def test_escape_closes_the_house_not_the_page(self):
        a = self.app; a.open_diary(); h = a.home_win; QTest.keyClick(a.diary_win, Qt.Key_Escape); self.assertFalse(h.isVisible()); a.open_inbox(); self.assertTrue(h.isVisible()); self.assertEqual(h.back, [])

    def test_same_page_is_not_rebuilt(self):
        a = self.app; a.open_dex("arisa"); w = a.dex_win; a.open_dex("fern"); self.assertIs(a.dex_win, w); self.assertEqual(w.sel, "fern"); a.open_dex(False); self.assertEqual(w.sel, "fern")

    def test_narrow_and_back(self):
        a = self.app; a.open_home(); h = a.home_win; h.resize(900, 600); wait(20); self.assertFalse(h.narrow); h.toggle(); wait(20); self.assertTrue(h.narrow); self.assertEqual(h.bt["inbox"].text(), "🔔"); h.go("friends"); wait(20); self.assertEqual(a.dex_win.cols, 99); h.toggle(); wait(20); self.assertFalse(h.narrow); self.assertEqual(h.width(), min(900, h.screen_now().width() - 40))

    def test_musts(self):
        a = self.app; now = dt.datetime.now().replace(hour=12, minute=0); at = now.replace(hour=23, minute=59).timestamp()
        a.cfg.update(reminders=[{"at": at, "text": "빨래", "label": ""}, {"at": at + 90000, "text": "내일 것", "label": ""}], attend={"sites": [{"name": "가", "url": "https://a"}]}, games={"x.exe": {"name": "게임", "daily": True}}, home_done={})
        k = [m[2] for m in hm.musts(a, now)]; self.assertEqual(k, ["빨래", "출석 1곳", "게임"]); a.open_home(); t = a.home_win.pages["today"][1]; t.done("attend"); self.assertEqual([m[2] for m in hm.musts(a, now)], ["빨래", "게임"])
        with patch.dict(a.cfg, reminders=[], attend={"sites": []}, games={}):
            self.assertEqual(hm.musts(a, now), []); t.fill()

    def test_hello_by_hour(self):
        seen = {hm.hello(self.app, dt.datetime(2027, 1, 2, h))[1] for h in (8, 12, 15, 20, 23, 2)}; self.assertEqual(len(seen), 5)

    def test_unseen_numbers_go_away(self):
        a = self.app; a.inbox_add("claude", "arisa", "답", seen=False); a.open_home(); h = a.home_win; self.assertEqual(h.bt["inbox"].n, 1); h.go("inbox"); self.assertEqual(h.bt["inbox"].n, 0); h.go("today"); self.assertEqual(h.bt["inbox"].n, 0)

    def test_comes_back_after_restart(self):
        a = self.app; a.cfg["home_open"] = "diary"; a.home_again(); self.assertEqual(a.home_win.cur, "diary"); self.assertNotIn("home_open", a.cfg)

    def test_remembers_place(self):
        a = self.app; a.open_home(); h = a.home_win; h.setGeometry(30, 40, 700, 500); h.close(); self.assertEqual(a.cfg["home_win"]["w"], 700); a.cfg["home_win"].update(x=99999, y=99999); a.open_home(); self.assertLess(a.home_win.x(), 9999)


if __name__ == "__main__":
    unittest.main()
