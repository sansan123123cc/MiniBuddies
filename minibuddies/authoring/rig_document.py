"""Storage for authoring, compact archives and installed playback.

Small projects retain their original bytes. Split only known, fixed sections.
A pack never gets to specify a path to read from the installed directory.
"""
import json


RIG_FILE = "rig/rig.json"
SECTIONS = {name: f"rig/{name}.json" for name in ("bones", "clips", "behaviors", "controls")}
SECTION_FILES = frozenset(SECTIONS.values())
ROOT_LIMIT = 64 * 1024
SECTION_LIMIT = 1024 * 1024
TOTAL_LIMIT = 2 * 1024 * 1024


def encode(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def check_sizes(sizes):
    if (sizes.get(RIG_FILE, 0) > ROOT_LIMIT or any(sizes.get(path, 0) > SECTION_LIMIT for path in SECTION_FILES)
            or sum(sizes.get(path, 0) for path in (RIG_FILE, *SECTION_FILES)) > TOTAL_LIMIT):
        raise ValueError("리깅 설정이 너무 커요. 항목별 1MB, 전체 2MB까지 저장할 수 있어요.")


def serialized(document):
    """Never mutate the editor's copy. The installed file also has a baked list."""
    source = document["source"]
    original = encode(document)
    if len(original) <= ROOT_LIMIT and not source.get("controls"):
        return {RIG_FILE: original}
    fields = [key for key in SECTIONS if key in source]
    header = {**document, "sections": fields, "source": {k: v for k, v in source.items() if k not in fields}}
    parts = {RIG_FILE: encode(header)}
    parts.update((SECTIONS[key], encode(source[key])) for key in fields)
    check_sizes({k: len(data) for k, data in parts.items()})
    return parts


def write_document(root, document):
    data = serialized(document)
    for name, content in data.items():
        (root / name).write_bytes(content)
    return data.keys()


def section_names(document):
    if not isinstance(document, dict) or not isinstance(document.get("source"), dict):
        raise ValueError("리깅 파일 형식을 확인하세요.")
    keys = document.get("sections", [])
    if (not isinstance(keys, list) or len(keys) > len(SECTIONS)
            or any(not isinstance(k, str) or k not in SECTIONS or k in document["source"] for k in keys)
            or len(set(keys)) != len(keys)):
        raise ValueError("나누어 저장한 리깅 항목을 확인하세요.")
    return keys


def read_document(read, sizes=None):
    if sizes is not None:
        check_sizes(sizes)
    try:
        header = read(RIG_FILE)
        if len(header) > ROOT_LIMIT:
            raise ValueError("리깅 기본 설정이 너무 커요.")
        result = json.loads(header)
        fields = section_names(result)
        if sizes is not None and SECTION_FILES.intersection(sizes) != {SECTIONS[k] for k in fields}:
            raise ValueError("팩의 리깅 항목과 실제 파일이 일치하지 않아요.")
        total = len(header)
        for name in fields:
            data = read(SECTIONS[name])
            total += len(data)
            if len(data) > SECTION_LIMIT or total > TOTAL_LIMIT:
                raise ValueError("리깅 설정이 너무 커요.")
            result["source"][name] = json.loads(data)
        result.pop("sections", None)
        return result
    except (KeyError, OSError, RecursionError, json.JSONDecodeError, UnicodeError) as exc:
        raise ValueError("리깅 설정 파일을 읽을 수 없어요.") from exc


def installed_document(folder):
    from minibuddies.plugins.packs import pack_file

    def read(name):
        path = pack_file(folder, name)
        limit = ROOT_LIMIT if name == RIG_FILE else SECTION_LIMIT
        if path.stat().st_size > limit:
            raise ValueError("리깅 설정 파일이 너무 커요.")
        return path.read_bytes()

    return read_document(read)
