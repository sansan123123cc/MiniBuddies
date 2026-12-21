"""Shared, scale-aware contact points for the editor and desktop."""

from math import sqrt
from typing import NamedTuple


class Shoulder(NamedTuple):
    x: float
    y: float
    reach: float


def shoulder(sk, role, size=256, center=128, top=0):
    """All members of a hand chain face right. Resolve in the same coordinate space."""
    if sk and role in sk.controls:
        point = sk.origin[role]
        return Shoulder(center + (point.x() - 128) * size / 256,
                        top + point.y() * size / 256, sk.lengths[role] * size / 256)
    return Shoulder(center, top + .4 * size, .3 * size)


def separation(a, b, minimum):
    """Return the distance between character centers with some elbow room."""
    width = sqrt(max(0., (.88 * (a.reach + b.reach)) ** 2 - (b.y - a.y) ** 2))
    return max(minimum, width + a.x - b.x)


def clasp(a, b):
    """Divide the span by arm length and let the hands drop together a little."""
    total = a.reach + b.reach
    portion = a.reach / total
    dx, dy = b.x - a.x, b.y - a.y
    slack = sqrt(max(0., total ** 2 - dx ** 2 - dy ** 2))
    return (a.x + dx * portion, a.y + dy * portion + min(slack * .31, .32 * min(a.reach, b.reach)))


def preview_pair(sk):
    gap = separation(shoulder(sk, "far_arm", center=0), shoulder(sk, "arm", center=0), 256 * .24)
    x, y = clasp(shoulder(sk, "far_arm"), shoulder(sk, "arm", center=128 + gap))
    return gap, (x, y), (x - gap, y)
