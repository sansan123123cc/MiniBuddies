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


_TITLES = {}
_MY = {}                                          # 내 배경 폴더 — 그 .titles.json 은 다른 폴더(스팀 창작마당 등) 배경 이름에도 씀


def local_titles(base):
    """base/.titles.json — 원본 안 건드리고 표시 이름만 바꾸는 표 {id: "작품명_캐릭터명"}"""
    p = os.path.join(base or "", ".titles.json")
    m = _mtime(p)
    c = _TITLES.get(p)
    if c and c[0] == m:
        return c[1]
    try:
        d = json.load(open(p, encoding="utf-8-sig")) if m else {}
        d = {str(k): str(v) for k, v in d.items() if v} if isinstance(d, dict) else {}
    except Exception:
        d = {}
    _TITLES[p] = (m, d)
    return d


def local_removed(base):
    """base/.remove.json — 지우기로 한 배경 id 목록 (목록에 있으면 안 보이고, 펫 켤 때 휴지통으로)"""
    try:
        d = json.load(open(os.path.join(base or "", ".remove.json"), encoding="utf-8-sig"))
        return {str(x) for x in d} if isinstance(d, list) else set()
    except Exception:
        return set()


def _to_recycle(path):
    """윈도 휴지통으로 (되살릴 수 있게). 성공 True"""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    op = SHFILEOPSTRUCTW()
    op.wFunc = 3                                  # FO_DELETE
    op.pFrom = os.path.abspath(path) + "\0\0"
    op.fFlags = 0x40 | 0x10 | 0x04 | 0x400        # ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI
    try:
        r = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    except Exception:
        return False
    return r == 0 and not op.fAnyOperationsAborted and not os.path.exists(path)


def trash_removed(base):
    """.remove.json 에 적힌 배경 폴더를 휴지통으로. 못 지운 건 목록에 남겨 다음에 다시. → 지운 개수"""
    ids = local_removed(base)
    if not ids:
        return 0
    left, n = [], 0
    for i in sorted(ids):
        p = os.path.join(base, i)
        if not os.path.isdir(p):
            continue
        if _to_recycle(p):
            n += 1
        else:
            left.append(i)
    try:
        json.dump(left, open(os.path.join(base, ".remove.json"), "w", encoding="utf-8"))
    except OSError:
        pass
    return n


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
    fid = os.path.basename(folder.rstrip("\\/"))
    orig = str(d.get("title") or fid)
    return {
        "id": fid,
        "title": local_titles(os.path.dirname(folder.rstrip("\\/"))).get(fid) or local_titles(_MY.get("d")).get(fid) or orig,
        "orig_title": orig,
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
    gone = local_removed(folder)
    for n in names:
        if n.startswith(".") or n in gone:        # .engine_assets 같은 숨은 폴더·지우기로 한 배경은 빼고
            continue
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
    _MY["d"] = d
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
    hay = (item.get("title", "") + " " + item.get("orig_title", "") + " " + " ".join(item.get("tags") or [])).lower()
    return any(n and n.lower() in hay for n in names)


# ── 장면 배경용 엔진 부품 (셰이더·효과·기본 그림·파티클 설정) — 펫 폴더 안에 둠 ──
# 이 PC 에 깔린 월페이퍼 엔진에서 한 번 복사해 와서, 그 뒤엔 엔진을 지워도 장면 배경이 돌게.
# 펫 폴더(wallpapers/.engine_assets)에만 있고 업데이트·공유용(깃허브)에는 안 올라감 (엔진 쪽 파일이라).
ENGINE_PARTS = ("shaders", "effects", "materials", "particles", "models", "scripts")
ENGINE_EXT = (".json", ".frag", ".vert", ".geom", ".h", ".tex", ".tex-json", ".js")
ENGINE_VER = "1"


def engine_assets_dir(base):
    return os.path.join(my_folder(base), ".engine_assets")


def engine_assets_ready(base):
    try:
        return open(os.path.join(engine_assets_dir(base), "VERSION"), encoding="utf-8").read().strip() == ENGINE_VER
    except OSError:
        return False


def find_engine_assets(folders):
    """더한 폴더(창작마당 받은 곳) 위치로 이 PC 의 월페이퍼 엔진 assets 폴더 찾기 (없으면 None)"""
    cands = []
    for f in folders or []:
        p = os.path.abspath(f)
        for _ in range(6):
            if os.path.basename(p).lower() == "steamapps":
                cands.append(os.path.join(p, "common", "wallpaper_engine", "assets"))
                break
            p = os.path.dirname(p)
    cands += [r"C:\Program Files (x86)\Steam\steamapps\common\wallpaper_engine\assets",
              r"C:\Program Files\Steam\steamapps\common\wallpaper_engine\assets"]
    for c in cands:
        if os.path.isdir(os.path.join(c, "shaders")):
            return c
    return None


def import_engine_assets(base, src, progress=None):
    """src(엔진 assets) → 펫 폴더로 복사. 미리보기(preview) 폴더는 빼고. → 복사한 파일 수"""
    dst = engine_assets_dir(base)
    tmp = dst + ".tmp"
    if os.path.isdir(tmp):
        shutil.rmtree(tmp, ignore_errors=True)
    n = 0
    for part in ENGINE_PARTS:
        root = os.path.join(src, part)
        if not os.path.isdir(root):
            continue
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x.lower() not in ("preview", "editor")]
            rel = os.path.relpath(d, src)
            for fn in files:
                if not fn.lower().endswith(ENGINE_EXT):
                    continue
                os.makedirs(os.path.join(tmp, rel), exist_ok=True)
                shutil.copy2(os.path.join(d, fn), os.path.join(tmp, rel, fn))
                n += 1
                if progress and n % 200 == 0:
                    progress(n)
    with open(os.path.join(tmp, "VERSION"), "w", encoding="utf-8") as f:
        f.write(ENGINE_VER)
    if os.path.isdir(dst):
        shutil.rmtree(dst, ignore_errors=True)
    os.replace(tmp, dst)
    return n


def is_workshop(folder):
    p = os.path.normcase(os.path.abspath(folder)).replace("/", "\\")
    return p.rstrip("\\").endswith("\\workshop\\content\\431960")


def copy_to_workshop(base, folders, progress=None):
    """펫 폴더로 옮겨 왔던 창작마당 배경(번호 폴더)을 월페이퍼 엔진 폴더에 다시 복사 — 펫 쪽 것은 그대로 둠 (서로 따로).
    이미 거기 있으면 건너뜀. → (복사한 수, 실패 [(이름, 이유)])"""
    src_root = my_folder(base)
    ws = next((f for f in folders or [] if is_workshop(f) and os.path.isdir(f)), None)
    if not ws:
        return 0, []
    done, failed = 0, []
    for n in sorted(os.listdir(src_root)):
        src = os.path.join(src_root, n)
        if not n.isdigit() or not os.path.isfile(os.path.join(src, "project.json")):
            continue
        dst = os.path.join(ws, n)
        if os.path.exists(dst):
            continue
        tmp = os.path.join(ws, "." + n + ".part")       # 점으로 시작 → 복사 중엔 펫·엔진 목록에 안 잡힘
        try:
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.copytree(src, tmp)
            os.replace(tmp, dst)
            done += 1
            if progress:
                progress(done)
        except Exception as e:
            shutil.rmtree(tmp, ignore_errors=True)
            failed.append((n, str(e)))
    return done, failed


def copy_from_workshop(base, folders, skip=()):
    """월페이퍼 엔진 폴더의 배경(번호 폴더)을 펫 폴더에도 복사 — 둘이 따로 갖게. 이미 있거나 skip 이면 건너뜀"""
    dst_root = my_folder(base)
    ws = next((f for f in folders or [] if is_workshop(f) and os.path.isdir(f)), None)
    if not ws:
        return 0, []
    gone = set(skip) | local_removed(dst_root)
    done, failed = 0, []
    for n in sorted(os.listdir(ws)):
        src = os.path.join(ws, n)
        if not n.isdigit() or n in gone or not os.path.isfile(os.path.join(src, "project.json")):
            continue
        dst = os.path.join(dst_root, n)
        if os.path.exists(dst):
            continue
        tmp = os.path.join(dst_root, "." + n + ".part")
        try:
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.copytree(src, tmp)
            os.replace(tmp, dst)
            done += 1
        except Exception as e:
            shutil.rmtree(tmp, ignore_errors=True)
            failed.append((n, str(e)))
    return done, failed


def restore_from_recycle(deleted_from, folders, ids):
    """휴지통에서 deleted_from 에서 지운 ids 폴더를 월페이퍼 엔진 폴더로 꺼냄 (윈도우만) → 꺼낸 수"""
    ws = next((f for f in folders or [] if is_workshop(f) and os.path.isdir(f)), None)
    if os.name != "nt" or not ws:
        return 0
    import subprocess
    ps = r"""
$from = $env:MB_FROM.TrimEnd('\'); $to = $env:MB_TO; $ids = $env:MB_IDS -split ','
$rb = (New-Object -ComObject Shell.Application).Namespace(10); $n = 0
foreach ($i in @($rb.Items())) {
  $orig = ($rb.GetDetailsOf($i, 1)).TrimEnd('\')
  if ($orig -ieq $from -and $ids -contains $i.Name) {
    $dst = Join-Path $to $i.Name
    if (-not (Test-Path -LiteralPath $dst)) { try { Move-Item -LiteralPath $i.Path -Destination $dst -ErrorAction Stop; $n++ } catch {} }
  }
}
$n"""
    env = dict(os.environ, MB_FROM=os.path.abspath(deleted_from), MB_TO=os.path.abspath(ws), MB_IDS=",".join(ids))
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=600,
                             env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        return int(out.split()[-1]) if out else 0
    except Exception:
        return 0


def move_workshop(base, folders, progress=None):
    """창작마당(월페이퍼 엔진)에서 받은 배경 폴더들을 펫 배경 폴더로 옮김. 이름(번호) 그대로라 설정은 안 바뀜.
    → (옮긴 수, 건너뛴 수, 실패 [(이름, 이유)])"""
    dst_root = my_folder(base)
    os.makedirs(dst_root, exist_ok=True)
    moved, skipped, failed = 0, 0, []
    for ws in folders or []:
        if not is_workshop(ws) or not os.path.isdir(ws):
            continue
        for n in sorted(os.listdir(ws)):
            src = os.path.join(ws, n)
            if not os.path.isdir(src) or not os.path.isfile(os.path.join(src, "project.json")):
                continue
            dst = os.path.join(dst_root, n)
            if os.path.exists(dst):
                skipped += 1
                continue
            try:
                try:
                    os.rename(src, dst)                     # 같은 드라이브면 바로
                except OSError as e:
                    if getattr(e, "winerror", None) == 17 or getattr(e, "errno", None) == 18:   # 다른 드라이브 → 복사 후 지움
                        shutil.copytree(src, dst + ".part")
                        os.replace(dst + ".part", dst)
                        shutil.rmtree(src, ignore_errors=True)
                    elif getattr(e, "winerror", None) == 5 or isinstance(e, PermissionError):   # Program Files 처럼 못 빼는 곳 → 복사만 (원본은 그대로)
                        shutil.copytree(src, dst + ".part")
                        os.replace(dst + ".part", dst)
                    else:
                        raise
                moved += 1
                if progress:
                    progress(moved)
            except Exception as e:
                shutil.rmtree(dst + ".part", ignore_errors=True)
                failed.append((n, str(e)))
    return moved, skipped, failed
