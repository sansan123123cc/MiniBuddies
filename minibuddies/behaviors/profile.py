"""Authoring data for live behavior bindings. No instructions in a pack are executed."""

import re

from minibuddies.behaviors.catalog import ACTIONS, CLOCKS, EXPRESSIONS, HANDS, LIMBS, PROPS, ROLES, definition
from minibuddies.plugins.scenes import MAX_TIMELINE_TICKS, integer


PROFILE = "behaviors"
# Values are in the editor's coordinate system. A profile is optional, even for
# packs which already have walk_cycle and baked clips.
FIELDS = {
    "ticks": ("한 주기 길이", 1, MAX_TIMELINE_TICKS, " 틱"),
    "blend": ("이어지는 시간", 0, 30, " 틱"),
    "stride": ("한 주기 이동 거리", 2, 640, " px"),
    "strength": ("움직임 크기", 0, 150, "%"),
    "follow": ("꼬리·옷자락 흔들림", 0, 180, "%"),
    "swing": ("팔 흔들기", 0, 65, "°"),
    "lift": ("발 들기", 0, 60, " px"),
    "support": ("한 발의 접지 시간", 20, 68, "%"),
    "roll": ("발끝으로 밀기", 0, 35, "°"),
    "lean": ("몸 기울기", -25, 35, "°"),
    "drop": ("무릎 낮추기", 0, 40, " px"),
    "recoil": ("반동", 0, 180, "%"),
    "reach": ("손 뻗기", 25, 125, "%"),
    "rise": ("몸 띄우기", 0, 24, " px"),
}
PAIR = ("arm", "far_arm", "leg", "far_leg")
WALK = ("walk", "run", "train")
GRIP = ("hang", "climb", "rope", "rope_pause", "wallclimb", "wallslide", "hands", "prop", "push")
AIR = ("jump", "land", "crouch", "fall", "thrown", "drag", "knocked")


def settings(key, height=220):
    spec = definition(key)
    factor = min(1.1, max(0.2, height / 220))
    running = key == "run"
    duration = {"nap": 16, "read": 16, "sleep": 24, "wiggle": 22, "faint": 14, "crawl": 12, "roll": 10,
                "hit": 2, "poke": 3, "shoot_fire": 2}.get(key, 3 if key in AIR else 7)
    return dict(ticks=spec.ticks, blend=duration, strength=100, follow=100,
                stride=max(6, round((spec.stride or 94) * factor)), swing=42 if running else 24,
                lift=round((39 if running else 7) * factor), support=38 if running else 60,
                roll=26 if running else 15, lean=10 if running else 0,
                drop=max(1, round((14 if key in AIR else 7 if running else 2) * factor)),
                rise=round(2 * factor), recoil=100, reach=100, clock=spec.clock)


def tuning(key, cfg):
    """Only expose controls used by this playback mode."""
    clock = cfg.get("clock", definition(key).clock)
    fields = ["blend"]
    if clock in ("distance", "vertical"):
        fields.append("stride")
    elif clock != "air":
        fields.append("ticks")
    if "clip" in cfg:
        return fields
    fields += ["strength", "follow"]
    if key in WALK:
        fields += ["support", "lift", "roll", "drop", "lean"]
        if key != "train":
            fields.append("swing")
        if key == "run":
            fields.append("rise")
    if key in ("jump", "crouch", "land"):
        fields += ["drop", "swing"]
    if key in ("land", "hit", "bump", "shoot_fire", "burst"):
        fields.append("recoil")
    if key in GRIP or key in ("wave", "dance", "cheer", "catch", "crawl"):
        fields.append("reach")
    return fields


def interval(key, field):
    if field == "support":
        return (20, 47) if key == "run" else (50, 68)
    return FIELDS[field][1:3]


def _mapping(value, allowed, message):
    if not isinstance(value, dict) or not value.keys() <= set(allowed):
        raise ValueError(message)


def endpoint(roles, bones, limb, options):
    """Create IK input in the joint's local space for a connected limb."""
    joint_role, end_role = LIMBS[limb]
    top, joint = roles.get(limb), roles.get(joint_role)
    if not top or not joint or bones[joint].get("parent") != top:
        return None
    end = bones.get(roles.get(end_role))
    if end and end.get("parent") == joint:
        x, y = end["x"], end["y"]
    else:
        x, y = options.get("x", 0), options.get("y", 0)
    if not (x or y) or not (bones[joint]["x"] or bones[joint]["y"]):
        return None
    leg = limb.endswith("leg")
    c = dict(kind="walk" if leg else "ik", bone=top, joint=joint,
             tip_x=x, tip_y=y, bend=options.get("bend", 1 if leg else -1))
    if leg:
        if end and end.get("parent") == joint:
            c["shoe"] = end["id"]
        c["sole"] = options.get("sole", 0)
    return c


def _art(profile, register_part, choices):
    if "mouth" in profile:
        mouth = profile["mouth"]
        _mapping(mouth, ("x", "y"), "입 위치를 확인하세요.")
        for axis in ("x", "y"):
            integer(mouth.get(axis), -1024, 1024, "머리 기준 입 위치")
    art = profile.get("art", {})
    _mapping(art, choices, "표정·소품 이름을 확인하세요.")
    for name, item in art.items():
        _mapping(item, ("part", "x", "y", "size", "angle", "front", "tile", "region"), "표정·소품 설정을 확인하세요.")
        image = register_part(item.get("part"))
        if "region" in item:
            rect = item["region"]
            if name not in EXPRESSIONS or not isinstance(rect, list) or len(rect) != 4:
                raise ValueError("표정에서 바꿀 영역을 확인하세요.")
            for i in (0, 1):
                start = integer(rect[i], 0, 99, "영역 시작점")
                integer(rect[i+2], start+1, 100, "영역 끝점")
        if "tile" in item:
            cell = item["tile"]
            if not isinstance(cell, list) or len(cell) != 3 or name in HANDS:
                raise ValueError("표정·소품 시트의 칸을 확인하세요.")
            cols = integer(cell[0], 1, 12, "시트 가로 칸 수")
            rows = integer(cell[1], 1, 12, "시트 세로 칸 수")
            integer(cell[2], 0, cols * rows - 1, "시트 칸 번호")
            if image is not None and (cols > image.width() or rows > image.height()):
                raise ValueError("표정 칸보다 시트가 작아요.")
        for axis in ("x", "y"):
            integer(item.get(axis, 50), -100, 200, "그림의 기준점")
        integer(item.get("size", 100), 1, 240, "그림 크기")
        integer(item.get("angle", 0), -360, 360, "소품 각도")
        if type(item.get("front", False)) is not bool:
            raise ValueError("그림 앞뒤 순서를 확인하세요.")


def validate_profile(profile, bones, clips, register_part):
    _mapping(profile, ("version", "roles", "tips", "actions", "art", "mouth", "views"), "기본 동작 설정 형식을 확인하세요.")
    if type(profile.get("version")) is not int or profile["version"] != 1:
        raise ValueError("지원하지 않는 기본 동작 설정 버전이에요.")
    roles = profile.get("roles", {})
    _mapping(roles, ROLES, "지원하지 않는 뼈 역할이에요.")
    if (any(not isinstance(k, str) or k not in bones for k in roles.values())
            or len(set(roles.values())) != len(roles)):
        raise ValueError("각 역할에 서로 다른 뼈를 연결하세요.")
    tips = profile.get("tips", {})
    _mapping(tips, LIMBS, "손발 끝점의 역할을 확인하세요.")
    for limb, options in tips.items():
        _mapping(options, ("x", "y", "bend", "sole"), "손발 끝점 형식을 확인하세요.")
        for axis in ("x", "y"):
            integer(options.get(axis, 0), -1024, 1024, "손발 끝점")
        sole = integer(options.get("sole", 0), 0, 1024, "발목 높이")
        if "bend" in options and (type(options["bend"]) is not int or options["bend"] not in (-1, 1)):
            raise ValueError("관절 굽힘 방향을 확인하세요.")
        if sole and limb.endswith("arm"):
            raise ValueError("팔에는 발목 높이를 설정할 수 없어요.")
    for limb, (joint, end) in LIMBS.items():
        if roles.get(joint) and (limb not in roles or bones[roles[joint]].get("parent") != roles[limb]):
            raise ValueError(f"{ROLES[joint]}는 {ROLES[limb]} 바로 아래에 연결하세요.")
        if roles.get(end) and (joint not in roles or bones[roles[end]].get("parent") != roles[joint]):
            raise ValueError(f"{ROLES[end]}은 {ROLES[joint]} 바로 아래에 연결하세요.")
        if limb not in tips:
            continue
        control = endpoint(roles, bones, limb, tips[limb])
        if not control:
            raise ValueError(f"{ROLES[limb]}의 관절과 끝점 길이를 확인하세요.")
        if control.get("sole") and not control.get("shoe"):
            bend = bones[roles[limb]].get("bend") or {}
            if bend.get("joint") != roles[joint] or control["sole"] >= control["tip_y"]:
                raise ValueError("한 장인 다리는 무릎 휘기와 발바닥 끝점, 발목 높이를 확인하세요.")
    _art(profile, register_part, EXPRESSIONS.keys() | PROPS.keys() | HANDS.keys())
    views = profile.get("views", {})
    _mapping(views, clips, "구도에 연결한 리깅 동작이 없어요.")
    for view in views.values():
        _mapping(view, ("art", "mouth"), "구도별 표정과 입 위치를 확인하세요.")
        _art(view, register_part, EXPRESSIONS)
    actions = profile.get("actions")
    if not isinstance(actions, dict) or len(actions) > 256:
        raise ValueError("기본 동작과 프레임 연결은 최대 256개예요.")
    for key, item in actions.items():
        if not isinstance(key, str):
            raise ValueError("기본 동작 이름을 확인하세요.")
        definition(key)
        _mapping(item, FIELDS.keys() | {"clock", "clip", "prop", "face", "offsets", "view"}, "기본 동작 옵션을 확인하세요.")
        if "clip" in item and (not isinstance(item["clip"], str) or item["clip"] not in clips):
            raise ValueError("기본 동작에 연결한 리깅 동작이 없어요.")
        if "view" in item:
            name = item["view"]
            if ("clip" in item or not isinstance(name, str) or name not in clips
                    or clips[name].get("drawings") or clips[name].get("pixel")):
                raise ValueError("구도에는 파츠가 있는 리깅 동작의 첫 자세를 지정하세요.")
        if "clip" not in item and (key not in ACTIONS or not roles):
            raise ValueError("자동 생성에 쓸 뼈 역할 또는 연결할 리깅 동작을 선택하세요.")
        for prop, choices in (("clock", CLOCKS), ("prop", PROPS), ("face", EXPRESSIONS)):
            if prop in item and (not isinstance(item[prop], str) or item[prop] not in choices):
                raise ValueError("재생 방식과 표정·소품 설정을 확인하세요.")
        for field in item.keys() & FIELDS.keys():
            integer(item[field], *interval(key, field), FIELDS[field][0])
        offsets = item.get("offsets", {})
        _mapping(offsets, bones, "기본 동작 보정 키에 없는 뼈가 연결돼 있어요.")
        if offsets and "clip" in item:
            raise ValueError("직접 연결한 리깅 동작은 원래 키프레임에서 수정하세요.")
        for keys in offsets.values():
            if not isinstance(keys, list) or not 1 <= len(keys) <= 101:
                raise ValueError("뼈마다 보정 키를 1~101개 넣어 주세요.")
            last = -1
            for adjustment in keys:
                _mapping(adjustment, ("at", "x", "y", "angle", "scale"), "보정 키 형식을 확인하세요.")
                last = integer(adjustment.get("at"), last + 1, 100, "보정 시점")
                for axis in ("x", "y", "angle"):
                    integer(adjustment.get(axis, 0), -360, 360, "보정 위치·각도")
                integer(adjustment.get("scale", 100), 10, 300, "보정 크기")


def _name(bone):
    return re.sub(r"[ _·.\-]", "", bone.get("name", "").lower())


def infer_roles(rig):
    """Suggest assignments. The stored profile always uses explicit bone IDs."""
    roles = {}
    bones = {b["id"]: b for b in rig["bones"]}
    for c in rig["clips"]:
        if not c.get("gait"):
            continue
        legs = [m for m in c["motion"] if m["kind"] == "walk"]
        legs.sort(key=lambda m: list(bones).index(m["bone"]), reverse=True)
        for leg, prefix in zip(legs, ("", "far_")):
            roles[prefix + "leg"], roles[prefix + "knee"] = leg["bone"], leg["joint"]
            arm = c["gait"].get("arms", {}).get(leg["bone"])
            if arm:
                roles[prefix + "arm"] = arm
            if leg.get("shoe"):
                roles[prefix + "foot"] = leg["shoe"]
        break
    names = {"root": ("골반", "중심", "root", "pelvis", "hips", "발밑"),
             "body": ("몸통", "허리", "spine", "body", "torso", "가슴"),
             "head": ("머리", "얼굴", "head", "face"), "hair": ("머리카락", "hair", "앞머리"),
             "tail": ("꼬리뿌리", "꼬리", "tail"), "tip": ("꼬리끝", "tailtip"),
             "bag": ("가방", "옷자락", "bag", "우편가방", "satchel")}
    for role, choices in names.items():
        for b in bones.values():
            normalized = _name(b)
            if (role == "head" and "머리카락" in normalized) or (role == "tail" and ("끝" in normalized or "tip" in normalized)):
                continue
            if b["id"] not in roles.values() and (b["id"] in choices or normalized.startswith(choices)):
                roles[role] = b["id"]
                break
    for limb, pattern in (("leg", r"고관절|다리|허벅지|thigh|upperleg|leg$"),
                          ("arm", r"어깨|위팔|상완|shoulder|upperarm|(?<!fore)arm$|^팔$|[좌우왼른먼운]팔$")):
        candidates = [b["id"] for b in reversed(list(bones.values()))
                      if b["id"] not in roles.values() and re.search(pattern, _name(b))]
        for prefix in ("", "far_"):
            if prefix + limb not in roles and candidates:
                roles[prefix + limb] = candidates.pop(0)
    for limb, (joint, end) in LIMBS.items():
        if limb not in roles:
            continue
        parent = bones[roles[limb]]
        child = (parent.get("bend") or {}).get("joint")
        if not child:
            child = next((k for k, b in bones.items() if b.get("parent") == roles[limb]
                          and re.search(r"무릎|팔꿈치|knee|elbow|shin|forearm", _name(b))), None)
        if child and joint not in roles and child not in roles.values():
            roles[joint] = child
        if joint in roles and end not in roles:
            target = next((k for k, b in bones.items() if b.get("parent") == roles[joint]
                           and re.search(r"발목|손목|신발|wrist|hand|foot|shoe", _name(b))), None)
            if target and target not in roles.values():
                roles[end] = target
    if not roles and bones:
        roles["root"] = next(k for k, b in bones.items() if not b.get("parent"))
    return roles
