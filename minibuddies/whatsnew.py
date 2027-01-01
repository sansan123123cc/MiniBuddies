"""업데이트 뒤 '바뀐 것' 안내 — whatsnew.json 을 읽어 처음 켜질 때 말풍선으로, 환경설정에선 전체 목록으로."""

import json
import os

from PyQt5.QtCore import QTimer

from minibuddies.runtime import BASE

FIRST_VER = "26.12.30.0000"      # '바뀐 것' 안내가 처음 들어간 버전 (그 전 소식은 이미 아는 걸로)
TOUR = (
    "안녕! 나를 한 번 누르면 이름표가, 우클릭하면 놀이·노래·배경화면 메뉴가 나와. 꾹 눌러 끌어서 옮길 수도 있어!",
    "나를 따닥 두 번 누르면(우클릭 › 물어보기도 돼) 뭐든 물어볼 수 있어. '배경 30fps로', '말풍선 꺼 줘' 같은 설정도 말로 바꿔 줄게!",
    "게임할 땐 Ctrl+Alt+G 누르면 숨어 (전체화면이면 알아서 숨어). 설정은 작업표시줄 트레이 아이콘을 눌러!",
)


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
    def tour_start(self, i=0):
        """처음 깐 사람 안내: 말풍선 3번 (한 명이 차례로)"""
        if i >= len(TOUR) or not self.buddies or getattr(self, "game_on", False):
            return
        b = ([x for x in self.buddies if x.surface] or self.buddies)[0]
        self.force_say(b, f"({i + 1}/{len(TOUR)}) " + TOUR[i], 11, raw=True)
        if i == 0:
            try:
                b.set("wave", 90)
            except Exception:
                pass
        QTimer.singleShot(12000, lambda: self.tour_start(i + 1))

    def whatsnew_tick(self):
        """켜고 조금 뒤 한 번: 지난번에 본 버전보다 새 버전이면 바뀐 것 말풍선"""
        from minibuddies.updates import upd_load
        now = upd_load("manifest.json").get("version")
        if not now:                                  # 설치 안 한 개발용 폴더
            return
        seen = self.cfg.get("seen_version")
        if seen == now:
            return
        if self.idle_seconds() > 90 or getattr(self, "brief_card_open", lambda: False)():      # 자리 비운 사이에 업데이트됨 → 돌아오면 (브리핑 카드가 떠 있으면 그다음에)
            QTimer.singleShot(20000, self.whatsnew_tick)
            return
        old_user = getattr(self, "used_before", False) or getattr(self, "cfg_keys_at_start", len(self.cfg)) >= 6   # 예전에 켠 기록이 있거나 설정이 쌓였으면 원래 쓰던 사람
        self.cfg["seen_version"] = now
        if not self.cfg.get("tour_done"):
            self.cfg["tour_done"] = True
            if not seen and not old_user:            # 새로 깐 사람: 지난 소식 대신 쓰는 법 안내
                self.save_cfg()
                QTimer.singleShot(4000, self.tour_start)
                return
        self.save_cfg()
        if not seen:
            seen = FIRST_VER                         # 이 기능이 생기기 전부터 쓰던 사람 → 그 뒤 소식만
        text = bubble_text(new_since(load_notes(), seen, now))
        if text and self.buddies:
            b = ([x for x in self.buddies if x.surface] or self.buddies)[0]
            self.force_say(b, text, 25, raw=True, log="update")
