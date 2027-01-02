import json, os, shutil, sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from minibuddies import app as application
from minibuddies.catalog import F

SRC = Path(__file__).resolve().parents[1] / "chars" / "marian_ld"


class LDStayTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="mb-ld-")))
        shutil.copytree(SRC, root / "chars" / "marian_ld")
        (root / "roster.txt").write_text("marian_ld!", encoding="utf-8")
        (root / "settings.json").write_text(json.dumps({"active": ["marian_ld"], "mcp": False, "weather": False, "climb": False,
                                                       "cursor_avoid": False, "on_top": False}), encoding="utf-8")
        with patch.object(application, "BASE", str(root)), patch.object(application, "CHARS_DIR", str(root / "chars")), \
                patch.object(sys, "argv", [str(root / "buddies.py")]):
            self.app = application.App()
        self.addCleanup(self.app.lock.close)
        self.app.t.stop()

    def test_idle_cycle_plays_in_place_big_and_unflipped(self):
        app = self.app
        app.add(entrance="drop", char="marian_ld")
        pet = app.buddies[-1]; self.addCleanup(pet.close)
        pet.near_cursor = lambda: None; pet.check_pat = lambda: None
        self.assertEqual(app.chars["marian_ld"]["label"], "마리안 LD")
        self.assertEqual(pet.state, "peek")                    # 하늘에서 안 떨어짐
        self.assertGreater(pet.S, 150)                          # LD 배율 1.7
        pet.stand_on(pet.surfaces()[-1]); pet.choose()
        self.assertEqual(pet.state, "idle")
        x0 = pet.fx; seen = set()
        for _ in range(600):
            pet.step(); seen.add(pet.frame())
            if pet.surface and pet.state not in ("idle",):
                pet.choose()
        self.assertTrue(all(400 <= f < 640 for f in seen), sorted(seen)[:5])
        self.assertGreater(len(seen), 200)                      # 240장 대기 동작이 돈다
        self.assertAlmostEqual(pet.fx, x0, delta=1)             # 제자리
        self.assertEqual(pet.breath(), 0.0)
        pet.face = -1; pet.repaint()                            # 뒤집기 요청이 와도 그림은 그대로 (paint 오류 없음)
        from minibuddies.catalog.base import CRY_LINES, SQUADS
        self.assertEqual(SQUADS["ldtest"], ["marian_ld"])
        self.assertTrue(CRY_LINES.get("marian_ld"))                 # 원래 마리안 대사를 빌려 씀


if __name__ == "__main__":
    unittest.main()


class OutfitLockTest(unittest.TestCase):
    def test_locked_character_keeps_outfit(self):
        from minibuddies.controllers.wardrobe import WardrobeController
        calls = []
        class Fake:
            pass
        f = Fake(); f.outfits = {"a": {"x": 1, "y": 2}, "b": {"x": 1, "y": 2}}; f.outfit = {"a": "x", "b": "x"}
        f.cfg = {"outfit_auto": True, "outfit_lock": ["a"]}; f.outfit_t = 999
        f.buddies = [type("B", (), {"char": "a", "surface": 1})(), type("B", (), {"char": "b", "surface": 1})()]
        f.set_outfit = lambda base, of: calls.append(base)
        f.outfit_freq = lambda c: WardrobeController.outfit_freq(f, c)
        WardrobeController.auto_outfit(f); f._ward_next = {k: 0 for k in f._ward_next}; WardrobeController.auto_outfit(f)
        self.assertEqual(calls, ["b"])
