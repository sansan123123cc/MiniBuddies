"""Measure a rig in world pixels. All saved joint tips stay in local coordinates."""

from math import hypot
from PyQt5.QtCore import QPointF, QRectF
from PyQt5.QtGui import QImage

from minibuddies.authoring.rig_gait import limb_lengths, limb_tip
from minibuddies.behaviors.catalog import ACTIONS, LIMBS
from minibuddies.behaviors.profile import WALK, endpoint, infer_roles

ALPHA = bytes(int(n >= 48) for n in range(256))


def ink(image):
    """Bounds of a part, not necessarily a 256px character cell."""
    alpha = image.convertToFormat(QImage.Format_Alpha8)
    pixels = alpha.constBits().asstring(alpha.sizeInBytes()).translate(ALPHA)
    stride, width = alpha.bytesPerLine(), alpha.width()
    l, r, t, b = width, -1, alpha.height(), -1
    for y in range(alpha.height()):
        row = pixels[y * stride:y * stride + width]
        start = row.find(b"\1")
        if start >= 0:
            l, r = min(l, start), max(r, row.rfind(b"\1"))
            t, b = min(t, y), y
    if r < l:
        return QRectF(0, 0, image.width(), image.height())
    return QRectF(l, t, r - l + 1, b - t + 1)


def suggest_tips(rig, images, roles):
    bones = {b["id"]: b for b in rig["bones"]}
    tips = {}
    controls = {}
    for c in sorted(rig["clips"], key=lambda a: a.get("walk_cycle", False)):
        for ctrl in c.get("motion", []):
            if ctrl["kind"] in ("walk", "ik"):
                controls[ctrl["bone"], ctrl["joint"]] = ctrl
    for role, (joint, end) in LIMBS.items():
        if role not in roles or joint not in roles:
            continue
        top, mid = bones[roles[role]], bones[roles[joint]]
        foot = role.endswith("leg")
        ctrl = controls.get((top["id"], mid["id"]))
        if ctrl:
            tips[role] = dict(x=ctrl["tip_x"], y=ctrl["tip_y"], bend=ctrl["bend"], sole=ctrl.get("sole", 0))
            continue
        if roles.get(end):
            anchor = bones[roles[end]]
            x, y = anchor["x"], anchor["y"]
        else:
            x, y = mid["x"], mid["y"]
            # Standalone forearm or a single PNG bent at the elbow.
            piece = mid if mid.get("part") else top
            if (pic := images.get(piece.get("part"))) is not None:
                rect = ink(pic)
                across = abs(x) > abs(y)
                edge = ((rect.right() if x >= 0 else rect.left()) if across else
                        (rect.bottom() if y >= 0 else rect.top()))
                offset = piece["pivot_x" if across else "pivot_y"]
                if piece is top:
                    offset += x if across else y
                reach = (edge - offset) * (1 if foot else 0.83)
                x, y = (round(reach), 0) if across else (0, round(reach))
        if (x or y) and (mid["x"] or mid["y"]):
            tips[role] = dict(x=max(-1024, min(x, 1024)), y=max(-1024, min(y, 1024)),
                              bend=1 if foot else -1, sole=0)
    return tips


def suggested(rig, images):
    roles = infer_roles(rig)
    profile = dict(version=1, roles=roles, tips=suggest_tips(rig, images, roles), actions={}, art={})
    # A pre-existing automatic walk is a stronger signal than a name match.
    for clip in rig["clips"]:
        if clip.get("walk_cycle"):
            profile["actions"]["walk"] = dict(clip=clip["id"])
    return profile


def missing_roles(key, roles):
    if key in WALK or key in ("jump", "crouch", "land", "crawl", "wallclimb", "wallslide",
                               "hang", "climb", "push", "pushed", "prop", "ontop", "dance"):
        needed = ("root", "leg", "knee", "far_leg", "far_knee")
        if key in ("train", "hang", "climb", "wallclimb", "wallslide", "crawl", "push", "prop"):
            needed += ("arm", "elbow", "far_arm", "far_elbow")
    elif key in ("hands", "rope", "rope_pause", "umbrella", "balloon"):
        needed = ("arm", "elbow", "far_arm", "far_elbow")
    elif ACTIONS[key].prop or key in ("cry", "rub", "kiss", "catch", "lol", "persona", "angry"):
        needed = ("arm", "elbow")
    elif key in ("idle", "pat", "peek", "dizzy"):
        needed = () if "head" in roles or "body" in roles else ("head",)
    elif key in ("sleep", "faint", "wiggle", "nap", "sit_edge", "roll", "trip", "thrown"):
        needed = ("root", "leg", "knee", "far_leg", "far_knee")
    elif key == "yawn":
        needed = ("arm", "elbow")
    elif key in ("wave", "photo", "chat", "shoot_end"):
        needed = ("far_arm",)
    else:
        needed = ("arm",)
    return [role for role in needed if role not in roles]


def connect_all(profile):
    """Never replace a manual link or opt into a numbered special sequence."""
    actions = profile["actions"]
    roles = profile["roles"].copy()
    # A named joint alone has no end point to solve toward.
    for limb, (joint, end) in LIMBS.items():
        if end not in roles and limb not in profile.get("tips", {}):
            roles.pop(joint, None)
    for key in ACTIONS:
        if not missing_roles(key, roles):
            actions.setdefault(key, {})


class Skeleton:
    def __init__(self, renderer, profile, floor=None, rects=None):
        self.renderer = renderer
        self.roles = roles = profile.get("roles", {})
        self.art = profile.get("art", {})
        self.expressions = {}
        self.bones = bones = renderer.bones
        self.rects = dict(rects or {})
        for part, image in renderer.images.items():
            if part not in self.rects:
                self.rects[part] = ink(image)
        self.rest = renderer.poses(None, 0, drive=False)
        self.world = renderer.world_transforms(self.rest)
        self.origin = {role: self.world[key].map(QPointF()) for role, key in roles.items()}
        self.root = roles.get("root")
        box = QRectF()
        for k, b in bones.items():
            if b.get("part"):
                bounds = self.rects[b["part"]].translated(-b["pivot_x"], -b["pivot_y"])
                box = box.united(self.world[k].mapRect(bounds))
        self.height = min(256, max(30, box.height() or 216))
        self.unit = self.height / 220
        self.floor = floor if floor is not None else min(252, max(32, box.bottom() or 239))
        self.pelvis = self.origin.get("root", QPointF(128, self.floor - 96 * self.unit))
        self.controls = {}
        self.lengths = {}
        self.soles = {}
        self.feet = {}
        for limb in LIMBS:
            options = profile.get("tips", {}).get(limb, {})
            ctrl = endpoint(roles, bones, limb, options)
            if not ctrl:
                continue
            top, mid = bones[ctrl["bone"]], bones[ctrl["joint"]]
            x, y, sole = limb_tip(bones, ctrl)
            first, second, unit = limb_lengths(top, mid, x, y)
            matrix = self.world.get(top.get("parent"))
            scale = hypot(matrix.m11(), matrix.m12()) if matrix else 1
            self.controls[limb] = ctrl
            self.lengths[limb] = (first + second) * scale
            self.soles[limb] = sole * unit * scale
            if limb.endswith("leg"):
                self.feet[limb] = self.world[ctrl["joint"]].map(QPointF(x, y))
        mouth = profile.get("mouth")
        self.mouth = QPointF(mouth["x"], mouth["y"]) if mouth else self._mouth()

    def _mouth(self):
        b = self.bones.get(self.roles.get("head"))
        if b and b.get("part"):
            r = self.rects[b["part"]]
            return QPointF(r.left() + 0.79 * r.width() - b["pivot_x"],
                           r.top() + 0.84 * r.height() - b["pivot_y"])
        return QPointF()
