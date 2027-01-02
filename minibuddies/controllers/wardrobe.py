"""옷장 (기획안 14탄): 알아서 갈아입는 횟수를 친구마다, 상황별 옷, 최근에 입은 옷.

cfg.outfit_freq {친구: "often"|"some"|"none"}  예전 '이 모습 고정'(outfit_lock)은 none 과 같음
cfg.outfit_star {친구: [옷]}, cfg.outfit_staronly [친구]  — ★만 돌려 입기
cfg.outfit_rules {친구: {rain|night|focus|week: 옷}}, cfg.outfit_order [상황], cfg.outfit_rule_on (기본 끔)
상황이 되면 갈아입고, 끝나면 입던 옷으로. 상황 옷을 입은 동안엔 알아서 안 갈아입음. 직접 고른 옷은 그 상황이 끝날 때까지 안 바꿈
"""

import datetime
import random
import time

from minibuddies.controllers.gameside import tone

SITU = (("rain", "☔", "비 오는 날"), ("night", "🌙", "밤 11시 뒤"), ("focus", "📚", "집중할 때"), ("week", "🎈", "주말"))
FREQ = (("often", "자주", (5, 10)), ("some", "가끔", (12, 25)), ("none", "안 함", None))
SAY = {"rain": ("비 온다! 옷 갈아입었어", "비 와요! 옷 갈아입었어요"), "night": ("밤이니까 편한 옷!", "밤이니까 편한 옷으로요!"), "focus": ("집중할 옷으로 갈아입었어", "집중할 옷으로 갈아입었어요"),
       "week": ("주말이다! 이 옷 어때?", "주말이에요! 이 옷 어때요?")}


class WardrobeController:
    def outfit_freq(self, c):
        if c in (self.cfg.get("outfit_lock") or []):
            return "none"
        return (self.cfg.get("outfit_freq") or {}).get(c, "some")

    def outfit_freq_set(self, c, k):
        self.cfg.setdefault("outfit_freq", {})[c] = k
        lock = [x for x in self.cfg.get("outfit_lock") or [] if x != c]
        self.cfg["outfit_lock"] = lock + [c] if k == "none" else lock

    def outfit_order(self):
        o = [k for k in self.cfg.get("outfit_order") or [] if k in SAY]
        return o + [k for k, _i, _n in SITU if k not in o]

    def outfit_situ(self, now=None):
        """지금 상황들"""
        now = now or datetime.datetime.now(); out = set()
        try:
            from minibuddies.features.weather import WEATHER
            if WEATHER.get("kind") == "rain":
                out.add("rain")
        except Exception:
            pass
        if now.hour >= 23 or now.hour < 6:
            out.add("night")
        if getattr(self, "focus_phase", None) == "work":
            out.add("focus")
        if now.weekday() >= 5:
            out.add("week")
        return out

    def outfit_want(self, c, situ):
        """(상황, 옷) 또는 (None, None)"""
        r = (self.cfg.get("outfit_rules") or {}).get(c) or {}
        for k in self.outfit_order():
            if k in situ and r.get(k) in self.outfits.get(c, {}):
                return k, r[k]
        return None, None

    def outfit_minute(self):
        """1분마다: 상황별 옷"""
        st = self.__dict__.setdefault("_situ", {})             # {친구: (상황, 그 전에 입던 옷, 상황 옷)}
        situ = self.outfit_situ()
        if "rain" in situ:
            self.outfit_rain_ask()
        if self.game_busy() or self.group or self.scene:        # 합동 장면 중이면 끝난 뒤
            return
        on = self.cfg.get("outfit_rule_on", False)
        for b in list(self.buddies):
            c = b.char
            if len(self.outfits.get(c, {})) < 2 or b.surface is None or b.drag is not None:
                continue
            k, o = self.outfit_want(c, situ) if on else (None, None); cur = self.outfit.get(c); old = st.get(c)
            if old and old[0] == k and old[2] == o:
                continue                                         # 이미 맞춰 입었음 (그 뒤에 직접 바꿨어도 그대로 둠)
            if k:
                st[c] = (k, old[1] if old else cur, o)
                if cur != o:
                    self.set_outfit(c, o, say=False, show=False)
                    b.say(tone(c, *SAY[k]), 130)
            elif old:
                st.pop(c)
                if cur == old[2] and old[1] in self.outfits[c] and old[1] != cur:
                    self.set_outfit(c, old[1], say=False, show=False)

    def outfit_rain_ask(self):
        """처음 비 오는 날 한 번: 비 오는 날 옷을 정할까"""
        if self.cfg.get("outfit_rain_asked") or self.cfg.get("outfit_rule_on") or self.game_busy() or self.quiet_now or self.idle_seconds() > 120:
            return
        b = next((x for x in self.buddies if x.surface and x.isVisible() and len(self.outfits.get(x.char, {})) > 1 and not (x.bubble and x.bubble.sticky)), None)
        if b is None:
            return
        self.cfg["outfit_rain_asked"] = True; self.save_cfg()
        self.force_say(b, tone(b.char, "비 온다! 비 오는 날 입을 옷 정해 줄래?", "비 와요! 비 오는 날 입을 옷 정해 줄래요?"), None, raw=True)

        def go():
            self.cfg["outfit_rule_on"] = True; self.save_cfg(); self.open_wardrobe(b.char)
        self.say_buttons(b, [("정할래", go), ("괜찮아", lambda: None)])

    def open_wardrobe(self, c=None):
        self.open_settings("의상")
        d = self.settings_dlg
        if d is not None and c and getattr(d, "ward", None) is not None:
            d.ward.pick(c)

    def outfit_recent(self, c, n=3):
        """이름표에 보일 옷: 최근에 입은 것부터 (모자라면 차례대로)"""
        ofs = list(self.outfits.get(c, {})); rec = [o for o in (self.cfg.get("outfit_recent") or {}).get(c, []) if o in ofs]
        cur = self.outfit.get(c)
        out = list(dict.fromkeys(([cur] if cur in ofs else []) + rec + ofs))[:n]
        return [o for o in ofs if o in out]                       # 자리는 늘 같은 차례로

    def outfit_note(self, c, o):
        """입은 옷 기억 (set_outfit 이 부름)"""
        r = self.cfg.setdefault("outfit_recent", {}); r[c] = [o] + [x for x in r.get(c, []) if x != o][:5]

    def auto_outfit(self):
        """1분마다: 친구마다 정한 만큼 알아서 갈아입기"""
        if not self.outfits or not self.cfg.get("outfit_auto", True):
            return
        nx = self.__dict__.setdefault("_ward_next", {}); now = time.time()
        star, only = self.cfg.get("outfit_star") or {}, self.cfg.get("outfit_staronly") or []
        for c, ofs in self.outfits.items():
            span = next((s for k, _n, s in FREQ if k == self.outfit_freq(c)), None)
            if len(ofs) < 2 or not span or c in getattr(self, "_situ", {}) or not any(b.char == c and b.surface for b in self.buddies):
                nx.pop(c, None); continue
            if c not in nx:
                nx[c] = now + random.uniform(*span) * 60; continue
            if now < nx[c]:
                continue
            nx[c] = now + random.uniform(*span) * 60
            pool = [o for o in ofs if o != self.outfit.get(c) and (c not in only or o in star.get(c, []))]
            if pool:
                self.set_outfit(c, random.choice(pool))
                return                                            # 한꺼번에 여럿이 갈아입지 않게
