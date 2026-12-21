"""Rest and prop-driven poses. Targets are computed relative to the measured neck and mouth."""

from math import cos, pi, radians, sin, tau
from PyQt5.QtCore import QPointF

from minibuddies.behaviors.pose import ease, mix


def normal(p, key, t, cfg, inputs):
    strength = cfg["strength"] / 100
    breath = (1 - cos(tau * t)) * .5 * strength
    p.shift("body", 0, -1.6 * p.u * breath)
    p.rotate("head", -.8 * breath)
    p.rotate("arm", 2 * breath)
    p.rotate("far_arm", -2 * breath)
    p.secondary(t, 4.4 * cfg["follow"] / 100)
    if key == "persona":
        p.arm(-16 - 10 * breath, -45 - 13 * breath)
        p.face = "talk" if (t * 4) % 1 < .5 else ""
    if .57 < t < .62:
        p.face = "blink"


def seat(p, angle=0):
    p.root(-14, 79)
    p.lean(angle, angle * .6)
    p.leg(-145, 76, -43)
    p.leg(-128, 53, -50, far=True)
    p.align = True


def lying(p, key, t, cfg):
    wave = sin(tau * t) * cfg["strength"] / 100
    p.root(15, 61)
    p.rotate("root", -94 - .6 * wave)
    p.rotate("head", 12)
    p.absolute("tail", -44 + 1.8 * wave * cfg["follow"] / 100)
    p.rotate("tip", 10 + wave * cfg["follow"] / 100)
    p.absolute("bag", -151)
    p.align = True
    p.face = "blink"
    if key == "wiggle":
        p.leg(-136 - wave * 18, 46, -51)
        p.leg(-140 + wave * 18, 42, -55, far=True)
        p.arm(-80 - wave * 12, -39)
        p.arm(-90 + wave * 7, -14, far=True)
        p.face = "smile"
    elif key == "sleep":
        p.leg(-139, 100, -52)
        p.leg(-145, 86, -52, far=True)
        p.arm(-61 + wave * 2, -69)
        p.arm(-78, -10, far=True)
    else:
        p.arm(-72, -18)
        p.arm(-99, -7, far=True)
        p.leg(-91, 20, -72)
        p.leg(-111, 37, -64, far=True)
        p.face = "dizzy" if t < .18 else "blink"


def rest(p, key, t, cfg, inputs):
    wave = sin(tau * t) * cfg["strength"] / 100
    if key in ("wiggle", "sleep", "faint"):
        lying(p, key, t, cfg)
        return
    p.secondary(t, 3 * cfg["follow"] / 100)
    if key == "nap":
        seat(p, 9)
        p.face = "blink"
        p.rotate("head", 6 + wave)
        p.leg(-160, 95, -16)
        p.leg(-148, 81, -17, far=True)
        p.reach(22, 26 + wave)
        p.reach(24, 23 + wave, far=True)
        p.face = "blink"
    elif key == "sit_edge":
        p.root(-9, 12)
        p.lean(-3, 1)
        p.leg(-73, 68 + wave * 16, 14 + wave * 8)
        p.leg(-68, 66 - wave * 14, 12 - wave * 8, far=True)
        p.arm(14, -6)
        p.arm(-18, -6, far=True)
    elif key == "yawn":
        stretch = sin(pi * t) ** 2
        lift = ease(t / .38) * (1 - ease((t - .62) / .38))
        p.lean(-6 * stretch, -6 * stretch)
        p.to_face(p.mouth() + QPointF(-2, 6) * p.u, lift)
        p.arm(-14 - 32 * stretch * cfg["strength"] / 100, -8, far=True)
        p.face = "yawn" if .31 < t < .7 else "blink" if .2 < t < .79 else ""
    elif key == "peek":
        p.lean(10 + wave * 4, -1)
        p.arm(29 + 4 * wave, -10)
        p.arm(25, -12, far=True)
        p.face = "blink" if .65 < t < .73 else ""


def with_prop(p, key, t, cfg, inputs):
    wave = sin(t * tau) * cfg["strength"] / 100
    p.secondary(t + .14, 5 * cfg["follow"] / 100)
    v = p.u
    if key == "read":
        seat(p, 6)
        # Let the eyes travel down the page, then lift back to the next line.
        scan = ease(t / .73) - ease((t - .78) / .22)
        p.rotate("head", 13 + 5 * scan)
        p.leg(-145, 79, -44)
        p.leg(-125, 51, -51, far=True)
        p.reach(38 + wave, 25 + 1.4 * wave)
        p.accessory("book", -6 + wave * 2)
        p.fingers("grip", far=True)
        p.aim(p.prop_point(.89, .73, QPointF(20, -4) * v), far=True)
        p.face = "blink" if .77 < t < .82 else "down"
        return
    if key in ("umbrella", "balloon"):
        p.root(-8, 4)
        p.leg(-5 + wave * 8, 34, 24)
        p.leg(-23 + wave * 7, 31, 10, far=True)
        p.lean(-3 + wave * 2, -3)
        p.arm(22 + wave * 9, -8)
        if key == "umbrella":
            p.reach(41 - 2 * wave, -42 - 2 * wave, far=True)
            p.accessory(key, -17 + wave * 2, "far_arm", 1.2)
        else:
            p.reach(36 - 2 * wave, -46 - 2 * wave, far=True)
            p.accessory(key, 5 + wave * 5, "far_arm", 1.17)
        return
    if key == "dig":
        down = (1 - cos(tau * t)) * .5
        p.root(-10, 14 + 10 * down)
        p.lean(12 * down * cfg["strength"] / 100, 7)
        p.stand(4, -15)
        p.reach(42, 10 + 42 * down)
        angle = -31 + 15 * down
        p.accessory("spade", angle)
        p.fingers("grip", far=True)
        grip = QPointF(-sin(radians(angle)), cos(radians(angle)))
        p.aim(p.hand() + grip * (16 * v), far=True)
        return
    if key == "sing":
        p.lean(2 * wave, -5 + 2 * wave)
        p.aim(p.mouth() + QPointF(9, 18) * v)
        p.arm(-45 - wave * 22, -20, far=True)
        p.face = "talk" if t < .38 or .68 <= t < .92 else "smile"
        p.accessory("mic", -16)
        return
    # Settle into the bite before withdrawing. The sip is intentionally slower.
    lift = ease(t / .32) * (1 - ease((t - .62) / .34))
    p.lean(2 * lift, (4 if key == "eat" else -4) * lift * cfg["strength"] / 100)
    mouth = p.mouth()
    if key == "eat":
        goal = mouth + QPointF(7, 10) * v
        p.face = "blink" if .4 < t < .58 else "talk" if .29 < t < .38 else ""
        p.accessory("snack", -9 * lift)
    else:
        goal = mouth + QPointF(11, 19) * v
        p.face = "blink" if .41 < t < .62 else ""
        p.accessory("drink", -6 * lift)
    p.aim(mix(p.point("arm") + QPointF(31, 24) * v, goal, lift))
    support = p.hand() + QPointF(10, -2) * v
    # Determine the grip once from the bind pose. Switching mid-sip can
    # snap the supporting arm from the cup to a rest position.
    span = p.sk.origin.get("far_arm", p.sk.pelvis) - p.sk.origin.get("arm", p.sk.pelvis)
    if abs(span.x()) > 22 * v:
        p.arm(-10 + 3 * wave, -6, far=True)
    else:
        p.aim(support, far=True)
