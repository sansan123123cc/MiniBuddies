import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

from minibuddies.authoring.rig import read_part
from minibuddies.behaviors.paint import render_pose
from minibuddies.behaviors import rig_surface
from minibuddies.pets.rig import rotated
from test_behavior_profiles import project_at, program
from test_rig_editor import part_png


class ResolutionTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.p = project_at(self.root)

    def test_same_geometry_and_rest_size(self):
        m = program(self.p)
        for action in ("idle", "run", "roll", "read", "faint"):
            pose = m.evaluate(action, .38)
            default = render_pose(pose)
            for size in (256, 512, 1024):
                v = render_pose(pose, resolution=size)
                self.assertEqual((v.image.width(), v.image.height()), (size, size))
                for side in v.bounds:
                    self.assertAlmostEqual(v.bounds[side], default.bounds[side], delta=2/256)
                if action == "roll":
                    self.assertEqual(rotated(v.image, 64, True, 232).size(), v.image.size())
        self.p.rig["controls"] = dict(version=1, resolution=512)
        m = program(self.p)
        self.assertEqual(m.sample("idle", .6).image.width(), 512)
        self.assertEqual(m.renderer.frame(None, 0).width(), 256)

    def test_missing_gl_falls_back_and_failure_is_sticky(self):
        ps = program(self.p).evaluate("idle", 0)
        with patch.object(rig_surface, "_surface", None), patch.object(rig_surface, "_failure", ""), \
             patch.object(rig_surface, "_GLSurface", side_effect=RuntimeError("no driver")) as ctx:
            for _ in range(2):
                fallback = render_pose(ps, backend="opengl")
                self.assertEqual(fallback.backend, "cpu")
                self.assertEqual(fallback.image, render_pose(ps).image)
            self.assertEqual(ctx.call_count, 1)

    def test_part_size_and_version_guards(self):
        f = self.root / "hires.png"
        part_png(f, Qt.red, 2048, 48)
        self.assertTrue(read_part(f))
        part_png(f, Qt.red, 2049, 48)
        with self.assertRaises(ValueError):
            read_part(f)
        for settings in (dict(resolution=99999), dict(resolution=512.), dict(backend="unknown")):
            self.p.rig["controls"] = dict(version=1, **settings)
            with self.assertRaises(ValueError):
                program(self.p)
