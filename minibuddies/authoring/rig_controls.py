"""User-defined scalar channels. Pose offsets are relative to the solved action.

The same data drives clip baking, scrubbing and live behavior. A parameter can
address many bones. Distinct channels can affect one bone without overwriting
its parent transform, authored keys, gait, or the pose of another player.
"""
from bisect import bisect_right
from math import cos, isfinite, sin, tau
import re

from minibuddies.authoring.rig_masks import validate_masks
from minibuddies.authoring.rig_mesh import mixed_points, validate_meshes, validate_points
from minibuddies.authoring.rig_physics import breeze, validate_physics
from minibuddies.plugins.scenes import integer


SOURCES = {
    "manual": "직접 조절", "blink": "눈 깜빡이기", "smile": "미소",
    "breath": "호흡", "wave": "반복 흔들기", "phase": "동작 진행률",
    "impact": "착지 충격", "speed": "이동 속도", "wind": "바람",
}
# A binding key uses local coordinates. Missing channels remain neutral.
CHANNELS = {
    "x": ("좌우", -1024, 1024, 0), "y": ("상하", -1024, 1024, 0),
    "angle": ("회전", -360, 360, 0), "scale": ("크기", 1, 400, 100),
    "stretch": ("늘이기", 1, 400, 100), "opacity": ("불투명도", 0, 100, 100),
}
CONTROL_ID = re.compile("[a-z0-9]{1,32}")
MAX_VALUE = 10000


def items(data, key):
    seq = data.get(key, [])
    if not isinstance(seq, list) or not all(isinstance(o, dict) for o in seq):
        raise ValueError(f"리깅 목록 형식을 확인하세요. {key}")
    return seq


def number(v, lo, hi, field):
    if type(v) not in (int, float) or not lo <= v <= hi or not isfinite(v):
        raise ValueError(f"{field} 값을 {lo}~{hi} 사이로 정해 주세요.")
    return v


def validate_controls(data, bones, clips, actions):
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("지원하지 않는 세부 리깅 형식이에요.")
    resolution = data.get("resolution", 256)
    if type(resolution) is not int or resolution not in (256, 512, 1024):
        raise ValueError("실시간 해상도는 256, 512, 1024 중에서 선택하세요.")
    if data.get("backend", "cpu") not in ("cpu", "opengl"):
        raise ValueError("렌더링 방식을 확인하세요.")
    validate_masks(items(data, "masks"), bones)
    validate_meshes(data.get("meshes", {}), bones)
    validate_physics(items(data, "physics"), bones)
    params = {}
    for p in items(data, "parameters"):
        name, key = p.get("name"), p.get("id")
        if (not isinstance(key, str) or not CONTROL_ID.fullmatch(key) or key in params
                or not isinstance(name, str) or not name.strip() or len(name) > 80):
            raise ValueError("파라미터 이름과 ID를 확인하세요.")
        lo = integer(p.get("min"), -MAX_VALUE, MAX_VALUE - 1, "최솟값")
        hi = integer(p.get("max"), lo + 1, MAX_VALUE, "최댓값")
        integer(p.get("default"), lo, hi, "기본값")
        if not isinstance(p.get("input"), str) or p["input"] not in SOURCES:
            raise ValueError("파라미터 입력을 확인하세요.")
        integer(p.get("period", 180), 2, 36000, "주기")
        integer(p.get("phase", 0), 0, 100, "시작 시점")
        params[key] = p
    pairs = set()
    for binding in items(data, "bindings"):
        channel = binding.get("parameter")
        bone = binding.get("bone")
        view = binding.get("view")
        if (not isinstance(channel, str) or channel not in params
                or not isinstance(bone, str) or bone not in bones
                or (view is not None and (not isinstance(view, str) or (view and view not in clips)))):
            raise ValueError("파라미터에 연결된 뼈와 구도를 확인하세요.")
        pair = channel, bone, view
        if pair in pairs:
            raise ValueError("같은 파라미터와 뼈, 구도를 두 번 연결했어요.")
        pairs.add(pair)
        p = params[channel]
        last = p["min"] - 1
        for key in items(binding, "keys"):
            last = integer(key.get("at"), last + 1, p["max"], "파라미터 키 위치")
            if "points" in key:
                validate_points(key["points"], data.get("meshes", {}).get(bone))
            for field, (label, lo, hi, default) in CHANNELS.items():
                number(key.get(field, default), lo, hi, label)
    targets = {"clip:" + k for k in clips} | {"action:" + k for k in actions}
    pairs.clear()
    for curve in items(data, "curves"):
        target, channel = curve.get("target"), curve.get("parameter")
        if (not isinstance(target, str) or target not in targets
                or not isinstance(channel, str) or channel not in params or (target, channel) in pairs):
            raise ValueError("동작에 연결된 파라미터 트랙을 확인하세요.")
        pairs.add((target, channel))
        p = params[channel]
        last = -1
        for key in items(curve, "keys"):
            last = integer(key.get("at"), last + 1, 100, "동작 진행률")
            integer(key.get("value"), p["min"], p["max"], "파라미터 값")


def sample_keys(keys, at):
    """Endpoints hold. Adjacent authored shapes use smooth interpolation."""
    i = bisect_right(keys, at, key=lambda k: k["at"])
    if not i or i == len(keys):
        k = keys[-1 if i else 0]
        return k, k, 0.
    a, b = keys[i - 1], keys[i]
    t = (at - a["at"]) / (b["at"] - a["at"])
    return a, b, t * t * (3 - 2 * t)


def interpolate_field(a, b, t, field, default):
    first = a.get(field, default)
    return first + (b.get(field, default) - first) * t


def _drive(p, inputs, tick, phase, action, face):
    source = p["input"]
    if source == "phase":
        return phase
    if source == "smile":
        return float(face in ("smile", "kiss") or action in ("happy", "lol", "cheer"))
    if source == "impact" and action != "land":
        return 0.
    if source == "wind":
        return breeze(tick, inputs)
    if source == "speed":
        travel = getattr(inputs, "travel", None)
        if travel is not None:
            return travel
        # The editor has no desktop displacement. Use the nominal action pace.
        return {"walk": .4, "run": 1., "train": .6, "wallclimb": .35, "crawl": .2,
                "fall": getattr(inputs, "speed", 0.)}.get(action, 0.)
    if source in ("wave", "breath", "blink"):
        period = p.get("period", 180)
        u = (tick / period + p.get("phase", 0) / 100) % 1
        if source == "wave":
            return sin(tau * u)
        if source == "breath":
            return .5 - .5 * cos(tau * u)
        # Close faster than reopening, with a short pause at full closure.
        at = (u - .75) * period
        return max(0., min(1., (at + 3) / 3, (6 - at) / 5))
    return getattr(inputs, source, 0.)


def values_for(data, tick, phase, *, clip="", action="", inputs=None, face="", overrides=()):
    params = {p["id"]: p for p in data.get("parameters", ())}
    values = {}
    for key, p in params.items():
        value = _drive(p, inputs, tick, phase, action, face)
        middle = p["default"]
        if p["input"] == "phase":
            values[key] = p["min"] + (p["max"] - p["min"]) * value
        else:
            span = p["max"] - middle if value >= 0 else middle - p["min"]
            values[key] = middle + max(-1., min(1., value)) * span
    for target in ("clip:" + clip, "action:" + action):
        for curve in data.get("curves", ()):
            if curve["target"] == target and curve.get("keys"):
                a, b, t = sample_keys(curve["keys"], 100 * phase)
                values[curve["parameter"]] = interpolate_field(a, b, t, "value", 0)
    for key, value in overrides:
        if key in params:
            p = params[key]
            values[key] = min(p["max"], max(p["min"], value))
    return values


def apply_controls(data, poses, values, view=""):
    for binding in data.get("bindings", ()):
        if not binding.get("keys") or binding.get("view", view) != view:
            continue
        bone = binding["bone"]
        if bone not in poses or binding["parameter"] not in values:
            continue
        pose = poses[bone]
        a, b, t = sample_keys(binding["keys"], values[binding["parameter"]])
        if "points" in a or "points" in b:
            pose["warp"] = mixed_points(a.get("points", ()), b.get("points", ()), t, pose.get("warp", ()))
        for field, (_, _, _, default) in CHANNELS.items():
            if field not in a and field not in b:
                continue
            value = interpolate_field(a, b, t, field, default)
            if field in ("scale", "stretch"):
                pose[field] = min(1600., max(.01, pose.get(field, 100) * value / 100))
            elif field == "opacity":
                pose[field] = pose.get(field, 1.) * value / 100
            else:
                pose[field] += value
    return poses


def references_bone(data, key):
    return (any(b["bone"] == key for b in data.get("bindings", ())) or uses_image(data, key)
            or any(key in (s["driver"], s["bone"]) for s in data.get("physics", ())))


def uses_image(data, key):
    return (key in data.get("meshes", {})
            or any(key in (m["bone"], m["source"]) for m in data.get("masks", ())))


def references_clip(data, key):
    return (any(b.get("view") == key for b in data.get("bindings", ()))
            or any(c["target"] == "clip:" + key for c in data.get("curves", ())))
