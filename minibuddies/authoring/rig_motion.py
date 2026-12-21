"""Two-link goals in canvas space. Keys describe the input, never the solved pose."""

from copy import deepcopy
from math import acos, atan2, cos, degrees, hypot, pi, sin, tau

from PyQt5.QtCore import QPointF

from minibuddies.authoring.rig_gait import gait_targets, limb_lengths, limb_tip, validate_gait
from minibuddies.authoring.rig_pixel import PALETTES
from minibuddies.plugins.scenes import integer


def solve_limb(renderer, poses, control, point, foot=None):
    """Solve in the hip/shoulder parent's space, preserving both segment lengths."""
    upper, joint = control["bone"], control["joint"]
    base, elbow = renderer.bones[upper], renderer.bones[joint]
    a, b = poses[upper], poses[joint]
    parent = base.get("parent")
    vx, vy = elbow["x"], elbow["y"]
    if not (vx or vy):
        return
    tx, ty, sole = limb_tip(renderer.bones, control)
    shoe = control.get("shoe") if control["kind"] == "walk" else None
    if sole and not shoe:
        b["ankle"] = (tx, ty)
        if foot:
            b["foot_pitch"] = foot.pitch
    first, second, unit = limb_lengths(base, elbow, tx, ty)
    matrix = renderer.world_transforms(poses)[parent] if parent else None
    if sole and not foot:
        parent_scale = hypot(matrix.m11(), matrix.m12()) if matrix else 1
        point = point - QPointF(0, parent_scale * unit * sole)
    if parent:
        inverse, valid = matrix.inverted()
        if not valid:
            return
        point = inverse.map(point)
    dx, dy = point.x() - a["x"], point.y() - a["y"]
    if first * second == 0:
        return
    # Project unreachable targets onto the annulus. At the origin use the rest direction.
    reach = max(abs(first - second), min(first + second, hypot(dx, dy)))
    if foot:
        b["contact"] = (foot.contact, foot.pivot.x(), foot.pivot.y(), abs(reach - hypot(dx, dy)) > 0.01)
    cosine = (reach ** 2 - first ** 2 - second ** 2) / (2 * first * second)
    bend = acos(min(1, max(-1, cosine))) * control["bend"]
    direction = atan2(dy, dx) if dx or dy else atan2(vy, vx)
    offset = atan2(second * sin(bend), first + second * cos(bend))
    scale = first / hypot(vx, vy)
    a.update(angle=degrees(direction - offset - atan2(vy, vx)), scale=scale * 100, stretch=100)
    b.update(x=vx, y=vy, angle=degrees(bend + atan2(vy, vx) - atan2(ty, tx)),
             scale=100 * second / (scale * hypot(tx, ty)), stretch=100)
    if shoe:
        # Rotate a separate shoe at its ankle without bending the calf PNG.
        pitch = foot.pitch if foot else 0
        inverse, valid = renderer.world_transforms(poses)[joint].inverted()
        if valid:
            axis = inverse.map(QPointF(cos(pitch), sin(pitch))) - inverse.map(QPointF())
            poses[shoe].update(x=tx, y=ty, angle=degrees(atan2(axis.y(), axis.x())))


def foot_goal(control, phase):
    """Stance covers half a cycle, matching the pet's horizontal travel exactly."""
    p = (phase + control["phase"] / 100) % 1
    x, y, stride = control["x"], control["y"], control["stride"]
    if p <= 0.5:
        return QPointF(x + stride * (0.25 - p), y)
    t = 2 * p - 1
    # Zero vertical velocity at toe-off and contact. Match horizontal stance velocity.
    step = t * t * (3 - 2 * t) - 0.5 * t - 0.25
    return QPointF(x + stride * step, y - control["lift"] * sin(pi * t) ** 2)


def apply_goals(renderer, poses, controls, phase, gait=None):
    feet = gait_targets(renderer, poses, controls, phase, gait) if gait else {}
    for c in controls:
        foot = None
        if c["kind"] == "walk":
            foot = feet.get(c["bone"])
            point = foot.ankle if foot else foot_goal(c, phase)
        elif c["kind"] == "ik":
            if c.get("target"):
                point = renderer.world_transforms(poses)[c["target"]].map(QPointF())
            else:
                point = QPointF(c["x"], c["y"])
        else:
            continue
        solve_limb(renderer, poses, c, point, foot)


def combined_pose(renderer, clip, tick):
    """Overlay raw tracks only. A linked clip never evaluates its own procedural stack."""
    poses = renderer.key_poses(clip, tick)
    phase = tick / clip["ticks"]
    for c in clip["motion"]:
        key = c["bone"]
        if c["kind"] == "wave":
            wave = sin(tau * (phase * c["cycles"] + c["phase"] / 100))
            for field in ("angle", "x", "y"):
                poses[key][field] += wave * c[field]
        elif c["kind"] == "layer":
            source = renderer.clips[c["source"]]
            at = ((phase * c["cycles"] + c["phase"] / 100) % 1) * (source["ticks"] - 1)
            if c["cycles"] == 1 and not c["phase"] and not clip.get("loop_motion"):
                at = tick * (source["ticks"] - 1) / max(1, clip["ticks"] - 1)
            weight = c["weight"] / 100
            for name in subtree(renderer.bones, key, c.get("children")):
                if not source["tracks"].get(name):
                    continue
                other = renderer.key_pose(source, name, at)
                for field in ("angle", "x", "y", "stretch", "scale"):
                    current = poses[name][field]
                    poses[name][field] = current + weight * (other[field] - current)
                if weight >= 0.5:
                    for field in ("part", "layer"):
                        poses[name][field] = other[field]
    apply_goals(renderer, poses, clip["motion"], phase, clip.get("gait"))
    return poses


def subtree(bones, root, children):
    yield root
    if not children:
        return
    branches = {}
    for key, bone in bones.items():
        branches.setdefault(bone.get("parent"), []).append(key)
    stack = list(reversed(branches.get(root, ())))
    while stack:
        key = stack.pop()
        yield key
        stack.extend(reversed(branches.get(key, ())))


def apply_motion(renderer, clip, tick):
    poses = combined_pose(renderer, clip, tick)
    springs = [c for c in clip["motion"] if c["kind"] == "spring"]
    if not springs:
        return poses

    # Integrate a damped oscillator over a bounded history. Seeking backwards and
    # exporting sparse samples must give the same pose as playing every tick.
    # Adjacent frames share almost all of this history. Keep a bounded window
    # and invalidate it on edits, including changes in referenced motion layers.
    inputs = (renderer.bones, clip, [renderer.clips[c["source"]]
                                    for c in clip["motion"] if c["kind"] == "layer"])
    if renderer.motion_history is None or renderer.motion_history[0] != inputs:
        renderer.motion_history = (deepcopy(inputs), {})
    cache = renderer.motion_history[1]
    history = []
    for t in range(tick - 32, tick + 1):
        at = t % clip["ticks"] if clip.get("loop_motion") else max(0, t)
        if at not in cache:
            frame = poses if at == tick else combined_pose(renderer, clip, at)
            matrices = renderer.world_transforms(frame)
            cache[at] = {c["driver"]: matrices[c["driver"]] for c in springs}
            if len(cache) > 96:
                del cache[next(iter(cache))]
        history.append(cache[at])
    for c in springs:
        driver = c["driver"]
        value = speed = 0.0
        strength = c["strength"] / 100
        for previous, current in zip(history, history[1:]):
            a, b = previous[driver], current[driver]
            turn = degrees(atan2(b.m12(), b.m11()) - atan2(a.m12(), a.m11()))
            turn = (turn + 180) % 360 - 180
            impulse = (b.dx() - a.dx()) * 1.4 - turn
            speed = (speed - value * 0.085 + strength * impulse) * (1 - c["damping"] / 100)
            value += speed
        poses[c["bone"]]["angle"] += max(-c["limit"], min(c["limit"], value))
    return poses


# Limits and defaults are shared with the motion inspector.
TIP = {"tip_x": (-1024, 1024, 0), "tip_y": (-1024, 1024, 32)}
GOAL = {"x": (-1024, 1024, 128), "y": (-1024, 1024, 200)}
PHASE = {"phase": (0, 99, 0)}
CYCLE = {**PHASE, "cycles": (1, 16, 1)}
FIELDS = {
    "ink": {"width": (1, 32, 3)},
    "ik": {**TIP, **GOAL},
    "walk": {**TIP, **GOAL, "stride": (2, 256, 48), "lift": (0, 120, 8), "sole": (0, 1024, 0), **PHASE},
    "wave": {"angle": (-180, 180, 5), "x": (-256, 256, 0), "y": (-256, 256, 0), **CYCLE},
    "layer": {"weight": (0, 100, 100), **CYCLE},
    "spring": {"strength": (-300, 300, 45), "damping": (10, 95, 32), "limit": (1, 90, 14)},
}


def validate_motion(clip, bones, clips):
    pixel = clip.get("pixel", 0)
    if type(pixel) is not int or pixel not in (0, 32, 64, 128) or (pixel and clip.get("drawings")):
        raise ValueError("픽셀 출력은 원화가 없는 동작에서 32, 64, 128 중 선택하세요.")
    controls = clip.get("motion", [])
    if not isinstance(controls, list) or len(controls) > 24:
        raise ValueError("동작마다 움직임 설정은 최대 24개예요.")
    if "walk_speed" in clip:
        integer(clip["walk_speed"], 10, 200, "걷기 속도")
    for flag in ("loop_motion", "walk_cycle"):
        if type(clip.get(flag, False)) is not bool:
            raise ValueError("반복과 걷기 설정을 확인하세요.")
    locked = set()
    strides = set()
    for c in controls:
        kind = c.get("kind") if isinstance(c, dict) else None
        if not isinstance(kind, str) or kind not in FIELDS:
            raise ValueError("지원하지 않는 움직임이에요.")
        key = c.get("bone")
        if not isinstance(key, str) or key not in bones:
            raise ValueError("움직일 뼈를 선택하세요.")
        for field, (lo, hi, _) in FIELDS[kind].items():
            integer(c.get(field, 0) if field == "sole" else c.get(field), lo, hi, field)
        if kind in ("ik", "walk"):
            joint = c.get("joint")
            if not isinstance(joint, str) or joint not in bones or bones[joint].get("parent") != key:
                raise ValueError("팔꿈치나 무릎은 시작 뼈에 바로 연결된 하위 뼈를 고르세요.")
            if not (bones[joint]["x"] or bones[joint]["y"]) or not (c["tip_x"] or c["tip_y"]):
                raise ValueError("관절과 끝점 사이에 길이가 필요해요.")
            if type(c.get("bend")) is not int or c["bend"] not in (-1, 1):
                raise ValueError("관절의 굽힘 방향을 선택하세요.")
            if locked.intersection((key, joint)):
                raise ValueError("한 관절에 목표를 두 번 지정할 수 없어요.")
            locked.update((key, joint))
            if kind == "walk":
                strides.add(c["stride"])
                shoe = c.get("shoe")
                if shoe is not None:
                    if (not isinstance(shoe, str) or shoe not in bones or shoe in locked
                            or bones[shoe].get("parent") != joint or not (bones[shoe]["x"] or bones[shoe]["y"])):
                        raise ValueError("발목은 무릎 바로 아래의 뼈를 고르고 위치를 무릎과 다르게 맞춰 주세요.")
                    locked.add(shoe)
                elif c.get("sole") and (c["sole"] >= c["tip_y"] or (bones[key].get("bend") or {}).get("joint") != joint):
                    raise ValueError("발목 고정에는 무릎 휘기 설정과 끝점 Y보다 작은 발목 높이가 필요해요.")
            elif c.get("target") is not None:
                target = c["target"]
                if not isinstance(target, str) or target not in bones or target in subtree(bones, key, True):
                    raise ValueError("목표 뼈는 움직일 관절 밖에 두세요.")
        elif kind == "layer":
            source = c.get("source")
            if not isinstance(source, str) or source not in clips or source == clip["id"]:
                raise ValueError("겹쳐 쓸 다른 리깅 동작을 선택하세요.")
            if type(c.get("children", False)) is not bool:
                raise ValueError("하위 뼈 포함 설정을 확인하세요.")
        elif kind == "spring":
            driver = c.get("driver")
            if not isinstance(driver, str) or driver not in bones or driver == key:
                raise ValueError("관성을 전달할 다른 뼈를 선택하세요.")
        elif kind == "ink":
            if not pixel or not isinstance(c.get("joint"), str) or c["joint"] not in bones:
                raise ValueError("픽셀 출력을 켜고 선의 끝 뼈를 선택하세요.")
            integer(c.get("palette"), 0, len(PALETTES) - 1, "색상")
    for c in controls:
        if c["kind"] == "spring" and locked.intersection(subtree(bones, c["bone"], True)):
            raise ValueError("발이나 손을 고정할 때는 고정 관절을 움직이지 않는 뼈에 관성을 추가하세요.")
    validate_gait(clip, bones)
    if clip.get("walk_cycle") and (len(strides) != 1 or not clip.get("enabled") or clip["samples"] < 2
                                  or clip["ticks"] < 2 or clip.get("drawings")):
        raise ValueError("기본 걷기는 같은 보폭의 발 접지를 넣고 원화 없이 놀이 메뉴와 두 장 이상을 설정하세요.")
