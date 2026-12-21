"""Behavior authoring, transport, render and fitting regressions."""

from copy import deepcopy
from math import atan2, degrees, hypot
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QColor, QImage
from PyQt5.QtWidgets import QApplication

from minibuddies.authoring.archive import export_archive, install_project, load_archive
from minibuddies.authoring.installed import sprite_record
from minibuddies.authoring.project import Project
from minibuddies.authoring.rig import read_part, validate_rig
from minibuddies.behaviors.catalog import ACTIONS, FRAMES
from minibuddies.behaviors.engine import MAX_CELLS, Program, load_program
from minibuddies.behaviors.player import Player
from minibuddies.behaviors.pose import Inputs, blend_angle
from minibuddies.behaviors.recipes import GENERATORS, offset_at
from minibuddies.behaviors.skeleton import connect_all, suggested
from minibuddies.ui.editor.frames import FRAME_NAMES


def project_at(root):
    """Small synthetic fixture with arbitrary bone IDs, usable without any character art."""
    p = Project(kind="character", id="geometry", name="기본 동작 검사")
    def part(name, w, h, color):
        path = root / (name + ".png")
        image = QImage(w, h, QImage.Format_ARGB32)
        image.fill(QColor(color))
        image.save(str(path))
        key, data = read_part(path)
        p.rig_parts[key] = data
        return key

    leg = part("leg", 9, 92, "#5d969b")
    arm = part("arm", 8, 62, "#c5a98c")
    body = part("torso", 38, 63, "#5881b5")
    face = part("face", 47, 54, "#ecad65")
    def bone(key, name, parent, x, y, pic=None, px=0, py=0, joint=None):
        b = dict(id=key, name=name, x=x, y=y, scale=100, angle=0, parent=parent, pivot_x=px, pivot_y=py)
        if pic:
            b.update(part=pic)
        if joint:
            b["bend"] = dict(joint=joint, radius=10)
        return b
    bones = [
        bone("p", "골반", None, 128, 143),
        bone("q", "먼 어깨", "v", 10, -24, arm, 4, 2, "r"),
        bone("r", "먼 팔꿈치", "q", 0, 27),
        bone("a", "먼 다리", "p", -6, 0, leg, 4, 2, "b"),
        bone("b", "먼 무릎", "a", 0, 42),
        bone("c", "가까운 다리", "p", 6, 0, leg, 4, 2, "d"),
        bone("d", "가까운 무릎", "c", 0, 42),
        bone("v", "몸통", "p", 0, -24, body, 19, 33),
        bone("h", "머리", "v", 0, -52, face, 23, 29),
        bone("g", "가까운 어깨", "v", -10, -24, arm, 4, 2, "j"),
        bone("j", "가까운 팔꿈치", "g", 0, 27)]
    p.rig = dict(version=1, bones=bones, clips=[])
    profile = suggested(p.rig, validate_rig(p.rig, p.rig_parts))
    connect_all(profile)
    for role in ("leg", "far_leg"):
        profile["tips"][role].update(sole=10)
    p.rig["behaviors"] = profile
    return p


def program(p):
    images = validate_rig(p.rig, p.rig_parts, p.frames)
    return Program(p.rig, images, p.frames, 233)


def clip():
    return dict(id="greet", name="고개 끄덕임", enabled=False, ticks=18, samples=9, tracks={
        "h": [dict(at=9, x=0, y=-52, angle=12, scale=100)]})


class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.project = project_at(self.folder)
        self.profile = self.project.rig["behaviors"]

    def test_every_registered_action_has_a_pose_and_covers_original_frame_numbers(self):
        self.assertEqual(set(GENERATORS), set(ACTIONS))
        self.assertEqual(set(FRAME_NAMES), set(FRAMES))
        self.assertEqual(self.profile["roles"]["arm"], "g")
        self.assertEqual(self.profile["roles"]["far_arm"], "q")
        self.assertEqual(self.profile["roles"]["leg"], "c")
        self.assertEqual(set(self.profile["actions"]), set(ACTIONS))
        model = program(self.project)
        before = deepcopy(model.renderer.bones)
        for name in ACTIONS:
            with self.subTest(name=name):
                first = model.sample(name, 0.)
                middle = model.sample(name, .53)
                self.assertIsNotNone(first.bounds)
                self.assertIsNotNone(middle.bounds)
                self.assertNotEqual(first.image, middle.image)
        self.assertEqual(model.renderer.bones, before)

    def test_optional_mapping_uses_no_png_or_menu_budget(self):
        self.project.rig["clips"].append(clip())
        self.profile["actions"]["happy"] = dict(clip="greet", clock="once")
        self.profile["actions"]["frame:150"] = dict(clip="greet")
        connect_all(self.profile)
        for compact in (False, True):
            with self.subTest(compact=compact):
                self.project.compact_rig = compact
                path = self.folder / "test.mbpack"
                export_archive(self.project, path)
                with ZipFile(path) as z:
                    self.assertNotIn("plugin.json", z.namelist())
                    self.assertEqual(sum(n.startswith("character/") and n.endswith(".png") for n in z.namelist()),
                                     0 if compact else 1)
                restored = load_archive(path)
                self.assertEqual(restored.rig, self.project.rig)
                dest, info = install_project(restored, self.folder / str(compact), set())
                self.assertEqual((info["frames"], info["actions"]), (1, 0))
                rec = sprite_record(dest / "character", info["name"])
                self.assertTrue(rec["live_rig"])
                model = load_program(rec)
                self.assertEqual(model.config["happy"]["ticks"], 18)
                self.assertEqual(model.evaluate("happy", 9 / 17).part("head")["angle"], 12)
                self.assertTrue(model.sample("frame:150", .5).bounds)

    def test_binding_errors_do_not_survive_export(self):
        for value in [
            {"roles": {"root": "nope"}}, {"roles": {"head": "v", "root": "v"}},
            {"roles": {"arm": "g", "elbow": "b"}}, {"actions": {"unknown": {}}},
            {"actions": {"walk": {"support": 45}}}, {"actions": {"run": {"support": 51}}},
            {"actions": {"idle": {"clock": "invalid"}}}, {"actions": {"jump": {"clip": "absent"}}},
            {"actions": {"frame:10001": {"clip": "absent"}}}, {"actions": {"idle": {"ticks": False}}},
            {"actions": {"walk": {"stride": 0}}}, {"tips": {"arm": {"x": 1, "y": 5, "sole": 2}}},
            {"art": {"blink": {"part": "../outside.png"}}}, {"art": {"unknown": {}}},
            {"actions": {"wave": {"offsets": {"g": [{"at": 60}, {"at": 10}]}}}},
            {"actions": {"wave": {"offsets": {"missing": [{"at": 25}]}}}},
        ]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                altered = {**self.project.rig, "behaviors": {**self.profile, **value}}
                validate_rig(altered, self.project.rig_parts)

    def test_variable_timings_and_blended_interruptions(self):
        self.profile["actions"]["wave"].update(ticks=24, blend=8)
        player = Player(program(self.project))
        start = player.advance("idle", 8).pose
        mid = player.advance("wave", 9).pose
        end = player.advance("wave", 17).pose
        self.assertIsNotNone(end)
        self.assertEqual(player.u, 8/24)
        self.assertIsNone(player.start)
        self.assertNotEqual(start.parts, mid.parts)
        player.advance("crouch", 18)
        old = player.current.pose
        player.advance("jump", 19, air_phase=.52)
        self.assertIs(player.start, old)
        self.assertEqual(player.u, .52)
        self.assertIsNone(player.advance("none", 20))
        self.assertIsNone(player.start)
        self.assertEqual(blend_angle(170, -170, .5), 180)

    def test_distance_phase_idempotent_and_continues_on_run(self):
        player = Player(program(self.project))
        player.advance("walk", 1)
        step = player.program.config["walk"]["stride"] * .25
        for _ in range(3):
            player.advance("walk", 2, -step)
        self.assertAlmostEqual(player.u, .25)
        player.advance("run", 3)
        self.assertAlmostEqual(player.u, .25)
        player.advance("run", 4, player.program.config["run"]["stride"] * .25)
        self.assertAlmostEqual(player.u, .5)

    def test_contact_and_flight_at_actual_solved_joints(self):
        model = program(self.project)
        for name in ("walk", "run"):
            contacts = {}
            airborne = []
            for tick in range(80):
                pose = model.evaluate(name, tick / 80)
                world = pose.world()
                planted = 0
                for limb in ("leg", "far_leg"):
                    c = model.skeleton.controls[limb]
                    joint = pose.parts[c["joint"]]
                    stage, x, y, missed = joint["contact"]
                    knee = world[c["joint"]].map(QPointF())
                    ankle = world[c["joint"]].map(QPointF(*joint["ankle"]))
                    hip = world[c["bone"]].map(QPointF())

                    self.assertAlmostEqual(hypot(knee.x()-hip.x(), knee.y()-hip.y()), 42.)
                    self.assertAlmostEqual(hypot(knee.x()-ankle.x(), knee.y()-ankle.y()), 38.)
                    if stage == "swing":
                        contacts.pop(limb, None)
                        continue
                    self.assertFalse(missed, (name, tick, limb))
                    self.assertEqual(y, 233)
                    planted += 1
                    contact = x + tick / 80 * model.config[name]["stride"]
                    if limb in contacts and stage == contacts[limb][0]:
                        self.assertAlmostEqual(contacts[limb][1], contact)
                    contacts[limb] = (stage, contact)
                airborne.append(not planted)
            self.assertEqual(any(airborne), name == "run")

    def test_wall_braces_on_toes_without_turning_the_boot_vertical(self):
        model = program(self.project)
        for name in ("wallclimb", "wallslide"):
            for step in range(60):
                pose = model.evaluate(name, step / 60)
                world = pose.world()
                for limb in ("leg", "far_leg"):
                    joint = pose.sk.controls[limb]["joint"]
                    shin = world[joint]
                    pitch = degrees(pose.parts[joint]["foot_pitch"])
                    bend = pitch - degrees(atan2(shin.m12(), shin.m11()))
                    self.assertLess(abs(bend), 23, (name, limb, step))
                    self.assertEqual(pose.parts[joint]["contact"][0], "toe")

    def test_hands_reach_the_face_without_an_elbow_flip(self):
        model = program(self.project)
        for key in ("yawn", "bump"):
            last = None
            for i in range(121):
                pose = model.evaluate(key, i / 120)
                points = pose.hand(), pose.point("elbow")
                if last:
                    for a, b in zip(last, points):
                        self.assertLess(hypot(a.x() - b.x(), a.y() - b.y()), 4, (key, i))
                last = points
        pose = model.evaluate("yawn", .5)
        delta = pose.hand() - pose.mouth()
        self.assertLess(hypot(delta.x(), delta.y()), 12)

    def test_both_hands_hold_the_book_in_its_rotated_coordinate_space(self):
        art = self.profile["art"]
        image = next(b["part"] for b in self.project.rig["bones"] if b["id"] == "v")
        art["book"] = dict(part=image, size=43, x=21, y=74, angle=6)
        model = program(self.project)
        for u in (0., .25, .5, .75):
            pose = model.evaluate("read", u)
            self.assertEqual(pose.face, "down")
            for hand, x, y in (("arm", .21, .74), ("far_arm", .89, .73)):
                delta = pose.prop_point(x, y, QPointF()) - pose.hand(hand)
                self.assertAlmostEqual(hypot(delta.x(), delta.y()), 0., places=4)

    def test_running_recovers_the_trailing_heel_before_the_knee_leads(self):
        model = program(self.project)
        early = model.evaluate("run", .6)
        late = model.evaluate("run", .8)
        self.assertLess(early.point("knee").x(), late.point("knee").x())
        heel = early.world()[early.sk.roles["knee"]].map(QPointF(*early.part("knee")["ankle"]))
        self.assertLess(heel.x(), early.point("leg").x() - 20)
        self.assertLess(heel.y(), early.sk.floor - 25)
        for i in range(100):
            pose = model.evaluate("run", i / 100)
            for role in ("leg", "far_leg"):
                joint = pose.parts[pose.sk.controls[role]["joint"]]
                self.assertGreater(joint["angle"], 9.)
            self.assertTrue(-116 < pose.part("elbow")["angle"] < -83)
        # Per-pixel sampling should not depend on the editor preview duration.
        self.assertGreaterEqual(model.samples("run"), model.config["run"]["stride"])

    def test_low_postures_are_grounded_in_both_directions(self):
        from minibuddies.behaviors.transitions import interpolate
        from minibuddies.behaviors.paint import render_pose
        model = program(self.project)
        upright = model.evaluate("idle", 0.)
        for key in ("sleep", "nap", "read", "roll", "crawl", "trip"):
            low = model.evaluate(key, .85)
            for step in range(1, 8):
                pose = interpolate(upright, low, step / 8)
                reverse = interpolate(low, upright, 1 - step / 8)
                self.assertEqual(pose.parts, reverse.parts)
                self.assertAlmostEqual(render_pose(pose).bounds["bottom"] * 256, 233, delta=1)
        self.assertEqual(model.evaluate("trip", .05).support, "upright")

    def test_custom_clips_keep_a_single_tick_drawing_between_long_holds(self):
        model = program(self.project)
        a = model.renderer.sprite()
        c = clip()
        b = model.renderer.sprite(c, 9)
        self.assertNotEqual(a, b)
        self.project.frames = {0: a, 21: b}
        c.update(ticks=4201, samples=2, tracks={}, drawings=[
            dict(at=0, frame=0, mode="hold"), dict(at=4000, frame=21, mode="hold"),
            dict(at=4001, frame=0, mode="hold")])
        self.project.rig["clips"].append(c)
        self.profile["actions"]["wave"] = dict(clip=c["id"], clock="once", ticks=4201)
        self.project.compact_rig = True
        folder, info = install_project(self.project, self.folder / "installed", set())
        model = load_program(sprite_record(folder / "character", info["name"]))
        for tick, original in ((3999, a), (4000, b), (4001, a)):
            self.assertEqual(model.sample("wave", tick / 4200).image, QImage.fromData(original))

    def test_disabled_pixel_clip_uses_its_pixel_art_instead_of_parts(self):
        c = {**clip(), "pixel": 64}
        self.project.rig["clips"].append(c)
        self.profile["actions"]["happy"] = dict(clip=c["id"], clock="once")
        model = program(self.project)
        v = model.sample("happy", 9 / 17)
        self.assertTrue(v.pixel)
        self.assertIsNone(v.pose)
        self.assertEqual(v.image, model.renderer.frame(c, 9))

    def test_view_uses_keyed_socket_and_expression_tile_without_mutating_side(self):
        # A second camera angle is a conventional disabled pose with new parts and sockets.
        second = clip()
        second["tracks"]["g"] = [dict(at=0, x=-18, y=-28, angle=0, scale=100)]
        self.project.rig["clips"].append(second)
        head = self.project.rig["bones"][8]["part"]
        self.profile["art"]["pout"] = {"part": head}
        self.profile["art"]["book"] = {"part": head}
        self.profile["views"] = {"greet": dict(mouth=dict(x=9, y=-7),
            art=dict(blink=dict(part=head, tile=[3, 3, 1])))}
        self.profile["actions"]["idle"]["view"] = "greet"
        model = program(self.project)
        front = model.skeleton_for("idle")
        side = model.skeleton_for("walk")
        self.assertEqual(front.mouth, QPointF(9, -7))
        self.assertEqual(front.origin["arm"].x(), side.origin["arm"].x() - 8)
        self.assertNotIn("pout", front.art)
        self.assertIn("book", front.art)
        self.assertIn("pout", side.art)
        self.assertEqual(front.renderer.images[front.art["blink"]["part"]].width(), 16)
        player = Player(model)
        player.advance("walk", 0)
        for t in range(1, 10):
            self.assertTrue(player.advance("idle", t).bounds)
        self.assertIs(player.current.pose.sk, front)
        self.assertEqual(self.profile["views"]["greet"]["art"]["blink"]["part"], head)
        self.project.compact_rig = True
        package = self.folder / "angle.mbpack"
        export_archive(self.project, package)
        restored = load_archive(package)
        self.assertEqual(restored.rig["behaviors"], self.profile)

    def test_malformed_views_and_out_of_range_tiles_are_rejected(self):
        head = self.project.rig["bones"][8]["part"]
        self.project.rig["clips"].append(clip())
        for item in (dict(views=dict(unknown={})), dict(actions=dict(idle=dict(view="missing"))),
                     dict(actions=dict(idle=dict(view="greet", clip="greet"))),
                     dict(views={"greet": {"mouth": {"x": 7}}}),
                     dict(views={"greet": {"art": {"book": {"part": head}}}}),
                     *[dict(art=dict(smile=dict(part=head, tile=tile)))
                       for tile in ([0, 3, 2], [3, 3, 9], [1, 1, -1], [1, 13, 1], [1], "wrong")]):
            with self.subTest(item=item), self.assertRaises(ValueError):
                cfg = {**self.profile, **item}
                validate_rig({**self.project.rig, "behaviors": cfg}, self.project.rig_parts)

    def test_cache_separates_poses_and_inputs_and_stays_bounded(self):
        model = program(self.project)
        source = model.sample("pat", .5)
        self.assertIs(source, model.sample("pat", .5))
        self.assertEqual(model.cache.hits, 1)
        self.assertIsNot(source, model.sample("pat", .5, Inputs(focus=.5)))
        for i in range(MAX_CELLS + 3):
            model.cache.put(("fake", i), source)
        self.assertLessEqual(len(model.cache.cells), MAX_CELLS)

    def test_normalized_offsets_survive_duration_edits(self):
        keys = [{"at": 0, "angle": 0}, {"at": 50, "angle": 14}, {"at": 100, "angle": 0}]
        self.assertEqual(offset_at(keys, 25)["angle"], 7)
        self.profile["actions"]["idle"].update(offsets={"h": keys})
        for duration in (65, 72, 262):
            self.profile["actions"]["idle"]["ticks"] = duration
            pose = program(self.project).evaluate("idle", .5)
            self.assertAlmostEqual(pose.part("head")["angle"], 13.2)
