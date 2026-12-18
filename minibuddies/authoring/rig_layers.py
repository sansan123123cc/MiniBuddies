"""Back-to-front drawing blocks and held layer-order keys independent of pose keys."""

from bisect import bisect_right

from minibuddies.plugins.scenes import MAX_RIG_STEPS, integer


def blocks(bones, order=()):
    """Keep each named group contiguous, including after a membership edit."""
    units = {}
    for key, bone in bones.items():
        label = bone.get("group")
        token = (label, None if label else key)
        units.setdefault(token, []).append(key)
    rows = list(units.values())
    if order:
        rank = {key: i for i, key in enumerate(order)}
        for row in rows:
            row.sort(key=lambda key: rank.get(key, len(rank)))
        rows.sort(key=lambda row: min(rank.get(key, len(rank)) for key in row))
    return rows


def flatten(rows):
    return [key for row in rows for key in row]


def layer_at(clip, tick):
    keys = clip.get("layer_keys", ()) if clip else ()
    i = bisect_right(keys, tick, key=lambda item: item["at"])
    return keys[i - 1] if i else None


def set_layer_key(clip, tick, order):
    keys = [item for item in clip.get("layer_keys", ()) if item["at"] != tick]
    if order is not None:
        keys.append({"at": tick, "order": list(order)})
    if keys:
        clip["layer_keys"] = sorted(keys, key=lambda item: item["at"])
    else:
        clip.pop("layer_keys", None)


def refresh_orders(rig):
    """Preserve explicit snapshots by ID across group edits and bone addition/removal."""
    bones = {bone["id"]: bone for bone in rig["bones"]}
    for clip in rig["clips"]:
        for item in clip.get("layer_keys", ()):
            if item["order"]:
                item["order"] = flatten(blocks(bones, item["order"]))


def validate_groups(bones):
    for bone in bones.values():
        if "group" in bone:
            name = bone["group"]
            if (not isinstance(name, str) or not name or name != name.strip()
                    or len(name) > 40 or not name.isprintable()):
                raise ValueError("파츠 그룹 이름은 공백을 제외하고 1~40자로 입력하세요.")
    if flatten(blocks(bones)) != list(bones):
        raise ValueError("같은 그룹의 파츠를 뼈 목록에서 연달아 배치하세요.")


def validate_layer_keys(clip, bones):
    keys = clip.get("layer_keys", [])
    if not isinstance(keys, list) or len(keys) > MAX_RIG_STEPS:
        raise ValueError(f"레이어 순서 키는 동작마다 최대 {MAX_RIG_STEPS}개예요.")
    previous = -1
    for item in keys:
        if not isinstance(item, dict):
            raise ValueError("레이어 순서 키를 확인하세요.")
        previous = integer(item.get("at"), previous + 1, clip["ticks"] - 1, "레이어 순서 시점")
        order = item.get("order")
        if (not isinstance(order, list) or order and (
                len(order) != len(bones) or not all(isinstance(key, str) for key in order)
                or set(order) != bones.keys() or flatten(blocks(bones, order)) != order)):
            raise ValueError("레이어 순서에 모든 뼈가 한 번씩 들어가고 그룹이 유지되어야 해요.")


def drawing_order(bones, poses, order=()):
    if order:
        return order
    rows = blocks(bones)
    # Old front/back keys still apply to individual layers. Within a group
    # they change only sibling order, never putting a hand between shirt and leg.
    rows.sort(key=lambda row: 0 if bones[row[0]].get("group") else poses[row[0]]["layer"])
    return [key for row in rows for key in sorted(row, key=lambda k: poses[k]["layer"])]
