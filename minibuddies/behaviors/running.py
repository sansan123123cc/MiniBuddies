"""Run cycle. Match the pace of the ground while planted; fold the heel before driving the knee."""

from math import cos, degrees, pi, radians, sin, sqrt, tau

from PyQt5.QtCore import QPointF

from minibuddies.authoring.rig_gait import Foot
from minibuddies.behaviors.pose import clamp, ease


def _support(hip, floor, height, length, phase, cfg):
    """The rear half of a running stance is longer. Roll over a fixed heel or toe."""
    stance = cfg["support"] / 100
    t = phase / stance
    tilt = cfg["roll"] if height else 0.
    roll = radians(tilt * (ease((t - .58) / .42) - .32 * ease(1 - t / .31)))
    travel = hip + cfg["stride"] * (stance * .385 - phase)
    lever = length * (-.13 if roll < 0 else .29 if roll > 0 else 0)
    point = QPointF(travel + lever, floor)
    ankle = point + QPointF(height * sin(roll) - lever * cos(roll), -height * cos(roll) - lever * sin(roll))
    return Foot(ankle, roll, "heel" if roll < 0 else "toe" if roll > 0 else "flat", point)


def _curve(t, keys, first=0., last=0.):
    """Shape-preserving Hermite curve. End slopes can match the belt under the planted foot."""
    i = next((i for i in range(1, len(keys)) if t <= keys[i][0]), len(keys) - 1)

    def velocity(j):
        if j == 0:
            return first
        if j == len(keys) - 1:
            return last
        a, b, c = keys[j-1:j+2]
        left, right = (b[1] - a[1]) / (b[0] - a[0]), (c[1] - b[1]) / (c[0] - b[0])
        return 2 * left * right / (left + right) if left * right > 0 else 0.

    (t0, v0), (t1, v1) = keys[i-1:i+1]
    u = clamp((t - t0) / (t1 - t0))
    tangent = (t1 - t0) * u * (1 - u) * ((1 - u) * velocity(i - 1) - u * velocity(i))
    return v0 + (v1 - v0) * ease(u) + tangent


def _recovery(hip, floor, sole, length, lift, phase, cfg):
    stance = cfg["support"] / 100
    t = (phase - stance) / (1 - stance)
    start = _support(0, floor, sole, length, stance, cfg)
    end = _support(0, floor, sole, length, 0, cfg)
    leave, arrive = start.ankle.x(), end.ankle.x()
    speed = -cfg["stride"] * (1 - stance)
    rear = max(-.70 * length, leave - .25 * length)
    forward = min(.56 * length, arrive + .119 * length)
    # The heel travels behind the hip BEFORE the knee comes through. A sinusoid
    # would put the foot under the knee too early and read as a high march.
    dx = _curve(t, [(0., leave), (.223, rear), (.375, rear * .85), (.57, -.11 * length),
                    (.765, forward * .83), (.887, forward), (1., arrive)], speed, speed)
    y = floor - sole
    dy = _curve(t, [(0., y - start.ankle.y()), (.12, .55 * lift), (.37, lift),
                    (.56, .78 * lift), (.79, .42 * lift), (.9, .27 * lift), (1., y - end.ankle.y())])
    tilt = _curve(t, [(0., degrees(start.pitch)), (.34, cfg["roll"] + 42),
                      (.64, 25.), (.90, degrees(end.pitch)), (1., degrees(end.pitch))])
    angle = radians(tilt)
    # Clearance for boots with a long toe or unusually short legs.
    edge = length * (.29 if angle > 0 else -.13)
    dy = max(dy, edge * sin(angle) - sole * (1 - cos(angle)))
    ankle = QPointF(hip + dx, y - dy)
    return Foot(ankle, angle, "swing", ankle)


def run(pose, legs, u, cfg):
    sk = pose.sk
    stance = cfg["support"] / 100
    phase = u % .5
    floor = sk.floor
    # A single smooth vertical cycle per step. Avoid an isolated jump in the
    # few ticks of flight. The lowest point comes before mid-stance.
    low = .325 * stance
    wave = .5 + .5 * cos(2 * tau * (phase - low))
    extension = min(sk.lengths[role] + sk.soles[role] for role in ("leg", "far_leg"))
    pelvis = floor - extension + pose.u * (cfg["drop"] * wave - cfg["rise"] * (1 - wave))
    goals = []
    for i, limb in enumerate(("leg", "far_leg")):
        ctrl = legs[i]
        t = (u + i * .5) % 1
        sole, leg = sk.soles[limb], sk.lengths[limb]
        if t <= stance:
            foot = _support(ctrl["x"], floor, sole, leg, t, cfg)
        else:
            foot = _recovery(ctrl["x"], floor, sole, leg, ctrl["lift"], t, cfg)
        # Ensure reach on both sides of touchdown, even when the user chose
        # an extreme stride. The foot never pulls the knee through straight.
        hip = pose.point(limb)
        dx = foot.ankle.x() - hip.x()
        drop = sqrt(max(0., (.991 * leg) ** 2 - dx ** 2))
        pelvis = max(pelvis, foot.ankle.y() - drop + sk.pelvis.y() - hip.y())
        goals.append((limb, foot, sole))
    pose.shift("root", 0., pelvis - sk.pelvis.y())
    for limb, foot, height in goals:
        pose.foot(limb, foot.ankle.x() - height * sin(foot.pitch), foot.ankle.y() + height * cos(foot.pitch),
                  degrees(foot.pitch), foot.contact, foot.pivot)


def counter_swing(pose, u, cfg):
    """The elbow leads behind the hip; the opposite fist returns toward the chest."""
    power = cfg["strength"] / 100
    follow = cfg["follow"] / 100
    bounce = cos(2 * tau * (u - .124))
    pose.lean(cfg["lean"] + 1.3 * bounce * power, 1.1 * bounce * power)
    for i in (0, 1):
        phase = (u + i / 2 + .058) * tau
        pose.fingers("grip", far=i)
        swing = cfg["swing"] * power
        pose.arm(18 + swing * cos(phase), -99 + 10 * cos(phase + .30) * power, far=i)
    pose.rotate("tail", -18 * follow)
    pose.secondary(2 * u + .32, 8 * follow)
