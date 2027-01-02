"""바뀐 것 눌러 보기 (기획안 23탄)"""
import datetime as dt
import json
import time
import unittest
from pathlib import Path

from appkit import Kit, wait
from PyQt5.QtWidgets import QPushButton

from minibuddies import whatsnew as wn
from minibuddies.controllers.settings_talk import SETTINGS
from minibuddies.ui.dialogs.settings.find import entries
from minibuddies.ui.dialogs.settings.nav import PLACE

NOTES = json.loads((Path(__file__).parents[1] / "whatsnew.json").read_text(encoding="utf-8-sig"))["notes"]


class NewCardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa"], max_on=1, size=120); cls.app = cls.kit.app

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def test_every_big_change_is_complete(self):
        ids = []
        for b in wn.bigs_of(NOTES):
            ids.append(b["id"])
            for k in ("title", "line", "stage"):
                self.assertTrue(b.get(k), b["id"])
            self.assertTrue((b.get("old") and b.get("was")) or b.get("why"), b["id"]); self.assertIn(b["stage"]["t"], ("press", "steps", "monitors", "rows")); self.assertLess(len(b["line"]), 75)
            for k in b.get("old") or {}:
                self.assertIn(k, [s[0] for s in SETTINGS] + ["name_card_how", "theme"])
            for t in (b.get("tab"), (b.get("go") or [0, None])[1]):
                self.assertTrue(t is None or t in PLACE or (t.startswith("!") and hasattr(self.app, t[1:])), t)
        self.assertEqual(len(ids), len(set(ids)))

    def test_marks_point_at_real_rows(self):
        a = self.app; a.open_settings(); es = entries(a.settings_dlg.tabs)
        for b in wn.bigs_of(NOTES, 30):
            if b.get("mark"):
                self.assertTrue(any(e["tab"] == b["tab"] and e["name"].startswith(b["mark"]) for e in es), b["mark"])
        a.settings_dlg.close(); wait(20)

    def test_old_way_and_back(self):
        a = self.app; a.cfg["menu_style"] = "ring"; bs = {b["id"]: b for b in wn.bigs_of(NOTES)}; b = bs["ring"]; self.assertFalse(a.big_is_old(b)); a.big_set(b, True); self.assertEqual(a.cfg["menu_style"], "list"); self.assertTrue(a.big_is_old(b)); a.big_set(b, False); self.assertEqual(a.cfg["menu_style"], "ring")
        a.cfg["theme"] = "light"; a.big_set(bs["night"], False); self.assertNotEqual(a.cfg.get("theme"), "light")                     # 처음부터 예전 방식이던 사람
        n = bs["namecard"]; a.big_set(n, True); self.assertEqual(a.name_card_how(), "hover"); a.big_set(n, False); self.assertEqual(a.name_card_how(), "click")

    def test_card_flow(self):
        a = self.app; bs = wn.bigs_of(NOTES); w = a.whatsnew_open(bs, ["고친 것"]); self.assertEqual(len(w.bt), min(4, len(bs))); w.stage.act() if bs[0]["stage"]["t"] in ("press", "monitors") else w.stage.step(1) if bs[0]["stage"]["t"] == "steps" else next(x for x in w.stage.findChildren(QPushButton)).click(); self.assertIn(bs[0]["id"], w.seen)
        for i in range(len(w.bt)):
            w.pick(i); w.grab()
        w.pick(0); w.choose(bs[0], False); self.assertNotEqual(w.cur, 0); w.view("old"); w.view("text"); w.close(); wait(20)

    def test_new_marks_go_away(self):
        a = self.app; a.new_marks_add([{"id": "x", "tab": "화면", "mark": "창 색"}, {"id": "y", "tab": "의상"}]); a.open_settings("화면"); d = a.settings_dlg; self.assertEqual(d.tabs.nav.fresh, {"화면", "의상"}); wait(1300); self.assertEqual(d.tabs.nav.fresh, {"의상"}); self.assertEqual(list(a.new_marks()), ["y"]); d.close(); wait(20)
        a.cfg["new_marks"]["y"]["till"] = time.time() - 1; self.assertEqual(a.new_marks(), {})

    def test_old_notes_still_read(self):
        self.assertEqual(wn.bigs_of([{"ver": "26.12.30.0000", "lines": ["x"]}]), []); self.assertEqual([b["id"] for b in wn.bigs_of([{"ver": "26.12.30.0000", "lines": ["x"], "big": [{"id": "a", "stage": {"t": "rows"}}]}], 30, dt.date(2027, 3, 1))], [])


if __name__ == "__main__":
    unittest.main()
