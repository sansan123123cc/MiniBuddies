"""업데이트 뒤 '바뀐 것' 안내 — whatsnew.json 을 읽어 처음 켜질 때 말풍선으로, 환경설정에선 전체 목록으로."""

import json
import os

from minibuddies.runtime import BASE


def load_notes(base=BASE):
    try:
        with open(os.path.join(base, "whatsnew.json"), encoding="utf-8-sig") as f:
            notes = json.load(f).get("notes") or []
    except Exception:
        return []
    return [n for n in notes if isinstance(n, dict) and n.get("ver") and n.get("lines")]


def new_since(notes, seen, now):
    """seen 보다 새롭고 지금 버전(now) 이하인 항목 (버전 글자는 yy.mm.dd.HHMM 이라 글자 비교로 순서가 맞음)"""
    return [n for n in notes if str(n["ver"]) > str(seen or "") and (not now or str(n["ver"]) <= str(now))]


def bubble_text(items, limit=3):
    lines = [l for n in items for l in n["lines"]]
    if not lines:
        return ""
    more = len(lines) - limit
    body = " / ".join("· " + l for l in lines[:limit])
    return ("업데이트됐어! " + body
            + (f" 외 {more}개" if more > 0 else "")
            + " (전체: 환경설정 › 업데이트 › 바뀐 것 보기)")


def full_text(notes):
    out = []
    for n in notes:
        v = str(n["ver"])
        p = v.split(".")
        date = f"20{p[0]}년 {int(p[1])}월 {int(p[2])}일" if len(p) >= 3 and all(x.isdigit() for x in p[:3]) else v
        out.append(f"■ {date}\n" + "\n".join("  · " + l for l in n["lines"]))
    return "\n\n".join(out) or "아직 적힌 내용이 없어요."


class WhatsNewController:
    def whatsnew_tick(self):
        """켜고 조금 뒤 한 번: 지난번에 본 버전보다 새 버전이면 바뀐 것 말풍선"""
        from minibuddies.updates import upd_load
        now = upd_load("manifest.json").get("version")
        if not now:                                  # 설치 안 한 개발용 폴더
            return
        seen = self.cfg.get("seen_version")
        if seen == now:
            return
        self.cfg["seen_version"] = now; self.save_cfg()
        if not seen:                                 # 처음 깐 사람에겐 지난 소식을 늘어놓지 않음
            return
        text = bubble_text(new_since(load_notes(), seen, now))
        if text and self.buddies:
            b = ([x for x in self.buddies if x.surface] or self.buddies)[0]
            self.force_say(b, text, 25, raw=True)
