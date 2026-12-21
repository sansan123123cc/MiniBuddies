"""One transparent part driven by several consecutive bones."""
from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication, QDialog

from minibuddies.authoring.archive import export_archive, install_project, load_archive
from minibuddies.authoring.installed import sprite_record
from minibuddies.authoring.project import Project
from minibuddies.authoring.rig import RigRenderer, read_part, validate_rig
from minibuddies.behaviors.engine import load_program
from minibuddies.ui.editor.dialog import PackEditor
from minibuddies.ui.editor.rigging import RigBendDialog
from test_rig_editor import part_png
from test_rig_motion import bone


def fixture(folder):
    file = folder / "hair.png"
    part_png(file, "#ea9b36", 120, 10)
    png, data = read_part(file)
    first = dict(bone("root", 40, 85), part=png, pivot_y=5)
    first["bend"] = {"joint": "a", "radius": 14, "chain": [
        {"joint": "b", "radius": 13}, {"joint": "c", "radius": 12}]}
    bones = [first, bone("a", 30, 0, "root"), bone("b", 30, 0, "a"),
             bone("c", 30, 0, "b"), bone("other", -10, 0, "root")]
    clip = dict(id="wave", name="살랑", ticks=13, samples=5, enabled=True, adaptive=True, tracks={
        k: [dict(at=12, x=30, y=0, angle=v, scale=100)] for k, v in (("a", 60), ("b", -100), ("c", 60))})
    profile = dict(version=1, roles={"root": "root"}, actions={"idle": {"clip": "wave", "clock": "once"}})
    return Project(kind="character", id="ribbon", name="리본", rig_parts={png: data},
                   rig=dict(version=1, bones=bones, clips=[clip], behaviors=profile))


def renderer(p):
    return RigRenderer(p.rig["bones"], validate_rig(p.rig, p.rig_parts), p.frames, p.rig["clips"])


class ChainTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.p = fixture(self.folder)

    def assert_connected(self, image):
        points = {(x, y) for x in range(256) for y in range(256) if image.pixelColor(x, y).alpha() >= 128}
        self.assertTrue(points)
        fringe = [points.pop()]
        while fringe:
            x, y = fringe.pop()
            for p in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
                if p in points:
                    points.remove(p)
                    fringe.append(p)
        self.assertFalse(points, f"{len(points)} separated pixels")

    def test_three_hinges_follow_the_skeleton_without_moving_the_root(self):
        r = renderer(self.p)
        clip = r.clips["wave"]
        static = deepcopy(self.p)
        static.rig["bones"][0].pop("bend")
        self.assertEqual(r.frame(clip, 0), renderer(static).frame(clip, 0))
        for t in (3, 7, 12):
            im = r.frame(clip, t)
            self.assert_connected(im)
            tr = r.transforms(clip, t)
            for key, x in [("root", 4), ("a", 15), ("b", 15), ("c", 26)]:
                point = tr[key].map(QPointF(x, 0)).toPoint()
                self.assertGreater(im.pixelColor(point).alpha(), 160, (t, key, point))
        self.assertGreater(len(r.sample_markers()["c"]), 1)
        self.assertEqual(im.pixelColor(154, 85).alpha(), 0)
        # Moving only the terminal hinge must leave the start and the preceding links in place.
        clip["tracks"] = {"c": clip["tracks"]["c"]}
        a, b = r.frame(clip, 0), r.frame(clip, 12)
        self.assertEqual(a.copy(40, 75, 65, 20), b.copy(40, 75, 65, 20))
        self.assertNotEqual(a, b)

    def test_baked_and_live_paths_in_both_pack_formats(self):
        for compact in (False, True):
            self.p.compact_rig = compact
            archive = self.folder / "demo.mbpack"
            export_archive(self.p, archive)
            restored = load_archive(archive)
            self.assertEqual(restored.rig, self.p.rig)
            self.assertEqual(len(restored.rig_parts), 1)
            dest, info = install_project(restored, self.folder / str(compact), set())
            program = load_program(sprite_record(dest / "character", info["name"]))
            live = program.sample("idle", 1.).image
            r = renderer(restored)
            expected = r.frame(r.clips["wave"], 12)
            self.assert_connected(live)
            self.assertNotEqual(live, program.sample("idle", 0.).image)
            tip = r.transforms(r.clips["wave"], 12)["c"].map(QPointF(26, 0)).toPoint()
            self.assertGreater(live.pixelColor(tip).alpha(), 128)
            rules = json.loads((dest / "plugin.json").read_bytes())
            last = rules["actions"][0]["frames"][-1]["frame"]
            picture = QImage(str(dest / "character" / f"{last}.png"))
            self.assertEqual(picture.convertToFormat(expected.format()), expected)

    def test_foot_pitch_holds_the_shoe_after_a_second_joint(self):
        r = renderer(self.p)
        poses = r.poses(None, 0)
        poses["a"].update(ankle=(60, 0), foot_pitch=1.5707963267948966)
        im = r.render(poses)
        # Ankle pivot is 40+30+60. Positive quarter-turn points the end down.
        self.assertGreater(im.pixelColor(130, 105).alpha(), 200)
        self.assertEqual(im.pixelColor(150, 85).alpha(), 0)
        self.assert_connected(im)

    def test_vertical_strand_has_independent_radii_and_a_stationary_socket(self):
        path = self.folder / "strand.png"
        part_png(path, "#aa7733", 10, 120)
        name, png = read_part(path)
        root, *rest = self.p.rig["bones"]
        root.update(part=name, pivot_x=5, pivot_y=0, x=100, y=40)
        self.p.rig_parts = {name: png}
        for item in rest[:3]:
            item.update(x=0, y=30)
        r = renderer(self.p)
        poses = r.poses(None, 0)
        poses["b"]["angle"] = -60
        wide = r.render(poses)
        root["bend"]["chain"][0]["radius"] = 3
        narrow = r.render(poses)
        self.assertNotEqual(wide, narrow)
        self.assertEqual(wide.copy(90, 40, 20, 25), narrow.copy(90, 40, 20, 25))
        for image in [wide, narrow]:
            self.assertGreater(image.pixelColor(100, 47).alpha(), 200)
            self.assert_connected(image)

    def test_curved_bind_path_and_changed_parent_transform(self):
        # The last segment bends back toward the root. Sorting joints along Y would lose it.
        _, a, b, c, _ = self.p.rig["bones"]
        a.update(x=25, y=0, angle=90)
        b.update(x=30, y=0, angle=90)
        c.update(x=18, y=0)
        root = self.p.rig["bones"][0]
        root.update(x=100, y=100, angle=-15, scale=90, pivot_y=10)
        file = self.folder / "wide.png"
        part_png(file, "#442277", 42, 72)
        name, png = read_part(file)
        self.p.rig_parts = {name: png}
        root["part"] = name
        r = renderer(self.p)
        pose = r.poses(None, 0)
        still = r.render(pose)
        pose["c"]["angle"] += 22
        bent = r.render(pose)
        self.assertNotEqual(still, bent)
        self.assert_connected(bent)
        self.assertEqual(r.render(r.poses(None, 0)), still)

    def test_bad_chain_is_rejected(self):
        root = self.p.rig["bones"][0]
        for invalid in (None, "b", [False], [{}],
                        [{"joint": "b", "radius": 0}], [{"joint": "b", "radius": True}],
                        [{"joint": "b", "radius": 1025}], [{"joint": []}]):
            root["bend"]["chain"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                renderer(self.p)
        for key in ("missing", "c", "a", "root", "other"):
            root["bend"]["chain"] = [dict(joint=key, radius=4)]
            with self.subTest(key=key), self.assertRaises(ValueError):
                renderer(self.p)
        root["bend"]["chain"] = [dict(joint="b", radius=10)]
        self.p.rig["bones"][2]["x"] = 0
        with self.assertRaisesRegex(ValueError, "위치"):
            renderer(self.p)

    def test_editor_edits_and_trims_only_the_disconnected_suffix(self):
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.close)
        editor.load(self.p)
        panel = editor.rig
        root = panel.bones[0]

        def edit(dialog):
            self.assertEqual(len(dialog.rows), 3)
            self.assertEqual(dialog.rows[1][1].count(), 1)
            self.assertEqual(dialog.rows[1][1].currentData(), "b")
            self.assertFalse(dialog.more.isEnabled())
            dialog.less.click()
            self.assertTrue(dialog.more.isEnabled())
            dialog.rows[-1][2].setValue(9)
            dialog.more.click()
            self.assertEqual(dialog.last(), "c")
            dialog.rows[-1][2].setValue(7)
            dialog.accept()
            return QDialog.Accepted

        with patch.object(RigBendDialog, "exec_", edit):
            panel.edit_bend()
        self.assertEqual(root["bend"]["chain"], [dict(joint="b", radius=9), dict(joint="c", radius=7)])
        panel.select_bone("c")
        panel.remove_bone()
        self.assertEqual(root["bend"]["chain"], [dict(joint="b", radius=9)])
        panel.select_bone("b")
        panel.parent_pick.setCurrentIndex(panel.parent_pick.findData("other"))
        panel.change_parent(0)
        self.assertEqual(root["bend"], {"joint": "a", "radius": 14})
        renderer(self.p)
