from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QBuffer, QIODevice, Qt
from PyQt5.QtGui import QColor, QImage, QPainter
from PyQt5.QtWidgets import QApplication, QDialog

from minibuddies.authoring.archive import export_archive, load_archive
from minibuddies.authoring.project import Project
from minibuddies.authoring.rig import RigRenderer, read_part, sample_times, validate_rig
from minibuddies.authoring.rig_drawings import drawing_at
from minibuddies.ui.editor.dialog import PackEditor
from minibuddies.ui.editor.rig_drawings import DrawingDialog


def png(x, color, size=256):
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.fillRect(x, size // 2 - 6, 12, 12, QColor(color))
    painter.end()
    data = QBuffer()
    data.open(QIODevice.WriteOnly)
    assert image.save(data, "PNG")
    return bytes(data.data())


class DrawingTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.root = Path(self.enterContext(TemporaryDirectory(prefix="mb-drawings-")))
        file = self.root / "test.png"
        file.write_bytes(png(0, "green", 12))
        path, data = read_part(file)
        start = dict(x=34, y=128, angle=0, scale=100)
        bone = dict(start, id="arm", name="손", part=path, pivot_x=0, pivot_y=6)
        self.clip = dict(id="reach", name="손 내밀기", enabled=True, ticks=11, samples=5,
                         drawings=[dict(at=0, frame=0), dict(at=10, frame=21)],
                         tracks={"arm": [dict(start, at=0), dict(start, at=10, x=134)]})
        self.project = Project(kind="character", id="sprite-rig", name="예시",
                               frames={0: png(34, "red"), 21: png(134, "blue")},
                               rig={"version": 1, "bones": [bone], "clips": [self.clip]},
                               rig_parts={path: data})

    def renderer(self):
        p = self.project
        return RigRenderer(p.rig["bones"], validate_rig(p.rig, p.rig_parts, p.frames), p.frames)

    def test_originals_are_exact_and_only_gaps_are_baked(self):
        p = self.project
        renderer = self.renderer()
        self.assertEqual(renderer.sprite(self.clip, 0), p.frames[0])
        self.assertEqual(renderer.sprite(self.clip, 10), p.frames[21])
        self.assertEqual(renderer.frame(self.clip, 5).pixelColor(90, 128), QColor("green"))
        self.assertEqual(renderer.frame(self.clip, 5, originals_only=True).pixelColor(40, 128), QColor("red"))
        original = deepcopy(p)
        path = self.root / "roundtrip.mbpack"
        export_archive(p, path)
        self.assertEqual(p, original)
        with ZipFile(path) as archive:
            steps = json.loads(archive.read("plugin.json"))["actions"][0]["frames"]
            baked = json.loads(archive.read("rig/rig.json"))["baked"]
            self.assertEqual(len(baked), 3)
            self.assertNotIn(0, baked)
            self.assertNotIn(21, baked)
            self.assertEqual([step["frame"] for step in (steps[0], steps[-1])], [0, 21])
            self.assertEqual(sum(step["ticks"] for step in steps), 11)
            for number, data in p.frames.items():
                self.assertEqual(archive.read(f"character/{number}.png"), data)
        restored = load_archive(path)
        self.assertEqual(restored.frames, original.frames)
        self.assertEqual(restored.rig, original.rig)

    def test_holds_and_short_gaps_keep_all_drawing_times(self):
        c = self.clip
        c["drawings"] = [dict(at=1, frame=0, mode="hold"), dict(at=7, frame=21), dict(at=9, frame=0)]
        self.assertEqual(sample_times(c), [0, 1, 7, 8, 9])
        self.assertEqual([drawing_at(c, t) for t in (0, 6, 7, 8, 9, 10)], [0, 0, 21, None, 0, 0])
        c["samples"] = 1
        self.assertEqual(sample_times(c), [0, 1, 7, 8, 9])

    def test_skin_binds_either_drawing_to_its_own_skeleton(self):
        p = self.project
        p.rig["bones"][0].pop("part")
        p.rig_parts.clear()
        self.clip["drawings"][0]["mode"] = "skin"
        r = self.renderer()
        self.assertEqual(r.frame(self.clip, 2).pixelColor(60, 128), QColor("red"))
        self.assertEqual(r.frame(self.clip, 8).pixelColor(120, 128), QColor("blue"))
        self.assertEqual(r.frame(self.clip, 5).pixelColor(40, 128).alpha(), 0)
        p.rig["bones"].append(dict(id="pin", name="고정점", x=225, y=120, angle=0,
                                  scale=100, pivot_x=0, pivot_y=0))
        self.clip["tracks"]["arm"][-1]["x"] = 44
        p.frames[21] = png(44, "blue")
        r = self.renderer()
        self.assertEqual(r.frame(self.clip, 3).pixelColor(47, 128), QColor("red"))
        path = self.root / "skin.mbpack"
        export_archive(p, path)
        self.assertEqual(load_archive(path).rig, p.rig)

    def test_missing_frame_duplicate_tick_and_forged_reference_are_rejected(self):
        p = self.project
        for item in [dict(at=0, frame=21), dict(at=10, frame=100), dict(at=11, frame=0),
                     dict(at=10, frame=True), dict(at=10, frame=0, mode="other")]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                copy = deepcopy(p)
                copy.rig["clips"][0]["drawings"][-1] = item
                export_archive(copy, self.root / "bad.mbpack")
        archive = self.root / "original.mbpack"
        bad = self.root / "tampered.mbpack"
        export_archive(p, archive)
        with ZipFile(archive) as src, ZipFile(bad, "w") as dst:
            for name in src.namelist():
                data = src.read(name)
                if name == "rig/rig.json":
                    doc = json.loads(data)
                    doc["source"]["clips"][0]["drawings"][0]["frame"] = doc["baked"][0]
                    data = json.dumps(doc).encode()
                dst.writestr(name, data)
        with self.assertRaisesRegex(ValueError, "원화"):
            load_archive(bad)

    def test_editor_assignment_capture_jump_and_unlink(self):
        p = self.project
        del self.clip["drawings"]
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.deleteLater)
        editor.load(p)
        panel = editor.rig
        panel.inspector.setCurrentIndex(1)
        bar = panel.drawings

        def assign(dialog):
            self.assertEqual(dialog.mode.currentData(), "parts")
            if panel.slider.value():
                dialog.capture()
            return QDialog.Accepted

        with patch.object(DrawingDialog, "exec_", assign):
            bar.assign()
            panel.slider.setValue(10)
            bar.assign()
        self.assertEqual(len(p.frames), 3)
        self.assertEqual(bar.keys.count(), 2)
        bar.jump(0)
        self.assertEqual(panel.slider.value(), 0)
        self.assertEqual(panel.canvas.renderer.sprite(panel.clip(), 0), p.frames[0])
        with patch("minibuddies.ui.editor.frames.show_error") as error:
            editor.frames.refresh(0)
            editor.frames.remove()
            error.assert_called_once()
        bar.remove()
        self.assertIn(0, p.frames)
        self.assertEqual(len(self.clip["drawings"]), 1)
        bar.jump(0)
        bar.remove()
        self.assertNotIn("drawings", self.clip)
        self.assertEqual(len(self.clip["tracks"]["arm"]), 2)
