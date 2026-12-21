"""Route changes of support through poses that can carry the pet's weight."""

from minibuddies.behaviors.pose import Pose, between


def _squat(sk, forward):
    p = Pose(sk)
    p.root(-12, 45)
    p.lean(26 if forward else 14, 12 if forward else 4)
    p.stand(-2, -9)
    for side in (0, 1):
        p.reach(24 if forward else 36, 39 if forward else 11, far=side)
    p.rotate("tail", -9)
    p.align = True
    return p


def _seated(sk):
    p = Pose(sk)
    p.root(-15, 78)
    p.lean(-12, -4)
    p.leg(-147, 81, -21)
    p.leg(-148, 85, -22, far=True)
    p.arm(17, -7)
    p.arm(15, -3, far=True)
    p.align = True
    return p


def interpolate(a, b, weight):
    """A descent and its reverse follow the same set of joints in reverse order."""
    if weight <= 0 or weight >= 1 or a.support == b.support:
        return between(a, b, weight)
    if b.support == "upright":
        a, b, weight = b, a, 1 - weight
    if a.support != "upright" or b.support == "air":
        return between(a, b, weight)
    # Reaching all the way down by interpolating angles alone would put the
    # knees under the floor, or rotate a folded leg up through the torso.
    low = _squat(a.sk, b.support in ("crawl", "folded", "prone"))
    pivot = .34 if b.support == "lying" else .52
    if weight < pivot:
        return between(a, low, weight / pivot)
    if b.support == "lying":
        seat = _seated(a.sk)
        if weight < .64:
            return between(low, seat, (weight - pivot) / (.64 - pivot))
        low, pivot = seat, .64
    return between(low, b, (weight - pivot) / (1 - pivot))
