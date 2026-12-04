import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from minibuddies.catalog import FRANCHISE, SQUADS  # noqa: E402

CHARS = Path(__file__).resolve().parents[1] / "chars"


class MMDGroupTest(unittest.TestCase):
    def test_mmd_group_sits_above_ld(self):
        self.assertEqual(list(SQUADS)[:2], ["mmdtest", "ldtest"])
        self.assertEqual([f[0] for f in FRANCHISE[:2]], ["MMD 모음(테스트)", "LD 모음(테스트)"])

    def test_mmd_folders_have_idle_and_walk(self):
        for name in SQUADS["mmdtest"]:
            d = CHARS / name
            if not d.is_dir():
                continue
            meta = json.load(open(d / "meta.json", encoding="utf-8"))
            self.assertTrue(meta["stay"])
            for cyc in ("idle", "walk"):
                frames = meta["cycles"][cyc]
                self.assertTrue(frames, (name, cyc))
                for f in set(frames):
                    self.assertTrue((d / f"{f}.png").exists(), (name, f))
                    self.assertIn(str(f), meta["frames"])


if __name__ == "__main__":
    unittest.main()
