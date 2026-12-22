"""Read and write portable .mbpack ZIP files without extracting arbitrary paths."""

import json
import os
from pathlib import Path
import re
import time
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from minibuddies.authoring.lines import validate_lines
from minibuddies.authoring.project import (
    ASSET, FRAME_LIMIT, ID, IMAGE_LIMIT, JSON_LIMIT, SKIN_LIMIT, Project, Skin, materialize,
    json_file, sections, skin_details, validate_id, validate_skin_id, validate_text,
)
from minibuddies.authoring.rig import MAX_PART_BYTES, MAX_PARTS, PART_FILE, RIG_FILE, validate_rig
from minibuddies.authoring.rig_document import (
    SECTION_FILES, SECTION_LIMIT, check_sizes, read_document, write_document,
)
from minibuddies.authoring.rig_drawings import drawing_at, validate_drawings
from minibuddies.plugins.scenes import integer

EXTENSION = ".mbpack"
CHARACTER_FRAME = re.compile(r"character/(0|[1-9][0-9]{0,3})\.png")
SKIN_FILE = re.compile(rf"skins/({ID.pattern})/((0|[1-9][0-9]{{0,3}})\.png|meta\.json|name\.txt|lines\.json)")
CONTROL_FILES = {"pack.json", "plugin.json", "preview.png", "character/meta.json", "character/name.txt", "character/lines.json", RIG_FILE}
MAX_SIZE = 128 * 1024 * 1024


def index(archive):
    entries = archive.infolist()
    names = set()
    if len(entries) > (FRAME_LIMIT + 2) * (SKIN_LIMIT + 1) + 69 + MAX_PARTS + len(SECTION_FILES) or sum(entry.file_size for entry in entries) > MAX_SIZE:
        raise ValueError("팩의 파일 수 또는 압축 해제 크기가 제한을 넘었어요.")
    for entry in entries:
        name = entry.filename
        skin = SKIN_FILE.fullmatch(name)
        if (name not in CONTROL_FILES and name not in SECTION_FILES and not CHARACTER_FRAME.fullmatch(name)
                and not ASSET.fullmatch(name) and not PART_FILE.fullmatch(name) and not skin):
            raise ValueError(f"지원하지 않는 팩 경로예요. {name}")
        if skin:
            validate_skin_id(skin[1])
        if name != entry.orig_filename or name in names or entry.flag_bits & 1 or entry.compress_type not in (ZIP_DEFLATED, ZIP_STORED):
            raise ValueError("중복 파일이 있거나 지원하지 않는 압축 방식이에요.")
        limit = SECTION_LIMIT if name in SECTION_FILES else JSON_LIMIT
        if name.endswith(".png"):
            limit = MAX_PART_BYTES if PART_FILE.fullmatch(name) else IMAGE_LIMIT
        if entry.file_size > limit:
            raise ValueError(f"팩 파일이 너무 커요. {name}")
        names.add(name)
    check_sizes({e.filename: e.file_size for e in entries})
    if sum(PART_FILE.fullmatch(name) is not None for name in names) > MAX_PARTS:
        raise ValueError(f"리깅 파츠 이미지는 최대 {MAX_PARTS}장이에요.")
    return names


def read_info(archive, names):
    if "pack.json" not in names:
        raise ValueError("MiniBuddies 팩 정보가 없어요.")
    info = json.loads(archive.read("pack.json"))
    if (not isinstance(info, dict) or info.get("format") != "minibuddies-pack"
            or type(info.get("version")) is not int or info["version"] not in (1, 2)):
        raise ValueError("지원하지 않는 MiniBuddies 팩 버전이에요.")
    validate_id(info.get("id"))
    kind = info.get("kind")
    if kind not in ("plugin", "character", "skin"):
        raise ValueError("지원하지 않는 팩 종류예요.")
    rig = info.get("rig", False)
    if info["version"] == 2 and (not rig or "character/meta.json" in names):
        raise ValueError("경량 팩에는 리깅 원본만 넣어 주세요.")
    if (type(rig) is not bool or rig != (RIG_FILE in names)
            or (rig and kind != "character") or (not rig and (SECTION_FILES & names or any(PART_FILE.fullmatch(name) for name in names)))):
        raise ValueError("팩의 리깅 정보와 파일이 일치하지 않아요.")
    declared_skins = skin_details(info.get("skins", []))
    if kind == "skin":
        validate_id(info.get("target"))
        if not declared_skins:
            raise ValueError("스킨 팩에 스킨 목록이 없어요.")
    if kind == "plugin" and declared_skins:
        raise ValueError("플러그인 팩에는 스킨을 넣을 수 없어요.")
    actual_skins = {match[1] for name in names if (match := SKIN_FILE.fullmatch(name))}
    if actual_skins != set(declared_skins):
        raise ValueError("팩의 스킨 목록과 파일이 일치하지 않아요.")
    for field, size in (("name", 80), ("author", 80), ("description", 2000)):
        validate_text(info.get(field, ""), size, field, required=field == "name")
    for field, maximum in (("actions", 24), ("interactions", 16), ("frames", FRAME_LIMIT)):
        count = info.get(field)
        if type(count) is not int or not 0 <= count <= maximum:
            raise ValueError(f"팩의 {field} 개수 정보가 올바르지 않아요.")
    effect_count = info.get("effects", 0)
    if type(effect_count) is not int or not 0 <= effect_count <= 24:
        raise ValueError("팩의 효과 개수 정보가 올바르지 않아요.")
    if info.get("preview") not in (None, "preview.png") or info.get("preview") and "preview.png" not in names:
        raise ValueError("팩의 미리보기 정보를 확인해 주세요.")
    return info


def inspect_archive(path):
    """Read the ZIP index, metadata, and thumbnail only."""
    with ZipFile(path) as archive:
        names = index(archive)
        info = read_info(archive, names)
        cover = archive.read("preview.png") if info.get("preview") else None
    return info, cover


def load_rig(project, archive, names):
    document = read_document(archive.read, {e.filename: e.file_size for e in archive.infolist()})
    if not isinstance(document, dict) or type(document.get("auto_cover")) is not bool:
        raise ValueError("리깅 파일 형식을 확인하세요.")
    source, baked = document.get("source"), document.get("baked")
    parts = {name: archive.read(name) for name in names if PART_FILE.fullmatch(name)}
    if set(validate_rig(source, parts)) != set(parts):
        raise ValueError("리깅의 파츠 목록과 파일이 일치하지 않아요.")
    if project.compact_rig:
        if "baked" in document or any("rig_clip" in a for a in sections(project.rules, "actions")):
            raise ValueError("경량 팩에 생성된 리깅 동작이 들어 있어요.")
        project.rig, project.rig_parts = source, parts
        if document["auto_cover"]:
            project.cover = None
        return
    if (not isinstance(baked, list) or len(baked) > FRAME_LIMIT
            or any(type(number) is not int or number not in project.frames for number in baked)
            or len(set(baked)) != len(baked)):
        raise ValueError("리깅에서 만든 프레임 목록을 확인하세요.")
    numbers = set(baked)
    originals = project.frames.keys() - numbers
    for clip in source["clips"]:
        validate_drawings(clip, originals)
    pending = {clip["id"]: clip for clip in source["clips"] if clip["enabled"]}
    authored = []
    used = set()
    for action in sections(project.rules, "actions"):
        if "rig_clip" not in action:
            authored.append(action)
            continue
        key = action["rig_clip"]
        if not isinstance(key, str) or key not in pending or pending[key]["name"] != action.get("name"):
            raise ValueError("리깅 동작 목록과 재생 데이터가 일치하지 않아요.")
        clip = pending.pop(key)
        steps = sections(action, "frames")
        tick = 0
        missing = {item["at"] for item in clip.get("drawings", ())}
        missing.update(item["at"] for item in clip.get("layer_keys", ()))
        for step in steps:
            missing.discard(tick)
            frame = integer(step.get("frame"), 0, 9999, "재생 프레임")
            original = drawing_at(clip, tick)
            if original is not None:
                if frame != original:
                    raise ValueError("리깅 원화와 재생 프레임이 일치하지 않아요.")
            elif frame in numbers and frame != 0:
                used.add(frame)
            else:
                raise ValueError("리깅 동작의 재생 프레임을 확인하세요.")
            tick += integer(step.get("ticks"), 1, clip["ticks"] - tick, "재생 길이")
        if tick != clip["ticks"] or missing:
            raise ValueError("리깅 동작의 원화 시점 또는 재생 길이를 확인하세요.")
    if pending or used != numbers - {0}:
        raise ValueError("리깅 동작 목록과 재생 프레임이 일치하지 않아요.")
    project.rig, project.rig_parts = source, parts
    if document["auto_cover"]:
        project.cover = None
    project.rules["actions"] = authored
    for number in numbers:
        del project.frames[number]


def load_archive(path):
    with ZipFile(path) as archive:
        names = index(archive)
        info = read_info(archive, names)
        project = Project(info["kind"], info["id"], info["name"], info.get("author", ""), info.get("description", ""))
        project.compact_rig = info["version"] == 2
        project.target = info.get("target", "") if project.kind == "skin" else ""
        project.skins = {skin["id"]: Skin(skin["name"]) for skin in info.get("skins", [])}
        project.cover = archive.read("preview.png") if info.get("preview") else None
        if "plugin.json" in names:
            project.rules = json.loads(archive.read("plugin.json"))
            if not isinstance(project.rules, dict) or project.rules.get("version") != 1:
                raise ValueError("동작 파일 형식을 확인해 주세요.")
        project.assets = {name: archive.read(name) for name in sorted(names) if ASSET.fullmatch(name)}
        project.frames = {int(match.group(1)): archive.read(name) for name in names if (match := CHARACTER_FRAME.fullmatch(name))}
        if "character/lines.json" in names:
            project.lines = validate_lines(json.loads(archive.read("character/lines.json")))
        for name in names:
            if (skin := SKIN_FILE.fullmatch(name)) and skin[3] is not None:
                project.skins[skin[1]].frames[int(skin[3])] = archive.read(name)
            elif skin and skin[2] == "lines.json":
                project.skins[skin[1]].lines = validate_lines(json.loads(archive.read(name)))
        if ((project.kind != "character" and project.frames)
                or (project.kind == "character" and 0 not in project.frames and not project.compact_rig)):
            raise ValueError("팩의 종류와 캐릭터 프레임 구성이 맞지 않아요.")
        if info.get("rig"):
            load_rig(project, archive, names)
    with TemporaryDirectory(prefix="mbpack-check-") as directory:
        actual = materialize(project, Path(directory) / project.id, cache=project.compact_rig)
    if (any(actual[field] != info[field] for field in ("actions", "interactions", "frames"))
            or actual.get("effects", 0) != info.get("effects", 0)
            or skin_details(actual.get("skins", [])) != skin_details(info.get("skins", []))):
        raise ValueError("팩의 미리보기 정보와 실제 내용이 일치하지 않아요.")
    return project


def export_archive(project, path):
    path = Path(path)
    with TemporaryDirectory(prefix="mbpack-export-", dir=path.parent) as directory:
        root = Path(directory) / project.id
        info = materialize(project, root)
        compact = project.compact_rig and project.rig
        if compact:
            json_file(root / "pack.json", {**info, "version": 2})
            compact_files = write_document(root, {"source": project.rig, "auto_cover": project.cover is None})
            if (root / "plugin.json").exists():
                json_file(root / "plugin.json", {**project.rules, "name": project.name, "version": 1})
        staged = Path(directory) / "export.mbpack"
        with ZipFile(staged, "w", compression=ZIP_DEFLATED) as archive:
            for item in sorted(root.rglob("*")):
                name = item.relative_to(root).as_posix()
                if compact and (name == "character/meta.json"
                                or (name in SECTION_FILES and name not in compact_files)
                                or (CHARACTER_FRAME.fullmatch(name) and int(item.stem) not in project.frames)):
                    continue
                if item.is_file():
                    archive.write(item, name)
        with ZipFile(staged) as archive:
            index(archive)
        os.replace(staged, path)


def install_project(project, directory, used_ids):
    directory = Path(directory)
    key = validate_id(project.id)
    destination = directory / key
    if key in used_ids or destination.exists():
        raise ValueError("이 ID를 쓰는 팩이나 캐릭터가 이미 있어요. 팩 정보에서 ID를 바꿔 주세요.")
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".install-", dir=directory) as scratch:
        staged = Path(scratch) / key
        info = materialize(project, staged)
        # Windows can briefly hold a just-written rig PNG open. Retry the
        # directory rename only, never replace another installation.
        for attempt, delay in enumerate((0., .03, .07, .15)):
            if delay:
                time.sleep(delay)
            if destination.exists():
                raise ValueError("같은 ID를 쓰는 팩이 먼저 설치됐어요.")
            try:
                os.rename(staged, destination)
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 3:
                    raise
    return destination, info
