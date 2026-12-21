"""Right-facing prop poses for the app's multi-stage shooting sequence."""

from math import cos, pi, sin, tau
from PyQt5.QtCore import QPointF

from minibuddies.behaviors.pose import ease


def shooting(p, key, t, cfg, inputs):
    wave = sin(t * tau) * cfg["strength"] / 100
    p.secondary(t, cfg["follow"] * .04)
    p.face = "focus"
    p.rotate("head", 2 * wave)
    x, y, angle = 48., 1., -2.
    if key == "shoot_ready":
        x, y, angle = 31, 22 + wave * 2, 29
    elif key == "shoot_aim":
        lift = ease(t)
        x, y, angle = 32 + 16 * lift, 22 - 21 * lift, 29 - 31 * lift
    elif key in ("shoot_fire", "burst"):
        burst = key == "burst"
        kick = max(0., cos(t * tau * (3 if burst else 1))) ** 4
        impulse = kick * cfg["recoil"] / 100 * (1.6 if burst else 1.)
        p.root(-2 * impulse, 3 + impulse * 2)
        p.stand(9, -9)
        p.lean(-3 * impulse, -impulse)
        x, y, angle = 48 - impulse * 10, 1 - impulse * 5, -2 - impulse * 11
    elif key == "shoot_reload":
        press = sin(pi * t) ** 2
        x, y, angle = 48 - 16 * press, 1 + 17 * press, -2 - 42 * press
        p.lean(3 * press, 7 * press)
    elif key == "shoot_cover":
        p.root(-9, 24)
        p.stand(11, -6)
        p.lean(9, 4)
        x, y, angle = 32, 13 + wave, -33
    elif key == "shoot_end":
        p.fingers("wave", far=True)
        salute = ease(t / .28) * (1 - ease((t - .78) / .22))
        p.arm(-15 - 22 * salute, -14 - 105 * salute + 11 * wave, far=True)
        p.arm(11 + 9 * salute, -18)
        p.face = "smile"
        return
    p.reach(x, y)
    p.aim(p.hand() + QPointF(19, -3 + angle * .18) * p.u, far=True)
    p.accessory("toy", angle)
