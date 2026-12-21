"""Exercise the desktop bridge and the file format without touching the user's pack directory."""

from math import hypot
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from weakref import ref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QPoint
from PyQt5.QtWidgets import QApplication

from minibuddies.authoring.archive import install_project
from minibuddies.authoring.installed import sprite_record
from minibuddies.behaviors.catalog import state_key
from minibuddies.behaviors.skeleton import connect_all
from minibuddies.catalog import F
from minibuddies.pets import rig, rig_contacts
from minibuddies.pets.animation import PetAnimation
from test_behavior_profiles import clip, program, project_at


class Pet(SimpleNamespace):
    @property
    def cx(self):
        return self.fx + self.S / 2

    def start(self, key, ticks=60):
        self.state, self.t = key, ticks
        rig.on_state(self, key)

    def hand(self, role):
        pos = self._rig_player.current.pose.hand(role)
        return self.fx + pos.x() * self.S / 256, self.fy + pos.y() * self.S / 256


class PlaybackTest(unittest.TestCase):
    def setUp(self):
        self.qt = QApplication.instance() or QApplication([])
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.project = project_at(self.root)
        self.model = program(self.project)
        self.record = dict(live_rig=True, _live_program=ref(self.model))
        self.app = SimpleNamespace(chars={"test": self.record}, group=None, buddies=[])

    def spawn(self, size=256, x=100):
        b = Pet(app=self.app, char="test", state="idle", anim=100, S=size, fx=x, fy=800-233*size/256,
                face=1, drag=None, vx=0, vy=0, t=0, surface=(-9999, 800, 9999))
        self.app.buddies.append(b)
        return b

    def test_render_cache_is_shared_but_time_and_change_of_costume_are_independent(self):
        a, b = self.spawn(), self.spawn()
        a.start("idle")
        b.start("idle")
        first = rig.visual(a, 0)
        self.assertIs(first, rig.visual(b, 0))
        self.assertIsNot(a._rig_player, b._rig_player)
        b.anim += 20
        self.assertIsNot(first, rig.visual(b, 0))
        self.assertEqual(a._rig_player.age, 0)
        self.app.chars["test"] = {"dir": "ordinary"}
        self.assertIsNone(rig.visual(b, 0))
        self.assertIsNone(b._rig_player)
        self.app.chars["test"] = {"stay": True, "live_rig": True}
        with patch.object(rig, "load_program") as loader:
            self.assertIsNone(rig.visual(a, 0))
            loader.assert_not_called()

    def test_overhead_props_keep_logical_position_and_restore_square_window(self):
        profile = self.project.rig["behaviors"]
        image = next(b["part"] for b in self.project.rig["bones"] if b["id"] == "v")
        for key in ("umbrella", "balloon"):
            profile["art"][key] = dict(part=image, size=120, x=50, y=86)
        self.model = program(self.project)
        self.record.update(_live_program=ref(self.model), dir="test")
        for size in (128, 179, 256):
            b = self.spawn(size)
            b.angle = 0
            b.frame = lambda: 0
            b.breath = lambda: 0.
            b.update = lambda: None
            sizes, positions = [], []
            b.setFixedSize = lambda w, h: sizes.append((w, h))
            b.height = lambda: sizes[-1][1]
            b.move = lambda x, y: positions.append((x, y))
            base_y = b.fy
            for action in ("umbrella", "idle", "balloon", "idle"):
                b.start(action)
                b.anim += 1
                PetAnimation.flush(b)
                b.anim += 15
                PetAnimation.flush(b)
                v = b._rig_player.current
                self.assertEqual(v.image.height(), 256 + v.overhead)
                self.assertEqual(b.fy, base_y)
                self.assertEqual(positions[-1][1] + sizes[-1][1], int(base_y) + size)
                if action == "idle":
                    self.assertEqual(sizes[-1], (size, size))
                else:
                    self.assertGreater(v.overhead, 0)
                    self.assertLess(v.pose.hand("far_arm").y(), v.pose.point("far_arm").y())
                    self.assertGreater(v.overhead + v.bounds["top"] * 256, 0)

    def test_state_precedes_ambiguous_art_and_protects_external_sequences(self):
        self.assertEqual(state_key("pushed", 29), "pushed")
        self.assertEqual(state_key("pout", 29), "pout")
        self.assertEqual(state_key("crouch", F["land"]), "crouch")
        self.assertEqual(state_key("air", 4, "thrown"), "thrown")
        self.assertEqual(state_key("air", 44, "knocked"), "hit")
        self.assertEqual(state_key("air", 45, "knocked"), "knocked")
        b = self.spawn()
        b.start("seq")
        self.assertIsNone(rig.visual(b, 0))
        self.assertIsNone(rig.visual(b, -1))
        self.assertTrue(rig.visual(b, F["shoot_ready"]).bounds)
        b.plugin_action = object()
        self.assertIsNone(rig.visual(b, F["shoot_fire"][0]))
        b.start("group")
        self.app.group = {"kind": "plugin_interaction", "hooks": object()}
        self.assertIsNone(rig.visual(b, F["cheer"]))
        self.project.rig["clips"].append(clip())
        self.project.rig["behaviors"]["actions"]["frame:52"] = dict(clip="greet")
        self.model = program(self.project)
        self.app.chars["test"] = dict(live_rig=True, _live_program=ref(self.model))
        self.assertTrue(rig.visual(b, 52).bounds)
        self.assertEqual(b._rig_player.key, "frame:52")

    def test_takeoff_apex_landing_and_same_kind_restart(self):
        b = self.spawn()
        b.air_kind, b.vy = "hop", -10
        b.start("air")
        for velocity, expected in ((-10, 0), (0, .5), (10, 1)):
            b.anim += 1
            b.vy = velocity
            rig.visual(b, F["jump"])
            self.assertEqual(b._rig_player.u, expected)
        b.start("land", 20)
        rig.visual(b, F["land"])
        b.anim += 8
        rig.visual(b, F["land"])
        self.assertGreater(b._rig_player.u, .3)
        b.start("land", 20)
        rig.visual(b, F["land"])
        self.assertEqual(b._rig_player.u, 0.)

    def test_distance_does_not_depend_on_tick_count_or_direction(self):
        for size, direction in ((128, -1), (192, 1), (256, 1)):
            b = self.spawn(size)
            b.face = direction
            b.start("run")
            rig.visual(b, F["run"][0])
            for amount in (2.5, 0., 3., 1.25):
                b.fx += direction * amount * size / 256
                b.anim += 1
                rig.visual(b, F["run"][0])
                rig.visual(b, F["run"][0])
            self.assertAlmostEqual(b._rig_player.distance, 6.75)
            b.start("wallclimb")
            rig.visual(b, F["wallclimb"][0])
            b.fy -= 2 * size / 256
            b.anim += 1
            rig.visual(b, F["wallclimb"][1])
            self.assertAlmostEqual(b._rig_player.distance, 2)

    def test_roll_finishes_on_a_whole_turn_without_inheriting_a_partial_stride(self):
        b = self.spawn(180)
        b.start("walk")
        rig.visual(b, 0)
        b.fx += 18
        b.anim += 1
        rig.visual(b, 1)
        b.start("roll", 125)
        b.vx = 3.45
        angles = []
        for t in range(125, 0, -1):
            b.t = t
            b.fx += b.vx
            b.anim += 1
            rig.visual(b, F["ball"])
            angles.append(b._rig_player.rotation)
        self.assertEqual(angles[:6], [0.] * 6)
        self.assertTrue(all(a <= b for a, b in zip(angles, angles[1:])))
        self.assertGreater(angles[-1], 350)
        self.assertAlmostEqual(angles[-1] / 360, round(angles[-1] / 360))

    def test_drag_and_click_overrides_expire_without_changing_game_state(self):
        b = self.spawn()
        b.start("wave")
        rig.touch(b, "poke", QPoint(220, 610))
        rig.visual(b, F["wave"])
        self.assertEqual(b._rig_player.key, "poke")
        b.anim += 50
        rig.visual(b, F["wave"])
        self.assertEqual(b._rig_player.key, "wave")
        b.drag = QPoint(0, 0)
        rig.visual(b, F["fall"])
        self.assertEqual(b._rig_player.key, "drag")
        self.assertEqual(b.state, "wave")

    def test_hand_chain_and_train_use_each_neighbors_size(self):
        mem = [self.spawn(size, i*140) for i, size in enumerate((234, 220, 252))]
        g = self.app.group = dict(mem=mem, kind="hands", phase="go", t=100, t0=90, cx=450)
        rig_contacts.arrange_hands(g, mem)
        for b in mem:
            b.fx = b.gx - b.S / 2
            b.start("group")
        for t in (100, 118, 139):
            g["t"] = t
            for b in mem:
                rig.visual(b, F["hands"])
            for a, b in zip(mem, mem[1:]):
                x, y = a.hand("far_arm")
                xx, yy = b.hand("arm")
                self.assertLess(hypot(x-xx, y-yy), .2)
        for face in (1, -1):
            rig_contacts.arrange_train(g, mem, face)
            self.assertNotEqual(mem[1].gx - mem[0].gx, mem[2].gx - mem[1].gx)
            self.assertTrue(all((a.gx - b.gx) * face > 0 for a, b in zip(mem, mem[1:])))
            self.assertAlmostEqual(.5 * (mem[0].gx + mem[-1].gx), 450.)

    def test_push_closes_the_gap_before_moving_both_actors(self):
        a, b = self.spawn(250), self.spawn(227, 233)
        a.vx = .6
        for t in range(70):
            x, y = rig_contacts.push_step(a, b)
            if not t:
                self.assertEqual(y, 0)
            a.fx += x
            b.fx += y
        self.assertAlmostEqual(x, .6)
        self.assertAlmostEqual(y, .6)
        self.assertGreater(b.fx, 233)

    def test_no_automatic_replacement_for_a_single_unrelated_bone(self):
        profile = dict(roles={"root": "base"}, actions={})
        connect_all(profile)
        self.assertFalse(profile["actions"])
        profile["roles"].update(leg="one", knee="two", far_leg="three", far_knee="four")
        connect_all(profile)
        self.assertNotIn("run", profile["actions"])

    def test_persona_without_dialogue_still_plays_when_bound(self):
        b = self.spawn()
        b.set = b.start
        self.assertTrue(PetAnimation.do_persona(b))
        self.assertEqual((b.state, b.pframes), ("persona", [0]))
        rig.visual(b, 0)
        self.assertEqual(b._rig_player.key, "persona")
        self.record["live_rig"] = False
        self.assertFalse(PetAnimation.do_persona(b))

    def test_missing_installed_part_disables_only_that_optional_animation(self):
        folder, info = install_project(self.project, self.root / "packs", set())
        record = sprite_record(folder / "character", info["name"])
        self.app.chars["test"] = record
        (folder / next(iter(self.project.rig_parts))).unlink()
        with patch.object(rig, "_crash_write") as log:
            b = self.spawn()
            self.assertIsNone(rig.visual(b, 0))
            self.assertIsNone(rig.visual(b, 0))
            log.assert_called_once()
        self.assertFalse(record["live_rig"])
        self.assertTrue((folder / "character/0.png").is_file())

    def test_install_retry_preserves_newer_destination(self):
        error = PermissionError("locked")
        error.winerror = 32
        parent = self.root / "installed"
        dest = parent / self.project.id
        original = os.rename
        calls = []

        def locked_then_release(a, b):
            calls.append(b)
            if len(calls) == 1:
                raise error
            return original(a, b)

        with patch("minibuddies.authoring.archive.os.rename", side_effect=locked_then_release), \
                patch("minibuddies.authoring.archive.time.sleep"):
            install_project(self.project, parent, set())
        self.assertEqual(calls, [dest, dest])

        def concurrent_install(delay):
            dest.mkdir()
            (dest / "other").write_text("existing")

        dest = self.root / "parallel" / self.project.id
        with patch("minibuddies.authoring.archive.os.rename", side_effect=error), \
                patch("minibuddies.authoring.archive.time.sleep", side_effect=concurrent_install):
            with self.assertRaises(ValueError):
                install_project(self.project, dest.parent, set())
        self.assertEqual((dest / "other").read_text(), "existing")
