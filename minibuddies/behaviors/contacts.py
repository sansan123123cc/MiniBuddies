"""Hands, soles and moving contacts for edges and group formations."""

from math import asin, atan2, cos, degrees, hypot, pi, radians, sin, tau

from PyQt5.QtCore import QPointF

from minibuddies.behaviors.pose import clamp, ease, mix


def path(phase, travel, support=.58):
    """Return surface displacement and lift; the support point cancels actual travel."""
    if phase < support:
        return travel * (.5 * support - phase), 0.
    u = (phase - support) / (1 - support)
    return travel * (.5 * support - phase + ease(u)), sin(pi * u) ** 2


def crawl(p, t, cfg):
    v = p.u
    power = cfg["strength"] / 100
    p.root(-21, 61 + sin(tau * 2 * t) * 1.5 * power)
    p.rotate("root", 73)
    p.absolute("head", 4)
    p.absolute("tail", -2 + 5 * sin(tau * t))
    p.absolute("bag", -40)
    for i in (0, 1):
        phase = (t + .5 * i) % 1
        x, lift = path(phase, cfg["stride"])
        p.palm(QPointF(p.sk.pelvis.x() + v * (27 * cfg["reach"] / 100 + x),
                       p.sk.floor - (7 + lift * 12 * power) * v), far=i)
        # The opposite knee supports the trunk as this hand swings forward.
        kx, up = path((phase + .5) % 1, cfg["stride"])
        name = "far_leg" if i else "leg"
        joint = "far_knee" if i else "knee"
        hip = p.point(name)
        delta = p.point(joint) - hip
        thigh = max(1., hypot(delta.x(), delta.y()))
        angle = -degrees(asin(clamp(kx / thigh, -.58, .58)))
        p.shift(name, p.point("root").x() - hip.x(), p.sk.floor - hip.y() -
                (4 + 6 * up * power) * v - thigh * cos(angle * pi / 180))
        p.leg(angle, 115 - angle + 9 * up * power, 93 + up * 14 * power, far=i)


def wall_toe(p, limb, x, y):
    """Brace on the toe cap. Keep the ankle near its neutral angle as the knee flexes."""
    ctrl = p.sk.controls.get(limb)
    if not ctrl:
        p.foot(limb, x, y)
        return
    height = p.sk.soles[limb]
    reach = p.sk.lengths[limb]
    toe = min(reach * .34, height * 1.48) if height else reach * .12
    pitch = 0.
    # Reproject the ankle after pitching the boot about a fixed toe.
    for _ in range(4):
        theta = radians(pitch)
        cx = x - toe * cos(theta) - height * .35 * sin(theta)
        cy = y - toe * sin(theta) + height * .35 * cos(theta)
        p.foot(limb, cx, cy, pitch, "toe", QPointF(x, y))
        shin = p.world()[ctrl["joint"]]
        neutral = degrees(atan2(shin.m12(), shin.m11()))
        goal = clamp(-6., neutral - 17., neutral + 16.)
        if abs(goal - pitch) < .5:
            break
        pitch = .3 * pitch + .7 * goal


def wall(p, key, t, cfg):
    v = p.u
    moving = key == "wallclimb"
    plane = p.sk.pelvis.x() + 49 * v
    p.root(6 if moving else 3, -6 + 2 * sin(t * 2 * tau) * cfg["strength"] / 100)
    p.lean(7, -9 if moving else 3)
    p.face = "focus" if moving else "gasp"
    for i, limb in enumerate(("leg", "far_leg")):
        phase = (t + .5 * i) % 1
        dy, up = path(phase, cfg["stride"])
        if not moving:
            dy, up = (7 if i else -7) + 3 * sin(tau * phase), 0.
        p.palm(QPointF(plane - (5 + up * 14) * v, p.sk.pelvis.y() - (67 * cfg["reach"] / 100 + dy) * v),
               far=i, angle=-90)
        dy, up = path((phase + .5) % 1, cfg["stride"])
        if not moving:
            dy, up = (10 if i else -10) + 3 * sin(tau * phase), 0.
        wall_toe(p, limb, plane - (1 + up * 15) * v, p.sk.pelvis.y() + 56 * v - dy)


def suspend(p, key, t, cfg):
    v = p.u
    wave = sin(tau * t) * cfg["strength"] / 100
    rope = key in ("rope", "rope_pause")
    climb = key == "climb"
    rise = ease(t) if climb else 0
    finish = ease((t - .56) / .44) if climb else 0.
    p.root(3.5 * wave if not climb else 9 * rise * (1 - finish), (3 - rise * 8) * (1 - finish))
    p.lean(3 * wave if not climb else 10 * rise * (1 - finish), (-7 + 10 * rise) * (1 - finish))
    reach = cfg["reach"] / 100
    # The hands stay together around the rope. At a ledge they brace apart.
    for i in (0, 1):
        if finish < .55:
            p.fingers("grip", far=i)
        if rope:
            target = QPointF(p.sk.pelvis.x() + 42 * reach * v, p.sk.pelvis.y() - (73 - i * 14) * v)
        else:
            target = QPointF(p.sk.pelvis.x() + (21 + i * 17) * v * reach,
                             p.sk.pelvis.y() - (89 - rise * 80) * v)
        if finish:
            shoulder = p.point("far_arm" if i else "arm")
            target = mix(target, shoulder + QPointF(8 if i else -6, 58) * v, finish)
        p.aim(target, far=i)
    p.leg((-10 + wave * 10 - 58 * rise) * (1 - finish), (30 + rise * 49) * (1 - finish), 20 * (1 - finish))
    p.leg((-22 - wave * 10) * (1 - finish), (20 + rise * 16) * (1 - finish), 12 * (1 - finish), far=True)
    p.face = "focus" if climb and finish < .78 else ""


def _brace(p, t, cfg, stagger):
    """Small steps under load keep the supporting foot still while both pets move."""
    for i, leg in enumerate(("leg", "far_leg")):
        shift, lift = path((t + .5 * i) % 1., cfg["stride"], .68)
        x = p.sk.pelvis.x() + shift + (1 if not i else -1) * stagger * p.u
        p.foot(leg, x, p.sk.floor - lift * 5 * p.u)


def together(p, key, t, cfg, inputs):
    power = cfg["strength"] / 100
    wave = sin(tau * t) * power
    v = p.u
    if key == "prop":
        p.root(0, 11 + 1.8 * wave)
        p.stand(5, -4)
        p.face = "focus"
        for i in (0, 1):
            p.aim(QPointF(p.sk.pelvis.x() + (-28 if not i else 29) * v * cfg["reach"] / 100, p.sk.pelvis.y() - 82 * v),
                  far=i, bend=1 if not i else -1)
    elif key == "hands":
        p.root(0, 2.5 * (1 - cos(tau * t)) * power)
        p.stand()
        p.lean(0, 2 * wave)
        for i, point in enumerate((inputs.near, inputs.far)):
            if point:
                p.fingers("grip", far=i)
                p.aim(QPointF(*point), far=i, bend=-1 if i else 1)
            else:
                p.reach((48 if i else -47) * cfg["reach"] / 100, 23 + wave * 3, far=i, bend=-1 if i else 1)
        p.face = "smile" if wave > .56 else ""
    elif key == "push":
        p.root(0, 7)
        p.lean(14 + wave * 2, 1)
        _brace(p, t, cfg, 10)
        for i, point in enumerate((inputs.near, inputs.far)):
            if point:
                p.palm(QPointF(*point), far=i, angle=-90)
            else:
                p.palm(p.point("far_arm" if i else "arm") + QPointF(
                    (52 - 10 * i + wave * 3) * cfg["reach"] / 100, 3 + wave * 4) * v, far=i, angle=-90)
        p.face = "focus"
    else:  # pushed
        p.root(0, 6 + wave)
        _brace(p, t, cfg, -6)
        p.lean(-11 * power, -6)
        p.arm(26 + 12 * wave)
        p.arm(-54 + 17 * wave, -28, far=True)
        p.face = "gasp"


def contact(p, key, t, cfg, inputs):
    p.secondary(t + .16, cfg["follow"] * .055)
    if key == "crawl":
        crawl(p, t, cfg)
    elif key in ("wallclimb", "wallslide"):
        wall(p, key, t, cfg)
    elif key in ("hang", "climb", "rope", "rope_pause"):
        suspend(p, key, t, cfg)
    else:
        together(p, key, t, cfg, inputs)
