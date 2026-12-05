"""내 배경 저장소 (클라우드플레어 R2, 내 PC끼리만) — devkit/walls_worker.js 와 짝

설정은 배경 폴더의 .cloud.json {"url": "...", "key": "..."} (이 PC에만 있음, 깃허브에 안 올라감)
올릴 목록: .cloud_push.json ["배경 id", ...] — 펫 켤 때 올리고, 다 올린 id 는 목록에서 빠짐
받기: 저장소에 있는데 이 PC에 없는 배경은 펫 켤 때 받음 (.remove.json 에 있는 건 안 받음)
"""

import json
import os
import urllib.parse
import urllib.request

PART = 50 * 1024 * 1024        # 큰 파일은 50MB씩 나눠 올림
SINGLE = 90 * 1024 * 1024      # 이보다 작으면 한 번에


def conf(base):
    try:
        d = json.load(open(os.path.join(base, ".cloud.json"), encoding="utf-8-sig"))
        if d.get("url") and d.get("key"):
            return d["url"].rstrip("/"), d["key"]
    except Exception:
        pass
    return None


def _req(c, method, path, data=None, headers=None, timeout=600):
    url, key = c
    h = {"x-wall-key": key, "user-agent": "MiniBuddies"}
    h.update(headers or {})
    r = urllib.request.Request(url + path, data=data, method=method, headers=h)
    return urllib.request.urlopen(r, timeout=timeout)


def _j(c, method, path, data=None, headers=None):
    with _req(c, method, path, data, headers) as r:
        return json.loads(r.read().decode("utf-8"))


def remote_list(c):
    """{id: {rel: size}}"""
    out = {}
    for o in _j(c, "GET", "/list").get("items", []):
        parts = o["key"].split("/", 2)
        if len(parts) == 3:
            out.setdefault(parts[1], {})[parts[2]] = o["size"]
    return out


def _files(folder):
    for root, _dirs, names in os.walk(folder):
        for n in names:
            p = os.path.join(root, n)
            yield os.path.relpath(p, folder).replace("\\", "/"), p


def _q(s):
    return urllib.parse.quote(s, safe="")


def upload_file(c, key, path):
    size = os.path.getsize(path)
    if size < SINGLE:
        with open(path, "rb") as f:
            _j(c, "PUT", "/f/" + urllib.parse.quote(key), f.read(), {"content-type": "application/octet-stream"})
        return
    up = _j(c, "POST", "/mpu/create?key=" + _q(key), b"")["uploadId"]
    parts = []
    try:
        with open(path, "rb") as f:
            n = 1
            while True:
                chunk = f.read(PART)
                if not chunk:
                    break
                r = _j(c, "PUT", "/mpu/part?key=%s&id=%s&n=%d" % (_q(key), _q(up), n), chunk,
                       {"content-type": "application/octet-stream"})
                parts.append({"partNumber": r["partNumber"], "etag": r["etag"]})
                n += 1
        _j(c, "POST", "/mpu/complete?key=%s&id=%s" % (_q(key), _q(up)),
           json.dumps({"parts": parts}).encode(), {"content-type": "application/json"})
    except Exception:
        try:
            _j(c, "POST", "/mpu/abort?key=%s&id=%s" % (_q(key), _q(up)), b"")
        except Exception:
            pass
        raise


def push(base, ids, have=None, log=print, dirs=()):
    """배경 폴더들을 저장소로 (같은 크기로 이미 있으면 건너뜀) → 다 올린 id 목록"""
    c = conf(base)
    if not c:
        return []
    have = remote_list(c) if have is None else have
    done = []
    for i in ids:
        folder = next((os.path.join(d, i) for d in (base,) + tuple(dirs or ()) if d and os.path.isdir(os.path.join(d, i))), None)
        if not folder:                             # 내 배경 폴더 말고 더한 폴더(스팀 창작마당 등)에 있는 것도 찾음
            continue
        try:
            for rel, p in sorted(_files(folder), key=lambda x: x[0] == "project.json"):   # project.json 은 맨 끝 (다 올라간 표시)
                if have.get(i, {}).get(rel) == os.path.getsize(p):
                    continue
                upload_file(c, "walls/%s/%s" % (i, rel), p)
            done.append(i)
            log("cloud push ok %s" % i)
        except Exception as e:
            log("cloud push fail %s: %s" % (i, e))
    return done


def pull(base, skip=(), log=print):
    """저장소에 있고 이 PC에 없는 배경 받기 → 받은 개수"""
    c = conf(base)
    if not c:
        return 0
    n = 0
    for i, files in remote_list(c).items():
        if i in skip or os.path.isdir(os.path.join(base, i)) or "project.json" not in files:
            continue
        tmp = os.path.join(base, "." + i + ".part")
        try:
            for rel in files:
                dst = os.path.join(tmp, *rel.split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                with _req(c, "GET", "/f/" + urllib.parse.quote("walls/%s/%s" % (i, rel))) as r, open(dst, "wb") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b:
                            break
                        f.write(b)
            os.replace(tmp, os.path.join(base, i))
            n += 1
            log("cloud pull ok %s" % i)
        except Exception as e:
            log("cloud pull fail %s: %s" % (i, e))
            import shutil
            shutil.rmtree(tmp, ignore_errors=True)
    return n


def sync(base, removed=(), log=print, dirs=()):
    """펫 켤 때: .cloud_push.json 올리기 + 없는 것 받기 → (올린 수, 받은 수)"""
    c = conf(base)
    if not c:
        return 0, 0
    pf = os.path.join(base, ".cloud_push.json")
    try:
        want = [str(x) for x in json.load(open(pf, encoding="utf-8-sig"))]
    except Exception:
        want = []
    up = 0
    if want:
        done = push(base, want, log=log, dirs=dirs)
        up = len(done)
        try:
            json.dump([i for i in want if i not in done], open(pf, "w", encoding="utf-8"))
        except OSError:
            pass
    got = pull(base, skip=set(removed), log=log)
    return up, got
