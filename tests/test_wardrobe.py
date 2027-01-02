"""옷장 (기획안 14탄)"""
import datetime as dt
import unittest

from appkit import Kit, wait

from minibuddies.controllers import wardrobe as wd


class WardrobeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa", "fern"], max_on=2, size=120); cls.app = cls.kit.app

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def setUp(self):
        a = self.app; a._situ = {}; a._ward_next = {}; a.cfg.update(outfit_rule_on=False, outfit_rules={}, outfit_lock=[], outfit_freq={}, outfit_star={}, outfit_staronly=[], outfit_order=[], outfit_rain_asked=True, outfit_recent={})
        a.set_outfit("arisa", "basic", say=False, show=False); a.group = None
        for b in a.buddies:
            b.drop_rope(); b.stand_on(b.surfaces()[-1]); b.set("idle", 9999)

    def situ(self, *k):
        self.app.outfit_situ = lambda now=None: set(k)

    def tearDown(self):
        self.app.__dict__.pop("outfit_situ", None)

    def test_situations_by_clock(self):
        a = self.app; self.assertEqual(a.outfit_situ(dt.datetime(2027, 1, 4, 14)) & {"night", "week"}, set()); self.assertEqual(a.outfit_situ(dt.datetime(2027, 1, 2, 23, 5)) & {"night", "week"}, {"night", "week"})

    def test_changes_and_comes_back(self):
        a = self.app; a.cfg.update(outfit_rules={"arisa": {"rain": "shin", "night": "anniv2"}})
        self.situ("rain"); a.outfit_minute(); self.assertEqual(a.outfit["arisa"], "basic")                  # 꺼 두면 안 바꿈
        a.cfg["outfit_rule_on"] = True; a.outfit_minute(); self.assertEqual(a.outfit["arisa"], "shin")
        self.situ("rain", "night"); a.outfit_minute(); self.assertEqual(a.outfit["arisa"], "shin")           # 비가 먼저
        self.situ("night"); a.outfit_minute(); self.assertEqual(a.outfit["arisa"], "anniv2")
        self.situ(); a.outfit_minute(); self.assertEqual(a.outfit["arisa"], "basic")                        # 처음 입던 옷으로

    def test_my_choice_wins_until_it_is_over(self):
        a = self.app; a.cfg.update(outfit_rules={"arisa": {"rain": "shin"}}, outfit_rule_on=True); self.situ("rain"); a.outfit_minute()
        a.set_outfit("arisa", "anniv2", say=False); a.outfit_minute(); self.assertEqual(a.outfit["arisa"], "anniv2"); self.situ(); a.outfit_minute(); self.assertEqual(a.outfit["arisa"], "anniv2")

    def test_waits_for_group_scene(self):
        a = self.app; a.cfg.update(outfit_rules={"arisa": {"rain": "shin"}}, outfit_rule_on=True); self.situ("rain"); a.group = {"x": 1}; a.outfit_minute(); self.assertEqual(a.outfit["arisa"], "basic"); a.group = None

    def test_how_often(self):
        a = self.app; go = lambda: (a.auto_outfit(), a._ward_next.update({k: 0 for k in a._ward_next}), a.auto_outfit())
        a.toggle_outfit_lock("arisa", True); self.assertEqual(a.outfit_freq("arisa"), "none"); go(); self.assertEqual(a.outfit["arisa"], "basic")
        a.outfit_freq_set("arisa", "often"); self.assertEqual(a.cfg["outfit_lock"], []); a.cfg.update(outfit_star={"arisa": ["shin"]}, outfit_staronly=["arisa"]); go(); self.assertEqual(a.outfit["arisa"], "shin")
        go(); self.assertEqual(a.outfit["arisa"], "shin")                                                    # ★ 하나뿐이면 그대로

    def test_settings_page(self):
        a = self.app; a.open_wardrobe("arisa"); d = a.settings_dlg; w = d.ward; self.assertEqual(w.c, "arisa"); w.try_on("shin"); self.assertEqual(a.outfit["arisa"], "basic")
        w.put_on(); self.assertEqual(a.outfit["arisa"], "shin"); self.assertFalse(w.wear.isEnabled())
        w.toggle_star(); w.fq.setCurrentIndex(w.fq.findData("none")); w.rule("night", "anniv2"); w.rule_on.setChecked(True); self.assertEqual(a.outfit_freq("arisa"), "some"); d.apply()
        self.assertEqual((a.outfit_freq("arisa"), a.cfg["outfit_star"], a.cfg["outfit_rules"]["arisa"], a.cfg["outfit_rule_on"]), ("none", {"arisa": ["shin"]}, {"night": "anniv2"}, True)); d.close(); wait(20)

    def test_recent_keeps_places(self):
        a = self.app; a.outfits["x"] = {k: {} for k in "abcde"}; a.cfg["outfit_recent"] = {"x": ["e", "b"]}; self.assertEqual(a.outfit_recent("x"), ["a", "b", "e"]); del a.outfits["x"]


if __name__ == "__main__":
    unittest.main()
