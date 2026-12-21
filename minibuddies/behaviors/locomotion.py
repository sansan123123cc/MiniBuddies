"""Grounded strides, flight and landing for rigs looking to the right."""

from math import cos, pi, sin, tau

from PyQt5.QtCore import QPointF

from minibuddies.authoring.rig_motion import apply_goals
from minibuddies.behaviors.pose import clamp, ease
from minibuddies.behaviors.running import counter_swing, run


def _legs(pose, stride, lift):
    sk = pose.sk
    legs = []
    for i, limb in enumerate(("leg", "far_leg")):
        if limb not in sk.controls:
            continue
        # The rest pose can have a broad stance. Bring the leg sockets toward
        # the midline, leaving the artist's neutral pose and layer order intact.
        x = sk.pelvis.x() + (2 if not i else -2) * pose.u
        pose.shift(limb, x - pose.point(limb).x(), 0)
        legs.append(dict(sk.controls[limb], x=x, y=sk.floor, phase=i * 50, stride=stride, lift=lift))
    return legs


def _walk(pose, legs, u, cfg):
    gait = dict(support=cfg["support"], width=4, knee=15, drop=cfg["drop"], sway=0,
                length=pose.u * 33, roll=cfg["roll"])
    apply_goals(pose.sk.renderer, pose.parts, legs, u, gait)


def stride(pose, key, u, cfg, inputs):
    power = cfg["strength"] / 100
    running = key == "run"
    legs = _legs(pose, cfg["stride"], cfg["lift"] * power)
    if len(legs) == 2:
        if running:
            run(pose, legs, u, cfg)
        else:
            _walk(pose, legs, u, cfg)
    else:
        for side in (0, 1):
            p = (u + side * .5) % 1
            pose.leg(-24 * cos(tau * p) * power, max(0., -sin(tau * p)) * 40, far=side)
    if running:
        counter_swing(pose, u, cfg)
        return
    pose.lean(cfg["lean"], 0)
    for i in (0, 1):
        phase = (u + i / 2 - .04) * tau
        swing = cfg["swing"] * power * cos(phase)
        if key == "train":
            pose.fingers("grip", far=i)
            target = inputs.far if i else inputs.near
            if target:
                pose.aim(QPointF(*target), far=i)
            else:
                pose.reach(52, 2 + 3 * sin(phase), far=i)
        else:
            pose.arm(4 + swing, -9 + 6 * cos(phase - .2) * power, far=i)
    pose.secondary(2 * u + .62, 4 * cfg["follow"] / 100)
    if key == "walk" and .8 < u < .86 and inputs.focus > 0:
        pose.face = "blink"


def airborne(pose, key, u, cfg, inputs):
    power = cfg["strength"] / 100
    swing = cfg["swing"] * power
    secondary = cfg["follow"] / 100
    if key in ("crouch", "land"):
        if key == "crouch":
            press = ease(u)
            pose.face = "focus"
        else:
            # Ease into the impact, recover slowly. Do not lengthen the planted legs.
            press = (ease(u / .21) if u < .21 else 1 - ease((u - .21) / .76))
            press *= (.48 + .72 * inputs.impact) * cfg["recoil"] / 100
            pose.face = "blink" if .12 < u < .46 else ""
        press *= power
        pose.root(-4 * press, min(29, cfg["drop"] * press))
        pose.lean(12 * press, 3 * press)
        pose.stand()
        for side in (0, 1):
            pose.arm((12 if not side else -10) + swing * press, -11 * press, far=side)
        pose.rotate("tail", -20 * press * secondary)
        pose.rotate("tip", -9 * press * secondary)
        pose.rotate("bag", -14 * press)
        pose.rotate("hair", 6 * press * secondary)
    elif key == "jump":
        # u is driven by vertical velocity, crossing .5 at the apex.
        lift = sin(pi * u)
        kick = sin(pi * ease(u / .85))
        rise = 1. - ease((u - .42) / .58)
        pose.lean(6 * (rise - .4), -4 * cos(pi * u))
        pose.leg(-7 - (34 + cfg["drop"]) * kick * power, 12 + 54 * kick * power, 5 + 10 * lift)
        pose.leg(6 + 7 * rise, 14 + 33 * lift * power, 25 + 11 * rise, far=True)
        pose.arm(12 + swing * rise, -20 - 19 * lift)
        pose.arm(-28 - (swing + 47) * lift, -22 * lift, far=True)
        pose.rotate("tail", (18 * cos(pi * u) - 5) * secondary)
        pose.rotate("tip", 11 * cos(pi * u - .66) * secondary)
        pose.rotate("bag", (10 - 16 * rise) * secondary)
        pose.rotate("hair", 9 * cos(pi * u) * secondary)
        pose.face = "smile" if .32 <= u <= .65 else ""
    elif key in ("roll", "thrown"):
        # Fold the hips and spine independently and keep the hands on the
        # shins. A single rigid forward lean leaves the legs trailing in a roll.
        pose.root(-18, 50)
        pose.rotate("root", 20)
        pose.rotate("body", 74)
        pose.rotate("head", 32 + 2 * sin(tau * u) * power)
        pose.leg(-133, 128, 15)
        pose.leg(-127, 122, 7, far=True)
        pose.absolute("tail", 57)
        pose.rotate("tip", 22 + 5 * sin(tau * u) * secondary)
        pose.absolute("bag", 6)
        for i, knee in enumerate(("knee", "far_knee")):
            pose.fingers("grip", far=i)
            pose.aim(pose.point(knee) + QPointF(-3, 22) * pose.u, far=i)
        pose.align = True
        pose.face = "blink" if key == "roll" else "gasp"
    else:
        drag = key == "drag"
        speed = clamp(inputs.speed, 0., 1.3)
        wave = sin(tau * u) * power
        flail = (10 if drag else 22) * wave
        pose.lean(-4 if drag else -9, -2 + 2 * wave)
        pose.arm(14 + flail if drag else 92 + flail, -13)
        pose.arm(-12 - flail if drag else -92 - flail, -18, far=True)
        pose.leg(-14 + flail * .5, 22 + 7 * wave, 14)
        pose.leg(-7 - flail * .5, 12 + 10 * (1 - wave), 14, far=True)
        pose.rotate("tail", -15 * speed * secondary)
        pose.secondary(u, 6 * secondary)
        pose.face = "dizzy" if key == "knocked" else "gasp"
