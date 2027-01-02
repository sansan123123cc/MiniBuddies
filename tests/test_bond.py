"""친해지면 생기는 것 (기획안 19탄)"""
import datetime as dt
import json
import os
import unittest
from unittest.mock import patch

from appkit import Kit, wait

from minibuddies.controllers import bond as bd


class BondTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa", "fern"], max_on=2, size=120, affinity={"arisa": 130, "fern": 640}); cls.app = cls.kit.app; wait(50)
        if not hasattr(cls.app, "widget_wins"):
            cls.app.widgets_boot(); cls.app.widgets_boot = lambda: None

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def setUp(self):
        a = self.app; a.cfg.update(aff_day={}, letter_day="", my_name="지우", my_birthday="", memories=[]); a.idle_seconds = lambda: 0; a.quiet_now = None; a.group = a.scene = None
        for b in a.buddies:
            b.drop_rope(); b.stand_on(b.surfaces()[-1]); b.set("idle", 9999)
            if b.bubble:
                b.bubble.close(); b.bubble = None
        self.b = next(b for b in a.buddies if b.char == "arisa")

    def test_fourteen_a_day_is_the_most(self):
        a = self.app; a.cfg["affinity"]["arisa"] = 130
        for _i in range(60):
            a.aff_gain(self.b, "pat"); a.aff_gain(self.b, "ask"); a.aff_gain(self.b, "play")
        for _i in range(900):
            a.aff_gain(self.b, "together")
        self.assertEqual(a.aff("arisa"), 130 + 14); self.assertIn("+14", a.aff_today_text("arisa"))

    def test_poking_and_throwing_never_lowers(self):
        a = self.app; before = a.aff("arisa")
        for _i in range(20):
            a.touch(self.b, "poke")
        self.assertEqual(a.aff("arisa"), before)

    def test_already_close_friends_get_everything_but_letters_daily(self):
        a = self.app; self.assertEqual(a.bond("fern")["got"], 4); self.assertEqual(a.bond("fern")["wait"], [2, 3, 4]); self.assertEqual(a.bond("arisa")["wait"], [2])
        self.assertTrue(a.has("fern", "edge")); self.assertFalse(a.has("arisa", "photo"))
        self.assertTrue(a.letter_due()); self.assertFalse(a.letter_due())
        got = a.bond("arisa").get("letters") or a.bond("fern").get("letters"); self.assertIn("지우에게", got[0]["text"])

    def test_level_up_offers_to_show(self):
        a = self.app; a.cfg["affinity"]["arisa"] = 299; a.cfg["bond"]["arisa"] = {"got": 2, "letters": [], "wait": []}; a.add_aff(self.b, 2); self.assertEqual(a.bond("arisa")["got"], 3); self.assertEqual(a.bond("arisa")["wait"], [3]); wait(1900); self.assertTrue(self.b.bubble and "단짝" in self.b.bubble.text)
        a.cfg["affinity"]["arisa"] = 130

    def test_nickname(self):
        a = self.app; a.set_nick("arisa", "  우리\n리사 정말정말정말정말긴이름 "); self.assertEqual(len(a.nick("arisa")), 12); self.assertNotIn("\n", a.nick("arisa")); a.set_nick("arisa", ""); self.assertEqual(a.nick("arisa"), a.chars["arisa"]["label"])

    def test_anniversary_from_best_friends_only(self):
        a = self.app; day = dt.date(2027, 4, 12); a.cfg["friend_stats"] = {c: {"first": (day - dt.timedelta(days=100)).isoformat()} for c in ("arisa", "fern")}; said = []
        with patch.object(a, "force_say", lambda b, t, *k, **kw: said.append((b.char, t))):
            self.assertTrue(a.bond_anniv(day)); self.assertFalse(a.bond_anniv(day))
        self.assertEqual(said[0][0], "fern"); self.assertIn("100일", said[0][1])

    def test_memory_card_picks_what_stood_out(self):
        a = self.app; day = lambda d, **s: {"date": d, "stats": {"min": 300, "chars": {"fern": 200, "arisa": 90}, **s}}
        ds = [day("2026-11-03", focus_n=1), day("2026-12-05", focus_n=9, pats=3), day("2026-12-06", focus_n=9), day("2027-01-01", pats=99)]; a.cfg["friend_stats"] = {"fern": {"first": "2026-10-01"}}
        with patch.object(a, "diary_list", lambda: ds):
            self.assertEqual(a.memory_make(dt.date(2027, 1, 2)), ["2026-11", "2026-12"]); self.assertEqual(a.memory_make(dt.date(2027, 1, 2)), [])
        m = a.cfg["memories"]; self.assertEqual([(x["char"], x["k"]) for x in m], [("fern", "min"), ("fern", "focus_n")]); self.assertIn("18번", m[1]["line"]); self.assertEqual(a.memory_pic(m[1]).width(), 900)

    def test_book_opens_and_photo_hangs(self):
        a = self.app; a.open_dex("fern"); w = a.dex_win; self.assertEqual(w.sel, "fern"); w.show_memories(); w.pick("arisa"); self.assertFalse(w.gscroll.isHidden())
        p = a.photo_take("fern", "arisa"); self.assertTrue(os.path.exists(p)); it = a.photo_hang(p); self.assertEqual(a.photo_hang(p)["id"], it["id"]); self.assertEqual(it["opts"]["img"], p); a.widget_remove(it["id"]); w.close()

    def test_every_gift_has_a_line(self):
        self.assertEqual(sorted(bd.UNLOCK), [0, 1, 2, 3, 4]); self.assertEqual(json.loads(json.dumps(self.app.cfg["bond"]))["fern"]["got"], 4)


if __name__ == "__main__":
    unittest.main()
