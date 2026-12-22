"""Editable 2D rigs and their sprite animation output."""

from bisect import bisect_right
from functools import lru_cache
from hashlib import sha256
from heapq import heappop, heappush
from math import hypot
from pathlib import Path
import re

from PyQt5.QtCore import QByteArray, QBuffer, QIODevice, QPointF, Qt
from PyQt5.QtGui import QImage, QImageReader, QPainter

from minibuddies.authoring.rig_chain import paint_chain, rest_links, validate_bend
from minibuddies.authoring.rig_controls import apply_controls, validate_controls, values_for
from minibuddies.authoring.rig_deform import paint_bent_part, pose_transform
from minibuddies.authoring.rig_document import RIG_FILE
from minibuddies.authoring.rig_drawings import (
    bind_grid, drawing_at, skin_image, skin_source, tween_pair, validate_drawings,
)
from minibuddies.authoring.rig_tween import TweenRenderer
from minibuddies.authoring.rig_masks import MaskLayers
from minibuddies.authoring.rig_mesh import paint_mesh, warped_texture
from minibuddies.authoring.rig_motion import apply_motion, validate_motion
from minibuddies.authoring.rig_layers import drawing_order, layer_at, validate_groups, validate_layer_keys
from minibuddies.authoring.rig_physics import solve_clip
from minibuddies.authoring.rig_pixel import pixel_frame
from minibuddies.behaviors.profile import PROFILE, validate_profile
from minibuddies.plugins.motion import EASINGS, eased_progress
from minibuddies.plugins.packs import CELL, sprite_bounds
from minibuddies.plugins.scenes import MAX_RIG_STEPS, MAX_TIMELINE_TICKS, integer


PART_FILE = re.compile(r"rig/parts/[a-f0-9]{24}\.png")
ITEM_ID = re.compile(r"[a-z0-9]{1,32}")
MAX_PARTS = 128
MAX_CLIPS = 24
MAX_TRACKS = 128  # Live-only clips need no menu entry and no generated PNGs.
MAX_SAMPLES = MAX_RIG_STEPS
MAX_PART_SIDE = 2048
MAX_BEND_RADIUS = 1024
MAX_PART_BYTES = 4 * 1024 * 1024
MAX_TEXTURE_PIXELS = 128 * 1024 * 1024
KEY_EASINGS = (*EASINGS, "flow", "hold")
POSE_FIELDS = {
    "x": (-1024, 1024, 0), "y": (-1024, 1024, 0),
    "angle": (-3600, 3600, 0), "scale": (1, 400, 100),
    "stretch": (1, 400, 100),
}


def part_image(data):
    if not isinstance(data, bytes) or len(data) > MAX_PART_BYTES:
        raise ValueError("파츠는 4MB 이하의 투명 PNG를 사용하세요.")
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer, b"png")
    size = reader.size()
    if not size.isValid() or max(size.width(), size.height()) > MAX_PART_SIDE:
        raise ValueError("파츠는 가로·세로 2048px 이하의 PNG를 사용하세요.")
    image = reader.read()
    if image.isNull() or not image.hasAlphaChannel():
        raise ValueError("파츠는 투명 배경이 있는 PNG를 사용하세요.")
    return image


def linked_parts(rig, *, replacing=None):
    """Count active PNG paths, ignoring detached files still in the editor cache."""
    def slots():
        yield from rig["bones"]
        for clip in rig["clips"]:
            for track in clip["tracks"].values():
                yield from track
        profile = rig.get(PROFILE, {})
        yield from profile.get("art", {}).values()
        for view in profile.get("views", {}).values():
            yield from view.get("art", {}).values()

    return {slot["part"] for slot in slots() if slot is not replacing and slot.get("part")}


def read_part(path, *, rig=None, replacing=None):
    path = Path(path)
    if path.stat().st_size > MAX_PART_BYTES:
        raise ValueError("파츠 PNG는 4MB 이하로 준비하세요.")
    data = path.read_bytes()
    name = f"rig/parts/{sha256(data).hexdigest()[:24]}.png"
    if rig is not None and len(linked_parts(rig, replacing=replacing) | {name}) > MAX_PARTS:
        raise ValueError(f"파츠 PNG는 최대 {MAX_PARTS}장이에요. 다른 파츠의 연결을 해제하거나 이미 쓰는 그림을 골라 주세요.")
    part_image(data)
    return name, data


def check_pose(item):
    for name, (minimum, maximum, default) in POSE_FIELDS.items():
        integer(item.get(name, default if name == "stretch" else None), minimum, maximum, name)


def indexed(items, label, limit=None):
    if not isinstance(items, list):
        raise ValueError(f"{label} 목록을 확인하세요.")
    if limit is not None and len(items) > limit:
        raise ValueError(f"{label}을(를) 최대 {limit}개까지 넣을 수 있어요.")
    result = {}
    for item in items:
        key = item.get("id") if isinstance(item, dict) else None
        name = item.get("name") if isinstance(item, dict) else None
        if (not isinstance(key, str) or not ITEM_ID.fullmatch(key) or key in result
                or not isinstance(name, str) or not name.strip() or len(name) > 80):
            raise ValueError(f"{label}의 이름과 ID를 확인하세요.")
        result[key] = item
    return result


def parent_order(bones):
    """Resolve each chain once, independent of depth and drawing order."""
    order = []
    seen = set()
    for key in bones:
        if key in seen:
            continue
        chain = []
        while key is not None:
            if not isinstance(key, str) or key not in bones:
                raise ValueError("존재하는 상위 뼈를 골라 주세요.")
            if key in seen:
                if key in chain:
                    raise ValueError("뼈를 순환 연결할 수 없어요.")
                break
            seen.add(key)
            chain.append(key)
            key = bones[key].get("parent")
        order.extend(reversed(chain))
    return order


def validate_rig(rig, parts, frames=None):
    """Check references and return the images used by the skeleton."""
    if not isinstance(rig, dict) or type(rig.get("version")) is not int or rig["version"] != 1:
        raise ValueError("지원하지 않는 리깅 형식이에요.")
    bones = indexed(rig.get("bones"), "뼈")
    parent_order(bones)
    validate_groups(bones)
    clips = indexed(rig.get("clips"), "리깅 동작", MAX_TRACKS)
    images = {}

    texels = 0

    def register_part(source):
        nonlocal texels
        if not isinstance(source, str) or not PART_FILE.fullmatch(source) or source not in parts:
            raise ValueError("리깅에 연결한 파츠 이미지가 팩 안에 없어요.")
        if source not in images:
            if len(images) >= MAX_PARTS:
                raise ValueError(f"교체용 PNG까지 포함해 파츠 이미지는 최대 {MAX_PARTS}장이에요.")
            image = part_image(parts[source])
            texels += image.width() * image.height()
            if texels > MAX_TEXTURE_PIXELS:
                raise ValueError("파츠의 전체 해상도가 너무 커요. 큰 그림을 줄여 주세요.")
            images[source] = image
        return images[source]

    for key, bone in bones.items():
        check_pose(bone)
        for name in ("pivot_x", "pivot_y"):
            integer(bone.get(name), -MAX_PART_SIDE, MAX_PART_SIDE, "파츠 기준점")
        source = bone.get("part")
        if source is not None:
            register_part(source)
    for bone in bones.values():
        validate_bend(bone, bones, MAX_BEND_RADIUS)
    if sum(bool(c.get("walk_cycle")) for c in clips.values()) > 1:
        raise ValueError("기본 걷기는 한 동작만 지정하세요.")
    for clip in clips.values():
        integer(clip.get("ticks"), 1, MAX_TIMELINE_TICKS, "동작 길이")
        validate_drawings(clip, frames)
        integer(clip.get("samples"), 1, MAX_SAMPLES, "재생 프레임 수")
        validate_motion(clip, bones, clips)
        validate_layer_keys(clip, bones)
        if type(clip.get("enabled")) is not bool:
            raise ValueError("리깅 동작의 놀이 메뉴 설정을 확인하세요.")
        if type(clip.get("lock_ground", False)) is not bool:
            raise ValueError("기본 자세 접지 설정을 확인하세요.")
        if type(clip.get("adaptive", False)) is not bool:
            raise ValueError("동작의 프레임 간격 설정을 확인하세요.")
        tracks = clip.get("tracks")
        if not isinstance(tracks, dict) or not tracks.keys() <= bones.keys():
            raise ValueError("키프레임은 팩에 있는 뼈에 지정하세요.")
        for keys in tracks.values():
            if not isinstance(keys, list):
                raise ValueError("뼈의 키프레임은 목록이어야 해요.")
            previous = -1
            for key in keys:
                if not isinstance(key, dict):
                    raise ValueError("키프레임 형식을 확인해 주세요.")
                integer(key.get("at"), previous + 1, clip["ticks"] - 1, "키프레임 시점")
                check_pose(key)
                integer(key.get("layer", 0), -1, 1, "파츠 앞뒤 순서")
                if "part" in key:
                    register_part(key["part"])
                if key.get("easing", "linear") not in KEY_EASINGS:
                    raise ValueError("지원하지 않는 키프레임 보간 방식이에요.")
                previous = key["at"]
    if PROFILE in rig:
        validate_profile(rig[PROFILE], bones, clips, register_part)
    if "controls" in rig:
        validate_controls(rig["controls"], bones, clips, rig.get(PROFILE, {}).get("actions", {}))
    return images


def _flow_value(before, left, end, after, field, t):
    """Monotone Hermite interpolation. Keep velocity through passing poses and stop at reversals."""
    default = POSE_FIELDS[field][2]
    start = left.get("at", 0)
    span = end["at"] - start
    first = left.get(field, default)
    last = end.get(field, default)
    velocity = (last - first) / span

    def tangent(neighbor, at, value):
        if neighbor is None:
            return 0
        other = (neighbor.get(field, default) - value) / (neighbor.get("at", 0) - at)
        if velocity * other <= 0:
            return 0
        return 2 * velocity * other / (velocity + other)

    incoming = tangent(before, start, first)
    outgoing = tangent(after, end["at"], last)
    interpolation = (last - first) * t * t * (3 - 2 * t)
    return first + interpolation + span * t * (1 - t) * ((1 - t) * incoming - t * outgoing)


def pose_at(bone, keys, tick):
    right = bisect_right(keys, tick, key=lambda key: key["at"])
    left = keys[right - 1] if right else bone
    pose = {field: left.get(field, default) for field, (_, _, default) in POSE_FIELDS.items()}
    pose["layer"] = left.get("layer", 0) if right else 0
    pose["part"] = left.get("part", bone.get("part"))
    if right == len(keys):
        return pose
    start = left["at"] if right else 0
    end = keys[right]
    progress = (tick - start) / (end["at"] - start)
    easing = end.get("easing", "linear")
    if easing == "hold" or tick == start:
        return pose
    if easing == "flow":
        before = keys[right - 2] if right >= 2 else bone if start > 0 else None
        after = keys[right + 1] if right + 1 < len(keys) else None
        for field in POSE_FIELDS:
            pose[field] = _flow_value(before, left, end, after, field, progress)
    else:
        progress = eased_progress(progress, easing)
        for field, (_, _, default) in POSE_FIELDS.items():
            pose[field] += (end.get(field, default) - pose[field]) * progress
    return pose


@lru_cache(maxsize=8)
def _drawing(data):
    image = part_image(data)
    if image.width() != CELL or image.height() != CELL:
        raise ValueError("원화는 256×256 투명 PNG여야 해요.")
    return image


class RigRenderer:
    def __init__(self, bones, images, frames=None, clips=(), controls=None):
        self.controls = controls or {}
        self.bones = {bone["id"]: bone for bone in bones}
        self._parent_order = parent_order(self.bones)
        self.clips = {clip["id"]: clip for clip in clips}
        self.images = images
        self.frames = frames if frames is not None else {}
        self._binding = None
        self._tween = TweenRenderer()
        self.motion_history = self.spring_history = None

    def key_pose(self, clip, key, tick):
        return pose_at(self.bones[key], clip["tracks"].get(key, ()), tick)

    def key_poses(self, clip, tick):
        tracks = clip["tracks"] if clip else {}
        return {key: pose_at(bone, tracks.get(key, ()), tick) for key, bone in self.bones.items()}

    def poses(self, clip, tick, *, drive=True, overrides=(), physics=True):
        if clip and clip.get("motion"):
            poses = apply_motion(self, clip, tick)
        else:
            poses = self.key_poses(clip, tick)
        layer = layer_at(clip, tick)
        order = layer["order"] if layer else ()
        if order or any(b.get("group") for b in self.bones.values()):
            # Include stacking in the bake cache key even if no joint moved.
            for rank, key in enumerate(drawing_order(self.bones, poses, order)):
                poses[key]["draw_rank"] = rank
        if self.controls and drive:
            phase = tick / max(1, clip["ticks"] - 1) if clip else 0.
            key = clip["id"] if clip else ""
            values = values_for(self.controls, tick, phase, clip=key, overrides=overrides)
            apply_controls(self.controls, poses, values, view=key)
            if clip and physics and self.controls.get("physics"):
                solve_clip(self, clip, tick, poses, overrides)
        return poses

    def transforms(self, clip, tick):
        return self.world_transforms(self.poses(clip, tick))

    def world_transforms(self, poses):
        transforms = {}
        for key in self._parent_order:
            transform = pose_transform(poses[key])
            parent = self.bones[key].get("parent")
            transforms[key] = transform * transforms[parent] if parent else transform
        return transforms

    def paint(self, painter, poses):
        transforms = self.world_transforms(poses)
        self.paint_layers(painter, poses, transforms)
        return transforms

    def paint_layers(self, painter, poses, transforms, *, live=False, custom=None, before=None):
        def draw(p, key):
            self.paint_layer(p, poses, transforms, key, live=live, custom=custom and custom.get(key))

        masks = self.controls.get("masks")
        stack = MaskLayers(painter, masks, draw) if masks else None
        for key in sorted(poses, key=lambda k: poses[k].get("draw_rank", poses[k]["layer"])):
            if before:
                before(key)
            if stack:
                stack.paint(key)
            else:
                draw(painter, key)

    def paint_layer(self, painter, poses, transforms, key, *, live=False, custom=None):
        opacity = poses[key].get("opacity", 1.)
        if opacity <= 0:
            return
        alpha = painter.opacity()
        if opacity < 1.:
            painter.setOpacity(alpha * opacity)
        if custom:
            custom(painter)
        else:
            self.paint_part(painter, poses, transforms, key, live=live)
        if opacity < 1.:
            painter.setOpacity(alpha)

    def paint_part(self, painter, poses, transforms, key, *, live=False):
        """Shared by the authoring canvas and the live layered renderer."""
        bone = self.bones[key]
        image = self.images.get(poses[key]["part"])
        if image is None:
            return
        bend = bone.get("bend")
        warp = poses[key].get("warp")
        mesh = self.controls.get("meshes", {}).get(key)
        if bend and mesh and warp:
            image = warped_texture(image, mesh, warp)
            warp = None
        if bend:
            joint = bend["joint"]
            if bend.get("chain"):
                drawn = paint_chain(painter, image, bone, self.bones, transforms, poses[joint], live=live)
            else:
                drawn = paint_bent_part(painter, image, bone, self.bones[joint], transforms[key], transforms[joint],
                                        poses[joint].get("ankle"), poses[joint].get("foot_pitch", 0), live=live)
            if drawn:
                return
        painter.save()
        painter.setWorldTransform(transforms[key], True)
        if mesh and warp:
            painter.translate(-bone["pivot_x"], -bone["pivot_y"])
            paint_mesh(painter, image, mesh, warp)
        else:
            painter.drawImage(QPointF(-bone["pivot_x"], -bone["pivot_y"]), image)
        painter.restore()

    def render(self, poses):
        # Oversample the internal mesh edges before reducing to the 256px pack format.
        image = QImage(CELL * 2, CELL * 2, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.scale(2, 2)
        self.paint(painter, poses)
        painter.end()
        return image.scaled(CELL, CELL, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)

    def drawing_transforms(self, clip, tick):
        transforms = self.transforms(clip, tick)
        # Optional props (bubbles, sparkles) must not drag the body behind them.
        for name, keys in clip["tracks"].items():
            if not self.bones[name].get("part") and any(k.get("part") for k in keys):
                transforms.pop(name)
        return transforms

    def frame(self, clip, tick, *, originals_only=False):
        number = drawing_at(clip, tick, originals_only=originals_only)
        if number is not None:
            return _drawing(self.frames[number])
        pair = tween_pair(clip, tick)
        if pair:
            images = [_drawing(self.frames[key["frame"]]) for key in pair]
            binds = [self.drawing_transforms(clip, key["at"]) for key in pair]
            progress = (tick - pair[0]["at"]) / (pair[1]["at"] - pair[0]["at"])
            return self._tween.render(images, binds, self.drawing_transforms(clip, tick), progress)
        source = skin_source(clip, tick)
        if source:
            data = self.frames[source["frame"]]
            image = _drawing(data)
            bind = self.drawing_transforms(clip, source["at"])
            target = self.drawing_transforms(clip, tick)
            if bind == target:
                return image
            transforms = [matrix.inverted()[0] * target[key] for key, matrix in bind.items()]
            if all(t == transforms[0] for t in transforms[1:]):
                output = QImage(CELL, CELL, QImage.Format_ARGB32_Premultiplied)
                output.fill(Qt.transparent)
                painter = QPainter(output)
                painter.setRenderHint(QPainter.SmoothPixmapTransform)
                painter.setTransform(transforms[0])
                painter.drawImage(QPointF(), image)
                painter.end()
                return output
            if self._binding is None or self._binding[:2] != (data, bind):
                self._binding = (data, bind, bind_grid(image, bind))
            return skin_image(image, self._binding[2], bind, target)
        poses = self.poses(clip, tick)
        if clip and clip.get("pixel"):
            image = self.render(poses) if self.images else None
            return pixel_frame(image, clip, self.world_transforms(poses))
        return self.render(poses)

    def sprite(self, clip=None, tick=0):
        number = drawing_at(clip, tick)
        if number is not None:
            return self.frames[number]
        image = self.frame(clip, tick)
        if sprite_bounds(image) is None:
            label = f"{clip['name']} · {tick}틱" if clip else "리깅 기본 자세"
            raise ValueError(f"{label}에 보이는 파츠가 없어요. 배치와 기준점을 확인해 주세요.")
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        if not image.save(buffer, "PNG"):
            raise ValueError("리깅 프레임을 PNG로 저장하지 못했어요.")
        return bytes(buffer.data())

    def sample_markers(self):
        """Track part corners in joint space, including tips carried by textureless bones."""
        markers = {key: [QPointF()] for key in self.bones}
        for key, bone in self.bones.items():
            image = self.images.get(bone.get("part"))
            if image is None:
                continue
            bounds = image.rect().translated(-bone["pivot_x"], -bone["pivot_y"])
            corners = [QPointF(bounds.topLeft()), QPointF(bounds.topRight()),
                       QPointF(bounds.bottomRight()), QPointF(bounds.bottomLeft())]
            markers[key].extend(corners)
            if bone.get("bend"):
                for joint, bind in rest_links(self.bones, bone["bend"]):
                    inverse = bind.inverted()[0]
                    markers[joint].extend(inverse.map(corner) for corner in corners)
        return markers


def sample_times(clip, renderer=None):
    """Keep authored ticks, splitting large visible displacements first when requested."""
    duration = clip["ticks"]
    drawings = clip.get("drawings", [])
    ticks = {0, *(item["at"] for item in drawings)}
    if renderer and not drawings:
        for curve in renderer.controls.get("curves", ()):
            if curve["target"] == "clip:" + clip["id"]:
                ticks.update(round(k["at"] * (duration - 1) / 100) for k in curve.get("keys", ()))
    ticks.update(item["at"] for item in clip.get("layer_keys", ()))
    ticks.update(key["at"] for track in clip["tracks"].values() for key in track
                 if not drawings or drawing_at(clip, key["at"]) is None)
    if len(ticks) > MAX_SAMPLES:
        raise ValueError(f"{clip['name']}의 키프레임 시점이 {MAX_SAMPLES}개를 넘어요.")
    count = min(clip["samples"], duration)
    if clip.get("walk_cycle"):
        # The first pose repeats after the last tick. Uniform distance samples
        # avoid lingering at the loop seam and preserve all explicitly keyed times.
        evenly = {i * duration // count for i in range(count)}
        if len(ticks | evenly) <= MAX_SAMPLES:
            return sorted(ticks | evenly)
    if not drawings and count > 1 and len(ticks) < MAX_SAMPLES:
        ticks.add(duration - 1)
    # Preserve even short bridges when a clip contains many long held drawings.
    for left, right in zip(drawings, drawings[1:]):
        if (left.get("mode") != "hold" and right["at"] - left["at"] > 1
                and not any(left["at"] < t < right["at"] for t in ticks) and len(ticks) < MAX_SAMPLES):
            ticks.add((left["at"] + right["at"]) // 2)
    if len(ticks) >= count:
        return sorted(ticks)

    markers = renderer.sample_markers() if renderer and clip.get("adaptive") else {}
    positions = {}

    def points(tick):
        if tick not in positions:
            transforms = renderer.transforms(clip, tick)
            positions[tick] = [transforms[key].map(point) for key, group in markers.items() for point in group]
        return positions[tick]

    gaps = []

    def add_gap(start, end):
        if end - start < 2 or (drawings and drawing_at(clip, start + 1) is not None):
            return
        distance = 0
        if markers:
            distance = max(hypot(a.x() - b.x(), a.y() - b.y()) for a, b in zip(points(start), points(end)))
        heappush(gaps, (-distance, start - end, start, end))

    ordered = sorted(ticks)
    for start, end in zip(ordered, ordered[1:]):
        add_gap(start, end)
    while gaps and len(ticks) < count:
        _, _, start, end = heappop(gaps)
        mid = (start + end) // 2
        ticks.add(mid)
        add_gap(start, mid)
        add_gap(mid, end)
    return sorted(ticks)


def bake_rig(project, images, frame_limit):
    """Build runtime frames and rules without modifying the open editor project."""
    renderer = RigRenderer(project.rig["bones"], images, project.frames, project.rig["clips"],
                           project.rig.get("controls"))
    frames = dict(project.frames)
    actions = list(project.rules.get("actions", []))
    names = {rule["name"] for rule in actions + project.rules.get("interactions", [])
             if isinstance(rule.get("name"), str)}
    baked = []
    if 0 not in frames and images:
        frames[0] = renderer.sprite()
        baked.append(0)
    elif 0 not in frames:
        pixel = next((c for c in project.rig["clips"] if c.get("pixel") and c["enabled"]), None)
        if pixel:
            frames[0] = renderer.sprite(pixel)
            baked.append(0)
    numbers = (number for number in range(9999, 0, -1) if number not in project.frames)
    # Reuse identical input poses without depending on platform-specific PNG output.
    sprites = {}
    for clip in project.rig["clips"]:
        validate_drawings(clip, project.frames)
        if not clip["enabled"]:
            continue
        if clip["name"] in names:
            raise ValueError(f"팩에 같은 이름의 동작이 있어요. {clip['name']}")
        if len(actions) >= MAX_CLIPS:
            raise ValueError("리깅 동작을 포함해 개별 동작은 최대 24개예요.")
        ticks = sample_times(clip, renderer)
        steps = []
        for start, end in zip(ticks, ticks[1:] + [clip["ticks"]]):
            original = drawing_at(clip, start)
            if original is not None:
                steps.append({"frame": original, "ticks": end - start})
                continue
            pose = tuple(value for part in renderer.poses(clip, start).values() for value in part.values())
            source = skin_source(clip, start)
            pair = tween_pair(clip, start)
            if (source or pair) and not renderer.bones:
                raise ValueError(f"{clip['name']}에서 원화를 움직일 뼈를 추가해 주세요.")
            if pair:
                # Identical joint poses can still have different amounts of each drawing.
                pose = ("tween", clip["id"], start)
            elif source:
                pose = ("skin", clip["id"], source["at"], pose)
            elif clip.get("pixel"):
                pose = ("pixel", clip["id"], pose)
            if pose not in sprites:
                if len(frames) >= frame_limit:
                    raise ValueError(f"리깅 프레임까지 포함해 {frame_limit}장 이하로 줄여 주세요.")
                number = next(numbers)
                sprites[pose] = number
                frames[number] = renderer.sprite(clip, start)
                baked.append(number)
            steps.append({"frame": sprites[pose], "ticks": end - start})
        action = {"name": clip["name"], "frames": steps, "rig_clip": clip["id"]}
        if clip.get("lock_ground"):
            action["lock_ground"] = True
        actions.append(action)
        names.add(clip["name"])
    return frames, {**project.rules, "actions": actions}, baked
