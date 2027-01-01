"""캐릭터 목록 한 파일 (기획안 4탄 ④ — 켜는 속도).

켤 때마다 캐릭터 폴더 180개의 meta.json·name.txt(파일 356개)를 전부 열면, 부팅 직후처럼 디스크가 식어 있을 때
그것만 수십 초가 걸림(백신이 파일마다 검사). 읽은 내용을 %APPDATA%\\DesktopPet\\chars_index.json 한 파일에 모아 두고,
다음부터는 파일을 열지 않고 수정 시각·크기만 보고 바뀐 폴더만 다시 읽음.
이 파일은 지워져도 됨(다음에 켤 때 다시 만듦). 깨졌거나 형식이 바뀌면 버리고 새로 읽음.
"""

import json
import os
from tempfile import NamedTemporaryFile

from minibuddies.runtime import MCP_HOME

VERSION = 1
EXTRA = ("speed", "cycle_size", "cycle_marks", "stay", "touch_rest", "touch_toggle", "walk_ticks", "cell")


def index_path():
    return os.path.join(MCP_HOME, "chars_index.json")


def _stamp(path):
    try:
        s = os.stat(path)
        return [s.st_mtime_ns, s.st_size]
    except OSError:
        return None


def _read(d, name):
    """폴더 하나를 직접 읽음 → (json 으로 그대로 저장할 수 있는 내용, 다 읽었는지)"""
    ok = True
    out = {"frames": {}, "rope": {}, "scale": 1.0, "cycles": {}, "extra": {}, "label": name}
    try:
        with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
            raw = json.load(f)
        frames = {str(int(k)): v for k, v in raw["frames"].items()}
        cycles = {k: [int(f) for f in v] for k, v in (raw.get("cycles") or {}).items()
                  if isinstance(v, list) and v and all(str(f).isdigit() for f in v)}
        out.update(frames=frames, rope=raw.get("rope", {}), scale=float(raw.get("scale", 1.0)), cycles=cycles,
                   extra={k: raw[k] for k in EXTRA if k in raw})
    except FileNotFoundError:
        pass
    except Exception:
        ok = False                                  # 쓰는 중이거나 깨진 파일은 기억해 두지 않음 (다음에 다시 읽게)
    try:
        with open(os.path.join(d, "name.txt"), encoding="utf-8") as f:
            out["label"] = f.read().strip()
    except FileNotFoundError:
        pass
    except Exception:
        ok = False
    return out, ok


def _load(root):
    try:
        with open(index_path(), encoding="utf-8") as f:
            data = json.load(f)
        if data.get("v") == VERSION and data.get("root") == root and isinstance(data.get("chars"), dict):
            return data["chars"]
    except Exception:
        pass
    return {}


def _save(root, chars):
    tmp = None
    try:
        os.makedirs(MCP_HOME, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=MCP_HOME, prefix="chars_index-", suffix=".tmp", delete=False) as f:
            tmp = f.name
            json.dump({"v": VERSION, "root": root, "chars": chars}, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, index_path())
    except OSError:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def read_chars(chars_dir):
    """[(이름, 폴더, 내용)] 이름 순, 그리고 새로 읽은 폴더 수"""
    root = os.path.abspath(chars_dir)
    old, new, out, fresh = _load(root), {}, [], 0
    for name in sorted(os.listdir(chars_dir)):
        if name.startswith("_"):
            continue
        d = os.path.join(chars_dir, name)
        if not os.path.exists(os.path.join(d, "0.png")):
            continue
        stamp = [_stamp(os.path.join(d, "meta.json")), _stamp(os.path.join(d, "name.txt"))]
        rec = old.get(name)
        if isinstance(rec, dict) and rec.get("s") == stamp and isinstance(rec.get("d"), dict):
            data = rec["d"]
            new[name] = rec
        else:
            data, ok = _read(d, name)
            fresh += 1
            if ok:
                new[name] = {"s": stamp, "d": data}
        out.append((name, d, data))
    if fresh or set(new) != set(old):
        _save(root, new)
    return out, fresh
