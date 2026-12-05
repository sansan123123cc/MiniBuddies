"""배경 목록: 월페이퍼 엔진 창작마당 폴더(읽기만) + 내 배경 폴더 + 직접 더한 파일.

항목 = {"id", "title", "type", "path"(틀 파일), "folder", "preview", "tags", "src", "props", "project"}
type: video · image · gif · web · scene · application
"""

import json
import os
import re
import shutil

VIDEO = (".mp4", ".webm", ".mov", ".mkv", ".m4v", ".avi", ".wmv")
IMAGE = (".png", ".jpg", ".jpeg", ".bmp", ".webp")
GIF = (".gif",)
WE_APP = "431960"


def steam_paths():
    """스팀 라이브러리 폴더들 (레지스트리 + libraryfolders.vdf). 윈도우가 아니면 빈 목록"""
    roots = []
    try:
        import winreg
        for hive, key in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                          (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam")):
            try:
                with winreg.OpenKey(hive, key) as k:
                    for name in ("SteamPath", "InstallPath"):
                        try:
                            roots.append(os.path.normpath(winreg.QueryValueEx(k, name)[0]))
                        except OSError:
                            pass
            except OSError:
                pass
    except ImportError:
        pass
    for guess in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
        roots.append(guess)
    libs = []
    for r in roots:
        if r and os.path.isdir(r) and r not in libs:
            libs.append(r)
        vdf = os.path.join(r or "", "steamapps", "libraryfolders.vdf")
        try:
            for m in re.finditer(r'"path"\s+"([^"]+)"', open(vdf, encoding="utf-8", errors="ignore").read()):
                p = os.path.normpath(m.group(1).replace("\\\\", "\\"))
                if os.path.isdir(p) and p not in libs:
                    libs.append(p)
        except OSError:
            pass
    return libs


def find_engine(extra=None):
    """(엔진 폴더 또는 None, [창작마당 폴더들])"""
    engine, workshops = None, []
    for lib in ([extra] if extra else []) + steam_paths():
        if not lib:
            continue
        e = os.path.join(lib, "steamapps", "common", "wallpaper_engine")
        if engine is None and os.path.isdir(e):
            engine = e
        w = os.path.join(lib, "steamapps", "workshop", "content", WE_APP)
        if os.path.isdir(w) and w not in workshops:
            workshops.append(w)
    return engine, workshops


def engine_exe(engine):
    if not engine:
        return None
    for n in ("wallpaper64.exe", "wallpaper32.exe"):
        p = os.path.join(engine, n)
        if os.path.exists(p):
            return p
    return None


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
        "src": "we",
        "props": props if isinstance(props, dict) else {},
        "project": pj,
    }


def file_item(path, src="my"):
    t = _type_of(path)
    if not t:
        return None
    return {"id": "file:" + os.path.normcase(os.path.abspath(path)), "title": os.path.basename(path), "type": t,
            "path": path, "folder": os.path.dirname(path), "preview": path if t in ("image", "gif") else "",
            "tags": [], "src": src, "props": {}, "project": ""}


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
                    it["src"] = src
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
    """→ (항목 목록, 엔진 폴더 또는 None)"""
    wcfg = cfg.get("wallpaper") or {}
    engine, workshops = find_engine(wcfg.get("steam_dir"))
    items = []
    seen = set()
    for w in workshops:
        try:
            for n in sorted(os.listdir(w)):
                p = os.path.join(w, n)
                if os.path.isdir(p):
                    it = read_project(p)
                    if it and it["id"] not in seen:
                        seen.add(it["id"]); items.append(it)
        except OSError:
            pass
    for it in scan_folder(my_folder(base), "my"):
        items.append(it)
    for extra in wcfg.get("folders") or []:
        items += scan_folder(extra, "my")
    return items, engine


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
