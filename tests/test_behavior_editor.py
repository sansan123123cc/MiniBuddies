"""Round-trip and scrub the opt-in behavior editor without using desktop settings."""

from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication, QDialog

from minibuddies.authoring.archive import export_archive, load_archive
from minibuddies.behaviors.catalog import ACTIONS
from minibuddies.ui.editor.behaviors import AUTO, ArtDialog, BehaviorDialog, RoleDialog
from minibuddies.ui.editor.dialog import PackEditor
from minibuddies.ui.editor.behavior_sheet import SheetDialog
from test_behavior_profiles import clip, project_at


class BehaviorEditorTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.project = project_at(self.root)
        self.project.rig["clips"].append({**clip(), "id": "auto"})
        self.editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(self.editor.close)
        self.editor.load(self.project)
        self.dialog = BehaviorDialog(self.editor.rig)
        self.addCleanup(self.dialog.close)

    def select(self, name):
        self.dialog.list.setCurrentRow(list(ACTIONS).index(name))
        self.assertEqual(self.dialog.key, name)

    def test_filter_restore_unlink_and_cancel_are_transactional(self):
        d = self.dialog
        original = deepcopy(self.project.rig)
        d.search.setText("달리기")
        self.assertEqual(d.key, "run")
        self.assertFalse(d.fields["stride"].isHidden())
        self.assertTrue(d.fields["ticks"].isHidden())
        d.fields["stride"].setValue(155)
        d.mode.setCurrentIndex(d.mode.findData("auto"))
        self.assertEqual(d.model.config["run"]["clip"], "auto")
        self.assertFalse(d.tabs.isTabEnabled(1))
        d.mode.setCurrentIndex(d.mode.findData(AUTO))
        self.assertEqual(d.model.config["run"]["stride"], 155)
        d.mode.setCurrentIndex(0)
        self.assertNotIn("run", d.model.config)
        d.reject()
        self.assertEqual(self.project.rig, original)

    def test_short_actions_support_exact_correction_percent_and_end_key(self):
        d = self.dialog
        self.select("crouch")  # Six ticks. 33% isn't an integral tick.
        d.tabs.setCurrentIndex(1)
        panel = d.corrections
        panel.bone.setCurrentIndex(panel.bone.findData("h"))
        panel.at.setValue(33)
        panel.fields["angle"].setValue(17)
        self.assertEqual(panel.at.value(), 33)
        panel.at.setValue(100)
        panel.neutral()
        keys = d.profile["actions"]["crouch"]["offsets"]["h"]
        self.assertEqual([k["at"] for k in keys], [33, 100])
        self.assertEqual(keys[0]["angle"], 17)
        self.assertEqual(keys[1]["angle"], 0)
        panel.at.setValue(33)
        panel.remove_key()
        self.assertEqual(panel.list.count(), 1)
        panel.at.setValue(100)
        panel.remove_key()
        self.assertNotIn("offsets", d.profile["actions"]["crouch"])

    def test_live_default_and_numbered_slots_roundtrip_without_menu_entries(self):
        d = self.dialog
        d.generate_all()
        with patch("minibuddies.ui.editor.behaviors.QInputDialog.getInt", return_value=(87, True)):
            d.frame_slot()
        self.assertEqual(d.key, "frame:87")
        self.assertEqual(d.model.config["frame:87"]["clip"], "auto")
        d.accept()
        self.assertEqual(d.result(), QDialog.Accepted)
        self.editor.prepare()
        package = self.root / "preview.mbpack"
        export_archive(self.project, package)
        restored = load_archive(package)
        self.assertEqual(restored.rig["behaviors"], d.profile)
        self.assertFalse(restored.rules.get("actions"))
        self.assertFalse(restored.rig["clips"][0]["enabled"])

    def test_transition_scrubbing_matches_playback_and_pair_is_in_contact(self):
        d = self.dialog
        d.demo.setCurrentIndex(d.demo.findData("hop"))
        for tick in range(34):
            d.slider.setValue(tick)
        expected = d.stage.current.image
        d.slider.setValue(95)
        d.slider.setValue(33)
        self.assertEqual(d.stage.current.image, expected)
        d.demo.setCurrentIndex(d.demo.findData("pair"))
        self.assertIsNotNone(d.stage.second)
        a, b = d.stage.current.pose.hand("far_arm"), d.stage.second.pose.hand()
        self.assertAlmostEqual(a.x(), b.x() + d.stage.gap, places=4)
        self.assertAlmostEqual(a.y(), b.y(), places=4)
        d.demo.setCurrentIndex(0)
        for name in ("wallclimb", "climb", "rope", "sit_edge"):
            self.select(name)
            self.assertTrue(d.stage.support, name)
            self.assertFalse(d.stage.grab().isNull())

    def test_optional_view_sheet_and_mouth_are_separate_from_default_art(self):
        d = self.dialog
        self.select("wave")
        d.view.setCurrentIndex(d.view.findData("auto"))
        self.assertEqual(d.model.config["wave"]["view"], "auto")
        self.assertIsNot(d.model.skeleton_for("wave"), d.model.skeleton_for("walk"))
        art = ArtDialog(d)
        self.addCleanup(art.close)
        self.assertNotIn("book", art.names)
        sheet = SheetDialog(art, next(iter(d.images.values())))
        self.addCleanup(sheet.close)
        sheet.number.setValue(3)
        self.assertEqual(sheet.selection(), [3, 3, 2])
        self.assertFalse(sheet.preview.grab().isNull())
        bones = RoleDialog(d)
        self.addCleanup(bones.close)
        bones.mouth["x"].setValue(11)
        bones.accept()
        self.assertEqual(bones.result(), QDialog.Accepted)
        self.assertEqual(bones.profile["views"]["auto"]["mouth"]["x"], 11)
        self.assertNotIn("mouth", bones.profile)
        self.assertNotIn("views", d.profile)

    def test_art_pivots_and_bone_roles_remain_local_until_accept(self):
        d = self.dialog
        props = ArtDialog(d)
        self.addCleanup(props.close)
        props.items.setCurrentRow(list(props.names).index("snack"))
        with patch("minibuddies.ui.editor.behavior_parts.run_native_dialog",
                   return_value=(str(self.root / "face.png"), "")):
            props.choose()
        props.fields["x"].setValue(17)
        props.fields["size"].setValue(28)
        self.assertEqual(props.art["snack"]["x"], 17)
        self.assertNotIn("snack", d.profile["art"])
        props.reject()
        bones = RoleDialog(d)
        self.addCleanup(bones.close)
        bones.mouth["x"].setValue(42)
        bones.accept()
        self.assertEqual(bones.result(), QDialog.Accepted)
        self.assertEqual(bones.profile["mouth"]["x"], 42)
        self.assertNotIn("mouth", d.profile)
