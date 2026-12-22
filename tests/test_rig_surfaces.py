"""Pixel-level checks for compositing, clipping and deformable lattices."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import Qt, QRectF
from PyQt5.QtGui import QColor, QImage, QPainter
from PyQt5.QtWidgets import QApplication

from minibuddies.authoring.rig import RigRenderer, validate_rig
from minibuddies.authoring.rig_mesh import mixed_points, paint_mesh
from minibuddies.behaviors.paint import render_pose
from minibuddies.behaviors.pose import Inputs, between
from minibuddies.behaviors.rig_surface import gl_failure
from test_behavior_profiles import project_at, program
from test_rig_controls import example
from test_rig_motion import bone


def rectangle(w, h, color):
    im = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    im.fill(QColor(color))
    return im


class SurfaceTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.folder = Path(self.enterContext(TemporaryDirectory()))

    def test_normal_inverted_shared_and_hidden_mask(self):
        images = {"white": rectangle(20, 20, "#ffffff"), "red": rectangle(30, 5, "#ff0000")}
        bones = [dict(bone("eye", 100, 100), part="white"),
                 dict(bone("pupil", 95, 100), part="red"), dict(bone("highlight", 95, 110), part="red")]
        masks = [dict(bone="pupil", source="eye", hide=True), dict(bone="highlight", source="eye", invert=True)]
        r = RigRenderer(bones, images, controls=dict(version=1, masks=masks))
        poses = r.poses(None, 0)
        im = r.render(poses)
        self.assertFalse(im.pixelColor(97, 102).alpha())
        self.assertEqual(im.pixelColor(106, 102), QColor("red"))
        self.assertEqual(im.pixelColor(97, 112), QColor("red"))
        self.assertFalse(im.pixelColor(106, 112).alpha())
        self.assertFalse(im.pixelColor(106, 108).alpha())
        poses["eye"]["x"] = 112
        poses["eye"]["opacity"] = .5
        im = r.render(poses)
        self.assertFalse(im.pixelColor(106, 102).alpha())
        self.assertTrue(124 <= im.pixelColor(117, 102).alpha() <= 129)

    def test_invalid_masks_and_vertices(self):
        p = project_at(self.folder)
        for data in [dict(masks=[dict(bone="h", source="v"), dict(bone="v", source="h")]),
                     dict(masks=[dict(bone="p", source="v")]), dict(masks=[dict(bone="h", source="gone")]),
                     dict(meshes={"h": {"cols": 1, "rows": 2, "ys": [0, 0, 1000]}}),
                     dict(meshes={"h": {"cols": 1, "rows": 0}})]:
            p.rig["controls"] = dict(version=1, **data)
            with self.assertRaises(ValueError):
                validate_rig(p.rig, p.rig_parts)
        p = example(self.folder)
        c = p.rig["controls"]
        c["meshes"] = {"h": {"cols": 2, "rows": 2}}
        for points in ([[9, 0, 1]], [[0, 0, 0], [0, 0, 0]], [[1, 3, 2000]], [[]]):
            c["bindings"][0]["keys"][0]["points"] = points
            with self.assertRaises(ValueError):
                program(p)

    def test_expression_region_keeps_the_base_art_outside_the_selection(self):
        p = project_at(self.folder)
        body = next(b["part"] for b in p.rig["bones"] if b["id"] == "v")
        item = {"part": body, "region": [10, 30, 90, 75]}
        p.rig["behaviors"]["art"] = {"blink": item}
        model = program(p)
        pose = model.evaluate("idle", .58)
        self.assertEqual(pose.face, "blink")
        v = render_pose(pose)
        pose.face = ""
        plain = render_pose(pose)
        socket = pose.world()["h"]
        from PyQt5.QtCore import QPointF
        middle = socket.map(QPointF()).toPoint()
        forehead = socket.map(QPointF(0., -18.)).toPoint()
        self.assertEqual(plain.image.pixelColor(forehead), v.image.pixelColor(forehead))
        self.assertNotEqual(plain.image.pixelColor(middle), v.image.pixelColor(middle))
        item["region"] = [30, 55, 25, 75]
        with self.assertRaises(ValueError):
            program(p)

    def test_gl_first_paint_after_resizing_includes_layers_after_the_mask(self):
        p = example(self.folder)
        p.rig["controls"].update(masks=[dict(bone="q", source="v")],
                                 meshes={"h": dict(cols=2, rows=2)})
        p.rig["controls"]["bindings"][0]["keys"][2]["points"] = [[4, 90, -50]]
        model = program(p)
        for size in (512, 1024, 256, 512):
            pose = model.evaluate("idle", .1, Inputs(parameters=(("angle", 100),)))
            gpu = render_pose(pose, resolution=size, backend="opengl")
            if gpu.backend != "opengl":
                self.skipTest(gl_failure() or "OpenGL not available")
            cpu = render_pose(pose, resolution=size, backend="cpu")
            self.assertEqual(gpu.image.size(), cpu.image.size())
            # Compare the entire alpha field. Small differences are expected at sampled edges.
            def alpha(image):
                a = image.convertToFormat(QImage.Format_Alpha8)
                return a.constBits().asstring(a.sizeInBytes())
            a, b = alpha(gpu.image), alpha(cpu.image)
            self.assertLess(sum(abs(x-y) for x, y in zip(a, b)), size*90)

    def test_texture_motion_stays_seamless(self):
        image = rectangle(100, 100, "red")
        painter = QPainter(image)
        painter.fillRect(QRectF(46, 46, 8, 8), QColor("blue"))
        painter.end()
        output = rectangle(100, 100, Qt.transparent)
        painter = QPainter(output)
        paint_mesh(painter, image, {"rows": 4, "cols": 4}, ((12, 125, -80),))
        painter.end()
        self.assertEqual(output.pixelColor(62, 42), QColor("blue"))
        self.assertEqual(output.pixelColor(50, 50), QColor("red"))
        self.assertTrue(all(output.pixelColor(x, y).alpha() for x in range(100) for y in range(100)))

    def test_shape_interpolation_mode_and_bind_space(self):
        p = example(self.folder)
        c = p.rig["controls"]
        c["meshes"] = {"h": dict(cols=2, rows=2), "g": dict(cols=2, rows=3)}
        c["bindings"][0]["keys"][2]["points"] = [[2, 0, -80]]
        c["bindings"].append(dict(parameter="angle", bone="g", keys=[dict(at=0), dict(at=100, points=[[3, 220, 0]])]))
        model = program(p)
        first = model.sample("walk", .4)
        mid = model.sample("walk", .4, Inputs(parameters=(("angle", 50),)))
        last = model.sample("walk", .4, Inputs(parameters=(("angle", 100),)))
        self.assertEqual(mid.pose.parts["h"]["warp"], ((2, 0., -40.),))
        self.assertEqual(between(first.pose, last.pose, .5).parts["h"]["warp"], mid.pose.parts["h"]["warp"])
        self.assertNotEqual(first.image, last.image)
        self.assertEqual(mixed_points([[4, 100, 0]], [[4, -100, 0]], .5), ())
