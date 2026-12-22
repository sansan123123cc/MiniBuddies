"""Edit an expressive pack through actual Qt controls, including the canvas drag."""
from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QEvent, QPointF, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox

from minibuddies.authoring.archive import export_archive, load_archive
from minibuddies.ui.editor.dialog import PackEditor
from minibuddies.ui.editor.rig_controls import RigControlsDialog
from test_behavior_profiles import project_at, clip
from test_rig_controls import channel


class ControlEditorTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.project = project_at(self.folder)
        self.project.rig["clips"].append(clip())
        self.editor = PackEditor(SimpleNamespace(mode="", chars={}))
        self.addCleanup(self.editor.close)
        self.editor.load(self.project)
        self.panel = self.editor.rig
        self.dialog = RigControlsDialog(self.panel)
        self.addCleanup(self.dialog.close)

    def test_unchanged_and_cancelled(self):
        orig = deepcopy(self.project.rig)
        self.dialog.accept()
        self.assertEqual(self.project.rig, orig)
        second = RigControlsDialog(self.panel)
        second.store_parameter(channel())
        second.output.setCurrentIndex(2)
        second.reject()
        self.assertEqual(self.project.rig, orig)

    def test_keys_curve_mask_spring_and_mesh_drag_round_trip(self):
        w = self.dialog
        w.show()
        w.store_parameter(channel())
        w.select_part("h")
        w.set_value(100)
        w.keys.fields["angle"].setValue(12)
        self.assertEqual(w.preview.pose.parts["h"]["angle"], 12)
        w.tabs.setCurrentIndex(1)
        w.keys.set_mesh()
        w.keys.radius.setValue(1)
        self.app.processEvents()
        w.stage.repaint()
        start = w.stage.nodes[14]
        end = start + QPointF(-20, 10)
        for kind, pos in ((QEvent.MouseButtonPress, start), (QEvent.MouseMove, end), (QEvent.MouseButtonRelease, end)):
            self.app.sendEvent(w.stage, QMouseEvent(kind, pos, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier))
        points = w.keys.binding()["keys"][-1]["points"]
        self.assertGreater(len(points), 1)
        self.assertIn(14, [pt[0] for pt in points])
        w.tabs.setCurrentIndex(2)
        w.set_percent(36)
        w.set_value(75)
        w.tracks.record()
        self.assertEqual(w.data["curves"][0]["keys"], [dict(at=36, value=75)])
        w.select_part("g")
        w.masks.source.setCurrentIndex(w.masks.source.findData("v"))
        w.masks.invert.setChecked(True)
        w.masks.apply()
        w.springs.axis.setCurrentIndex(w.springs.axis.findData("y"))
        w.springs.inputs["mass"].setValue(160)
        w.springs.apply()
        w.output.setCurrentIndex(1)
        w.toggle()
        QTest.qWait(80)
        w.stop()
        self.assertEqual(w.preview.image.width(), 512)
        w.accept()
        self.assertEqual(w.result(), QDialog.Accepted)
        self.editor.prepare()
        path = self.folder / "test.mbpack"
        export_archive(self.project, path)
        loaded = load_archive(path)
        self.assertEqual(loaded.rig, self.project.rig)
        self.assertEqual(loaded.rig["controls"]["physics"][0]["mass"], 160)
        self.assertTrue(loaded.rig["controls"]["masks"][0]["invert"])

    def test_explicit_defaults_survive_an_unedited_dialog(self):
        self.project.rig["controls"] = {"version": 1, "backend": "cpu", "resolution": 256}
        self.editor.load(self.project)
        dlg = RigControlsDialog(self.panel)
        dlg.accept()
        self.assertEqual(self.project.rig["controls"], {"version": 1, "backend": "cpu", "resolution": 256})

    def test_remove_references_safely(self):
        w = self.dialog
        w.store_parameter(channel())
        w.select_part("h")
        w.set_value(60)
        w.keys.fields["angle"].setValue(5)
        w.tracks.record()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            w.remove_parameter()
        w.accept()
        self.assertNotIn("controls", self.project.rig)
