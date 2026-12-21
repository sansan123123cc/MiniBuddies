"""Lazy pack loading, shared sampling and a size-bounded cache of rendered cells."""

from collections import OrderedDict
import json
from pathlib import Path
from weakref import ref

from minibuddies.authoring.rig import PART_FILE, RIG_FILE, RigRenderer, validate_rig
from minibuddies.behaviors.paint import Visual, render_pose
from minibuddies.behaviors.pose import Inputs, Pose, clamp
from minibuddies.behaviors.transitions import interpolate
from minibuddies.behaviors.profile import PROFILE, settings
from minibuddies.behaviors.skeleton import Skeleton
from minibuddies.behaviors.views import tile_parts, view_bones, view_profile
from minibuddies.plugins.packs import pack_file, sprite_bounds


# Pools are shared by pets using the same appearance. Overhead props use taller cells.
# Three linked pets may need two distinct follower cycles and a leader cycle.
MAX_CELLS = 224
MAX_IMAGE_BYTES = MAX_CELLS * 256 * 256 * 4
_recent = OrderedDict()


class CellCache:
    def __init__(self):
        self.cells = {}
        self.hits = self.misses = 0
        self.owner = ref(self, _forget)

    def get(self, key):
        if key in self.cells:
            self.hits += 1
            _recent.move_to_end((self.owner, key))
            return self.cells[key]
        self.misses += 1
        return None

    def put(self, key, visual):
        self.cells[key] = visual
        _recent[(self.owner, key)] = visual.image.sizeInBytes()
        while len(_recent) > MAX_CELLS or sum(_recent.values()) > MAX_IMAGE_BYTES:
            (owner, old), _ = _recent.popitem(last=False)
            cache = owner()
            if cache is not None:
                cache.cells.pop(old, None)
        return visual


def _forget(owner):
    for token in list(_recent):
        if token[0] is owner:
            _recent.pop(token, None)


class Program:
    """Immutable authoring snapshot. Time, transitions and targets belong to a player."""

    def __init__(self, rig, images, frames, floor=None, rects=None):
        self.profile = rig[PROFILE]
        images = dict(images)
        self.renderer = RigRenderer(rig["bones"], images, frames, rig["clips"])
        art = tile_parts(images, self.profile.get("art", {}))
        self.skeleton = Skeleton(self.renderer, {**self.profile, "art": art}, floor, rects)
        self.views = {None: self.skeleton}
        self.cache = CellCache()
        self.config = {}
        for key, item in self.profile["actions"].items():
            view = item.get("view")
            if view not in self.views:
                profile = view_profile(self.profile, view)
                profile["art"] = tile_parts(images, profile["art"])
                renderer = RigRenderer(view_bones(self.renderer, view), images)
                self.views[view] = Skeleton(renderer, profile, self.skeleton.floor, self.skeleton.rects)
            cfg = settings(key, self.views[view].height)
            if "clip" in item:
                clip = self.renderer.clips[item["clip"]]
                cfg["ticks"] = clip["ticks"]
                cfg["stride"] = next((c["stride"] for c in clip.get("motion", [])
                                      if c["kind"] == "walk"), cfg["stride"])
            self.config[key] = {**cfg, **item}

    def skeleton_for(self, key):
        return self.views[self.config.get(key, {}).get("view")]

    def samples(self, key):
        cfg = self.config[key]
        if "clip" in cfg:
            clip = self.renderer.clips[cfg["clip"]]
            # The sample limit is a PNG export budget. Evaluate authored
            # time directly so even a one-tick swap or drawing is reachable.
            return clip["ticks"]
        if cfg["clock"] in ("distance", "vertical"):
            # Align the cache to travel rather than the editor preview duration.
            # Keep half-strides symmetric, within half a nominal pixel of contact.
            return min(256, max(16, (cfg["stride"] + 1) // 2 * 2))
        if key in ("hands", "prop", "ontop") and not cfg.get("offsets"):
            # These small, synchronized weight shifts can share two ticks per pose.
            return min(48, max(16, cfg["ticks"] // 2))
        return min(96, max(16, cfg["ticks"]))

    def evaluate(self, key, u, inputs=Inputs()):
        from minibuddies.behaviors.recipes import generate
        cfg = self.config[key]
        if "clip" not in cfg:
            return generate(self.skeleton_for(key), key, u, cfg, inputs)
        clip = self.renderer.clips[cfg["clip"]]
        tick = min(clip["ticks"] - 1, round(u * (clip["ticks"] if cfg["clock"] not in ("once", "air")
                                             else clip["ticks"] - 1)))
        if clip.get("drawings") or clip.get("pixel"):
            image = self.renderer.frame(clip, tick)
            return Visual(image, sprite_bounds(image), pixel=bool(clip.get("pixel")))
        return Pose(self.skeleton, self.renderer.poses(clip, tick))

    def sample(self, key, u, inputs=Inputs(), start=None, mix=1.0):
        """Transitions are evaluated on joints before rasterization. Never retain intermediate blends."""
        count = self.samples(key)
        one_shot = self.config[key]["clock"] in ("once", "air")
        step = round(clamp(u) * (count - 1)) if one_shot else round(u * count) % count
        phase = step / max(1, count - 1 if one_shot else count)
        token = (key, step, inputs)
        blending = start is not None and mix < 1.
        cached = self.cache.get(token)
        if cached and (not blending or cached.pose is None):
            return cached
        result = cached.pose if cached else self.evaluate(key, phase, inputs)
        if isinstance(result, Visual):
            return self.cache.put(token, result)
        if blending:
            return render_pose(interpolate(start, result, mix))
        return self.cache.put(token, render_pose(result))


def load_program(record):
    """Use the same validator and path checks at startup as when importing the pack."""
    from minibuddies.authoring.project import JSON_LIMIT, read_image
    from minibuddies.authoring.rig import MAX_BONES, MAX_PART_BYTES
    folder = Path(record["dir"]).parent
    path = pack_file(folder, RIG_FILE)
    if path.stat().st_size > JSON_LIMIT:
        raise ValueError("리깅 설정 파일이 너무 커요.")
    rig = json.loads(path.read_bytes())["source"]
    parts = {}
    for candidate in (folder / "rig" / "parts").glob("*.png"):
        name = "rig/parts/" + candidate.name
        if not PART_FILE.fullmatch(name) or len(parts) >= MAX_BONES:
            raise ValueError("리깅 파츠 목록을 확인하세요.")
        file = pack_file(folder, name)
        if file.stat().st_size > MAX_PART_BYTES:
            raise ValueError("리깅 파츠가 너무 커요.")
        parts[name] = file.read_bytes()
    images = validate_rig(rig, parts, record["meta"])
    used = {d["frame"] for clip in rig["clips"] for d in clip.get("drawings", ())}
    if len(used) > 256:
        raise ValueError("리깅 원화가 너무 많아요.")
    frames = {n: read_image(pack_file(folder, f"character/{n}.png")) for n in used}
    return Program(rig, images, frames, record["meta"][0]["bottom"] * 256)
