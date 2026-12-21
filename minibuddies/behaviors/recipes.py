"""Registry of reusable skeletal generators. Bindings are independent of play-menu actions."""

from minibuddies.behaviors.contacts import contact
from minibuddies.behaviors.daily import normal, rest, with_prop
from minibuddies.behaviors.locomotion import airborne, stride
from minibuddies.behaviors.pose import Pose, ease, mix
from minibuddies.behaviors.reaction import react
from minibuddies.behaviors.special import shooting


GENERATORS = {
    key: fn
    for fn, keys in (
        (normal, "idle persona"),
        (stride, "walk run train"),
        (airborne, "jump fall land drag thrown knocked roll crouch"),
        (contact, "crawl wallclimb wallslide hang climb rope rope_pause prop hands push pushed"),
        (rest, "sleep nap yawn sit_edge peek wiggle faint"),
        (with_prop, "sing read milk eat umbrella balloon dig"),
        (react, "cheer wave cry dance pout surprise happy kiss hit bump dizzy angry rub catch pat poke trip ontop photo chat lol"),
        (shooting, "shoot_ready shoot_aim shoot_fire shoot_reload shoot_cover burst shoot_end"),
    )
    for key in keys.split()
}


SUPPORT = {
    "read": "seated", "nap": "seated", "sleep": "lying", "wiggle": "lying", "faint": "lying",
    "crawl": "crawl", "roll": "folded", "trip": "prone",
    **{key: "air" for key in ("jump", "fall", "drag", "thrown", "knocked", "hit", "land",
                                 "hang", "rope", "rope_pause", "wallclimb", "wallslide", "umbrella", "balloon")},
}


def offset_at(keys, at):
    """Bone-local corrections stay independent of the underlying stride or duration."""
    if not keys:
        return {}
    index = next((i for i, frame in enumerate(keys) if frame["at"] > at), len(keys))
    if not index or index == len(keys):
        return keys[0 if not index else -1]
    a, b = keys[index-1:index+1]
    t = ease((at - a["at"]) / (b["at"] - a["at"]))
    return {k: mix(a.get(k, default), b.get(k, default), t)
            for k, default in (("x", 0), ("y", 0), ("angle", 0), ("scale", 100))}


def generate(sk, key, phase, cfg, inputs):
    pose = Pose(sk)
    GENERATORS[key](pose, key, phase, cfg, inputs)
    # The fall in a trip already has its own descent. Only a landed pet
    # needs the recovery path when returning to standing.
    pose.support = "upright" if key == "trip" and phase < .5 else SUPPORT.get(key, "upright")
    if "face" in cfg:
        pose.face = cfg["face"]
    if "prop" in cfg:
        pose.prop = cfg["prop"]
    for bone, keys in cfg.get("offsets", {}).items():
        offset = offset_at(keys, 100 * phase)
        part = pose.parts[bone]
        for field in ("x", "y", "angle"):
            part[field] += offset.get(field, 0)
        part["scale"] *= offset.get("scale", 100) / 100
    return pose
