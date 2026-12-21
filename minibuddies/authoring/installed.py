"""Discover, install, and remove authored packs."""

import json
from pathlib import Path

from PyQt5.QtCore import QFile

from minibuddies.authoring.archive import install_project
from minibuddies.authoring.pack_groups import forget as forget_group
from minibuddies.authoring.lines import read_lines, register_lines, unregister_lines
from minibuddies.authoring.project import JSON_LIMIT, skin_details, validate_id, validate_text
from minibuddies.plugins.packs import SETTINGS_KEY, pack_file


def installed_pack(directory, key):
    key = validate_id(key)
    root = directory.resolve(strict=True)
    path = root / key
    folder = path.resolve(strict=True)
    if path.is_symlink() or folder != path or not folder.is_dir():
        raise ValueError("설치한 팩 폴더를 확인해 주세요.")
    manifest = pack_file(folder, "pack.json")
    if manifest.stat().st_size > JSON_LIMIT:
        raise ValueError("팩 정보 파일이 너무 커요.")
    info = json.loads(manifest.read_text(encoding="utf-8"))
    if (not isinstance(info, dict) or info.get("format") != "minibuddies-pack"
            or type(info.get("version")) is not int or info["version"] != 1 or info.get("id") != key
            or info.get("kind") not in ("character", "plugin", "skin")):
        raise ValueError("설치한 MiniBuddies 팩 정보를 확인해 주세요.")
    validate_text(info.get("name"), 80, "이름", required=True)
    return folder, info


def installed_packs(directory):
    if not directory.exists():
        return []
    packs = []
    for path in directory.iterdir():
        try:
            _, info = installed_pack(directory, path.name)
        except (OSError, ValueError, RuntimeError):
            continue
        packs.append(info)
    return sorted(packs, key=lambda info: (info["name"].casefold(), info["id"]))


def sprite_record(directory, name):
    if not (directory / "0.png").is_file():
        raise ValueError("기본 자세 0번이 없어요.")
    with (directory / "meta.json").open(encoding="utf-8") as source:
        data = json.load(source)
    record = {"dir": str(directory), "label": name, "meta": {int(key): value for key, value in data["frames"].items()},
              "rope": {}, "persona": []}
    if data.get("live_rig") is True and directory.name == "character":
        # Decode parts only when the first pet with this appearance is shown.
        record["live_rig"] = True
    if "cycles" in data:
        walk = data["cycles"]["walk"]
        marks = data["cycle_marks"]["walk"]
        size = data["cycle_size"]["walk"]
        if (not isinstance(walk, list) or not walk or len(walk) != len(marks)
                or not all(type(f) is int and f in record["meta"] for f in walk)
                or not 0 < size <= 1 or marks[0] != 0 or marks[-1] >= 1
                or not all(a < b for a, b in zip(marks, marks[1:]))):
            raise ValueError("걷기 프레임과 보폭을 확인하세요.")
        record.update(cycles={"walk": walk}, cycle_size={"walk": size}, cycle_marks={"walk": marks})
        speed = data.get("speed", {}).get("walk", 1)
        if not 0.1 <= speed <= 2:
            raise ValueError("걷기 속도를 확인하세요.")
        record["speed"] = {"walk": speed}
    if "pixel_frames" in data:
        record["pixel_frames"] = set(data["pixel_frames"]) & record["meta"].keys()
    return record


def speak(record, key):
    """팩에 넣은 대사(lines.json)를 펫 대사 표에 등록 — 혼잣말은 이 모습의 개성 동작으로"""
    try:
        lines = read_lines(Path(record["dir"]) / "lines.json")
    except (OSError, ValueError) as error:
        unregister_lines(key)
        raise ValueError(f"대사 파일을 읽지 못했어요. {error}")
    record["persona"] = register_lines(key, lines, set(record["meta"]))
    return record


def skin_records(folder, info, target=None):
    records = {}
    for key, skin in skin_details(info.get("skins", [])).items():
        record = sprite_record(folder / "skins" / key, skin["name"])
        record["skin_label"] = skin["name"]
        if target:
            speak(record, f"{target}@{key}")
        records[key] = record
    return records


def mount_skins(chars, outfits, base, skins):
    if not skins:
        return
    choices = outfits.get(base, {})
    original = choices.get("basic") or chars.get(base) or next(iter(choices.values()), None)
    if original is None:
        return
    choices = outfits.setdefault(base, choices)
    if base in chars and chars[base] is not None and not choices:
        choices["basic"] = chars[base]
    for key, record in skins.items():
        choices.setdefault(key, {**record, "label": original["label"]})


def load_content(directory, occupied, report):
    characters = {}
    skins = {}
    try:
        folders = sorted(directory.iterdir()) if directory.is_dir() else []
    except OSError as error:
        report(f"[제작 팩] {error}\n")
        return characters, skins
    for folder in folders:
        try:
            if not folder.is_dir() or folder.name.startswith(".") or not (folder / "pack.json").is_file():
                continue
            folder, info = installed_pack(directory, folder.name)
            kind = info.get("kind")
            if kind == "character" and folder.name not in occupied:
                data = speak(sprite_record(folder / "character", info["name"]), folder.name)
                wardrobe = skin_records(folder, info, folder.name)
                characters[folder.name] = data
                target = folder.name
            elif kind == "skin":
                target = validate_id(info.get("target"))
                wardrobe = skin_records(folder, info, target)
            else:
                continue
            choices = skins.setdefault(target, {})
            for key, record in wardrobe.items():
                choices.setdefault(key, record)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as error:
            report(f"[제작 팩] {folder.name}: {error}\n")
    return characters, skins


def install_into(app, project):
    occupied = set(app.chars) | {pack.id for pack in app.plugins.packs}
    if project.kind == "skin":
        target = validate_id(project.target)
        if target not in app.chars:
            raise ValueError(f"대상 캐릭터 ‘{target}’를 먼저 설치해 주세요.")
        overlap = set(app.outfits.get(target, {})) & project.skins.keys()
        if overlap:
            raise ValueError(f"대상 캐릭터에 같은 스킨 ID가 있어요. {', '.join(sorted(overlap))}")
    folder, info = install_project(project, app.content_root, occupied)
    if (folder / "plugin.json").is_file():
        app.plugins.load_folder(folder, app.content_root, character_pack=info["kind"] == "character")
    if info["kind"] == "character":
        key = info["id"]
        app.chars[key] = speak(sprite_record(folder / "character", info["name"]), key)
        if not app.team:
            app.team = [app.mode]
        if not app.roster:
            app.roster = app.team[:]
        app.roster.append(key)
        app.one_each = True
    if info.get("skins"):
        target = info["target"] if info["kind"] == "skin" else info["id"]
        mount_skins(app.chars, app.outfits, target, skin_records(folder, info, target))
        choices = app.outfits.get(target, {})
        if choices and target not in app.outfit:
            app.outfit[target] = next(iter(choices))
    return folder


def belongs_to_pack(record, folder):
    return bool(record and Path(record["dir"]).resolve().is_relative_to(folder))


def discard_bindings(cfg, pack_id, removed_character):
    bindings = cfg.get(SETTINGS_KEY)
    if not isinstance(bindings, dict):
        return
    for char, ids in list(bindings.items()):
        if char == removed_character:
            del bindings[char]
        elif pack_id and isinstance(ids, list) and pack_id in ids:
            remaining = [item for item in ids if item != pack_id]
            if remaining:
                bindings[char] = remaining
            else:
                del bindings[char]


def remove_character(app, key):
    del app.chars[key]
    app.outfits.pop(key, None)
    app.outfit.pop(key, None)
    app.pending.discard(key)
    for roster in (app.roster, getattr(app, "new_friends", [])):
        roster[:] = [char for char in roster if char != key]
    for name in ("active", "seen_roster"):
        if isinstance(app.cfg.get(name), list):
            app.cfg[name] = [char for char in app.cfg[name] if char != key]
    app.cfg.get("outfit", {}).pop(key, None)
    forget_group(app.cfg, key)
    if app.mode == key:
        app.mode = next(iter(app.roster), next(iter(app.chars)))
    if key in app.team:
        team = [char for char in app.team if char != key]
        if not team:
            if app.mode not in app.roster:
                app.roster.append(app.mode)
            team = [app.mode]
        app.set_team(team)


def remove_skins(app, skins):
    for char, keys in skins.items():
        choices = app.outfits[char]
        for key in keys:
            del choices[key]
        current = app.outfit.get(char)
        if current not in keys:
            continue
        grounded = {pet: pet.fbottom(pet.frame()) for pet in app.buddies if pet.char == char
                    and pet.surface and pet.drag is None and pet.state not in app.BUSY}
        fallback = "basic" if "basic" in choices else next(iter(choices))
        app.apply_outfit(char, fallback)
        app.cfg.setdefault("outfit", {})[char] = fallback
        for pet in (pet for pet in app.buddies if pet.char == char):
            if pet in grounded:
                pet.fy += pet.S * (grounded[pet] - pet.fbottom(pet.frame()))
            pet.update()


def uninstall_from(app, key):
    folder, info = installed_pack(app.content_root, key)
    base = app.outfits.get(key, {}).get("basic") or app.chars.get(key)
    character = key if info["kind"] == "character" and belongs_to_pack(base, folder) else None
    if character and len(app.chars) == 1:
        raise ValueError("다른 캐릭터를 하나 이상 설치한 뒤 이 팩을 삭제해 주세요.")
    skins = {char: [skin for skin, art in choices.items() if belongs_to_pack(art, folder)]
             for char, choices in app.outfits.items() if char != character}
    skins = {char: keys for char, keys in skins.items() if keys}
    changed_outfits = {char for char, keys in skins.items() if app.outfit.get(char) in keys}
    affected = changed_outfits | ({character} if character else set())
    plugin = key if app.plugins.pack_folders.get(key) == folder else None

    trash = QFile(str(folder))
    if not trash.moveToTrash():
        raise OSError(f"팩을 휴지통으로 옮기지 못했어요. {trash.errorString()}")

    if app.scene and any(pet.char in affected for pet in app.scene_mem):
        app.scene_end()
    if app.group and ((plugin and app.group.get("pack_id") == plugin)
                      or any(pet.char in affected for pet in app.group["mem"])):
        app.group_break()
    for pet in list(app.buddies):
        if pet.char == character:
            app.remove(pet)
        elif pet.plugin_action and (pet.plugin_action.pack_id == plugin or pet.char in changed_outfits):
            pet.set("idle", 30)
            if pet.surface and pet.drag is None:
                pet.stand_on(pet.surface)
    removed_frames = app.plugins.unload_folder(folder)
    for cache in (app._pix, app._spix):
        for entry in [entry for entry in cache if entry[0] == character or entry[1] in removed_frames]:
            del cache[entry]
    discard_bindings(app.cfg, plugin, character)
    for char, keys in skins.items():
        for skin in keys:
            unregister_lines(f"{char}@{skin}")
    remove_skins(app, skins)
    if character:
        for skin in list(app.outfits.get(character, {})):
            unregister_lines(f"{character}@{skin}")
        unregister_lines(character)
        remove_character(app, character)
    return app.save_cfg()


def replace_pack(app, project):
    """같은 ID 팩을 새 판으로 바꿈 — 부를 친구·그룹·고른 옷·플러그인 연결은 그대로 둠"""
    key = project.id
    team = list(app.team)
    outfits = dict(app.outfit)
    groups = dict(app.cfg.get("pack_groups") or {})
    bindings = app.cfg.get(SETTINGS_KEY)
    bindings = {char: list(ids) for char, ids in bindings.items()} if isinstance(bindings, dict) else None
    uninstall_from(app, key)
    folder = install_into(app, project)
    if key in groups:
        app.cfg.setdefault("pack_groups", {})[key] = groups[key]
    if bindings is not None:
        app.cfg[SETTINGS_KEY] = {char: ids for char, ids in bindings.items() if char in app.chars}
    for char, skin in outfits.items():
        if char in app.chars and skin in app.outfits.get(char, {}) and app.outfit.get(char) != skin:
            app.apply_outfit(char, skin)
            app.cfg.setdefault("outfit", {})[char] = skin
    back = [char for char in team if char in app.roster]
    if back and back != list(app.team):
        app.set_team(back)
    app.save_cfg()
    return folder
