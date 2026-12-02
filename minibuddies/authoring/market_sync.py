"""창작마당에서 받은 팩의 새 판 알아보기 · 바꾸기 (화면 없이 쓰는 부분).

설정(settings.json):
  market_versions     {팩 ID: 창작마당에 올라온 시각(ms)} — 창작마당에서 받은 판
  market_auto_update  받은 팩을 새 판으로 알아서 바꾸기 (기본 켜짐)
"""

import json

from minibuddies.authoring.installed import installed_pack, installed_packs

VERSIONS = "market_versions"
AUTO = "market_auto_update"


def auto_enabled(cfg):
    return cfg.get(AUTO, True) is not False


def remember(app, pack):
    """창작마당에서 이 판을 받았다고 적어 둠"""
    data = app.cfg.get(VERSIONS)
    if not isinstance(data, dict):
        data = app.cfg[VERSIONS] = {}
    data[pack["id"]] = int(pack.get("updated") or 0)


def local_stamp(app, pack):
    """이 PC에 깔린 판의 시각(ms). 창작마당에서 받은 게 아니면 None.
    예전 판(기록이 생기기 전에 받은 것)은 이름·만든 사람이 같으면 설치한 시각으로 봄"""
    data = app.cfg.get(VERSIONS)
    if isinstance(data, dict) and isinstance(data.get(pack["id"]), int):
        return data[pack["id"]]
    try:
        folder, info = installed_pack(app.content_root, pack["id"])
    except (OSError, ValueError, TypeError, KeyError):
        return None
    if info.get("name") != pack.get("name") or (info.get("author") or "") != (pack.get("author") or ""):
        return None
    try:
        return int((folder / "pack.json").stat().st_mtime * 1000)
    except OSError:
        return None


def pending(app, packs, mine=None):
    """새 판이 올라온 받은 팩들 (내가 올린 팩은 빼고)"""
    try:
        have = {info["id"]: info for info in installed_packs(app.content_root)}
    except (OSError, ValueError, RuntimeError):
        return []
    out = []
    for pack in packs:
        if pack.get("id") not in have or (mine and pack.get("by") == mine):
            continue
        stamp = local_stamp(app, pack)
        if stamp is not None and int(pack.get("updated") or 0) > stamp:
            out.append(pack)
    return out


def parse_list(body):
    data = json.loads(body.decode("utf-8"))
    return [p for p in data.get("packs", []) if isinstance(p, dict) and p.get("id")]
