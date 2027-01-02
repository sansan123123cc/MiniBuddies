"""Download and apply application and character updates."""

import json
import os
import shutil
import time
from minibuddies.catalog import SQUADS
from minibuddies.runtime import BASE


# ── 자동 업데이트: GitHub 비공개 저장소의 manifest.json 과 비교해 바뀐 파일만 받아 옴 ──
#   manifest.json : 올리는 쪽(tools/publish.py)이 만듦 {"build", "version", "repo", "branch", "files": {경로: sha256}}
#   update.json   : 이 컴퓨터 전용 {"token": 읽기 전용 토큰, "auto": true} — 저장소에는 안 올라감
UPD_KEEP = {"settings.json", "update.json", "ask.log", "대화기록.txt", "manifest.json", "crash.log", "crash.log.old"}
UPD_KEEP_DIR = ("claude_history/", "브리핑/", "wallpapers/")      # 쓰는 사람의 기록·배경 — 받지도 지우지도 않음

def upd_path(name):
    return os.path.join(BASE, name)

def upd_load(name):
    try:
        with open(upd_path(name), encoding="utf-8") as source:
            return json.load(source)
    except Exception:
        return {}

def upd_save_cfg(d):
    tmp = upd_path("update.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, upd_path("update.json"))

def upd_sha(path):
    import hashlib
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for blk in iter(lambda: f.read(1 << 20), b""):
                h.update(blk)
    except OSError:
        return None
    return h.hexdigest()

def upd_get(repo, rel, token, ref="main", timeout=30):
    """저장소 파일 1개를 그대로(raw) 받아 옴 — 토큰 있으면 비공개 저장소(API), 없으면 공개 배포 저장소(raw)"""
    import urllib.request, urllib.parse
    if token:
        url = "https://api.github.com/repos/%s/contents/%s?ref=%s" % (repo, urllib.parse.quote(rel, safe="/"),
                                                                     urllib.parse.quote(ref))
        req = urllib.request.Request(url, headers={"Accept": "application/vnd.github.raw",
                                                   "User-Agent": "stellive-pet",
                                                   "X-GitHub-Api-Version": "2022-11-28"})
        req.add_header("Authorization", "Bearer " + token)
    else:
        url = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, urllib.parse.quote(ref, safe=""),
                                                              urllib.parse.quote(rel, safe="/"))
        req = urllib.request.Request(url, headers={"User-Agent": "stellive-pet", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

# ── 캐릭터 골라 받기: update.json 의 "chars" (없으면 = 전부 받는 예전 방식) ──
def upd_group(rel):
    """파일 → 어느 캐릭터 것인지 (chars/ 밖이면 None = 늘 받는 본체, '@squad:<그룹>' = 합동 장면)"""
    if not rel.startswith("chars/"):
        return None
    p = rel.split("/")
    if len(p) < 3:
        return None
    d = p[1]
    if d.startswith("_scenes_"):
        return "@squad:" + d[8:]
    if d == "_doro_motion":
        return "dorothy"
    if d.startswith("_"):
        return None
    return d.split("@")[0]

def upd_selected(files=None):
    """None = 전부, 아니면 받을 캐릭터 이름 set.
    고른 뒤에 새로 나온 캐릭터는 자동으로 받음 (예전엔 고르기 목록에 없던 새 캐릭터가 안 받아지고 지워졌음).
    '그때 있던 캐릭터' = chars_known (고를 때 저장) · 없으면 지금 깔린 manifest 의 캐릭터"""
    uc = upd_load("update.json")
    v = uc.get("chars")
    if v is None:
        return None
    sel = set(v)
    if files:
        known = uc.get("chars_known")
        if known is None:
            known = upd_all_chars(upd_load("manifest.json").get("files", {}))
        sel |= set(upd_all_chars(files)) - set(known)
    return sel

def upd_wanted(rel, sel):
    if sel is None:
        return True
    g = upd_group(rel)
    if g is None:
        return True
    if g.startswith("@squad:"):                      # 합동 장면은 그 그룹 멤버를 다 골랐을 때만
        mem = SQUADS.get(g[7:], [])
        return bool(mem) and all(m in sel for m in mem)
    return g in sel

def upd_all_chars(files):
    return sorted({g for g in map(upd_group, files) if g and not g.startswith("@")})

def upd_installed():
    """지금 깔려 있는 캐릭터 (그림 0.png 가 있는 폴더 기준)"""
    out = set()
    try:
        for d in os.listdir(upd_path("chars")):
            if not d.startswith("_") and os.path.exists(os.path.join(upd_path("chars"), d, "0.png")):
                out.add(d.split("@")[0])
    except OSError:
        pass
    return out

def upd_missing(files):
    """받아야 하는데 컴퓨터에 없는 파일 수 (고르기 적용이 중간에 끊겼거나 안 됐을 때)"""
    if not files:
        return 0
    sel = upd_selected(files)
    return sum(1 for rel in files if rel not in UPD_KEEP and not rel.startswith(("..",) + UPD_KEEP_DIR) and not os.path.isabs(rel)
               and upd_wanted(rel, sel) and not os.path.exists(upd_path(rel)))

def upd_fetch_manifest():
    """저장소의 최신 manifest (버전 비교 없이). 못 받으면 내 manifest"""
    local, cfg = upd_load("manifest.json"), upd_load("update.json")
    repo = cfg.get("repo") or local.get("repo")
    branch = cfg.get("branch") or local.get("branch") or "main"
    try:
        remote = json.loads(upd_get(repo, "manifest.json", cfg.get("token"), branch).decode("utf-8"))
        remote.setdefault("repo", repo); remote.setdefault("branch", branch)
        return remote
    except Exception:
        return local if local.get("files") else None

def upd_check():
    """(새 manifest 또는 None, 안내 문구)"""
    import urllib.error
    local, cfg = upd_load("manifest.json"), upd_load("update.json")
    repo = cfg.get("repo") or local.get("repo")
    branch = cfg.get("branch") or local.get("branch") or "main"
    if not repo:
        return None, "저장소 정보가 없어요 (설치 프로그램으로 깔면 자동으로 채워져요)"
    try:
        remote = json.loads(upd_get(repo, "manifest.json", cfg.get("token"), branch).decode("utf-8"))
    except urllib.error.HTTPError as e:
        h = e.headers or {}
        if e.code in (403, 429) and (h.get("x-ratelimit-remaining") == "0" or h.get("retry-after")):
            try:
                mins = max(1, int((int(h.get("x-ratelimit-reset") or 0) - time.time()) / 60) + 1)
            except Exception:
                mins = 60
            return None, "GitHub 요청 한도에 걸렸어요 — 약 %d분 뒤에 다시 해 주세요 (토큰 문제 아님)" % mins
        if e.code in (401, 403):
            return None, "토큰이 틀렸거나 만료됐어요 (환경설정 › 업데이트에서 새 토큰 넣기)"
        if e.code == 404:
            return None, "저장소를 못 찾았어요 (이름 또는 토큰 권한 확인)"
        return None, f"업데이트 확인 실패 (HTTP {e.code})"
    except Exception as e:
        return None, f"업데이트 확인 실패 ({type(e).__name__})"
    remote.setdefault("repo", repo); remote.setdefault("branch", branch)
    if int(remote.get("build", 0)) <= int(local.get("build", 0)):
        miss = upd_missing(remote.get("files", {}))
        if miss:                                       # 버전은 같아도 고른 캐릭터 파일이 빠져 있으면 채워 받기
            return remote, "빠진 친구 파일 %d개 받기" % miss
        return None, "최신 버전이에요 (v%s)" % (local.get("version") or local.get("build") or "?")
    return remote, "새 버전 v%s 있음" % remote.get("version", remote.get("build"))

UPD_BULK = 3000         # 이만큼 넘게 바뀌면 묶음(zip, 저장소 통째 1GB+) 한 번으로 받기 — 그보다 적으면 하나씩이 더 빠름

def _prog(progress, d, t, unit=None):
    if not progress:
        return
    try:
        progress(d, t, unit) if unit else progress(d, t)
    except TypeError:
        progress(d, t)

def upd_bulk(remote, need, stage, token, progress=None):
    """저장소 묶음(zipball)을 한 번에 받아 필요한 파일만 꺼내 stage 에 둠 — GitHub 요청 1~2번이면 끝"""
    import urllib.request, urllib.parse, zipfile, hashlib
    files = remote.get("files", {})
    left = [r for r in need if upd_sha(os.path.join(stage, r)) != files[r]]
    if not left:
        return 0
    os.makedirs(stage, exist_ok=True)
    zp = os.path.join(stage, "_bundle.zip")
    url = "https://api.github.com/repos/%s/zipball/%s" % (remote["repo"], urllib.parse.quote(remote.get("branch", "main")))
    req = urllib.request.Request(url, headers={"User-Agent": "stellive-pet", "X-GitHub-Api-Version": "2022-11-28",
                                               "Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=120) as r, open(zp + ".part", "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got, last = 0, 0
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b); got += len(b)
            if got - last >= (8 << 20):
                last = got
                _prog(progress, got >> 20, max(total, got) >> 20, "MB")
    os.replace(zp + ".part", zp)
    want, n = set(left), 0
    try:
        with zipfile.ZipFile(zp) as z:
            for info in z.infolist():
                rel = info.filename.split("/", 1)[1] if "/" in info.filename else ""
                if rel not in want:
                    continue
                data = z.read(info)
                if hashlib.sha256(data).hexdigest() != files[rel]:
                    continue                           # 묶음이 그새 바뀌었으면 이 파일만 따로 받음
                out = os.path.join(stage, rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as f:
                    f.write(data)
                n += 1
                if n % 200 == 0:
                    _prog(progress, n, len(left))
    finally:
        try:
            os.remove(zp)
        except OSError:
            pass
    return n

def upd_apply(remote, progress=None):
    """바뀐 파일만 받아서 교체. 받기를 전부 끝낸 뒤에 한꺼번에 바꿔서, 중간에 끊겨도 펫이 망가지지 않음"""
    return upd_swap(remote, upd_fetch(remote, progress))

def upd_fetch(remote, progress=None):
    """바뀐 파일을 받아만 둠(_update_tmp) — 지금 도는 펫은 그대로. 돌려주는 값: 바꿀 파일 목록"""
    from concurrent.futures import ThreadPoolExecutor
    token = upd_load("update.json").get("token")
    files = remote.get("files", {})
    if not upd_sane(files):
        raise RuntimeError("받은 목록이 온전하지 않아요 — 다음에 다시 확인할게요")
    sel = upd_selected(files)
    need = []
    for rel, sha in files.items():
        if rel in UPD_KEEP or rel.startswith(("..",) + UPD_KEEP_DIR) or os.path.isabs(rel):
            continue
        if not upd_wanted(rel, sel):                   # 고르지 않은 캐릭터는 안 받음
            continue
        if upd_sha(upd_path(rel)) != sha:
            need.append(rel)
    stage = upd_path("_update_tmp")          # 지난번에 받다 만 파일은 그대로 두고 이어 받기 (처음부터 다시 받으면 GitHub 요청 한도에 걸림)
    done = [0]
    import threading as _th, urllib.error as _ue
    stop = _th.Event()

    def fetch(rel):
        out = os.path.join(stage, rel)
        if upd_sha(out) == files[rel]:                 # 이미 받아 둔 파일
            done[0] += 1
            if progress:
                progress(done[0], len(need))
            return
        if stop.is_set():
            raise RuntimeError("중단")
        data, why = None, ""
        for wait in (0, 2, 5, 12, 25):
            if wait:
                time.sleep(wait)
            try:
                data = upd_get(remote["repo"], rel, token, remote.get("branch", "main"), timeout=60)
                break
            except _ue.HTTPError as e:
                why = "HTTP %s" % e.code
                left = e.headers.get("x-ratelimit-remaining") if e.headers else None
                if e.code in (403, 429) and (left == "0" or e.headers.get("retry-after")):
                    try:
                        mins = max(1, int((int(e.headers.get("x-ratelimit-reset") or 0) - time.time()) / 60) + 1)
                    except Exception:
                        mins = 60
                    stop.set()
                    raise RuntimeError("GitHub 요청 한도에 걸렸어요 — 약 %d분 뒤 다시 하면 받던 데서 이어 받아요" % mins)
                if e.code in (401, 404):
                    break
            except Exception as e:
                why = type(e).__name__
            data = None
        if data is None:
            raise RuntimeError("받기 실패 (%s): %s" % (why or "?", rel))
        import hashlib
        if hashlib.sha256(data).hexdigest() != files[rel]:
            raise RuntimeError("파일이 손상됨: " + rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)
        done[0] += 1
        if progress:
            progress(done[0], len(need))

    if token and len(need) >= UPD_BULK:                # 많이 바뀌었으면 저장소를 한 번에 통째로 받아서 꺼냄 (파일마다 요청하면 한도에 걸림)
        try:
            upd_bulk(remote, need, stage, token, progress)
        except Exception as e:
            print("update bulk fallback:", e)
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(fetch, need))
    return need

def _upd_replace(src, dst):
    """파일 하나 바꾸기 — 백신 등이 잠깐 잡고 있으면 조금 기다렸다 다시"""
    for wait in (0.2, 0.8, 2.0, None):
        try:
            return os.replace(src, dst)
        except PermissionError:
            if wait is None:
                raise
            time.sleep(wait)

def upd_sane(files):
    """온전한 목록인지: 본체가 빠졌거나 지금보다 확 줄었으면 반쯤 받은 것 → 그대로 믿으면 깔린 파일을 다 지우게 됨"""
    code = lambda fs: sum(1 for f in fs if not f.startswith("chars/"))
    old = code(upd_load("manifest.json").get("files", {}))
    return old < 20 or "buddies.py" in files and "minibuddies/app.py" in files and code(files) >= old * .5


def upd_swap(remote, need):
    """받아 둔 파일로 한꺼번에 바꿈 (바꾼 뒤엔 꼭 다시 켤 것)"""
    if not upd_sane(remote.get("files", {})):
        raise RuntimeError("받은 목록이 온전하지 않아요 — 다음에 다시 확인할게요")
    upd_ready_clear()                                  # 표식부터 지움: 바꾸다 멈춰도 켤 때마다 되풀이하지 않게
    files = remote.get("files", {})
    sel = upd_selected(files)
    stage = upd_path("_update_tmp")
    for rel in need:                                   # 다 받았으면 한꺼번에 교체
        dst = upd_path(rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        _upd_replace(os.path.join(stage, rel), dst)
    old = upd_load("manifest.json").get("files", {})
    for rel in old:                                    # 새 버전에서 빠진 파일 정리
        if rel not in files and rel not in UPD_KEEP and not rel.startswith(("..",) + UPD_KEEP_DIR):
            try:
                os.remove(upd_path(rel))
            except OSError:
                pass
    if sel is not None:                                # 고르기에서 뺀 캐릭터는 폴더째 지움
        try:
            for d in os.listdir(upd_path("chars")):
                g = upd_group("chars/%s/x" % d)
                if g and not upd_wanted("chars/%s/x" % d, sel):
                    shutil.rmtree(os.path.join(upd_path("chars"), d), ignore_errors=True)
        except OSError:
            pass
    shutil.rmtree(stage, ignore_errors=True)
    tmp = upd_path("manifest.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(remote, f, ensure_ascii=False, indent=0)
    os.replace(tmp, upd_path("manifest.json"))
    return len(need)


# ── 받아만 두기: 새 버전을 _update_tmp 에 받아 놓고, 펫이 꺼졌다 켜져도 되는 때(자리 비움·다음에 켤 때)에 바꿈 ──
UPD_READY = "_update_ready.json"        # {"remote": 새 manifest, "need": [바꿀 파일], "since": 처음 받아 둔 시각, "asked": 물어봤는지}

def upd_ready_clear():
    try:
        os.remove(upd_path(UPD_READY))
    except OSError:
        pass

def upd_ready_save(remote, need, since=None, asked=False):
    d = {"remote": remote, "need": list(need), "since": since or time.time(), "asked": bool(asked)}
    tmp = upd_path(UPD_READY + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, upd_path(UPD_READY))
    return d

def upd_ready_load(check=True):
    """받아 둔 새 버전. check 면 파일이 온전한지(해시)까지 보고, 못 쓰면 표식을 지우고 None"""
    d = upd_load(UPD_READY)
    if not d:
        return None
    try:
        remote, need = d["remote"], d["need"]
        files = remote["files"]
        new, now = int(remote.get("build", 0)), int(upd_load("manifest.json").get("build", 0))
        ok = (new > now or (new == now and bool(need))) and all(r in files for r in need)     # 이미 바꾼 것·더 옛날 것은 버림
        if ok and check:
            stage = upd_path("_update_tmp")
            ok = all(upd_sha(os.path.join(stage, r)) == files[r] for r in need)
    except Exception:
        ok = False
    if not ok:
        upd_ready_clear()
        return None
    return d

def upd_drops_code(remote):
    """새 버전에서 빠지는 파이썬 파일이 있는지 (있으면 바꾼 뒤 다시 켜야 함)"""
    new = remote.get("files", {})
    return any(r.endswith(".py") and r not in new for r in upd_load("manifest.json").get("files", {}))
