"""하루에 하나씩 (기획안 20탄 ②): 새로 깐 사람에게 일주일 동안 기능 하나씩. 이미 써 본 것은 건너뜀.

cfg.first {day, auto}: 처음 깐 날(ui/firstrun.py 가 적음, 원래 쓰던 사람은 없음), cfg.daily {n: 말한 것들, last: 마지막 날, off}
"""

import datetime

from minibuddies.controllers.gameside import tone

# 열쇠, 반말, 존댓말, 단추 글, 써 봤나(app) , 해 보기(app, b)
DAYS = (
    ("ask", "궁금한 거 있으면 나를 두 번 눌러 봐. ‘10분 뒤에 알려 줘’도 돼!", "궁금한 게 있으면 저를 두 번 눌러 보세요. ‘10분 뒤에 알려 줘’도 돼요!", lambda a: bool(a.cfg.get("one_recent") or a.cfg.get("ask_hist")), lambda a, b: a.ask_open_box(b)),
    ("widget", "바탕화면에 시계나 메모를 놓아 볼래? 끌어다 놓기만 하면 돼.", "바탕화면에 시계나 메모를 놓아 볼래요? 끌어다 놓기만 하면 돼요.", lambda a: bool(a.wgcfg().get("items")), lambda a, b: a.widgets_deco()),
    ("outfit", "나 다른 옷도 있어! 갈아입혀 볼래?", "저 다른 옷도 있어요! 갈아입혀 볼래요?", lambda a: bool(a.cfg.get("outfit_recent")) or not any(len(a.outfits.get(b.char, {})) > 1 for b in a.buddies), lambda a, b: a.open_wardrobe(next((x.char for x in a.buddies if len(a.outfits.get(x.char, {})) > 1), b.char))),
    ("focus", "집중할 일 있으면 말해. 25분 동안 조용히 책 읽고 있을게.", "집중할 일이 있으면 말해 주세요. 25분 동안 조용히 책 읽고 있을게요.", lambda a: a.focus_today()[0] > 0 or bool(a.cfg.get("focus_today")), lambda a, b: a.focus_start()),
    ("wall", "배경화면도 바꿔 줄 수 있어. 움직이는 것도 있어!", "배경화면도 바꿔 줄 수 있어요. 움직이는 것도 있어요!", lambda a: bool((a.cfg.get("wallpaper") or {}).get("mon") or (a.cfg.get("wallpaper") or {}).get("on")), lambda a, b: a.open_settings("배경화면")),
    ("brief", "좋아하는 걸 알려 주면 매일 소식을 찾아 둘게.", "좋아하는 걸 알려 주면 매일 소식을 찾아 둘게요.", lambda a: bool(a.cfg.get("brief_on")), lambda a, b: a.open_settings("AI 대화")),
    ("home", "일주일 동안 고마웠어! 내가 모아 둔 것들은 꼬마 집에 다 있어.", "일주일 동안 고마웠어요! 모아 둔 것들은 꼬마 집에 다 있어요.", lambda a: bool(a.cfg.get("home_win")), lambda a, b: a.open_home()),
)


class DailyController:
    def first_boot(self):
        """처음 안내에서 고른 것 중 펫이 켜져야 할 수 있는 것"""
        f = self.cfg.get("first") or {}
        if "auto" in f:
            if f.pop("auto") and not self.autostart_on():
                self.set_autostart(True)
            self.save_cfg()

    def daily_left(self):
        d = self.cfg.get("daily") or {}
        return [] if d.get("off") else [x for x in DAYS if x[0] not in d.get("n", [])]

    def daily_minute(self, today=None):
        """1분마다: 자리에 있고 한가하면 하루 한 번"""
        f = self.cfg.get("first") or {}; today = today or datetime.date.today(); day = today.isoformat(); d = self.cfg.setdefault("daily", {}) if f else {}
        if not f or d.get("off") or d.get("last") == day or f.get("day") == day or not self._bond_free():
            return False
        b = next((b for b in self.buddies if b.surface and b.isVisible() and not (b.bubble and b.bubble.sticky)), None)
        if b is None:
            return False
        for k, casual, polite, used, go in self.daily_left():
            d.setdefault("n", []).append(k)
            try:
                if used(self):                                    # 이미 써 봄 → 다음 것을 당겨서
                    continue
            except Exception:
                pass
            d["last"] = day; self.save_cfg(); b.vx = 0; b.set("wave", 100); self.force_say(b, tone(b.char, casual, polite), None, raw=True)
            self.say_buttons(b, [("해 볼래", lambda: go(self, b)), ("나중에", lambda: None), ("그만 알려 줘", self.daily_stop)]); return True
        d["off"] = True; self.save_cfg(); return False

    def daily_stop(self):
        self.cfg.setdefault("daily", {})["off"] = True; self.save_cfg()

    def guide_again(self):
        """환경설정 › 업데이트 › 처음 안내 다시: 만지는 법 힌트와 하루에 하나씩을 처음부터"""
        self.cfg["first"] = {"day": ""}; self.cfg["daily"] = {}; self.cfg["gest_hint"] = True; self.gest_again(); self.save_cfg()
        b = self.brief_pet()
        if b is not None:
            self.force_say(b, tone(b.char, "좋아, 처음부터 알려 줄게! 나한테 마우스를 올려 봐.", "좋아요, 처음부터 알려 줄게요! 저한테 마우스를 올려 보세요."), 9, raw=True)
