"""Convert a shared desktop contact into the two pets' individual rig spaces."""

from minibuddies.behaviors.formation import clasp, separation, shoulder
from minibuddies.behaviors.pose import clamp, ease
from minibuddies.pets.rig import player_for, visual


def _skeleton(pet, key):
    if pet is not None and (player := player_for(pet)) and key in player.program.config:
        return player.program.skeleton_for(key)
    return None


def _local(pet, x, y):
    return (round(128 + pet.face * (x - pet.cx) * 256 / pet.S, 1),
            round((y - pet.fy) * 256 / pet.S, 1))


def _anchor(pet, arm, relative=False):
    return shoulder(_skeleton(pet, "hands"), arm, pet.S, 0 if relative else pet.cx, pet.fy)


def arrange_hands(group, members):
    if not any(_skeleton(pet, "hands") for pet in members):
        return
    spans = [separation(_anchor(a, "far_arm", True), _anchor(b, "arm", True), .24 * max(a.S, b.S))
             for a, b in zip(members, members[1:])]
    x = group["cx"] - sum(spans) / 2
    for i, pet in enumerate(members):
        pet.gx = x
        if i < len(spans):
            x += spans[i]


def _clasp(left, right):
    return clasp(_anchor(left, "far_arm"), _anchor(right, "arm"))


def _back(pet):
    return .14 * pet.S


def _reach(pet, key):
    sk = _skeleton(pet, key)
    if not sk:
        return None
    arm = shoulder(sk, "arm", pet.S, 0)
    return arm.x + arm.reach * .89


def arrange_train(group, members, face):
    """Gather in formation. Work from each neighbor rather than scaling one lead gap."""
    if not any(_skeleton(b, "train") for b in members):
        return
    distances = [0.]
    for front, pet in zip(members, members[1:]):
        reach = _reach(pet, "train")
        gap = max(.245 * pet.S, reach + _back(front)) if reach else pet.S * .55
        distances.append(distances[-1] + gap)
    group["train_face"] = face
    for pet, distance in zip(members, distances):
        pet.gx = group["cx"] + face * (.5 * distances[-1] - distance)
        pet._train_distance = distance


def push_step(pet, other):
    """Close the gap before the push, then move together. Keep the old fallback for sprites."""
    reach = _reach(pet, "push")
    if reach is None:
        return pet.vx, pet.vx
    distance = (other.cx - pet.cx) * pet.face
    error = distance - max(.26 * pet.S, reach + _back(other))
    if error > .5:
        return min(error, 2.5) * pet.face, 0.
    return pet.vx, pet.vx - max(-1.5, error) * pet.face


def _train_front(pet):
    target = getattr(pet, "gx", None)
    if not isinstance(target, tuple):
        return None
    lead, index = target
    if index == 1:
        return lead
    return next((b for b in pet.app.buddies if b.state == "train" and b.gx == (lead, index - 1)), None)


def targets(pet, key):
    if key == "hands":
        group = getattr(pet.app, "group", None) or {}
        members = group.get("mem", [])
        if group.get("kind") == "hands" and pet in members:
            i = members.index(pet)
            near = _local(pet, *_clasp(members[i-1], pet)) if i else ()
            far = _local(pet, *_clasp(pet, members[i+1])) if i + 1 < len(members) else ()
            return near, far
    elif key in ("train", "push"):
        front = _train_front(pet) if key == "train" else pet.app.ahead(pet)
        if front and (front.cx - pet.cx) * pet.face > 0:
            x = front.cx - pet.face * _back(front)
            y = front.fy + .4 * front.S
            return _local(pet, x, y), _local(pet, x, y + .043 * front.S)
    return (), ()


def tower_offsets(pet, key):
    """Return the actual foot and support heights for live tower members."""
    if not _skeleton(pet, key):
        return None
    frame = visual(pet, pet.gframe[0])
    if not frame or not frame.bounds:
        return None
    return frame.bounds["bottom"], frame.bounds["top"] + .042


def stack(order):
    """A breathing base changes its support height by a few pixels each tick."""
    feet = order[0].surface[1]
    for i, pet in enumerate(order):
        frame = pet.gframe[0]
        offsets = tower_offsets(pet, "ontop" if i == len(order) - 1 else "prop")
        bottom, support = offsets or (pet.fbottom(frame), pet.ftop(frame) + .06)
        pet.fy = feet - pet.S * bottom
        feet = pet.fy + pet.S * support


def wall_x(pet, default):
    sk = _skeleton(pet, "wallclimb")
    return (sk.pelvis.x() + 49 * sk.unit) / 256 if sk else default


def rope_anchor(pet):
    key = pet.state
    sk = _skeleton(pet, key)
    if sk and key in ("rope", "rope_pause"):
        reach = player_for(pet).program.config[key]["reach"] / 100
        return (sk.pelvis.x() + 42 * reach * sk.unit) / 256, (sk.pelvis.y() - 73 * sk.unit) / 256
    return None


def edge_height(pet, state, fallback):
    sk = _skeleton(pet, state)
    if not sk:
        return fallback
    if state == "sit_edge":
        return (sk.pelvis.y() + 25 * sk.unit) / 256
    return (sk.pelvis.y() - 89 * sk.unit) / 256


def pull_up(pet):
    sk = _skeleton(pet, "climb")
    if not sk:
        return
    t = clamp((40 - pet.t) / 39)
    l, top, r = pet.surface
    up = ease(t)
    settle = ease((t - .65) / .35)
    height = sk.pelvis.y() - (89 - 80 * up) * sk.unit
    level = height + (sk.floor - height) * settle
    pet.fy = top - level * pet.S / 256
    edge = r if pet.edge > 0 else l
    pet.fx = edge + pet.edge * (.12 - .57 * ease((t - .42) / .58)) * pet.S - pet.S / 2
