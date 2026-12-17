"""Validate a local plugin manifest and its sprite data."""

import json
from dataclasses import dataclass
from pathlib import Path

from PyQt5.QtGui import QImage, QImageReader

from minibuddies.plugins.scenes import (
    PACK_ID, Timeline, action_name, probability, read_effect_designs, read_interaction, read_interval, read_timeline,
)

CELL = 256
SETTINGS_KEY = "character_plugins"
ALPHA_MASK = bytes(int(alpha >= 32) for alpha in range(256))


@dataclass(frozen=True)
class Sprite:
    path: Path
    bounds: dict


@dataclass(frozen=True)
class Action:
    label: str
    frames: tuple
    idle_chance: float
    characters: frozenset
    timeline: Timeline
    interval_seconds: int = 0
    lock_ground: bool = False


@dataclass(frozen=True)
class Pack:
    id: str
    label: str
    characters: frozenset
    actions: tuple
    interactions: tuple
    participants: frozenset


def character_ids(value):
    if not isinstance(value, list) or any(not isinstance(char, str) or not PACK_ID.fullmatch(char) for char in value):
        raise ValueError("characters에는 캐릭터 폴더 이름을 적어 주세요")
    return frozenset(value)


def pack_file(folder, name):
    if not isinstance(name, str) or not name:
        raise ValueError("파일 경로가 비어 있어요")
    relative = Path(name)
    if relative.anchor or ".." in relative.parts:
        raise ValueError(f"팩 안의 상대 경로를 사용하세요 ({name})")
    # 윈도우에서 한글 사용자 이름이면 임시 폴더가 8.3 짧은 이름(C:\Users\0000~1)으로 들어와서
    # resolve() 한 파일 경로와 비교가 어긋남 → 기준 폴더도 똑같이 resolve() 해서 비교
    root = Path(folder).resolve()
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"팩 밖의 파일은 사용할 수 없어요 ({name})")
    return path


def load_sprite(path):
    reader = QImageReader(str(path))
    if path.suffix.lower() != ".png" or reader.format() != b"png":
        raise ValueError(f"PNG 파일이 필요해요 ({path.name})")
    if (reader.size().width(), reader.size().height()) != (CELL, CELL):
        raise ValueError(f"PNG는 {CELL}×{CELL}이어야 해요 ({path.name})")
    image = reader.read()
    if image.isNull() or not image.hasAlphaChannel():
        raise ValueError(f"투명 배경이 있는 PNG가 필요해요 ({path.name})")
    bounds = sprite_bounds(image)
    if bounds is None:
        raise ValueError(f"보이는 픽셀이 없어요 ({path.name})")
    return Sprite(path, bounds)


def sprite_bounds(image):
    alpha = image.convertToFormat(QImage.Format_Alpha8)
    pixels = alpha.constBits().asstring(alpha.sizeInBytes()).translate(ALPHA_MASK)
    rows = [pixels[y * alpha.bytesPerLine():y * alpha.bytesPerLine() + CELL] for y in range(CELL)]
    occupied = [(y, row.find(b"\1"), row.rfind(b"\1")) for y, row in enumerate(rows) if b"\1" in row]
    if not occupied:
        return None
    return {"top": occupied[0][0] / CELL, "bottom": (occupied[-1][0] + 1) / CELL,
            "left": min(row[1] for row in occupied) / CELL,
            "right": (max(row[2] for row in occupied) + 1) / CELL}


def read_pack(folder, sprite_offset):
    document = pack_file(folder, "plugin.json")
    if document.stat().st_size > 65536:
        raise ValueError("plugin.json은 64KB 이하여야 해요")
    data = json.loads(document.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("지원하는 plugin.json 버전은 1이에요")
    label = data.get("name", folder.name)
    characters = character_ids(data.get("characters", []))
    if not isinstance(label, str) or not label.strip() or len(label) > 80:
        raise ValueError("플러그인 이름을 1~80자로 입력하세요")
    definitions = data.get("actions", [])
    interactions = data.get("interactions", [])
    if not isinstance(definitions, list) or len(definitions) > 24:
        raise ValueError("actions는 최대 24개까지 정의할 수 있어요")
    if not isinstance(interactions, list) or len(interactions) > 16:
        raise ValueError("interactions는 최대 16개까지 정의할 수 있어요")
    sprites = {}
    effect_images = {}
    actions = []
    names = set()

    def sprite_id(file):
        path = pack_file(folder, file)
        if path not in sprites:
            if len(sprites) >= 64:
                raise ValueError("팩마다 다른 PNG는 64장까지 넣을 수 있어요")
            # Negative IDs keep user frames separate from numbered built-in sprites.
            sprites[path] = (-1 - sprite_offset - len(sprites), load_sprite(path))
        return sprites[path][0]

    def effect_image(file):
        index = sprite_id(file)
        if index not in effect_images:
            image = QImage(str(pack_file(folder, file)))
            if image.isNull():
                raise ValueError("효과 PNG를 읽을 수 없어요")
            effect_images[index] = image
        return effect_images[index]

    designs = read_effect_designs(data.get("effects", {}), effect_image)
    if not definitions and not interactions and not designs:
        raise ValueError("개별 동작, 상호작용 또는 직접 만든 효과가 하나 이상 필요해요")

    for definition in definitions:
        if not isinstance(definition, dict):
            raise ValueError("행동은 JSON 객체로 정의해 주세요")
        name = action_name(definition.get("name"), names)
        chance = probability(definition.get("idle_chance", 0), "idle_chance")
        allowed = character_ids(definition.get("characters", []))
        if characters and not allowed <= characters:
            raise ValueError("동작의 캐릭터는 팩의 characters 목록에 포함되어야 해요")
        timeline = read_timeline(definition, "frames", sprite_id, designs=designs)
        if not timeline.duration:
            raise ValueError("개별 동작에 포즈·이동, 말풍선 또는 효과를 하나 이상 추가하세요")
        sequence = []
        frame = 0
        for beat in timeline.beats:
            if beat.frame is not None:
                frame = beat.frame
            sequence.append((frame, beat.ticks))
        # Keep the final pose on screen until all parallel tracks have finished.
        if sequence:
            sequence[-1] = (frame, timeline.duration - timeline.beats[-1].at)
        else:
            sequence.append((0, timeline.duration))
        lock_ground = definition.get("lock_ground", False)
        if type(lock_ground) is not bool:
            raise ValueError("기본 자세 접지 설정을 확인하세요.")
        actions.append(Action(name, tuple(sequence), chance, allowed, timeline, read_interval(definition, chance), lock_ground))
    allowed = frozenset(characters)
    interactions = tuple(read_interaction(item, allowed, names, sprite_id, designs) for item in interactions)
    participants = frozenset().union(*(interaction.characters for interaction in interactions))
    return Pack(folder.name, label, allowed, tuple(actions), interactions, participants), dict(sprites.values())
