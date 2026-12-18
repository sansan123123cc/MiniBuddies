"""Automatic gait must work with arbitrary bone names and preserve old walk clips."""

from copy import deepcopy
from math import atan2, cos, hypot, sin
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QImage, QPainter
from PyQt5.QtWidgets import QApplication, QDialog

from minibuddies.authoring.archive import export_archive, install_project, load_archive
from minibuddies.authoring.installed import sprite_record
from minibuddies.authoring.project import Project
from minibuddies.authoring.rig import RigRenderer, read_part, sample_times, validate_rig
from minibuddies.authoring.rig_gait import defaults, foot_path
from minibuddies.ui.editor.dialog import PackEditor
from minibuddies.ui.editor.rig_motion import ControlDialog, MotionDialog
from minibuddies.ui.editor.rig_gait import GaitDialog, advice


def bone(key, x, y, parent=None):
    return dict(id=key, name=key, x=x, y=y, parent=parent, pivot_x=0, pivot_y=0, scale=100, angle=0)


def make_project(thigh=30, calf=34, scale=100):
    distance = round((thigh + calf - 3) * scale / 100)
    bones = [bone("p", 128, 200 - distance), bone("a", -7, 0, "p"), bone("b", 7, 0, "p"),
             bone("c", 0, thigh, "a"), bone("d", 0, thigh, "b"),
             bone("u", -6, -10, "p"), bone("v", 6, -10, "p"), bone("marker", 11, 22)]
    bones[0]["scale"] = scale
    stride = min(40, round(distance * 0.6))
    controls = [dict(kind="walk", bone=key, joint=joint, tip_x=0, tip_y=calf, x=x, y=200,
                     bend=1, stride=stride, lift=4, phase=0)
                for key, joint, x in [("a", "c", 110), ("b", "d", 146)]]
    controls.extend(dict(kind="ink", bone=key, joint=joint, width=2, palette=i)
                    for i, (key, joint) in enumerate([("a", "c"), ("b", "d")]))
    clip = dict(id="move", name="발걸음", enabled=True, ticks=100, samples=16, tracks={},
                motion=controls, walk_cycle=True, gait=defaults(), pixel=64)
    return Project(kind="character", id="gait", name="발걸음", rig=dict(version=1, bones=bones, clips=[clip]))


def renderer(project):
    rig = project.rig
    return RigRenderer(rig["bones"], validate_rig(rig, project.rig_parts, project.frames),
                       project.frames, rig["clips"])


class GaitTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.project = make_project()
        self.clip = self.project.rig["clips"][0]
        self.folder = Path(self.enterContext(TemporaryDirectory(prefix="mb-gait-")))

    def test_two_steps_advance_and_leg_lengths_survive_scale_and_seeking(self):
        for thigh, calf, scale in [(12, 16, 80), (28, 32, 100), (50, 43, 125)]:
            with self.subTest(thigh=thigh, calf=calf, scale=scale):
                project = make_project(thigh, calf, scale)
                r = renderer(project)
                clip = project.rig["clips"][0]
                stride = clip["motion"][0]["stride"]
                steps = []
                support = {}
                for t in range(101):
                    poses = r.poses(clip, t % 100)
                    world = r.world_transforms(poses)
                    planted = 0
                    for i, (top, knee) in enumerate([("a", "c"), ("b", "d")]):
                        hip = world[top].map(QPointF())
                        joint = world[knee].map(QPointF())
                        end = world[knee].map(QPointF(0, calf))
                        self.assertAlmostEqual(hypot((hip-joint).x(), (hip-joint).y()), thigh * scale / 100)
                        self.assertAlmostEqual(hypot((joint-end).x(), (joint-end).y()), calf * scale / 100)
                        status, _, _, missed = poses[knee]["contact"]
                        if status == "swing":
                            support.pop(i, None)
                            continue
                        planted += 1
                        self.assertFalse(missed)
                        self.assertAlmostEqual(end.y(), 200)
                        x = end.x() + stride * t / 100
                        self.assertAlmostEqual(x, support.setdefault(i, x))
                        if t % 100 == 50*i:
                            steps.append(x)
                    self.assertGreaterEqual(planted, 1)
                self.assertLess(steps[0], steps[1])
                self.assertLess(steps[1], steps[2])
                self.assertAlmostEqual(steps[2] - steps[0], stride)
                self.assertEqual(r.poses(clip, 17), renderer(project).poses(clip, 17))

    def test_heel_and_toe_pivots_stay_stationary_and_clear_the_floor(self):
        gait = dict(defaults(), length=20)
        seen = set()
        for i in range(101):
            t = i / 100
            foot = foot_path(120, 180, 40, 7, t, 12, gait)
            seen.add(foot.contact)
            for x in [-10, 10]:
                point = foot.ankle + QPointF(x*cos(foot.pitch)-12*sin(foot.pitch),
                                             x*sin(foot.pitch)+12*cos(foot.pitch))
                self.assertLessEqual(point.y(), 180.00001)
                if foot.contact == ("heel" if x < 0 else "toe"):
                    self.assertAlmostEqual(point.x() + 40*t, 120 + 40*0.29 + x)
                    self.assertAlmostEqual(point.y(), 180)
        self.assertEqual(seen, {"heel", "flat", "toe", "swing"})
        self.assertEqual(foot_path(120, 180, 40, 7, 0, 12, gait).ankle,
                         foot_path(120, 180, 40, 7, 1, 12, gait).ankle)

    def test_weight_knee_and_optional_arm_swing(self):
        self.clip["gait"].update(arms={"a": "u", "b": "v"}, knee=14, drop=0, sway=3)
        r = renderer(self.project)
        first = r.poses(self.clip, 0)
        self.assertGreater(first["u"]["angle"], 0)
        self.assertAlmostEqual(first["u"]["angle"], -first["v"]["angle"])
        self.assertEqual((first["marker"]["x"], first["marker"]["y"]), (11, 22))
        self.assertLess(r.poses(self.clip, 29)["p"]["x"], 128)
        self.assertGreater(r.poses(self.clip, 79)["p"]["x"], 128)
        self.assertAlmostEqual(r.poses(self.clip, 29)["c"]["angle"], 14)
        self.clip["motion"][0]["x"] = 600
        self.assertTrue(r.poses(self.clip, 20)["c"]["contact"][-1])

    def test_clip_without_gait_keeps_both_manual_phases(self):
        del self.clip["gait"]
        r = renderer(self.project)
        at = r.transforms(self.clip, 25)
        for key in ["c", "d"]:
            self.assertNotIn("contact", r.poses(self.clip, 25)[key])
        self.assertAlmostEqual(at["c"].map(QPointF(0, 34)).x(), 110)
        self.assertAlmostEqual(at["d"].map(QPointF(0, 34)).x(), 146)

    def test_mesh_rolls_and_reopens_in_both_archive_formats(self):
        png = self.folder / "limb.png"
        image = QImage(36, 80, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        painter.fillRect(15, 0, 6, 70, Qt.black)
        painter.fillRect(8, 67, 20, 7, Qt.red)
        painter.end()
        image.save(str(png))
        part, data = read_part(png)
        self.project.rig_parts[part] = data
        self.clip.pop("pixel")
        self.clip["motion"] = self.clip["motion"][:2]
        self.clip["gait"]["length"] = 20
        for b, c in zip(self.project.rig["bones"][1:3], self.clip["motion"]):
            b.update(part=part, pivot_x=18, bend={"joint": c["joint"], "radius": 7})
            c.update(sole=10, tip_y=44)
        r = renderer(self.project)
        self.assertLess(r.poses(self.clip, 0)["c"]["foot_pitch"], 0)
        self.assertGreater(r.poses(self.clip, 54)["c"]["foot_pitch"], 0)
        # The planted heel is visibly lower than the toe on the rendered PNG.
        poses = r.poses(self.clip, 0)
        poses["b"]["part"] = None
        q = r.render(poses)
        ends = [max(y for y in range(256) if q.pixelColor(x, y).red() > 140 and q.pixelColor(x, y).alpha() > 100)
                for x in (131, 143)]
        self.assertGreater(ends[0], ends[1])
        for compact in (True, False):
            self.project.compact_rig = compact
            path = self.folder / f"check-{compact}.mbpack"
            export_archive(self.project, path)
            restored = load_archive(path)
            self.assertEqual(self.project.rig, restored.rig)
            folder, _ = install_project(restored, self.folder / str(compact), set())
            record = sprite_record(folder / "character", "연습")
            self.assertEqual(record["cycle_size"]["walk"], self.clip["motion"][0]["stride"]/256)
            for tick, number in zip(sample_times(self.clip, r), record["cycles"]["walk"]):
                self.assertEqual((folder / "character" / f"{number}.png").read_bytes(), r.sprite(self.clip, tick))

    def test_invalid_settings_rejected(self):
        for data in [None, {}, dict(defaults(), support=40), dict(defaults(), roll=True),
                     dict(defaults(), knee=-1), dict(defaults(), arms={"a": "p"}),
                     dict(defaults(), arms={"b": "missing"}), dict(defaults(), arms={"a": "u", "b": "u"})]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.clip["gait"] = data
                renderer(self.project)
        self.clip["gait"] = defaults()
        self.clip["motion"].pop(0)
        with self.assertRaises(ValueError):
            renderer(self.project)

    def test_shoe_bone_lands_on_its_pivot_and_can_be_bound_in_editor(self):
        self.project.rig["bones"].extend([bone("shoe1", 0, 26, "c"), bone("shoe2", 0, 26, "d")])
        self.clip["gait"]["length"] = 16
        for i in (0, 1):
            self.clip["motion"][i].update(sole=8, shoe=f"shoe{i+1}")
        r = renderer(self.project)
        for tick in range(100):
            pose = r.poses(self.clip, tick)
            transforms = r.world_transforms(pose)
            for knee, shoe in [("c", "shoe1"), ("d", "shoe2")]:
                contact, x, y, missed = pose[knee]["contact"]
                self.assertFalse(missed)
                self.assertNotIn("ankle", pose[knee])
                m = transforms[shoe]
                angle = atan2(m.m12(), m.m11())
                if contact == "swing":
                    continue
                self.assertAlmostEqual(m.map(QPointF(-8 if angle < -1e-6 else 8, 8)).y(), 200)
                delta = {"heel": -8, "toe": 8, "flat": 0}[contact]
                self.assertLess((m.map(QPointF(delta, 8))-QPointF(x, y)).manhattanLength(), 1e-6)
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.deleteLater)
        editor.load(self.project)
        m = MotionDialog(editor.rig)
        self.addCleanup(m.deleteLater)
        d = ControlDialog(m, "walk", m.stack[0])
        self.assertEqual(d.picks["shoe"].currentData(), "shoe1")
        self.assertFalse(d.fields["tip_y"].isEnabled())
        d.fields["sole"].setValue(9)
        self.assertEqual(d.fields["tip_y"].value(), 35)
        d.accept()
        self.assertEqual(d.data["shoe"], "shoe1")
        self.clip["motion"][0]["shoe"] = "shoe2"
        with self.assertRaisesRegex(ValueError, "발목"):
            renderer(self.project)

    def test_editor_drafts_preview_cancel_commit_and_disable(self):
        del self.clip["gait"]
        original = deepcopy(self.clip)
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.deleteLater)
        editor.load(self.project)
        panel = editor.rig
        panel.inspector.setCurrentIndex(1)
        m = MotionDialog(panel)
        self.addCleanup(m.deleteLater)
        self.assertTrue(m.gait_button.isEnabled())
        self.assertIn("시작 시점", advice(m.stack, None))
        d = GaitDialog(m)
        d.stride.setValue(44)
        d.reject()
        self.assertEqual(self.clip, original)
        self.assertEqual(m.stack, original["motion"])
        d = GaitDialog(m)
        d.stride.setValue(44)
        d.arms["a"].setCurrentIndex(d.arms["a"].findData("u"))
        d.slider.setValue(25)
        self.assertFalse(d.preview.pixmap().isNull())
        d.accept()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.assertEqual(self.clip, original)
        m.accept()
        self.assertEqual(self.clip["gait"]["arms"], {"a": "u"})
        self.assertEqual([c["stride"] for c in self.clip["motion"][:2]], [44, 44])
        m = MotionDialog(panel)
        self.addCleanup(m.deleteLater)
        d = GaitDialog(m)
        d.enabled.setChecked(False)
        d.accept()
        m.accept()
        self.assertNotIn("gait", self.clip)
