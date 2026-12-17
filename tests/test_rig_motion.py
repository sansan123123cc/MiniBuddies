from copy import deepcopy
from math import hypot
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication, QDialog

from minibuddies.authoring.archive import export_archive, inspect_archive, install_project, load_archive
from minibuddies.authoring.installed import sprite_record
from minibuddies.authoring.project import Project
from minibuddies.authoring.rig import RigRenderer, validate_rig
from minibuddies.authoring.rig_motion import foot_goal
from minibuddies.controllers.sprites import SpriteCache
from minibuddies.pets.animation import PetAnimation
from minibuddies.ui.editor.dialog import PackEditor
from minibuddies.ui.editor.rig_motion import ControlDialog, MotionDialog


def bone(name, x, y, parent=None):
    return dict(id=name, name=name, x=x, y=y, angle=0, scale=100, pivot_x=0, pivot_y=0, parent=parent)


class MotionTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="mb-motion-")))
        self.bones = [bone("root", 100, 90), bone("hip", 20, 0, "root"),
                      bone("knee", 0, 30, "hip"), bone("target", 150, 130), bone("tail", 10, 0, "root")]
        self.ik = dict(kind="ik", bone="hip", joint="knee", tip_x=0, tip_y=40,
                       target="target", x=120, y=150, bend=1)
        self.walk = dict(kind="walk", bone="hip", joint="knee", tip_x=0, tip_y=40,
                         x=120, y=150, bend=1, stride=40, lift=8, phase=0)
        self.ink = dict(kind="ink", bone="hip", joint="knee", palette=3, width=3)
        self.clip = dict(id="test", name="테스트", ticks=32, samples=8, enabled=True,
                         tracks={}, motion=[self.ik, self.ink], pixel=64)
        self.project = Project(kind="character", id="test-rig", name="연습", compact_rig=True,
                               rig=dict(version=1, bones=self.bones, clips=[self.clip]))

    def renderer(self):
        rig = self.project.rig
        return RigRenderer(self.bones, validate_rig(rig, {}), clips=rig["clips"])

    def test_ik_preserves_lengths_and_clamps_unreachable_target(self):
        r = self.renderer()
        for sign in [1, -1]:
            self.ik["bend"] = sign
            t = r.transforms(self.clip, 0)
            hip, knee = t["hip"].map(QPointF()), t["knee"].map(QPointF())
            end = t["knee"].map(QPointF(0, 40))
            self.assertAlmostEqual(hypot(hip.x()-knee.x(), hip.y()-knee.y()), 30)
            self.assertAlmostEqual(hypot(end.x()-knee.x(), end.y()-knee.y()), 40)
            self.assertLess((end - QPointF(150, 130)).manhattanLength(), 1e-6)
        self.bones[0]["angle"] = 90
        self.bones[3].update(x=100, y=700)
        self.assertLess((r.transforms(self.clip, 0)["knee"].map(QPointF(0, 40)) - QPointF(100, 180)).manhattanLength(), 1e-6)

    def test_stride_stays_planted_in_world_and_wraps(self):
        self.clip.update(motion=[self.walk, self.ink], walk_cycle=True, walk_speed=60)
        r = self.renderer()
        for t in range(32):
            foot = r.transforms(self.clip, t)["knee"].map(QPointF(0, 40))
            if t <= 16:
                self.assertAlmostEqual(foot.x() + 40*t/32, 130)
                self.assertAlmostEqual(foot.y(), 150)
            else:
                self.assertLess(foot.y(), 150)
        self.assertEqual(foot_goal(self.walk, 0), foot_goal(self.walk, 1))
        path, _ = install_project(self.project, self.root, set())
        record = sprite_record(path / "character", "연습")
        self.assertEqual(record["speed"]["walk"], 0.6)
        self.assertEqual(record["cycle_size"]["walk"], 40/256)
        cache = SpriteCache()
        cache.chars = {"test": record}
        frames = record["cycles"]["walk"]
        self.assertEqual(cache._sprite_filter("test", frames[0]), Qt.FastTransformation)
        pet = SimpleNamespace(app=cache, char="test", S=256, phase=20/160)
        self.assertEqual(PetAnimation.cycle_frame(pet, "walk", frames), frames[4])

    def test_layers_use_only_raw_keys_and_springs_are_seekable(self):
        source = dict(self.clip, id="lean", name="기울기", enabled=False, motion=[],
                      tracks={"root": [dict(at=31, x=120, y=90, angle=0, scale=100)]})
        self.project.rig["clips"].append(source)
        self.clip.update(loop_motion=True, motion=[
            dict(kind="layer", source="lean", bone="root", weight=50, phase=0, cycles=1),
            dict(kind="wave", bone="root", angle=4, x=0, y=3, phase=0, cycles=1),
            dict(kind="spring", bone="tail", driver="root", strength=45, damping=32, limit=10)])
        original = deepcopy(self.clip)
        r = self.renderer()
        result = r.poses(self.clip, 8)
        self.assertEqual(result["root"]["x"], 102.5)
        self.assertEqual(result["root"]["y"], 93)
        self.assertGreater(abs(result["tail"]["angle"]), 0)
        self.assertLessEqual(abs(result["tail"]["angle"]), 10)
        for t in [25, 14, 1, 0, 30]:
            r.poses(self.clip, t)
        self.assertEqual(r.poses(self.clip, 8), result)
        self.assertEqual(original, self.clip)
        source["tracks"]["root"][0]["x"] = 80
        self.assertEqual(r.poses(self.clip, 8), self.renderer().poses(self.clip, 8))

    def test_compact_pixel_pack_round_trip_regenerates_only_once(self):
        compact = self.root / "compact.mbpack"
        export_archive(self.project, compact)
        self.assertEqual(inspect_archive(compact)[0]["version"], 2)
        with ZipFile(compact) as z:
            self.assertNotIn("character/0.png", z.namelist())
            self.assertNotIn("character/meta.json", z.namelist())
        project = load_archive(compact)
        self.assertEqual(project.rig, self.project.rig)
        with patch("minibuddies.authoring.project.bake_rig", side_effect=AssertionError):
            path, info = install_project(project, self.root, set())
        self.assertEqual(info["version"], 1)
        img = QImage(str(path / "character/0.png"))
        self.assertFalse(img.isNull())
        self.assertTrue(any(img.pixelColor(x,y).alpha() for y in range(0,256,4) for x in range(0,256,4)))
        for x in range(0,256,4):
            for y in range(0,256,4):
                self.assertEqual(img.pixel(x, y), img.pixel(x+3, y+3))
        project.rig["clips"][0]["motion"][1]["palette"] = 1
        project.compact_rig = False
        full = self.root / "full.mbpack"
        export_archive(project, full)
        with ZipFile(full) as z:
            self.assertNotEqual(z.read("character/0.png"), (path / "character/0.png").read_bytes())
        self.assertEqual(load_archive(full).rig, project.rig)

    def test_reject_invalid_references_and_malformed_controls(self):
        for control in [dict(self.ik, target="knee"), dict(self.walk, joint="root"),
                        dict(self.walk, stride=0), dict(self.ink, palette=99), dict(self.ik, bend=True),
                        dict(self.walk, sole=99), dict(kind="unknown", bone="root")]:
            self.clip["motion"] = [control]
            with self.subTest(control=control), self.assertRaises(ValueError):
                self.renderer()
        self.clip.update(motion=[self.walk, self.ik])
        with self.assertRaises(ValueError):
            self.renderer()

    def test_editor_opens_records_and_reorders_motion_layers(self):
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.deleteLater)
        editor.load(self.project)
        panel = editor.rig
        self.assertTrue(panel.compact.isChecked())
        dialog = MotionDialog(panel)
        self.addCleanup(dialog.deleteLater)
        detail = ControlDialog(dialog, "wave", {})
        detail.fields["angle"].setValue(8)
        detail.accept()
        self.assertEqual(detail.result(), QDialog.Accepted)
        dialog.stack.append(detail.data)
        dialog.refresh(2)
        dialog.move(-1)
        dialog.accept()
        self.assertEqual(self.clip["motion"][1]["angle"], 8)
        self.assertEqual(self.clip["pixel"], 64)
        panel.compact.click()
        self.assertFalse(self.project.compact_rig)
