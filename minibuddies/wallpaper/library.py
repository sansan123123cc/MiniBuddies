"""배경 목록: 내 배경 폴더 + 직접 더한 폴더·파일. (다른 프로그램과는 연결 없음 —
폴더 안에 project.json 이 든 하위 폴더가 있으면 그 묶음 형식도 읽어 줌)

항목 = {"id", "title", "type", "path"(틀 파일), "folder", "preview", "tags", "src", "props", "project"}
type: video · image · gif · web · scene · application
"""

import json
import os
import shutil

VIDEO = (".mp4", ".webm", ".mov", ".mkv", ".m4v", ".avi", ".wmv")
IMAGE = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
GIF = (".gif",)


def _type_of(path):
    low = path.lower()
    if low.endswith(VIDEO):
        return "video"
    if low.endswith(GIF):
        return "gif"
    if low.endswith(IMAGE):
        return "image"
    if low.endswith((".html", ".htm")):
        return "web"
    return None


def read_project(folder):
    """월페이퍼 엔진 project.json → 항목 (못 읽으면 None)"""
    pj = os.path.join(folder, "project.json")
    try:
        d = json.load(open(pj, encoding="utf-8-sig"))
    except Exception:
        return None
    t = str(d.get("type") or "").lower()
    f = d.get("file") or ""
    if not t:
        t = _type_of(f) or ("scene" if os.path.exists(os.path.join(folder, "scene.pkg")) else "")
    if t not in ("video", "web", "scene", "application"):
        t = _type_of(f) or t or "scene"
    prev = d.get("preview") or ""
    props = ((d.get("general") or {}).get("properties") or {})
    return {
        "id": os.path.basename(folder.rstrip("\\/")),
        "title": str(d.get("title") or os.path.basename(folder)),
        "type": t,
        "path": os.path.join(folder, f) if f else "",
        "folder": folder,
        "preview": os.path.join(folder, prev) if prev and os.path.exists(os.path.join(folder, prev)) else "",
        "tags": [str(x) for x in (d.get("tags") or [])],
        "src": "folder",
        "props": props if isinstance(props, dict) else {},
        "project": pj,
        "mtime": _mtime(folder),
    }


def _mtime(p):
    try:
        return os.path.getmtime(p)
    except OSError:
        return 0


def file_item(path, src="my"):
    t = _type_of(path)
    if not t:
        return None
    return {"id": "file:" + os.path.normcase(os.path.abspath(path)), "title": os.path.basename(path), "type": t,
            "path": path, "folder": os.path.dirname(path), "preview": path if t in ("image", "gif") else "",
            "tags": [], "src": src, "props": {}, "project": "", "mtime": _mtime(path)}


def scan_folder(folder, src="my", depth=2):
    """폴더 안 동영상·그림·GIF + (월페이퍼 엔진식 project.json 하위 폴더)"""
    out = []
    if not folder or not os.path.isdir(folder):
        return out
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    for n in names:
        p = os.path.join(folder, n)
        if os.path.isdir(p):
            if os.path.exists(os.path.join(p, "project.json")):
                it = read_project(p)
                if it:
                    if src == "my":
                        it["src"] = "my"
                    out.append(it)
            elif depth > 0:
                out += scan_folder(p, src, depth - 1)
        else:
            it = file_item(p, src)
            if it:
                out.append(it)
    return out


def my_folder(base):
    d = os.path.join(base, "wallpapers")
    os.makedirs(d, exist_ok=True)
    return d


def add_file(base, path):
    """파일을 내 배경 폴더로 복사 (원본을 지워도 남게) → 항목"""
    if not _type_of(path):
        return None
    dst_dir = my_folder(base)
    dst = os.path.join(dst_dir, os.path.basename(path))
    if os.path.normcase(os.path.abspath(path)) != os.path.normcase(os.path.abspath(dst)):
        stem, ext = os.path.splitext(dst)
        k = 2
        while os.path.exists(dst):
            dst = f"{stem} ({k}){ext}"; k += 1
        shutil.copy2(path, dst)
    return file_item(dst)


def scan_all(base, cfg):
    """→ 항목 목록 (내 배경 폴더 + 더한 폴더들)"""
    wcfg = cfg.get("wallpaper") or {}
    items, seen = [], set()
    for folder, src in [(my_folder(base), "my")] + [(f, "folder") for f in (wcfg.get("folders") or [])]:
        for it in scan_folder(folder, src):
            if it["id"] not in seen:
                seen.add(it["id"]); items.append(it)
    return items


def default_props(item):
    """project.json properties → {키: 값}"""
    out = {}
    for k, v in (item.get("props") or {}).items():
        if isinstance(v, dict) and "value" in v:
            out[k] = v["value"]
    return out


def mentions(item, names):
    """제목·태그에 고른 친구 이름이 들어 있나 (어울리는 배경 먼저)"""
    hay = (item.get("title", "") + " " + " ".join(item.get("tags") or [])).lower()
    return any(n and n.lower() in hay for n in names)
