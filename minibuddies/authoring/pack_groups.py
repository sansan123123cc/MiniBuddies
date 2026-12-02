"""제작 팩 캐릭터를 어느 그룹에 보일지 (부를 친구 목록·우클릭 '멤버 부르기'용).

설정(settings.json)의 pack_groups 에 캐릭터마다 하나:
  "sq:<그룹 키>"  — 기존 그룹(예: sq:nagano → 먼작귀)에 같이 보이기
  "new:<이름>"    — 새로 만든 그룹 (왼쪽 작품 목록에 그 이름으로 따로 보임)
  없으면          — '그 밖의 친구들'

보이는 자리만 바꾸고 SQUADS 는 건드리지 않음 → 합동 장면·업데이트 받기는 그대로.
"""

from minibuddies.catalog import FRANCHISE, SQUADS, SQUAD_NAME

KEY = "pack_groups"
LOOSE = "그 밖의 친구들"
NAME_LIMIT = 24


def assignments(app):
    data = app.cfg.get(KEY)
    return data if isinstance(data, dict) else {}


def group_of(app, char):
    value = assignments(app).get(char)
    if not isinstance(value, str):
        return None
    if value.startswith("sq:") and value[3:] in SQUADS:
        return value
    if value.startswith("new:") and value[4:].strip():
        return value
    return None


def clean_name(name):
    name = " ".join(str(name or "").split())[:NAME_LIMIT]
    return name


def set_group(app, char, value):
    """value: 'sq:키' / 'new:이름' / None(그 밖의 친구들) — 바로 저장"""
    data = dict(assignments(app))
    if value and value.startswith("new:"):
        value = "new:" + clean_name(value[4:])
        if value == "new:":
            value = None
    if value:
        data[char] = value
    else:
        data.pop(char, None)
    app.cfg[KEY] = data
    save = getattr(app, "save_cfg", None)
    return save() if save else True


def forget(cfg, char):
    data = cfg.get(KEY)
    if isinstance(data, dict):
        data.pop(char, None)


def custom_names(app):
    """만들어 둔 새 그룹 이름들 (처음 만든 순서)"""
    out = []
    for char in assignments(app):
        value = group_of(app, char)
        if char in app.chars and value and value.startswith("new:") and value[4:] not in out:
            out.append(value[4:])
    return out


def label(value):
    if not value:
        return LOOSE
    if value.startswith("sq:"):
        sq = value[3:]
        fr = next((f for f, sqs in FRANCHISE if sq in sqs), "")
        name = SQUAD_NAME.get(sq, sq)
        return name if not fr or fr == name or name in fr else f"{fr} · {name}"
    return value[4:]


def choices(app):
    """그룹 고르는 칸에 넣을 [(보이는 이름, 값)] — 기존 그룹은 이 PC에 캐릭터가 있는 것만"""
    out = [(f"새 그룹: {n}", "new:" + n) for n in custom_names(app)]
    seen = set()
    for _fr, sqs in FRANCHISE:
        for sq in sqs:
            if sq in SQUADS and sq not in seen and any(c in app.chars for c in SQUADS[sq]):
                seen.add(sq); out.append((label("sq:" + sq), "sq:" + sq))
    for sq in SQUADS:
        if sq not in seen and any(c in app.chars for c in SQUADS[sq]):
            seen.add(sq); out.append((label("sq:" + sq), "sq:" + sq))
    return out


def layout(app, roster):
    """[(작품 이름, [(상자 제목, 키, [캐릭터])])] — 부를 친구 목록 순서.
    키: 기존 그룹 키 / 'new:이름' / None(그 밖의 친구들)"""
    roster = [c for c in roster if c in app.chars]
    extra = {}                                       # 그룹 값 → 그 그룹으로 옮긴 팩 캐릭터
    moved = set()
    for c in roster:
        value = group_of(app, c)
        if value and not any(c in m for m in SQUADS.values()):
            extra.setdefault(value, []).append(c); moved.add(c)

    def members(sq):
        return [c for c in SQUADS.get(sq, []) if c in roster] + extra.get("sq:" + sq, [])

    out, used = [], set()
    for fname, sqs in FRANCHISE:
        boxes = [(SQUAD_NAME.get(sq, sq), sq, members(sq)) for sq in sqs]
        boxes = [b for b in boxes if b[2]]
        used.update(sqs)
        if boxes:
            out.append((fname, boxes))
    rest = [(SQUAD_NAME.get(sq, sq), sq, members(sq)) for sq in SQUADS if sq not in used]
    rest = [b for b in rest if b[2]]
    if rest:
        out.append(("그 밖의 작품", rest))
    for name in custom_names(app):
        mem = extra.get("new:" + name, [])
        if mem:
            out.append((name, [(name, "new:" + name, mem)]))
    placed = {c for _f, boxes in out for _t, _k, mem in boxes for c in mem}
    loose = [c for c in roster if c not in placed]
    if loose:
        out.append((LOOSE, [(LOOSE, None, loose)]))
    return out
