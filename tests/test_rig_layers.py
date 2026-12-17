from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile
import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QImage
from PyQt5.QtWidgets import QApplication, QDialog, QInputDialog

from minibuddies.authoring.archive import export_archive, load_archive
from minibuddies.authoring.project import Project
from minibuddies.authoring.rig import RigRenderer, read_part, sample_times, validate_rig
from minibuddies.authoring.rig_layers import layer_at, set_layer_key
from minibuddies.ui.editor.dialog import PackEditor
from minibuddies.ui.editor.rig_layers import GroupMembers, LayerDialog
from minibuddies.ui.editor.rigging import RigClipDialog


class LayerTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.folder = Path(self.enterContext(TemporaryDirectory(prefix="mb-layers-")))
        bones, parts = [], {}
        for key, group, color, y, height in [
            ("arm", "오른팔", "red", 80, 60), ("hand", "오른팔", "green", 140, 25),
            ("left", "몸통", "yellow", 120, 60), ("right", "몸통", "blue", 120, 60),
            ("tee", "몸통", "black", 90, 45),
        ]:
            path = self.folder / (key + ".png")
            image = QImage(40, height, QImage.Format_ARGB32)
            image.fill(QColor(color))
            image.save(str(path))
            part, parts_data = read_part(path)
            parts[part] = parts_data
            bones.append(dict(id=key, name=key, x=100, y=y, angle=0, scale=100,
                              part=part, pivot_x=0, pivot_y=0, group=group))
        self.bones = bones
        self.clip = dict(id="step", name="걷기", enabled=True, samples=2, ticks=12, tracks={})
        self.rig = dict(version=1, bones=bones, clips=[self.clip])
        self.project = Project(kind="character", name="테스트", id="layer-check", rig=self.rig, rig_parts=parts)
        self.front = ["left", "right", "tee", "arm", "hand"]
        self.cross = ["arm", "hand", "right", "left", "tee"]

    def renderer(self):
        return RigRenderer(self.bones, validate_rig(self.rig, self.project.rig_parts))

    def panel(self):
        editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(editor.deleteLater)
        editor.load(self.project)
        editor.rig.inspector.setCurrentIndex(1)
        return editor.rig

    def test_front_back_leg_crossing_reset_and_sparse_bake(self):
        c = self.clip
        set_layer_key(c, 7, self.cross)
        set_layer_key(c, 3, self.front)
        set_layer_key(c, 9, [])
        original = deepcopy(self.rig)
        r = self.renderer()
        self.assertEqual(sample_times(c), [0, 3, 7, 9, 11])
        for tick, shirt, thigh in [(2, "black", "blue"), (3, "red", "green"), (6, "red", "green"),
                                   (7, "black", "yellow"), (8, "black", "yellow"), (9, "black", "blue")]:
            image = r.frame(c, tick)
            self.assertEqual(image.pixelColor(110, 100), QColor(shirt))
            self.assertEqual(image.pixelColor(110, 150), QColor(thigh))
            self.assertEqual(r.transforms(c, tick), r.transforms(None, 0))
        for compact in [False, True]:
            self.project.compact_rig = compact
            path = self.folder / f"layer-{compact}.mbpack"
            export_archive(self.project, path)
            self.assertEqual(load_archive(path).rig, original)
            if not compact:
                with ZipFile(path) as archive:
                    steps = json.loads(archive.read("plugin.json"))["actions"][0]["frames"]
                    self.assertEqual(len({s["frame"] for s in steps}), 3)
                    at = 0
                    for step in steps:
                        self.assertEqual(archive.read(f"character/{step['frame']}.png"), r.sprite(c, at))
                        at += step["ticks"]
        self.assertEqual(self.rig, original)

    def test_group_limits_legacy_extremes_and_preserves_old_packs(self):
        self.clip["tracks"]["hand"] = [dict(at=0, x=100, y=140, angle=0, scale=100, layer=1)]
        self.assertEqual(self.renderer().frame(self.clip, 1).pixelColor(110, 150), QColor("blue"))
        for bone in self.bones:
            bone.pop("group")
        self.assertEqual(self.renderer().frame(self.clip, 1).pixelColor(110, 150), QColor("green"))

    def test_malformed_or_split_order_rejected(self):
        for order in [None, "bad", ["arm"], self.front[:-1] + ["right"],
                      self.front[:-1] + ["missing"], self.front[:-1] + [{}],
                      ["left", "arm", "hand", "right", "tee"]]:
            self.clip["layer_keys"] = [dict(at=1, order=order)]
            with self.subTest(order=order), self.assertRaises(ValueError):
                self.renderer()
        for times in [(1, 1), (4, 3), (0, 12), (False, 1)]:
            self.clip["layer_keys"] = [dict(at=t, order=[]) for t in times]
            with self.assertRaises(ValueError):
                self.renderer()
        self.clip.pop("layer_keys")
        self.bones[0]["group"] = " "
        with self.assertRaises(ValueError):
            self.renderer()

    def test_dialog_group_move_member_move_reset_jump_and_delete(self):
        panel = self.panel()
        panel.select_bone("hand")
        panel.slider.setValue(3)
        dialog = LayerDialog(panel, self.clip)
        dialog.front.click()
        dialog.accept()
        self.assertEqual(layer_at(self.clip, 4)["order"], self.front)
        self.assertEqual(self.clip["tracks"], {})
        panel.slider.setValue(7)
        dialog = LayerDialog(panel, self.clip)
        dialog.back.click()
        dialog.tree.setCurrentItem(dialog.tree.topLevelItem(1).child(1))
        dialog.up.click()
        dialog.accept()
        self.assertEqual(layer_at(self.clip, 7)["order"], self.cross)
        self.assertFalse(panel.key_layer.isEnabled())
        panel.slider.setValue(9)
        panel.layers.reset.click()
        self.assertEqual(layer_at(self.clip, 9)["order"], [])
        self.assertTrue(panel.key_layer.isEnabled())
        self.assertEqual(RigClipDialog(panel, self.clip).duration.minimum(), 10)
        panel.layers.jump(1)
        self.assertEqual(panel.slider.value(), 7)
        panel.layers.remove.click()
        self.assertEqual(layer_at(self.clip, 7)["order"], self.front)
        self.assertEqual(self.clip["tracks"], {})

    def test_group_dialog_cancel_rename_ungroup_and_bone_edits(self):
        panel = self.panel()
        set_layer_key(self.clip, 3, self.front)
        original = deepcopy(self.rig)
        dlg = LayerDialog(panel)
        dlg.ungroup()
        dlg.reject()
        self.assertEqual(original, self.rig)
        dlg = LayerDialog(panel)

        def rename(form):
            form.name.setText("팔 전체")
            form.accept()
            return QDialog.Accepted

        with patch.object(GroupMembers, "exec_", rename):
            dlg.edit_group(True)
        dlg.accept()
        self.assertEqual([b["group"] for b in self.bones[:2]], ["팔 전체"] * 2)
        with patch.object(QInputDialog, "getText", return_value=("추가", True)):
            panel.add_bone()
        self.assertEqual(len(layer_at(self.clip, 3)["order"]), 6)
        panel.remove_bone()
        self.assertEqual(layer_at(self.clip, 3)["order"], self.front)
        self.renderer()
        panel.select_bone("arm")
        dlg = LayerDialog(panel)
        dlg.ungroup()
        dlg.accept()
        self.assertNotIn("group", self.bones[0])
        self.renderer()
