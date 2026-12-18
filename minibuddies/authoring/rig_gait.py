"""Distance-locked two-foot gait, computed from rig geometry at any timeline tick."""

from dataclasses import dataclass
from math import cos, hypot, pi, radians, sin, sqrt, tau

from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QTransform

from minibuddies.plugins.scenes import integer


# Min, max, default. Distances use the 256 px authoring cell.
FIELDS = {
    "support": (50, 68, 58), "width": (0, 40, 15), "knee": (0, 45, 10),
    "drop": (0, 16, 2), "sway": (0, 16, 2), "roll": (0, 35, 16),
    "length": (0, 100, 0), "swing": (0, 50, 12),
}


def defaults():
    return {key: field[2] for key, field in FIELDS.items()}


def validate_gait(clip, bones):
    if "gait" not in clip:
        return
    gait = clip["gait"]
    if not isinstance(gait, dict):
        raise ValueError("자동 보행 설정을 확인하세요.")
    for key, (lo, hi, _) in FIELDS.items():
        integer(gait.get(key), lo, hi, key)
    walks = [c for c in clip.get("motion", ()) if c["kind"] == "walk"]
    if len(walks) != 2 or walks[0]["stride"] != walks[1]["stride"]:
        raise ValueError("자동 보행에는 한 주기 이동 거리가 같은 두 다리의 발 접지가 필요해요.")
    arms = gait.get("arms", {})
    if not isinstance(arms, dict) or not arms.keys() <= {c["bone"] for c in walks}:
        raise ValueError("각 다리에 연결할 팔을 확인하세요.")
    locked = {c[k] for c in clip["motion"] if c["kind"] in ("walk", "ik") for k in ("bone", "joint")}
    locked.update(c["shoe"] for c in walks if c.get("shoe"))
    if (any(not isinstance(a, str) or a not in bones or a in locked for a in arms.values())
            or len(set(arms.values())) != len(arms)):
        raise ValueError("양쪽 팔은 손발 목표로 고정하지 않은 서로 다른 뼈를 고르세요.")
    # Moving an ancestor as an arm would also rotate the pelvis before IK.
    for leg in walks:
        parent = bones[leg["bone"]].get("parent")
        while parent:
            if parent in arms.values() or parent in locked:
                raise ValueError("다리의 상위 뼈는 팔이나 다른 손발 목표로 쓸 수 없어요.")
            parent = bones[parent].get("parent")


def limb_lengths(base, joint, tx, ty):
    """Keep the two rest lengths even if the artist stretched individual parts."""
    stretch = base.get("stretch", 100) / 100
    scale = base["scale"] / 100
    first = hypot(joint["x"], joint["y"] * stretch) * scale
    lower_scale = scale * joint["scale"] / 100
    lower_stretch = stretch * joint.get("stretch", 100) / 100
    return first, hypot(tx, ty * lower_stretch) * lower_scale, lower_scale * lower_stretch


def limb_tip(bones, control):
    """Return the IK endpoint in joint space and its height above the floor."""
    if control["kind"] == "walk":
        sole = control.get("sole", 0)
        if control.get("shoe"):
            shoe = bones[control["shoe"]]
            return shoe["x"], shoe["y"], sole
        bend = bones[control["bone"]].get("bend")
        if sole and bend and bend["joint"] == control["joint"]:
            return control["tip_x"], control["tip_y"] - sole, sole
    return control["tip_x"], control["tip_y"], 0


@dataclass(frozen=True)
class Foot:
    ankle: QPointF
    pitch: float
    contact: str
    pivot: QPointF


def _ease(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def foot_path(x, y, stride, lift, p, height, gait):
    """Pivot at a stationary heel/toe during support. Swing returns the foot one stride."""
    stance = gait["support"] / 100
    travel = x + stride * (stance / 2 - p)
    half = (gait["length"] or height * 0.9) / 2
    roll = radians(gait["roll"]) if height else 0
    land, push = -0.55 * roll, roll
    if p <= stance:
        strike = _ease(1 - p / 0.12)
        release = _ease((p - stance + 0.17) / 0.17)
        angle = land * strike + push * release
        pivot = -half if angle < 0 else half if angle > 0 else 0
        contact = "heel" if angle < 0 else "toe" if angle > 0 else "flat"
        planted = QPointF(travel + pivot, y)
        # Rotate the ankle around the support point, not the center of the shoe.
        center = planted - QPointF(pivot * cos(angle), pivot * sin(angle))
    else:
        swing = (p - stance) / (1 - stance)
        travel += stride * _ease(swing)
        mix = _ease((swing - 0.08) / 0.8)
        angle = push + (land - push) * mix
        dx = half * ((1 - cos(push)) * (1 - mix) - (1 - cos(land)) * mix)
        dy = half * (sin(push) * (1 - mix) - sin(land) * mix)
        center = QPointF(travel + dx, y - dy - lift * sin(pi * swing) ** 2)
        contact, planted = "swing", center
    return Foot(center + QPointF(height * sin(angle), -height * cos(angle)), angle, contact, planted)


def _height_bounds(parent, hip, foot, first, second, knee):
    """World-space drop needed to reach an ankle, even under a rotated parent."""
    inverse, valid = parent.inverted()
    if not valid:
        return 0, 0
    d = inverse.map(foot.ankle) - hip
    vertical = inverse.map(QPointF(0, 1)) - inverse.map(QPointF())
    size = max(1e-9, hypot(vertical.x(), vertical.y()))
    unit = vertical / size
    along = QPointF.dotProduct(d, unit)
    across = d.x() * unit.y() - d.y() * unit.x()

    def drop(radius_squared):
        return (along - sqrt(max(0, radius_squared - across ** 2))) / size

    straight = drop((first + second) ** 2)
    relaxed = drop(first ** 2 + second ** 2 + 2 * first * second * cos(radians(knee)))
    return straight, relaxed


def spacing(a, b, gait):
    return min(abs(a["x"] - b["x"]), a["stride"] * gait["width"] / 100)


def gait_targets(renderer, poses, controls, phase, gait):
    """Shift the weight to the support leg before solving legs and hand targets."""
    legs = [c for c in controls if c["kind"] == "walk"]
    a, b = legs
    stride = a["stride"]
    center = (a["x"] + b["x"]) / 2
    sign = 1 if a["x"] >= b["x"] else -1
    gap = spacing(a, b, gait)
    cycle = (phase + a["phase"] / 100) % 1
    overlap = gait["support"] / 100 - 0.5
    side = sin(tau * (cycle - overlap / 2))
    dx = gait["sway"] * sign * side
    matrices = renderer.world_transforms(poses)
    targets, heights = {}, []
    for i, c in enumerate(legs):
        p = (cycle + i * 0.5) % 1
        base = renderer.bones[c["bone"]]
        joint = renderer.bones[c["joint"]]
        hip = poses[c["bone"]]
        parent = matrices.get(base.get("parent"), QTransform())
        tx, ty, sole = limb_tip(renderer.bones, c)
        first, second, unit = limb_lengths(base, joint, tx, ty)
        height = sole * unit * hypot(parent.m11(), parent.m12())
        x = center + sign * (0.5 - i) * gap
        foot = foot_path(x, c["y"], stride, c["lift"], p, height, gait)
        targets[c["bone"]] = foot
        shifted = parent * QTransform.fromTranslate(dx, 0)
        heights.append(_height_bounds(shifted, QPointF(hip["x"], hip["y"]), foot,
                                      first, second, gait["knee"]))
        arm = gait.get("arms", {}).get(c["bone"])
        if arm:
            poses[arm]["angle"] += gait["swing"] * cos(tau * (p - 0.04))

    # In double support the leg carrying the weight changes continuously.
    window = max(overlap, 0.06)
    shift = (cycle + (window - overlap) / 2) % 1
    transfer = _ease((shift % 0.5) / window)
    load = transfer if shift < 0.5 else 1 - transfer
    desired = heights[0][1] * load + heights[1][1] * (1 - load)
    dy = max(heights[0][0], heights[1][0], desired + gait["drop"] * (1 - side ** 2))
    # Badly placed controls should not throw the entire model off the canvas.
    dy = max(-32, min(32, dy))
    # Move only the roots carrying the legs. Independent targets and props
    # must stay where the artist placed them.
    roots = set()
    for leg in legs:
        key = leg["bone"]
        while renderer.bones[key].get("parent"):
            key = renderer.bones[key]["parent"]
        roots.add(key)
    for key in roots:
        poses[key]["x"] += dx
        poses[key]["y"] += dy
    return targets
