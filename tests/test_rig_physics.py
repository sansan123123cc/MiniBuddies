"""Physics is per animated pet. Scrubbing rebuilds an independent trajectory."""
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication

from minibuddies.authoring.rig_physics import Physics
from minibuddies.behaviors.player import Player
from minibuddies.behaviors.pose import Inputs
from test_behavior_profiles import clip, program, project_at


def springs():
    return [dict(bone="h", driver="v", axis="angle", horizontal=90, limit=6),
            dict(bone="h", driver="v", axis="y", horizontal=0, vertical=65, landing=50, limit=4),
            dict(bone="q", driver="h", axis="angle", horizontal=0, vertical=0, follow=80)]


class PhysicsTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.p = project_at(Path(self.enterContext(TemporaryDirectory())))
        self.p.rig["controls"] = dict(version=1, physics=springs())

    def test_inertia_propagation_damping_and_impact(self):
        state = Physics(springs())
        coords = {"v": (0, 0, 0), "h": (0, 0, 0)}
        state.step(coords, 0)
        state.step(coords, 1, Inputs(velocity_x=22))
        self.assertEqual(state.states["h", "angle"][0], -6)
        self.assertEqual(state.states["q", "angle"][0], 0)
        state.step(coords, 2, Inputs(velocity_x=22))
        self.assertLess(state.states["q", "angle"][0], 0)
        for i in range(3, 80):
            state.step(coords, i)
        self.assertLess(abs(state.states["h", "angle"][0]), .01)
        state.step(coords, 80, Inputs(impact=.9), "land")
        self.assertGreater(state.states["h", "y"][0], 0)
        last = state.states.copy()
        state.step(coords, 80)
        self.assertEqual(state.states, last)
        state.step(coords, 0)
        self.assertEqual(state.states["h", "y"][0], 0)

    def test_wind_gravity_and_mass(self):
        coords = {"v": (0, 0, 0)}
        angles = []
        for mass in (20, 250):
            state = Physics([dict(bone="h", driver="v", axis="angle", gravity=25, wind=30, mass=mass)])
            state.step(coords, 0, Inputs(wind=1))
            angles.append(state.states["h", "angle"][0])
        self.assertGreater(angles[0], angles[1])
        self.assertGreater(angles[1], 0)

    def test_state_not_shared_between_actors_or_seeks(self):
        model = program(self.p)
        player, other = Player(model), Player(model)
        for p in (player, other):
            p.advance("idle", 0)
        first = player.advance("idle", 1, inputs=Inputs(velocity_x=6.))
        second = other.advance("idle", 1)
        self.assertNotEqual(first.pose.parts["h"]["angle"], second.pose.parts["h"]["angle"])
        for phase in (0., .3, .6, .8):
            model.sample("run", phase)
        before = model.sample("run", .33).image
        self.assertEqual(program(self.p).sample("run", .33).image, before)

    def test_exact_edit_position_keeps_inertia_and_the_last_key(self):
        controls = self.p.rig["controls"]
        controls["physics"] = [dict(bone="h", driver="v", axis="angle", gravity=40, limit=10,
                                    rotation=0, horizontal=0, vertical=0)]
        controls["parameters"] = [dict(id="turn", name="고개", min=0, max=100, default=0, input="phase")]
        controls["bindings"] = [dict(bone="q", parameter="turn", keys=[dict(at=0), dict(at=100, x=12)])]
        model = program(self.p)
        before = model.evaluate("idle", 1.)
        end = model.preview("idle", 1.).pose
        self.assertGreater(end.parts["h"]["angle"] - before.parts["h"]["angle"], 3.)
        self.assertEqual(end.parts["q"]["x"], before.parts["q"]["x"])
        first = model.preview("idle", 0.).pose
        self.assertAlmostEqual(end.parts["q"]["x"] - first.parts["q"]["x"], 12.)
        self.assertEqual(model.preview("idle", 1.).pose.parts, end.parts)

    def test_random_access_clip(self):
        c = clip()
        self.p.rig["clips"].append(c)
        r = program(self.p).renderer
        a = r.poses(c, 12)
        self.assertNotEqual(a, r.poses(c, 12, physics=False))
        r.poses(c, 8)
        self.assertEqual(r.poses(c, 12), a)

    def test_adjacent_seeks_reuse_drivers_and_invalidate_on_edit(self):
        from unittest.mock import patch
        c = clip()
        self.p.rig["clips"].append(c)
        r = program(self.p).renderer
        r.poses(c, 12)
        with patch.object(r, "key_poses", wraps=r.key_poses) as solve:
            previous = r.poses(c, 13)
            self.assertEqual(solve.call_count, 1)
        c["tracks"]["v"] = [dict(at=11, x=6, y=-24, angle=0, scale=100),
                            dict(at=13, x=0, y=-24, angle=0, scale=100)]
        changed = r.poses(c, 13)
        self.assertNotEqual(previous["h"]["angle"], changed["h"]["angle"])
        self.assertEqual(changed, program(self.p).renderer.poses(c, 13))

    def test_malformed_sources(self):
        for bad in ({"bone": "notfound"}, {"driver": "missing"}, {"axis": "bad"}, {"mass": 0}, {"damping": -1}):
            self.p.rig["controls"]["physics"] = [{**springs()[0], **bad}]
            with self.assertRaises(ValueError):
                program(self.p)
