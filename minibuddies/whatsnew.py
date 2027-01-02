"""업데이트 뒤 '바뀐 것' 안내 — whatsnew.json 을 읽어 처음 켜질 때 말풍선으로, 환경설정에선 전체 목록으로."""

import datetime
import json
import os
import time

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


def bigs_of(notes, days=None, today=None):
    """눌러 볼 큰 변화들, 중요한 것(w)부터. 항목: id·title·line·stage + old(예전 설정 값)·was(예전엔 어땠나) 또는 why, tab·mark('새로' 표시 자리), go"""
    lo = ((today or datetime.date.today()) - datetime.timedelta(days=days)).strftime("%y.%m.%d") if days else ""
    out = [dict(b, ver=n["ver"]) for n in notes if str(n["ver"]) >= lo for b in n.get("big") or [] if b.get("id") and b.get("stage")]
    return sorted(out, key=lambda b: (-b.get("w", 1), b["id"]))


class WhatsNewController:
    # ── 눌러 보기 (기획안 23탄) ──
    def big_is_old(self, b):
        """지금 예전 방식으로 쓰고 있나"""
        if b["id"] == "namecard":
            return self.name_card_how() != "click"
        return bool(b.get("old")) and all(self.cfg.get(k) == v for k, v in b["old"].items())

    def big_set(self, b, old):
        """old=True 면 예전 방식으로, False 면 새 방식으로 (예전으로 바꾸기 전에 쓰던 값)"""
        keep = self.cfg.setdefault("big_back", {})
        if b["id"] == "namecard":
            self.name_card_set("hover" if old else "click")
        elif old:
            keep[b["id"]] = {k: self.cfg.get(k) for k in b["old"]}; self.cfg.update(b["old"])
        else:
            for k, v in (keep.pop(b["id"], None) or {k: None for k in b["old"]}).items():
                self.cfg.pop(k, None) if v is None or v == b["old"][k] else self.cfg.__setitem__(k, v)
        self.save_cfg(); self.theme_tick(); self.ask_log(f"whatsnew: {b['id']} {'old' if old else 'new'}")

    def big_go(self, b):
        _lab, tab, card = (list(b["go"]) + [None])[:3]
        if tab.startswith("!"):                                     # 설정이 아니라 바로 하는 것 (App 의 함수 이름)
            getattr(self, tab[1:])(); return
        self.open_settings(tab)
        d = getattr(self, "settings_dlg", None)
        if card and d is not None:
            d.settings_goto(tab, card)

    def whatsnew_open(self, bigs=None, lines=(), parent=None, everything=False):
        from minibuddies.ui.dialogs.newcard import NewCard
        w = NewCard(self, bigs_of(load_notes(), 30) if bigs is None else bigs, list(lines), parent, everything)
        self.new_card = w
        if bigs is None:                                            # 직접 열면 꼬마 집의 '바뀐 것' 쪽, 업데이트 뒤엔 작은 카드
            self.home_show("new", w)
        else:
            w.place(); w.show(); w.raise_()
        return w

    # '새로' 표시: 일주일 동안, 그 칸에 들어가 보면 사라짐
    def new_marks(self):
        now = time.time(); m = {k: v for k, v in (self.cfg.get("new_marks") or {}).items() if v.get("till", 0) > now}
        return m

    def new_marks_add(self, bigs):
        m = self.new_marks()
        for b in bigs:
            if b.get("tab"):
                m[b["id"]] = {"tab": b["tab"], "mark": b.get("mark", ""), "till": time.time() + 7 * 86400}
        self.cfg["new_marks"] = m

    def new_marks_seen(self, tabs):
        m = {k: v for k, v in self.new_marks().items() if v["tab"] not in tabs}
        if m != (self.cfg.get("new_marks") or {}):
            self.cfg["new_marks"] = m; self.save_cfg()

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
        if self.game_busy() or getattr(self, "quiet_now", None) == "meet":
            self._new_hold = time.time() + 600                     # 게임·회의가 끝나고 10분은 조용히
        if time.time() < getattr(self, "_new_hold", 0) or self.idle_seconds() > 90 or getattr(self, "brief_card_open", lambda: False)():      # 자리 비운 사이에 업데이트됨 → 돌아오면 (브리핑 카드가 떠 있으면 그다음에)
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
        if not seen:
            seen = FIRST_VER                         # 이 기능이 생기기 전부터 쓰던 사람 → 그 뒤 소식만
        if not self.cfg.get("new_card_once"):        # 카드가 처음인 사람: 글로만 알렸던 며칠 치도
            self.cfg["new_card_once"] = True; seen = min(seen, (datetime.date.today() - datetime.timedelta(days=4)).strftime("%y.%m.%d"))
        notes = new_since(load_notes(), seen, now); text = bubble_text(notes); bigs = bigs_of(notes); self.new_marks_add(bigs); self.save_cfg()
        if text and self.buddies:
            self.inbox_add("update", ([x for x in self.buddies if x.surface] or self.buddies)[0], text)
        self.feedback_thanks(notes)
        if bigs:                                     # 큰 변화가 있을 때만 띄움. 고친 것뿐이면 알림함에만
            self.whatsnew_open(bigs, [l for n in notes for l in n["lines"]])
