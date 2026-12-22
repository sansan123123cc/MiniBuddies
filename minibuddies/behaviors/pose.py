"""Joint-space construction and cross-fades. A pose never mutates the source rig."""

from dataclasses import dataclass
from math import atan2, cos, degrees, hypot, radians, sin, tau
from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QTransform

from minibuddies.authoring.rig_mesh import mixed_points
from minibuddies.authoring.rig_gait import Foot, limb_lengths, limb_tip
from minibuddies.authoring.rig_motion import solve_limb
from minibuddies.behaviors.catalog import LIMBS


def clamp(x, low=0., high=1.):
    return max(low, min(high, x))


def ease(x):
    t = clamp(x)
    return t * t * (3 - 2 * t)


def mix(a, b, u):
    return a * (1 - u) + b * u


def blend_angle(a, b, t):
    distance = (b - a + 180) % 360 - 180
    if distance == -180 and b > a:
        distance = 180
    return a + distance * t


@dataclass(frozen=True)
class Inputs:
    """Quantized external state shared by the preview and desktop samplers."""
    speed: float = 1.0
    impact: float = 0.65
    focus: float = 0.0
    # Targets are in facing-local 256px cell coordinates, before scaling.
    near: tuple = ()
    far: tuple = ()
    wind: float = 0.
    velocity_x: float = 0.
    velocity_y: float = 0.
    travel: float = None
    parameters: tuple = ()
    tick: int = -1


class Pose:
    def __init__(self, skeleton, parts=None):
        self.sk = skeleton
        self.parts = parts if parts is not None else {k: v.copy() for k, v in skeleton.rest.items()}
        self.u = skeleton.unit
        self.face = ""
        self.prop = ""
        self.grip = "arm"
        self.angle = 0
        self.prop_scale = 1
        self.align = False
        self.support = "upright"

    def part(self, role):
        return self.parts.get(self.sk.roles.get(role))

    def world(self):
        return self.sk.renderer.world_transforms(self.parts)

    def point(self, role, fallback=None):
        k = self.sk.roles.get(role)
        if k:
            return self.world()[k].map(QPointF())
        return self.sk.pelvis if fallback is None else fallback

    def shift(self, role, x, y):
        """Translate by canvas pixels, including when the parent is scaled."""
        k = self.sk.roles.get(role)
        if not k:
            return
        parent = self.sk.bones[k].get("parent")
        delta = QPointF(x, y)
        if parent:
            inv, valid = self.world()[parent].inverted()
            if not valid:
                return
            delta = inv.map(delta) - inv.map(QPointF())
        self.parts[k]["x"] += delta.x()
        self.parts[k]["y"] += delta.y()

    def rotate(self, role, angle):
        p = self.part(role)
        if p:
            p["angle"] += angle

    def absolute(self, role, angle):
        """Set a limb's global orientation, compensating rotation of the torso."""
        k = self.sk.roles.get(role)
        if k:
            m = self.world()[k]
            self.rotate(role, (angle - degrees(atan2(m.m12(), m.m11())) + 180) % 360 - 180)

    def root(self, x=0, y=0):
        self.shift("root", x * self.u, y * self.u)

    def lean(self, angle, face=0):
        self.rotate("body", angle)
        if self.part("body"):
            self.rotate("head", face - angle)
        else:
            self.rotate("head", face)

    def arm(self, angle, elbow=0, *, far=False):
        name = "far_arm" if far else "arm"
        self.absolute(name, angle)
        joint = self.part(LIMBS[name][0])
        if joint:
            joint["angle"] = elbow

    def hand(self, role="arm", transforms=None):
        c = self.sk.controls.get(role)
        if c:
            matrices = transforms if transforms is not None else self.world()
            return matrices[c["joint"]].map(QPointF(c["tip_x"], c["tip_y"]))
        return self.point(role)

    def mouth(self):
        if self.part("head"):
            return self.world()[self.sk.roles["head"]].map(self.sk.mouth)
        return self.point("body") + QPointF(16, -33) * self.u

    def aim(self, target, *, far=False, bend=None):
        """Reach with a connected arm, or rotate a one-part arm about its shoulder."""
        key = "far_arm" if far else "arm"
        c = self.sk.controls.get(key)
        delta = target - self.point(key)
        if c:
            length = hypot(delta.x(), delta.y())
            # A deeply folded single-piece sleeve needs room inside its elbow.
            top, mid = self.sk.bones[c["bone"]], self.sk.bones[c["joint"]]
            first, second, _ = limb_lengths(top, mid, c["tip_x"], c["tip_y"])
            scale = self.sk.lengths[key] / (first + second)
            near = scale * (first ** 2 + second ** 2 + 2 * first * second * cos(radians(127))) ** .5
            if length and length < near and "bend" in top:
                target = self.point(key) + delta * (near / length)
            solve_limb(self.sk.renderer, self.parts, c if bend is None else dict(c, bend=bend), target)
        elif self.part(key):
            self.absolute(key, degrees(atan2(-delta.x(), delta.y())))

    def to_face(self, target, lift, swing=0):
        """Move around the shoulder instead of letting the IK target pass through it."""
        shoulder = self.point("arm")
        low = shoulder + QPointF(-swing, 57) * self.u
        arc = shoulder + QPointF(47 + swing * .5, 26) * self.u
        self.aim(mix(mix(low, arc, lift), mix(arc, target, lift), lift))

    def reach(self, x, y, *, far=False, bend=None):
        key = "far_arm" if far else "arm"
        self.aim(self.point(key) + QPointF(x, y) * self.u, far=far, bend=bend)

    def foot(self, key, x, y, pitch=0, contact="flat", pivot=None):
        """Place the sole center. Solve the knee and counter-rotate the boot."""
        c = self.sk.controls.get(key)
        if not c:
            delta = QPointF(x, y) - self.point(key)
            self.absolute(key, degrees(atan2(-delta.x(), delta.y())))
            return
        height = self.sk.soles[key]
        theta = radians(pitch)
        point = QPointF(x + height * sin(theta), y - height * cos(theta))
        foot = Foot(point, theta, contact, pivot if pivot is not None else QPointF(x, y))
        solve_limb(self.sk.renderer, self.parts, c, point, foot)

    def stand(self, near=0, far=0, y=0):
        for role, dx in (("leg", near), ("far_leg", far)):
            if role in self.sk.feet:
                self.foot(role, self.sk.feet[role].x() + dx * self.u, self.sk.floor + y * self.u)

    def leg(self, angle, knee=0, pitch=None, *, far=False):
        key = "far_leg" if far else "leg"
        self.absolute(key, angle)
        joint = self.part(LIMBS[key][0])
        if joint:
            joint["angle"] = knee
            c = self.sk.controls.get(key)
            if pitch is not None and c:
                if c.get("shoe"):
                    self.absolute(LIMBS[key][1], pitch)
                elif c.get("sole"):
                    joint.update(ankle=limb_tip(self.sk.bones, c)[:2], foot_pitch=radians(pitch))

    def accessory(self, kind, angle=0, grip="arm", size=1):
        self.prop, self.angle, self.grip, self.prop_scale = kind, angle, grip, size
        self.fingers("grip", far=grip == "far_arm")

    def prop_transform(self, item, transforms=None):
        """One transform for both drawing and attaching a second hand to the prop."""
        rect = self.sk.rects[item["part"]]
        grip = rect.topLeft() + QPointF(rect.width() * item.get("x", 50) / 100,
                                       rect.height() * item.get("y", 50) / 100)
        scale = self.prop_scale * self.u * item.get("size", 36) / max(rect.width(), rect.height())
        anchor = self.hand(self.grip, transforms)
        transform = QTransform.fromTranslate(anchor.x(), anchor.y())
        transform.rotate(self.angle + item.get("angle", 0))
        transform.scale(scale, scale)
        return transform.translate(-grip.x(), -grip.y())

    def prop_point(self, x, y, fallback):
        item = self.sk.art.get(self.prop)
        if not item:
            return self.hand(self.grip) + fallback
        rect = self.sk.rects[item["part"]]
        return self.prop_transform(item).map(rect.topLeft() + QPointF(x * rect.width(), y * rect.height()))

    def fingers(self, shape, *, far=False):
        """Alternate hand (or the entire sleeve) uses the same pivot as its rest part."""
        prefix = "far_" if far else ""
        part = self.part(prefix + "hand") or self.part(prefix + "arm")
        art = self.sk.art.get("wave" if shape == "wave" else prefix + shape)
        if part and art:
            part["part"] = art["part"]

    def palm(self, target, *, far=False, angle=0):
        self.fingers("palm", far=far)
        self.aim(target, far=far)
        role = "far_arm" if far else "arm"
        ctrl = self.sk.controls.get(role)
        if ctrl and self.sk.bones[ctrl["bone"]].get("bend"):
            self.parts[ctrl["joint"]].update(ankle=(ctrl["tip_x"], ctrl["tip_y"]), foot_pitch=radians(angle))

    def secondary(self, phase, power):
        # Phase delays keep distant tips following rather than moving the whole silhouette.
        wave = phase * tau
        self.rotate("tail", power * sin(wave))
        self.rotate("tip", power * .82 * sin(wave - .88))
        self.rotate("hair", power * .65 * sin(wave - .54))
        self.rotate("bag", power * .54 * sin(wave - .32))


def between(a, b, weight):
    """Interpolate whole joints, with held part/layer keys, never two translucent faces."""
    if weight >= 1:
        return b
    if weight <= 0:
        return a
    t = ease(weight)
    held = b if t >= .5 else a
    result = Pose(held.sk, {})
    for k, target in b.parts.items():
        start = a.parts[k]
        part = held.parts[k].copy()
        for field in ("x", "y", "scale", "stretch"):
            part[field] = mix(start[field], target[field], t)
        part["angle"] = blend_angle(start["angle"], target["angle"], t)
        if "warp" in start or "warp" in target:
            part["warp"] = mixed_points(start.get("warp", ()), target.get("warp", ()), t)
        if "opacity" in start or "opacity" in target:
            part["opacity"] = mix(start.get("opacity", 1.), target.get("opacity", 1.), t)
        if "ankle" in start or "ankle" in target:
            part["ankle"] = start.get("ankle") or target["ankle"]
            part["foot_pitch"] = mix(start.get("foot_pitch", 0), target.get("foot_pitch", 0), t)
        result.parts[k] = part
    result.prop, result.grip, result.face = held.prop, held.grip, held.face
    if a.sk is not b.sk and .25 < t < .75 and not held.face and "blink" in held.sk.art:
        result.face = "blink"
    result.support = held.support
    result.align = a.align or b.align or "crawl" in (a.support, b.support)
    result.angle = blend_angle(a.angle, b.angle, t) if a.prop == b.prop else held.angle
    result.prop_scale = mix(a.prop_scale, b.prop_scale, t) if a.prop == b.prop else held.prop_scale
    if a.prop != b.prop and held.prop == "umbrella":
        # Open around the grip only after the arm has cleared its outward swing.
        raised = t if held is b else 1 - t
        result.prop_scale *= ease((raised - .42) / .53)
    return result
