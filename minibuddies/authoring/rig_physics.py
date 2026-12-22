"""Small damped springs attached to posed drivers, in 60 Hz logical cell units.

Playback owns its integrator. Seeking and baking reconstruct a short independent
history to avoid depending on the order in which frames were requested.
"""
from copy import deepcopy
from math import atan2, degrees, sin
from PyQt5.QtCore import QPointF

from minibuddies.plugins.scenes import integer


AXES = {"angle": "회전", "x": "좌우", "y": "상하"}
FIELDS = {
    "mass": ("무게", 20, 500, 100),
    "return": ("복원력", 1, 100, 34),
    "damping": ("감쇠", 1, 99, 29),
    "limit": ("최대 변화량", 1, 90, 12),
    "horizontal": ("가로 가속도", -300, 300, 45),
    "vertical": ("세로 가속도", -300, 300, 18),
    "rotation": ("회전 관성", -300, 300, 35),
    "gravity": ("중력", -100, 100, 0),
    "wind": ("바람", -100, 100, 0),
    "landing": ("착지 충격", -100, 100, 30),
    "follow": ("앞 마디 따라가기", -100, 100, 45),
}
HISTORY = 32


def validate_physics(springs, bones):
    seen = set()
    for item in springs:
        key, axis = item.get("bone"), item.get("axis")
        if (not all(isinstance(k, str) and k in bones for k in (key, item.get("driver")))
                or not isinstance(axis, str) or axis not in AXES or (key, axis) in seen):
            raise ValueError("물리 효과의 기준 뼈와 대상, 중복된 축을 확인하세요.")
        seen.add((key, axis))
        for field, (label, lo, hi, default) in FIELDS.items():
            integer(item.get(field, default), lo, hi, label)


def _clamp(value, cap):
    return max(-cap, min(cap, value))


def _angle(delta):
    return (delta + 180.) % 360. - 180.


def drivers(world, names):
    return {key: (world[key].dx(), world[key].dy(), degrees(atan2(world[key].m12(), world[key].m11())))
            for key in names}


def breeze(tick, inputs=None):
    return getattr(inputs, "wind", 0.) + .42*sin(tick*.041) + .19*sin(tick*.087)


class Physics:
    def __init__(self, springs):
        defaults = {k: v[3] for k, v in FIELDS.items()}
        self.springs = [{**defaults, **item} for item in springs]
        self.names = {item["driver"] for item in springs}
        self.reset()

    def reset(self):
        self.previous = self.clock = None
        self.velocities = {}
        self.states = {}
        self.action = ""

    def step(self, coords, clock, inputs=None, action=""):
        if clock == self.clock:
            return
        if self.clock is not None and (clock < self.clock or clock - self.clock > 8):
            self.reset()
        span = 1 if self.clock is None else max(1, clock - self.clock)
        vx = getattr(inputs, "velocity_x", 0.)
        vy = getattr(inputs, "velocity_y", 0.)
        wind = breeze(clock, inputs)
        hit = getattr(inputs, "impact", .65) if action == "land" and action != self.action else 0.
        accelerations = {}
        for key, (x, y, angle) in coords.items():
            px, py, pa = (self.previous or coords)[key]
            speed = (vx + (x-px)/span, vy + (y-py)/span, _angle(angle-pa)/span)
            last = self.velocities.get(key, speed)
            accelerations[key] = tuple(_clamp((a-b)/span, 18.) for a, b in zip(speed, last))
            self.velocities[key] = speed
        self.clock, self.previous, self.action = clock, coords, action
        for frame in range(span):
            # All springs read the previous step. A downstream joint follows one
            # tick later regardless of layer order, and never forms a feedback loop.
            previous = self.states
            self.states = {}
            for item in self.springs:
                bone, axis, driver = item["bone"], item["axis"], item["driver"]
                dx, dy, da = accelerations[driver]
                value, speed = previous.get((bone, axis), (0., 0.))
                carried = previous.get((driver, axis), (0., 0.))[0] if driver != bone else 0.
                mass, cap = item["mass"]/100, item["limit"]
                k = .003 * item["return"]
                target = cap * (item["gravity"] + wind*item["wind"])/100 + carried*item["follow"]/100
                impulse = -(dx*item["horizontal"] + dy*item["vertical"] + da*item["rotation"])/100
                if frame == 0:
                    impulse += hit * item["landing"] * cap / 150
                speed = (speed + (k*(_clamp(target, cap)-value) + impulse)/mass) * (1.-item["damping"]/100)
                value += speed
                if abs(value) > cap:
                    value, speed = _clamp(value, cap), speed * .12
                self.states[bone, axis] = value, speed

    def apply(self, renderer, poses, world):
        for (key, axis), (value, _) in self.states.items():
            bone = poses[key]
            if axis == "angle":
                bone["angle"] += value
            else:
                delta = QPointF(value, 0) if axis == "x" else QPointF(0, value)
                parent = renderer.bones[key].get("parent")
                if parent:
                    inverse, valid = world[parent].inverted()
                    if not valid:
                        continue
                    delta = inverse.map(delta) - inverse.map(QPointF())
                bone["x"] += delta.x()
                bone["y"] += delta.y()

    def advance(self, renderer, poses, tick, inputs=None, action=""):
        world = renderer.world_transforms(poses)
        self.step(drivers(world, self.names), tick, inputs, action)
        self.apply(renderer, poses, world)


def solve_clip(renderer, clip, tick, poses, overrides=()):
    physics = Physics(renderer.controls["physics"])
    world = renderer.world_transforms(poses)
    # Overlapping seeks reuse unmodified driver coordinates, never spring state.
    # Include referenced layers, since the editor can update their keys in place.
    layers = [renderer.clips[c["source"]] for c in clip.get("motion", ()) if c["kind"] == "layer"]
    inputs = renderer.bones, clip, layers, renderer.controls, overrides
    if renderer.spring_history is None or renderer.spring_history[0] != inputs:
        renderer.spring_history = (deepcopy(inputs), {})
    history = renderer.spring_history[1]
    history[tick] = drivers(world, physics.names)
    for time in range(tick-HISTORY, tick+1):
        at = time % clip["ticks"] if clip.get("loop_motion") else max(0, time)
        if at not in history:
            parts = renderer.poses(clip, at, overrides=overrides, physics=False)
            history[at] = drivers(renderer.world_transforms(parts), physics.names)
        physics.step(history[at], time)
    while len(history) > 3*HISTORY:
        history.pop(next(iter(history)))
    physics.apply(renderer, poses, world)
