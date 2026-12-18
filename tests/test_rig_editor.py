import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QColor, QImage
from PyQt5.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog

from minibuddies.authoring.archive import export_archive, install_project, load_archive
from minibuddies.authoring.project import Project
from minibuddies.authoring.rig import RIG_FILE, RigRenderer, pose_at, read_part, sample_times, validate_rig
from minibuddies.plugins.packs import read_pack
from minibuddies.plugins.scenes import read_timeline
from minibuddies.ui.editor.dialog import PackEditor
from minibuddies.ui.editor.rigging import RigBendDialog, RigClipDialog


def part_png(path, color, width, height):
    image = QImage(width, height, QImage.Format_ARGB32)
    image.fill(QColor(color))
    if not image.save(str(path)):
        raise RuntimeError("Could not save the test part.")


class RigEditorTest(unittest.TestCase):
    def setUp(self):
        self.qapp = QApplication.instance() or QApplication([])
        self.directory = Path(self.enterContext(TemporaryDirectory(prefix="mbpack-rig-")))

    def test_edit_rig_save_reopen_and_install_a_playable_action(self):
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.deleteLater)
        editor.load(Project(kind="character", id="paper-cat", name="종이 고양이"))
        panel = editor.rig
        self.assertTrue(editor.tabs.isTabVisible(editor.tabs.indexOf(panel)))
        body = self.directory / "body.png"
        paw = self.directory / "paw.png"
        part_png(body, "#ce669a", 42, 54)
        part_png(paw, "#ffd074", 30, 12)
        with patch.object(QInputDialog, "getText", side_effect=[("몸통", True), ("앞발", True)]):
            panel.add_bone()
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(body), "")):
                panel.choose_part()
            panel.rest_fields["y"].setValue(170)
            panel.add_bone()
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(paw), "")):
            panel.choose_part()
        panel.rest_fields["x"].setValue(20)
        panel.pivots["x"].setValue(0)
        root, arm = panel.bones
        self.assertEqual(arm["parent"], root["id"])
        self.assertIn("0번은 리깅 기본 자세 사용", editor.frames.summary.text())

        def create(dialog):
            dialog.name.setText("앞발 인사")
            dialog.duration.setValue(400)
            dialog.samples.setValue(256)
            self.assertIn("257장", dialog.estimate.text())
            dialog.enabled.setChecked(False)
            self.assertIn("1장 /", dialog.estimate.text())
            dialog.enabled.setChecked(True)
            dialog.duration.setValue(16)
            dialog.samples.setValue(5)
            self.assertIn("6장 /", dialog.estimate.text())
            dialog.accept()
            return QDialog.Accepted

        with patch.object(RigClipDialog, "exec_", create):
            panel.add_clip()
        panel.slider.setValue(15)
        panel.key_fields["angle"].setValue(-90)
        panel.select_bone(root["id"])
        panel.key_fields["y"].setValue(165)
        panel.slider.setValue(7)
        self.assertAlmostEqual(panel.canvas.renderer.transforms(panel.clip(), 7)[arm["id"]].map(QPointF()).x(), 148)

        pack_path = self.directory / "paper-cat.mbpack"
        export_archive(editor.project, pack_path)
        self.assertEqual(editor.project.frames, {})
        self.assertEqual(editor.project.rules["actions"], [])
        with ZipFile(pack_path) as archive:
            self.assertIn(RIG_FILE, archive.namelist())
            self.assertIn("character/0.png", archive.namelist())
        restored = load_archive(pack_path)
        self.assertEqual(restored.rig, editor.project.rig)
        self.assertEqual(restored.rig_parts, editor.project.rig_parts)
        self.assertEqual(restored.frames, {})
        self.assertIsNone(restored.cover)
        editor.load(restored)
        self.assertEqual(editor.rig.clip_pick.currentText(), "앞발 인사")
        self.assertEqual(editor.rig.bone_list.count(), 2)
        self.assertIsNotNone(editor.step_image({"frame": 0}, restored.id))
        self.assertIsNone(editor.prepare(), "The generated rest pose must not become an explicit cover.")
        editor.rig.inspector.setCurrentIndex(1)
        editor.rig.select_bone(arm["id"])
        editor.rig.slider.setValue(15)
        self.assertEqual(editor.rig.key_fields["angle"].value(), -90)
        settings = RigClipDialog(editor.rig, editor.rig.clip())
        self.addCleanup(settings.deleteLater)
        self.assertIn("6장 /", settings.estimate.text())

        installed, _ = install_project(restored, self.directory / "installed", set())
        pack, _ = read_pack(installed, 0)
        self.assertEqual([action.label for action in pack.actions], ["앞발 인사"])
        action = pack.actions[0]
        self.assertEqual(action.timeline.duration, 16)
        self.assertTrue(action.lock_ground)
        first, last = action.frames[0][0], action.frames[-1][0]
        start_image = QImage(str(installed / "character" / f"{first}.png"))
        end_image = QImage(str(installed / "character" / f"{last}.png"))
        self.assertEqual(start_image.pixelColor(165, 170).name(), "#ffd074")
        self.assertEqual(end_image.pixelColor(148, 144).name(), "#ffd074")
        self.assertEqual(end_image.pixelColor(165, 170).alpha(), 0)

    def test_flow_passes_interior_keys_and_stops_at_reversals_without_overshoot(self):
        bone = {"angle": 0, "scale": 100, "x": 0, "y": 0}
        keys = [{**bone, "at": tick, "x": x, "easing": "flow"}
                for tick, x in [(10, 50), (20, 100), (25, 80), (40, 80)]]
        xs = [pose_at(bone, keys, t)["x"] for t in range(41)]
        self.assertEqual(xs[0:21:10], [0, 50, 100])
        self.assertGreater(xs[11] - xs[9], 9)
        self.assertEqual(xs[:21], sorted(xs[:21]))
        self.assertEqual(xs[20:], sorted(xs[20:], reverse=True))
        self.assertEqual(xs[25:], [80] * 16)
        self.assertEqual(pose_at(bone, keys, 1)["stretch"], 100)

    def test_adaptive_sampling_prioritizes_fast_motion_over_a_long_hold(self):
        bone = {"id": "arm", "x": 10, "y": 10, "angle": 0, "scale": 100}
        renderer = RigRenderer([bone], {})
        clip = {"name": "빠른 인사", "ticks": 2_147_483_647, "samples": 8, "adaptive": True,
                "tracks": {"arm": [{**bone, "at": 12, "x": 170, "easing": "flow"}]}}
        times = sample_times(clip, renderer)
        self.assertEqual(len(times), 8)
        self.assertEqual(times[0], 0)
        self.assertEqual(times[-2:], [12, clip["ticks"] - 1])
        clip["adaptive"] = False
        self.assertEqual(sample_times(clip, renderer)[1], 12)

    def test_key_drawing_layer_and_stretch_follow_the_saved_timing(self):
        parts = {}
        for color in ("red", "blue", "green"):
            file = self.directory / (color + ".png")
            part_png(file, color, 20, 20)
            path, data = read_part(file)
            parts[path] = data
        red, blue, green = parts
        pose = {"x": 50, "y": 50, "scale": 100, "angle": 0}
        arm = {**pose, "id": "arm", "name": "팔", "part": red, "pivot_x": 0, "pivot_y": 0}
        hair = {**arm, "id": "hair", "name": "머리카락", "part": blue}
        clip = {"id": "blink", "name": "눈 깜빡이기", "ticks": 85, "enabled": True, "samples": 70,
                "tracks": {"arm": [{**pose, "at": 12, "layer": 1, "part": green, "stretch": 50},
                                   {**pose, "at": 65, "easing": "hold"}]}}
        rig = {"version": 1, "bones": [arm, hair], "clips": [clip]}
        project = Project(kind="character", id="layer-test", name="교체", rig=rig, rig_parts=parts)
        target = self.directory / "parts.mbpack"
        export_archive(project, target)
        restored = load_archive(target)
        self.assertEqual(restored.rig_parts, parts)
        self.assertEqual(restored.rig, rig)
        root, _ = install_project(restored, self.directory / "test-playback", set())
        pack, _ = read_pack(root, 0)
        action, = pack.actions
        self.assertEqual(len(action.frames), 70)
        self.assertEqual(action.timeline.duration, 85)
        self.assertFalse(action.lock_ground)
        for beat in action.timeline.beats:
            image = QImage(str(root / "character" / f"{beat.frame}.png"))
            self.assertEqual(image.pixelColor(55, 55), QColor("green" if 12 <= beat.at < 65 else "blue"))
            self.assertEqual(image.pixelColor(55, 65), QColor("blue"))
        with self.assertRaisesRegex(ValueError, "64"):
            read_timeline({"frames": [{"frame": 0, "ticks": 1}] * 65}, "frames", None)

    def test_pack_preview_uses_sampled_tick_and_releases_it_when_stopped(self):
        file = self.directory / "paw.png"
        part_png(file, "#a75263", 20, 10)
        path, data = read_part(file)
        pose = {"x": 50, "y": 50, "scale": 100, "angle": 0}
        bone = {**pose, "id": "arm", "name": "팔", "part": path, "pivot_x": 0, "pivot_y": 0}
        clip = {"id": "wave", "name": "인사", "ticks": 40, "enabled": True, "samples": 3,
                "tracks": {"arm": [{**pose, "at": 20, "y": 90}]}}
        rig = {"version": 1, "bones": [bone], "clips": [clip]}
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.deleteLater)
        editor.load(Project(kind="character", id="wave", name="인사", rig=rig, rig_parts={path: data}))
        panel = editor.rig
        panel.slider.setValue(15)
        panel.toggle_play()
        self.assertEqual(panel.canvas.tick, 0)
        self.assertEqual(panel.canvas.ground, 60 / 256)
        panel.stop()
        self.assertEqual(panel.canvas.tick, 15)
        clip["lock_ground"] = True
        panel.toggle_play()
        self.assertIsNone(panel.canvas.ground)
        panel.stop()
        panel.sample_preview.setChecked(False)
        panel.toggle_play()
        self.assertEqual(panel.canvas.tick, 15)
        panel.stop()

    def test_hierarchical_rotation_and_cycle_validation(self):
        root = {"id": "root", "name": "몸통", "parent": None, "x": 100, "y": 100, "angle": 90,
                "scale": 200, "pivot_x": 0, "pivot_y": 0}
        child = {**root, "id": "arm", "name": "팔", "parent": "root", "x": 20, "y": 0, "angle": 0, "scale": 100}
        rig = {"version": 1, "bones": [child, root], "clips": []}
        self.assertEqual(validate_rig(rig, {}), {})
        transform = RigRenderer(rig["bones"], {}).transforms(None, 0)["arm"]
        self.assertEqual(transform.map(QPointF()), QPointF(100, 140))
        self.assertEqual(transform.map(QPointF(10, 0)), QPointF(100, 160))
        root["parent"] = "arm"
        with self.assertRaisesRegex(ValueError, "순환"):
            validate_rig(rig, {})

    def test_bent_png_stays_connected_and_survives_pack_round_trip(self):
        path = self.directory / "arm.png"
        part_png(path, "#ffd074", 72, 14)
        part, data = read_part(path)
        root = {"id": "upper", "name": "위팔", "x": 70, "y": 100, "angle": 0, "scale": 100,
                "pivot_x": 0, "pivot_y": 7, "part": part}
        elbow = {"id": "elbow", "name": "팔꿈치", "parent": "upper", "x": 30, "y": 0, "angle": 0,
                 "scale": 100, "pivot_x": 0, "pivot_y": 0}
        clip = {"id": "bend", "name": "팔 접기", "ticks": 21, "samples": 12, "enabled": True,
                "tracks": {"elbow": [{"at": 20, "x": 30, "y": 0, "angle": 90, "scale": 100, "easing": "ease-in"}]}}
        rig = {"version": 1, "bones": [root, elbow], "clips": [clip]}
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.deleteLater)
        editor.load(Project(kind="character", id="bend-test", name="팔 변형", rig=rig, rig_parts={part: data}))

        def bend(dialog):
            dialog.joint.setCurrentIndex(dialog.joint.findData("elbow"))
            dialog.radius.setValue(15)
            dialog.accept()
            return QDialog.Accepted

        with patch.object(RigBendDialog, "exec_", bend):
            editor.rig.edit_bend()
        self.assertEqual(root["bend"], {"joint": "elbow", "radius": 15})
        self.assertEqual(pose_at(elbow, clip["tracks"]["elbow"], 10)["angle"], 22.5)
        editor.rig.inspector.setCurrentIndex(1)
        editor.rig.select_bone("elbow")
        editor.rig.slider.setValue(20)
        self.assertEqual(editor.rig.key_easing.currentData(), "ease-in")

        archive = self.directory / "bend.mbpack"
        export_archive(editor.project, archive)
        restored = load_archive(archive)
        self.assertEqual(restored.rig, rig)
        installed, _ = install_project(restored, self.directory / "runtime", set())
        pack, _ = read_pack(installed, 0)
        first, last = pack.actions[0].frames[0][0], pack.actions[0].frames[-1][0]
        straight = QImage(str(installed / "character" / f"{first}.png"))
        bent = QImage(str(installed / "character" / f"{last}.png"))
        self.assertGreater(straight.pixelColor(130, 100).alpha(), 220)
        self.assertGreater(bent.pixelColor(80, 100).alpha(), 220)
        self.assertGreater(bent.pixelColor(100, 129).alpha(), 220)
        self.assertEqual(bent.pixelColor(130, 100).alpha(), 0)
        occupied = {(x, y) for y in range(80, 146) for x in range(60, 150)
                    if bent.pixelColor(x, y).alpha() >= 128}
        pending = [occupied.pop()]
        while pending:
            x, y = pending.pop()
            for neighbor in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if neighbor in occupied:
                    occupied.remove(neighbor)
                    pending.append(neighbor)
        self.assertFalse(occupied, "The baked texture separated around the joint.")
        editor.load(restored)
        editor.rig.select_bone("elbow")
        editor.rig.parent_pick.setCurrentIndex(0)
        editor.rig.change_parent(0)
        self.assertNotIn("bend", restored.rig["bones"][0])
