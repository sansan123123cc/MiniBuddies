"""Short physical responses and expressive gestures."""

from math import cos, pi, sin, tau
from PyQt5.QtCore import QPointF

from minibuddies.behaviors.pose import ease


def react(p, key, t, cfg, inputs):
    v = p.u
    strength = cfg["strength"] / 100
    wave = sin(tau * t) * strength
    half = .5 * (1 - cos(tau * t)) * strength
    reach = cfg["reach"] / 100
    p.secondary(t + .23, 6 * cfg["follow"] / 100)
    if key == "wave":
        p.fingers("wave", far=True)
        p.arm(8 + 3 * wave, -4)
        p.arm(-38 + wave * 6, -111 + 21 * wave * reach, far=True)
        p.face = "talk" if t < .53 else "smile"
    elif key in ("cheer", "ontop"):
        if key == "ontop":
            p.root(0, 4 + 3 * half)
            p.stand(5, -5)
        else:
            p.root(0, 3 * half)
            p.stand()
        p.arm(129 - half * 20 * reach, 9)
        p.arm(-120 + half * 22 * reach, -17, far=True)
        p.face = "smile"
    elif key == "dance":
        p.root(5 * wave, 4 * half)
        p.lean(7 * wave, 3 * wave)
        for role, side in (("leg", 1), ("far_leg", -1)):
            lift = max(0, side * wave) ** 2
            p.foot(role, p.sk.pelvis.x() + (9 + lift * 22) * v * side,
                   p.sk.floor - lift * 21 * v, -side * lift * 11)
        p.arm(60 + 44 * wave * reach, -9)
        p.arm(-66 + 42 * wave * reach, -16, far=True)
        p.face = "smile" if abs(wave) > .67 else ""
    elif key == "pat":
        p.root(0, 3 + half * 3)
        p.stand()
        p.lean(1, 4 + wave + 5 * inputs.focus)
        p.face = "blink"
        p.arm(6 + wave * 4, -6)
        p.arm(-9, -28, far=True)
        p.rotate("tail", -8 + 5 * sin(2 * tau * t))
    elif key in ("happy", "photo", "lol"):
        p.fingers("grip")
        p.fingers("wave" if key == "photo" else "grip", far=True)
        p.root(0, half * 4)
        p.stand()
        p.lean(6 * half if key == "lol" else 0, -3 + wave * 2)
        p.face = "smile" if key != "photo" else "talk"
        p.reach(25, 17 - 6 * wave)
        p.reach(30, (-16 if key == "photo" else 8) - 7 * wave, far=True)
        if key == "lol":
            p.aim(p.mouth() + QPointF(3, 10) * v)
    elif key in ("cry", "rub"):
        p.face = "sad" if key == "cry" else "blink"
        p.lean(5, 9 + 1.3 * wave)
        p.shift("arm", 0, -2 * wave * v)
        p.aim(p.mouth() + QPointF(-5, -6 + 5 * wave) * v)
        if key == "rub":
            p.aim(p.mouth() + QPointF(4, -6 - 5 * wave) * v, far=True)
    elif key == "pout":
        # Chin up, hands behind the hips; leave room for the front foot to tap.
        p.root(-3, 4)
        p.stand(10, 0)
        p.lean(-5, -8 + 1.5 * wave)
        p.arm(23, 12)
        p.arm(19, 11, far=True)
        p.face = "pout"
        p.rotate("tip", -7 + 9 * wave)
    elif key == "angry":
        stamp = sin(pi * ease(t / .53)) ** 2 * strength
        p.root(2, 4 + 4 * max(0, -wave))
        p.stand(5, 0)
        if "leg" in p.sk.feet:
            p.foot("leg", p.sk.feet["leg"].x() + 5 * v, p.sk.floor - 16 * v * stamp, -12 * stamp)
        p.lean(8 + 4 * wave, 3)
        p.fingers("grip")
        p.fingers("grip", far=True)
        p.reach(30, -9 + 10 * wave)
        p.reach(24, 22 - wave * 3, far=True)
        p.face = "focus" if "focus" in p.sk.art else "pout"
        p.rotate("tip", 11 * wave)
    elif key == "poke":
        flinch = ease(t / .16) * (1 - ease((t - .25) / .75)) * strength
        away = (1 + .55 * inputs.focus) * flinch
        p.root(-2 * away, 7 * flinch)
        p.stand()
        p.lean(-6 * away, 7 * flinch)
        p.arm(8 - 33 * flinch, -8 - 84 * flinch)
        p.arm(-12 - 39 * flinch, -32 * flinch, far=True)
        p.face = "blink" if t < .38 else "gasp" if t < .7 else ""
    elif key in ("surprise", "hit", "bump", "catch"):
        impulse = ease(t / .19) * (1 - ease((t - .44) / .56)) * strength
        power = impulse * cfg["recoil"] / 100
        if key == "catch":
            p.lean(-4, -11 + 9 * impulse)
            p.reach(48 * reach, -12 + impulse * 35)
            p.reach(40 * reach, -12 + impulse * 35, far=True)
            p.face = "gasp" if t < .48 else "smile"
        else:
            p.root(-4 * power, 5 * power)
            p.stand()
            p.lean(-10 * power, -6 * power)
            p.arm(8 + 54 * power, -15 * power)
            p.arm(-9 - 83 * power, -32 * power, far=True)
            p.face = "gasp" if t < .7 else ""
            if key == "hit":
                p.face = "blink" if t < .65 else "gasp"
                p.arm(8 + 76 * power, -56 * power)
                p.leg(-23 * power, 34 * power, 18 * power)
            elif key == "bump":
                lift = ease((t - .14) / .48)
                p.to_face(p.mouth() + QPointF(-3, -14 + 4 * wave) * v, lift, 13 * power)
                if t > .28:
                    p.face = "sad"
    elif key == "kiss":
        release = ease((t - .32) / .46)
        p.lean(6 * strength, -3)
        p.reach(35 + release * 21, -17 + release * 19)
        p.face = "kiss" if t < .8 else "smile"
    elif key == "dizzy":
        p.root(wave * 6, 4)
        p.stand()
        p.lean(8 * wave, 6 * wave)
        p.arm(45 + 20 * wave, 0)
        p.arm(-45 + 20 * wave, 0, far=True)
        p.face = "dizzy"
    elif key == "trip":
        down = ease(t / .65)
        p.root(-24 * down, 55 * down ** 2.1)
        p.rotate("root", 82 * down)
        p.leg(64 * down, 34 * down, 82 * down)
        p.leg(42 * down, (48 + 24 * strength) * down, 102 * down, far=True)
        p.arm(-38 * down, -12)
        p.arm(-46 * down, -20, far=True)
        p.align = True
        p.face = "gasp" if t < .5 else "blink"
    elif key == "chat":
        p.reach(43, 12 + 10 * wave, far=True)
        p.lean(2 * wave, 3 * wave)
        p.face = "talk" if t % .5 < .28 else ""
