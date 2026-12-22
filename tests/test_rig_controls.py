"""Parameter sources, clip keys, independent per-player values and pack round trips."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from minibuddies.authoring.archive import export_archive, install_project, load_archive
from minibuddies.authoring.installed import sprite_record
from minibuddies.authoring.rig import sample_times, validate_rig
from minibuddies.authoring.rig_controls import values_for
from minibuddies.behaviors.engine import load_program
from minibuddies.behaviors.player import Player
from minibuddies.behaviors.pose import Inputs
from test_behavior_profiles import clip, program, project_at


def channel(key="angle", source="manual"):
    return dict(name=key, id=key, min=-100, max=100, default=0, input=source)


def example(folder):
    p = project_at(folder)
    p.rig["clips"] = [clip()]
    p.rig["controls"] = dict(version=1, parameters=[channel(), channel("up", "manual")], bindings=[
        dict(parameter="angle", bone="h", keys=[dict(at=-100, x=-10), dict(at=0), dict(at=100, x=10)]),
        dict(parameter="angle", bone="v", keys=[dict(at=-100, angle=-4), dict(at=100, angle=4)]),
        dict(parameter="up", bone="h", keys=[dict(at=0), dict(at=100, y=-6, opacity=50)]),
    ])
    return p


class ParameterTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.project = example(self.folder)
        self.controls = self.project.rig["controls"]

    def test_many_to_many_and_cache_isolation(self):
        m = program(self.project)
        a = m.sample("idle", .5, Inputs(parameters=(("angle", 100), ("up", 100)))).pose
        b = m.sample("idle", .5, Inputs(parameters=(("angle", -100),))).pose
        self.assertAlmostEqual(a.parts["h"]["x"] - b.parts["h"]["x"], 20)
        self.assertAlmostEqual(a.parts["h"]["y"] - b.parts["h"]["y"], -6)
        self.assertAlmostEqual(a.parts["h"]["opacity"], .5)
        self.assertAlmostEqual(a.parts["v"]["angle"] - b.parts["v"]["angle"], 8)
        self.assertEqual(m.skeleton.rest["h"]["x"], 0)

    def test_clip_and_live_curves(self):
        c = self.project.rig["clips"][0]
        self.controls["curves"] = [dict(parameter="angle", target="clip:greet",
                                        keys=[dict(at=0, value=0), dict(at=50, value=100)]),
                                    dict(parameter="up", target="action:idle", keys=[dict(at=0, value=50)])]
        m = program(self.project)
        self.assertIn(round(.5 * (c["ticks"] - 1)), sample_times(c, m.renderer))
        self.assertEqual(m.renderer.poses(c, 14)["h"]["x"], 10)
        self.assertAlmostEqual(m.evaluate("idle", .5).parts["h"]["opacity"], .75)
        self.assertAlmostEqual(m.evaluate("idle", .5, Inputs(parameters=(("up", 200),))).parts["h"]["opacity"], .5)

    def test_loop_and_breath_independent_of_action(self):
        self.controls["parameters"][1].update(input="breath", period=100)
        m = program(self.project)
        p = Player(m)
        a = p.advance("idle", 0, phase=.3).pose
        b = p.advance("idle", 50, phase=.3).pose
        self.assertAlmostEqual(a.parts["h"]["y"] - b.parts["h"]["y"], 6)
        self.assertEqual(values_for(self.controls, 100, .3)["up"], 0)

    def test_speed_wind_and_static_quality_cache(self):
        self.controls["parameters"][0]["input"] = "wind"
        self.controls["parameters"][1]["input"] = "speed"
        first = values_for(self.controls, 0, .5, action="idle")
        latter = values_for(self.controls, 29, .5, inputs=Inputs(travel=.75))
        self.assertEqual(first["up"], 0.)
        self.assertEqual(latter["up"], 75.)
        self.assertNotEqual(first["angle"], latter["angle"])
        self.project.rig["controls"] = dict(version=1, resolution=512)
        player = Player(program(self.project))
        a = player.advance("idle", 0, phase=.2)
        b = player.advance("idle", 10, phase=.2)
        self.assertIs(a, b)

    def test_control_boundaries(self):
        for field, value in (("default", 200), ("min", 100), ("period", -1), ("input", [])):
            param = self.controls["parameters"][0]
            self.controls["parameters"][0] = {**param, field: value}
            with self.assertRaises(ValueError):
                program(self.project)
            self.controls["parameters"][0] = param
        self.controls["bindings"][0]["keys"][0]["angle"] = float("nan")
        with self.assertRaises(ValueError):
            validate_rig(self.project.rig, self.project.rig_parts)

    def test_installed_program_and_archive(self):
        for compact in (False, True):
            self.project.compact_rig = compact
            dest = self.folder / "parameters.mbpack"
            export_archive(self.project, dest)
            p = load_archive(dest)
            self.assertEqual(p.rig, self.project.rig)
            folder, info = install_project(p, self.folder / str(compact), set())
            m = load_program(sprite_record(folder / "character", info["name"]))
            self.assertEqual(m.sample("idle", .5, Inputs(parameters=(("angle", 50),))).pose.parts["h"]["x"], 5)
