"""Pet animation callbacks."""

import bisect
import math
import os
import random
from PyQt5.QtCore import QTimer, QPointF
from PyQt5.QtGui import QPainter
from minibuddies.catalog import F, SHOOT_LINES, SUMMON, TICK, voice_filter
from minibuddies.pets import rig
from minibuddies.ui.widgets import Bubble


class PetAnimation:
    def fbottom(self, f):
        return self.app.frame_bounds(self.char, f).get("bottom", 0.977)

    def ftop(self, f):
        return self.app.frame_bounds(self.char, f).get("top", 0.1)

    def flush(self):
        """틱마다 한 번: 위치·그림이 실제로 바뀐 경우에만 창을 옮기고 다시 그림 (렉 줄이기)"""
        f = F["fall"] if self.drag is not None else self.frame()
        live = rig.visual(self, f)
        # Keep fx/fy, contacts and pointer offsets in the original square.
        extra = round(live.overhead * self.S / 256) if live else 0
        if extra != getattr(self, "_rig_extra", 0) or (extra and self.height() != self.S + extra):
            self._rig_extra = extra
            self.setFixedSize(self.S, self.S + extra)
        pos = (int(self.fx), int(self.fy) - extra)
        if pos != getattr(self, "_lpos", None):
            self._lpos = pos
            self.move(*pos)
        key = (f, self.face, int(self.angle) if self.angle else 0, self.S, self.app.chars[self.char]["dir"],
               live.image.cacheKey() if live else None,
               0 if live else round(getattr(self, "sq", 0.0), 3), 0 if live else round(self.breath(), 3))
        if key != getattr(self, "_lkey", None):
            self._lkey = key
            self.update()

    def say(self, text, ticks=150, force=False, sticky=False):
        if getattr(self.app, "game_on", False):        # 게임 모드: 말풍선 안 띄움 (중요한 건 force_say 가 모아 둠)
            return
        if not force and getattr(self.app, "focus_phase", None) == "work":   # 집중 모드: 수다 말풍선 쉼
            return
        if not force and ((self.bubble and self.bubble.sticky) or getattr(self, "say_lock", 0) > 0):
            return                                   # Claude 가 띄운 말풍선은 사용자가 닫을 때까지 그대로
        if not force and not self.app.cfg.get("bubbles", True):
            return
        if not force and getattr(self.app, "chat_ok", None) and not self.app.chat_ok(self):   # 수다스러운 정도·방해 금지 (4탄)
            return
        if not sticky:
            text = voice_filter(f"{self.char}@{self.app.outfit.get(self.char)}", text)
        if self.bubble:
            self.bubble.close()
        hg = getattr(self.app, "hangul", None)
        if hg is not None:
            hg.mark("말풍선 뜸")
        self.bubble = Bubble(text, sticky, on_close=self.bubble_closed if sticky else None)
        self.bubble_t = ticks
        self.place_bubble()
        self.bubble.show()

    def bubble_closed(self):
        ids = getattr(self.bubble, "note_ids", None)
        self.bubble = None; self.bubble_t = 0; self.say_lock = 0
        if ids and getattr(self.app, "inbox_seen", None):      # 눌러서 닫음 = 알림을 봄
            self.app.inbox_seen(ids)

    def place_bubble(self):
        if not self.bubble:
            return
        player = getattr(self, "_rig_player", None)
        current = player.current if player else None
        height = current.bounds["top"] if current and current.bounds else self.ftop(self.frame())
        top = self.fy + self.S * height - self.bubble.height() + 4
        self.bubble.move(int(self.cx - self.bubble.width() / 2), int(top))

    def tick_bubble(self):
        if getattr(self, "say_lock", 0) > 0:
            self.say_lock -= 1
        if self.bubble:
            if not self.bubble.sticky:
                self.bubble_t -= 1
            if self.bubble_t <= 0 and not self.bubble.sticky:
                self.bubble.close(); self.bubble = None
            else:
                self.place_bubble()

    def do_persona(self, idx=None):
        """캐릭터 고유 동작 (6번 시트)"""
        lst = self.app.chars[self.char].get("persona") or []
        if not lst:
            if not rig.handles(self, "persona"):
                return False
            self.pframes, self.pspeed, self.pvx = [0], 1, 0.
            self.vx = 0.
            self.set("persona", self._rig_player.program.config["persona"]["ticks"])
            return True
        if idx is None:
            item = random.choices(lst, weights=[x[3] for x in lst])[0]
        else:
            item = lst[idx % len(lst)]
        frames, speed, dur, _, vx, lines = item
        self.pframes, self.pspeed = frames, speed
        self.pvx = vx
        self.vx = (self.face or 1) * vx
        self.set("persona", random.randint(*dur))
        self.say(random.choice(lines))
        # 시부키가 "다들 모여!" 하면 단체 놀이 시작
        if (self.char, frames[0]) in SUMMON and self.app.team:
            QTimer.singleShot(1500, lambda: self.app.group_event(leader=self))
        if self.char == "toa" and frames[0] in (52, 58):      # 퇴마 드립: 유령·저주인형은 도망!
            for o in self.app.buddies:
                if o.char in ("hiyori", "mary") and o.surface == self.surface and o.surface \
                        and abs(o.cx - self.cx) < self.S * 4 and o.state in ("idle", "walk", "read", "milk", "cheer") \
                        and o.goal is None:
                    o.say("히익! 퇴마당한다!" if o.char == "hiyori" else "냐악! 저리 가 냐!", 90)
                    o.go_to(self, "flee", ticks=110)
        if self.char in ("hiyori", "rang") and frames[0] in ((52,) if self.char == "hiyori" else (58,)):
            for o in self.app.buddies:                         # 뿌! / 어흥! 에 깜짝
                if o is not self and o.surface == self.surface and o.surface \
                        and abs(o.cx - self.cx) < self.S * 2.5 and o.state in ("idle", "walk", "read", "milk") \
                        and o.goal is None:
                    o.vx = 0; o.set("surprise", 50)
        if self.char == "riko" and frames == [56]:      # 점프킹: 웅크렸다가 크게 점프
            self.after = "bigjump"
        return True

    def has_frame(self, f):
        if rig.handles(self, f"frame:{f}") or (f == F["shoot_ready"] and rig.handles(self, "shoot_ready")):
            return True
        try:
            return os.path.exists(os.path.join(self.app.chars[self.char]["dir"], f"{f}.png"))
        except Exception:
            return False

    def play_seq(self, seq, after=None):
        """[(프레임, 틱), ...] 을 한 번 재생하고 after(함수 또는 다음 상태)"""
        self.vx = 0
        self.seqf = [(f, max(1, int(d))) for f, d in seq]
        self.seq_total = sum(d for _, d in self.seqf)
        self.set("seq", self.seq_total, after=after)

    def stop_plugin_action(self):
        if self.plugin_action is not None:
            playback, self.plugin_action = self.plugin_action, None
            playback.close()

    def say_later(self, ticks, text):
        QTimer.singleShot(int(ticks * TICK), lambda: self.say(text, 110) if self in self.app.buddies else None)

    def do_shoot(self):
        """니케: 뒷모습으로 총 쏘기 (대기 → 조준 → 연사 → 장전 → 연사 → 버스트 → 뒤돌아 브이)"""
        if not self.has_frame(F["shoot_ready"]):
            return False
        a, b = F["shoot_fire"]
        fire = lambda n, sp=6: [(a, sp), (b, sp)] * n
        seq = [(F["shoot_ready"], 30), (F["shoot_aim"], 26)] + fire(random.randint(8, 14)) \
            + [(F["shoot_reload"], 45)] + fire(random.randint(6, 10))
        if random.random() < 0.35:
            seq += [(F["shoot_cover"], 50)] + fire(5)
        t_burst = sum(d for _, d in seq)
        seq += [(F["burst"], 70), (F["shoot_end"], 70)]
        key = f"{self.char}@{self.app.outfit.get(self.char)}"
        lines = SHOOT_LINES.get(key) or SHOOT_LINES.get(self.char) or ("사격 개시!", "장전!", "버스트!", "클리어!")
        self.say(lines[0], 90)
        reload_t = 56 + 2 * 6 * 8
        self.say_later(reload_t, lines[1])
        self.say_later(t_burst, lines[2])
        self.say_later(t_burst + 70, lines[3])
        self.play_seq(seq)
        return True

    BREATHE = {"idle": (0.012, 170), "sleep": (0.02, 260), "nap": (0.02, 260), "read": (0.008, 200),
               "milk": (0.008, 200), "sit_edge": (0.008, 200)}

    def breath(self):
        """가만히 있을 때 숨쉬기: 발끝 기준으로 아주 살짝 커졌다 작아짐 (친구마다 박자 다르게)"""
        amp, period = self.BREATHE.get(self.state, (0, 1))
        if not amp or self.drag is not None or self.cycle("idle"):   # 그림 속에 숨쉬기가 있으면 크기 숨쉬기 안 함
            return 0.0
        phase = getattr(self, "breath_at", None)
        if phase is None:
            phase = self.breath_at = random.random() * 1000
        value = amp * (0.5 - 0.5 * math.cos((self.anim + phase) * 2 * math.pi / period))
        return round(value / 0.002) * 0.002        # 조금씩 끊어서 바뀔 때만 다시 그림

    def smooth(self, key):
        """부드러운 동작 그림(300번대)이 이 모습에 다 있는지 — 모습 기록마다 한 번만 확인"""
        record = self.app.chars.get(self.char) or {}
        cache = record.setdefault("_smooth", {})
        if key not in cache:
            meta = record.get("meta") or {}
            cache[key] = all(f in meta or f in self.app.plugins.sprites for f in F[key])
        return cache[key]

    CYCLE_SIZE = {"walk": 0.62, "run": 0.95}      # 한 사이클(두 걸음)에 나아가는 거리 = 캐릭터 크기의 몇 배

    def cycle(self, name):
        """의상 meta.json 의 "cycles" — 동작 하나를 여러 장(예: LD 걷기 24장, 대기 240장)으로 그린 반복 동작"""
        return ((self.app.chars.get(self.char) or {}).get("cycles") or {}).get(name)

    def stay_art(self):
        """meta.json "stay": 돌아다니지 않고 제자리에서 대기 동작만 하는 의상(LD 실험)"""
        return bool((self.app.chars.get(self.char) or {}).get("stay"))

    def start_touch(self):
        """meta.json "cycles"."touch": 눌렀을 때 한 번 재생하는 장면(LD 부케 모으기 등). 대기 동작이 쉬는 자세에 오면 시작"""
        if self.cycle("touch") and getattr(self, "touch_at", None) is None:
            self.touch_req = True
            return True
        return False

    def toggle_info(self):
        """meta.json "touch_toggle": {"on": n, "hold": [a, b]} — 누르면 변신해서 그대로 있다가, 다시 누르면 거꾸로 돌아옴 (도로시 제미니)"""
        return (self.app.chars.get(self.char) or {}).get("touch_toggle")

    def toggle_frame(self, tc):
        tg = self.toggle_info()
        uniq = list(dict.fromkeys(tc))
        ticks = max(1, round(len(tc) / max(1, len(uniq))))
        on = min(int(tg.get("on", len(uniq) // 3)), len(uniq) - 1)
        seq = [f for f in uniq[:on + 1] for _ in range(ticks)]
        at = getattr(self, "touch_at", None)
        if at is not None:
            i = self.anim - at
            back = getattr(self, "touch_back", False)
            if 0 <= i < len(seq):
                return seq[::-1][i] if back else seq[i]
            self.touch_at = None
            self.tf = not back                                       # 변신 끝 → 변신 상태 유지 / 되돌리기 끝 → 원래대로
            self.idle_off = self.anim
            self.act_at = None
            self.act_next = self.anim + random.randint(20, 50) * 60
        if getattr(self, "tf", False):                               # 변신한 채로: 변신 장면의 가만히 있는 부분을 앞뒤로 천천히
            a, b = (tg.get("hold") or [on, on])[:2]
            a, b = max(0, min(a, len(uniq) - 1)), max(0, min(b, len(uniq) - 1))
            n = max(1, b - a)
            k = (self.anim // (ticks * 2)) % (2 * n)
            return uniq[a + (k if k <= n else 2 * n - k)]
        return None

    def touch_frame(self, idle_cycle):
        tc = self.cycle("touch")
        if not tc:
            return None
        if self.toggle_info():
            if getattr(self, "touch_req", False):
                self.touch_req = False
                self.touch_back = bool(getattr(self, "tf", False))
                self.tf = False if self.touch_back else getattr(self, "tf", False)
                self.touch_at = self.anim
                if self.touch_back:
                    self.tf = True                                   # 되돌리는 중에도 끝날 때까지는 변신 상태로 침
            return self.toggle_frame(tc)
        if getattr(self, "touch_req", False):
            rest = int((self.app.chars.get(self.char) or {}).get("touch_rest") or 0)
            k = (self.anim - getattr(self, "idle_off", 0)) % (len(idle_cycle) if idle_cycle else 1)
            if not idle_cycle or not rest or k % rest == 0:          # 대기 그림이 시작 자세와 같은 장면에서 이어 붙임
                self.touch_req = False
                self.touch_at = self.anim
            elif getattr(self, "touch_ff", None) != self.anim:     # 기다리지 않고 쉬는 자세로 빨리 감아서(앞/뒤 중 가까운 쪽) 바로 시작 — 한 틱에 한 번만
                self.touch_ff = self.anim
                m = k % rest
                self.idle_off = getattr(self, "idle_off", 0) + (min(m, 5) if m <= rest // 2 else -min(rest - m, 5))
                if (self.anim - self.idle_off) % rest == 0:
                    self.touch_req = False
                    self.touch_at = self.anim
        at = getattr(self, "touch_at", None)
        if at is None:
            return None
        i = self.anim - at
        if 0 <= i < len(tc):
            return tc[i]
        self.touch_at = None
        self.idle_off = self.anim                                   # 끝나면 대기 동작을 첫 장부터
        self.act_at = None                                          # 눌린 동작 끝나자마자 비슷한 혼자 동작이 또 나와서 '연속 재생'처럼 보이지 않게
        self.act_next = self.anim + random.randint(20, 50) * 60
        return None

    def act_frame(self, idle_cycle):
        """meta.json "cycles"."act_*": 가만히 있을 때 가끔 혼자 하는 동작(손 흔들기 등).
        대기 동작이 첫 장(시작 자세)으로 돌아왔을 때 이어 붙이고, 끝나면 대기 동작을 첫 장부터 → 끊김 없이 이어짐"""
        rec = self.app.chars.get(self.char) or {}
        acts = [k for k in (rec.get("cycles") or {}) if k.startswith("act")]
        if not acts or not idle_cycle or self.drag is not None or getattr(self, "tf", False) or getattr(self, "touch_at", None) is not None:
            self.act_at = None
            return None
        at = getattr(self, "act_at", None)
        if at is None:
            if not (self.stay_art() or self.state == "idle") or self.state == "walk":
                return None
            nxt = getattr(self, "act_next", None)
            if nxt is None:
                self.act_next = nxt = self.anim + random.randint(15, 40) * 60
            pend = getattr(self, "act_pend", None)
            if pend not in acts:                                        # 다음에 할 동작을 미리 정하고 그림을 뒤에서 준비
                pend = self.act_pend = random.choice(acts)
                self.warm(self.cycle(pend) or [], 1)
            if self.anim < nxt:
                return None
            if (self.anim - getattr(self, "idle_off", 0)) % len(idle_cycle) != 0:     # 시작 자세가 올 때까지 기다림
                return None
            self.act_name = pend
            self.act_pend = None
            self.act_at = at = self.anim
        frames = self.cycle(getattr(self, "act_name", "")) or []
        i = self.anim - at
        if 0 <= i < len(frames):
            return frames[i]
        self.act_at = None
        self.act_next = self.anim + random.randint(20, 50) * 60
        self.idle_off = self.anim                                   # 끝나면 대기 동작을 첫 장부터
        return None

    def cycle_frame(self, name, frames):
        """움직인 거리로 장을 넘김 — 그림 속 보폭만큼 나아갈 때 한 사이클이 돌아서 발이 미끄러지지 않게"""
        rec = self.app.chars.get(self.char) or {}
        size = (rec.get("cycle_size") or {}).get(name) or self.CYCLE_SIZE.get(name, 0.62)
        dist = getattr(self, "phase", 0.0) * self.S ** 0.5 * 10
        pos = dist / (size * self.S) % 1.0
        marks = (rec.get("cycle_marks") or {}).get(name)
        if marks and len(marks) == len(frames):
            return frames[max(0, bisect.bisect_right(marks, pos) - 1)]
        return frames[int(pos * len(frames)) % len(frames)]

    def walk_frame(self):
        frames = self.cycle("walk")
        if frames:
            return self.cycle_frame("walk", frames)
        if self.smooth("walk8"):
            return F["walk8"][self.step_index(0.044, 8)]
        return F["walk"][self.step_index(0.088, 4)]

    def step_index(self, stride, count):
        """걸음 그림 번호: 움직인 거리(phase)로 넘김. stride 는 크기 100 기준 한 장당 이동 비율"""
        return int(getattr(self, "phase", 0.0) / stride) % count

    # ── 그리기 ────────────────────────────
    def warm(self, frames, face=1):
        """곧 쓸 그림들을 뒤에서 미리 화면 크기로 준비 (큰 그림 캐릭터만)"""
        try:
            if frames and int((self.app.chars.get(self.char) or {}).get("cell") or 0) >= 512 or len(frames) > 60:
                self.app.prefetch(self.char, frames, self.S, face, self.devicePixelRatioF())
        except Exception:
            pass

    def frame(self):
        st = self.state
        idle_cycle = self.cycle("idle")
        wk = (self.char, self.S)
        if getattr(self, "_warmed", None) != wk and idle_cycle:         # 크기·캐릭터가 바뀌면 대기·누르기·걷기 그림을 미리 준비
            self._warmed = wk
            self.warm(idle_cycle, 1)
            self.warm(self.cycle("touch") or [], 1)
            wl = self.cycle("walk") or []
            self.warm(wl, 1)
            self.warm(wl, -1)
        touch = self.touch_frame(idle_cycle)
        if touch is not None:
            self.act_at = None
            return touch
        act = self.act_frame(idle_cycle)
        if act is not None:
            return act
        if idle_cycle and ((self.stay_art() and st != "walk") or st == "idle"):      # 대기 동작 장면(1틱 = 1장, 60fps)
            return idle_cycle[(self.anim - getattr(self, "idle_off", 0)) % len(idle_cycle)]
        if st == "air":
            if self.air_kind == "thrown":
                return F["ball"]
            if self.air_kind == "knocked":
                return F["hit"] if self.knock_t > 0 else F["knocked"]
            return F["jump"] if self.air_kind == "hop" else F["fall"]
        if st == "walk":
            return self.walk_frame()
        if st == "run":
            frames = self.cycle("run")
            if frames:
                return self.cycle_frame("run", frames)
            if self.smooth("run4"):
                return F["run4"][self.step_index(0.09, 4)]
            return F["run"][self.step_index(0.18, 2)]
        if st == "roll":
            return F["ball"]
        if st == "idle":
            return F["walk"][0]
        if st == "umbrella":
            return F["umbrella"][(self.anim // 20) % 2]
        if st in ("rope", "rope_pause"):
            return F["rope"]
        if st == "wallclimb":
            return F["wallclimb"][(self.anim // 14) % 2] if self.t <= 0 else F["wallclimb"][0]
        if st == "dance":
            return F["dance"][(self.anim // 12) % 2]
        if st == "crawl":
            return F["crawl"][self.step_index(0.077, 2)]
        if st == "persona":
            return self.pframes[(self.anim // self.pspeed) % len(self.pframes)]
        if st == "seq":                          # 정해진 순서대로 한 번 재생(사격·변신)
            k, acc = self.seq_total - max(self.t, 0), 0
            for f, d in self.seqf:
                acc += d
                if k < acc:
                    return f
            return self.seqf[-1][0]
        if st in ("group", "tower"):
            return self.gframe[(self.anim // 12) % len(self.gframe)]
        if st == "gather":
            return self.walk_frame()
        if st == "train":
            return F["train"][(self.anim // 9) % 2] if abs(self.vx) > 0.3 else F["train"][0]
        if st == "wiggle":
            return F["wiggle"][(self.anim // 10) % 2]
        if st == "crouch":                       # 뛰기 직전 웅크림 (따로 그림이 없으면 착지 자세)
            return F["land"]
        v = F.get(st, 0)
        return v[0] if isinstance(v, list) else v

    def paintEvent(self, e):
        f = self.frame()
        if self.drag is not None:
            f = F["fall"]
        live = rig.visual(self, f)
        p = QPainter(self)
        if live:
            try:
                rig.paint(p, self, f, live)
            finally:
                p.end()
            return
        ball = f == F["ball"] or (f == F["knocked"] and self.state == "air")
        if ball and self.angle:                       # 굴러갈 때만 회전 (그 외에는 미리 줄여 둔 그림을 그대로)
            pm = self.app.pix(f, self.char)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            cy = self.S * (self.ftop(f) + self.fbottom(f)) / 2
            p.translate(self.S / 2, cy)
            p.rotate(self.angle)
            p.scale(self.face, 1)
            p.drawPixmap(int(-self.S / 2), int(-cy), self.S, self.S, pm)
        else:
            sq = getattr(self, "sq", 0.0) if self.drag is None else 0.0
            br = self.breath()
            if (abs(sq) > 0.004 or br) and f not in (self.app.chars.get(self.char) or {}).get("pixel_frames", ()):
                foot = self.S * self.fbottom(f)
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.translate(self.S / 2, foot)
                p.scale(1 - sq * 0.6 - br * 0.3, 1 + sq + br)
                p.translate(-self.S / 2, -foot)
            face = 1 if self.stay_art() and f not in (self.cycle("walk") or ()) else self.face   # 정면 LD 는 뒤집지 않음 (옆모습 걷기만 방향 따라)
            dpr = self.devicePixelRatioF()
            pm = self.app.spix(f, self.char, self.S, face, dpr)
            ox, oy = self.app.spos(f, self.char, self.S, face, dpr)
            p.drawPixmap(QPointF(ox, oy), pm)
