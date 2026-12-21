"""Bone hierarchies and the independent budget for distinct rig PNG files."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QApplication, QInputDialog

from minibuddies.authoring.archive import export_archive, inspect_archive, install_project, load_archive
from minibuddies.authoring.installed import sprite_record
from minibuddies.authoring.project import Project
from minibuddies.authoring.rig import RigRenderer, linked_parts, read_part, validate_rig
from minibuddies.authoring.rig_motion import subtree
from minibuddies.behaviors.engine import load_program
from minibuddies.ui.editor.behaviors import ArtDialog, BehaviorDialog
from minibuddies.ui.editor.dialog import PackEditor
from test_rig_editor import part_png
from test_rig_motion import bone


def full_project(folder):
    p = Project(kind="character", id="branches", name="나뭇가지")
    for i in range(128):
        path = folder / f"{i}.png"
        part_png(path, QColor(i, 42, 96), 6, 6)
        name, data = read_part(path)
        p.rig_parts[name] = data
    files = list(p.rig_parts)
    # 125 distinct base images, one switch, one expression sheet and one per-view image.
    bones = [dict(bone("root", 52, 70), part=files[0])]
    for i in range(1, 150):
        bones.append(dict(bone(f"b{i}", i % 15 * 8, i // 15 * 8, "root"), part=files[i % 125]))
    bones.append(bone("tip", 1, 2, "b1"))
    clip = dict(id="look", name="구도", ticks=3, samples=3, enabled=False, tracks={
        "b1": [dict(at=1, x=8, y=0, angle=0, scale=100, part=files[125])]})
    profile = dict(version=1, roles={"root": "root"}, actions={"idle": {"clip": "look"}},
                   art={"blink": {"part": files[126], "tile": [2, 1, 0]},
                        "smile": {"part": files[126], "tile": [2, 1, 1]}},
                   views={"look": {"art": {"blink": {"part": files[127]}}}})
    p.rig = dict(version=1, bones=bones, clips=[clip], behaviors=profile)
    return p


class RigLimitsTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def test_128_unique_parts_round_trip_with_more_bones_in_both_formats(self):
        p = full_project(self.folder)
        self.assertEqual(len(linked_parts(p.rig)), 128)
        for compact in (False, True):
            with self.subTest(compact=compact):
                p.compact_rig = compact
                path = self.folder / "test.mbpack"
                export_archive(p, path)
                restored = load_archive(path)
                self.assertEqual(restored.rig, p.rig)
                self.assertEqual(restored.rig_parts, p.rig_parts)
                dest, info = install_project(restored, self.folder / str(compact), set())
                model = load_program(sprite_record(dest / "character", info["name"]))
                self.assertEqual(len(model.renderer.bones), 151)
                self.assertTrue(model.sample("idle", .5).bounds)

    def test_129th_png_rejected_by_authoring_archive_and_on_disk_loader(self):
        p = full_project(self.folder)
        path = self.folder / "test.mbpack"
        export_archive(p, path)
        dest, info = install_project(p, self.folder / "installed", set())
        extra = self.folder / "extra.png"
        part_png(extra, "#987654", 6, 6)
        name, data = read_part(extra)
        p.rig_parts[name] = data
        p.rig["bones"][-1]["part"] = name
        with self.assertRaisesRegex(ValueError, "128"):
            validate_rig(p.rig, p.rig_parts)
        with ZipFile(path, "a") as archive:
            archive.writestr(name, data)
        with self.assertRaisesRegex(ValueError, "128"):
            inspect_archive(path)
        (dest / name).write_bytes(data)
        with self.assertRaisesRegex(ValueError, "파츠"):
            load_program(sprite_record(dest / "character", info["name"]))

    def test_editor_adds_siblings_and_replaces_only_exclusive_references_at_capacity(self):
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.close)
        editor.load(full_project(self.folder))
        panel = editor.rig
        with patch.object(QInputDialog, "getText", return_value=("가지", True)):
            for _ in range(2):
                panel.select_bone("root")
                panel.add_bone()
                self.assertEqual(panel.bone()["parent"], "root")
        self.assertEqual(len(panel.bones), 153)
        self.assertIn("128 / 128", panel.part_usage.text())

        def choose(i):
            with patch("minibuddies.ui.editor.rigging.run_native_dialog", return_value=(str(self.folder / i), "")):
                panel.choose_part()

        choose("1.png")
        shared = panel.bone()["part"]
        extra = self.folder / "new.png"
        part_png(extra, "#223355", 6, 6)
        with patch("minibuddies.ui.editor.rigging.show_error") as error:
            choose("new.png")
            error.assert_called_once()
            self.assertEqual(panel.bone()["part"], shared)
        panel.select_bone("b90")
        choose("new.png")
        self.assertEqual(panel.bone()["part"], read_part(extra)[0])
        panel.detach_part()
        self.assertIn("127 / 128", panel.part_usage.text())
        self.assertEqual(len(validate_rig(panel.rig, panel.parts)), 127)

    def test_key_and_expression_replacements_at_capacity(self):
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.close)
        editor.load(full_project(self.folder))
        panel = editor.rig
        panel.select_bone("b1")
        panel.inspector.setCurrentIndex(1)
        extra = self.folder / "switch.png"
        part_png(extra, "#119944", 6, 6)
        name, _ = read_part(extra)
        with patch("minibuddies.ui.editor.rigging.run_native_dialog", return_value=(str(extra), "")), \
                patch("minibuddies.ui.editor.rigging.show_error") as error:
            # An inherited key still uses the old PNG. Only replacing its exact tick frees it.
            panel.slider.setValue(2)
            panel.choose_key_part()
            error.assert_called_once()
            self.assertNotIn(name, panel.parts)
            panel.slider.setValue(1)
            panel.choose_key_part()
            self.assertEqual(panel.clip()["tracks"]["b1"][0]["part"], name)
        dialog = BehaviorDialog(panel)
        self.addCleanup(dialog.close)
        art = ArtDialog(dialog)
        self.addCleanup(art.close)
        art.items.setCurrentRow(list(art.names).index("blink"))
        with patch("minibuddies.ui.editor.behavior_parts.run_native_dialog",
                   return_value=(str(self.folder / "125.png"), "")), \
                patch("minibuddies.ui.editor.behavior_parts.show_error") as error:
            art.choose()
            error.assert_called_once()
            self.assertIn("tile", art.art["blink"])
            art.art.pop("smile")
            art.choose()
            self.assertNotIn("tile", art.art["blink"])
        self.assertIn("smile", dialog.profile["art"])

    def test_multiple_children_inherit_motion_without_sharing_a_transform(self):
        root = dict(bone("head", 100, 100), angle=90)
        left = bone("left", -20, 0, "head")
        right = bone("right", 20, 0, "head")
        tip = bone("tip", 0, 10, "left")
        rig = RigRenderer([left, tip, root, right], {})
        transforms = rig.transforms(None, 0)
        self.assertEqual(transforms["left"].map(QPointF()), QPointF(100, 80))
        self.assertEqual(transforms["right"].map(QPointF()), QPointF(100, 120))
        self.assertEqual(transforms["tip"].map(QPointF()), QPointF(90, 80))
        self.assertEqual(list(subtree(rig.bones, "head", True)), ["head", "left", "tip", "right"])

    def test_deep_chain_out_of_layer_order_and_cycles(self):
        chain = [bone("root", 1, 0)]
        for i in range(1500):
            chain.append(bone(f"j{i}", 1, 0, chain[-1]["id"]))
        rig = dict(version=1, bones=chain[::-1], clips=[])
        renderer = RigRenderer(rig["bones"], validate_rig(rig, {}))
        transforms = renderer.transforms(None, 0)
        self.assertEqual(transforms["j1499"].map(QPointF()), QPointF(1501, 0))
        self.assertEqual(list(subtree(renderer.bones, "root", True)), [b["id"] for b in chain])
        chain[0]["parent"] = "j1499"
        with self.assertRaisesRegex(ValueError, "순환"):
            validate_rig(rig, {})
        chain[0]["parent"] = "absent"
        with self.assertRaisesRegex(ValueError, "상위 뼈"):
            validate_rig(rig, {})
