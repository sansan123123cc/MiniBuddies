"""친해지면 생기는 것 (기획안 19탄): 점수 규칙 · 단계마다 생기는 것 · 편지 · 기념일 · 추억 카드.

점수는 오래 함께한 만큼: 같이 1시간 +1(하루 5) · 쓰다듬기 첫 세 번 +2 · 물어보기 하루 +1 · 같이 하기(집중·출석·숨바꼭질) 하루 +2 → 하루 최대 14, 깎지 않음
cfg.aff_day {"d": 날짜, "c": {친구: {m, p, a, g}}}
cfg.bond {친구: {got: 받은 단계, nick, edge, wait: [안 온 편지], letters: [{k, d, text, read}]}}
cfg.letter_day 마지막 편지 날(하루 한 통), cfg.memories [추억 카드], cfg.my_birthday "MM-DD", cfg.letter_claude
"""

import datetime
import os
import random

from PyQt5.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPixmap

from minibuddies.catalog import CHAR_CALL, F
from minibuddies.controllers.gameside import tone
from minibuddies.runtime import MCP_HOME

UNLOCK = {                                # 단계 → [(키, 그림, 이름, 설명)]
    0: [("shy", "👋", "낯을 가려요", "누르면 깜짝 놀라요")],
    1: [("nick", "🏷️", "별명 지어 주기", "이름표와 도감에서 그 이름으로 보여요"), ("greet", "🙌", "이름 불러 인사", "켰을 때 나를 이름으로 불러 줘요")],
    2: [("pose", "📸", "기념사진 · 손 키스", "부탁하면 해 줘요"), ("letter", "✉️", "편지", "우정 수첩에 한 통씩 와요")],
    3: [("photo", "🖼️", "같이 찍은 사진", "바탕화면 액자에 걸 수 있어요"), ("anniv", "🎂", "기념일 챙기기", "처음 만난 날과 내 생일")],
    4: [("edge", "💎", "이름표 테두리", "고른 색으로 둘러요"), ("scene", "🎬", "둘만의 장면", "그림을 준비하고 있어요")],
}
EDGE = (("#e86a9b", "분홍"), ("#d9a62e", "금빛"), ("#8b6fd6", "보라"), ("#3f8fd9", "하늘"), ("#2fa37a", "초록"), ("#e0713c", "주황"))
DAY_MAX = 14
LETTER = {                                # 단계 → (반말, 존댓말). {me} 나를 부르는 이름, {d} 처음 만난 날, {h} 함께한 시간
    2: ("{me}에게.\n{d}에 처음 만났을 때는 이렇게 오래 같이 있을 줄 몰랐어.\n벌써 {h}이나 같이 있었대. 앞으로도 잘 부탁해!", "{me}에게.\n{d}에 처음 만났을 때는 이렇게 오래 같이 있을 줄 몰랐어요.\n벌써 {h}이나 같이 있었대요. 앞으로도 잘 부탁해요!"),
    3: ("{me}에게.\n말을 걸어 주지 않는 날에도 옆에 있는 게 좋아.\n{h} 동안 내가 제일 많이 본 건 {me}의 뒷모습이야. 가끔은 쉬어 가면서 해.", "{me}에게.\n말을 걸어 주지 않는 날에도 옆에 있는 게 좋아요.\n{h} 동안 제가 제일 많이 본 건 {me}의 뒷모습이에요. 가끔은 쉬어 가면서 하세요."),
    4: ("{me}에게.\n{d}부터 지금까지, 켜질 때마다 오늘은 무슨 하루일까 기대했어.\n제일 좋아하는 사람 옆에 살아서 다행이야. 내일도 켜 줘.", "{me}에게.\n{d}부터 지금까지, 켜질 때마다 오늘은 무슨 하루일까 기대했어요.\n제일 좋아하는 사람 옆에 살아서 다행이에요. 내일도 켜 주세요."),
}
MEMO = {                                  # 가장 달랐던 것 → (제목, 반말, 존댓말, 그림)
    "first": ("처음 만난 달", "{d}에 처음 왔어. 앞으로 잘 부탁해!", "{d}에 처음 왔어요. 앞으로 잘 부탁해요!", "wave"),
    "game_min": ("게임을 많이 한 달", "게임을 {v}이나 했대. 나도 옆에서 게임기 했어.", "게임을 {v}이나 했대요. 저도 옆에서 게임기 했어요.", "happy"),
    "focus_n": ("집중을 많이 한 달", "집중을 {v}이나 해냈어. 나는 옆에서 책 읽었어.", "집중을 {v}이나 해냈어요. 저는 옆에서 책 읽었어요.", "read"),
    "pats": ("많이 쓰다듬어 준 달", "{v}이나 쓰다듬어 줬어. 기분 좋았어!", "{v}이나 쓰다듬어 줬어요. 기분 좋았어요!", "happy"),
    "asks": ("궁금한 게 많던 달", "{v}이나 물어봤어. 나 도움이 됐지?", "{v}이나 물어봤어요. 저 도움이 됐죠?", "read"),
    "min": ("오래 같이 있던 달", "이번 달엔 {v}이나 같이 있었어.", "이번 달엔 {v}이나 같이 있었어요.", "wave"),
}


def span(m):
    m = int(m or 0)
    return f"{m // 60}시간" if m >= 60 else f"{m}분"


def day_ko(iso):
    try:
        d = datetime.date.fromisoformat(iso); return f"{d.month}월 {d.day}일"
    except (TypeError, ValueError):
        return "처음 만난 날"


def cut(app, c, frames):
    """그림 한 장 (빈 곳 잘라 냄). 없는 번호면 다음 것"""
    data = app.chars.get(c) or {}; meta = data.get("meta") or {}
    for n in list(frames) + [0]:
        q = QPixmap(os.path.join(data.get("dir") or "", f"{n}.png"))
        if not q.isNull():
            b = meta.get(n) or {}; w, h = q.width(), q.height()
            if all(k in b for k in ("top", "bottom", "left", "right")) and b["right"] > b["left"] and b["bottom"] > b["top"]:
                q = q.copy(int(b["left"] * w), int(b["top"] * h), max(1, int((b["right"] - b["left"]) * w)), max(1, int((b["bottom"] - b["top"]) * h)))
            return q
    return QPixmap()


def picture(app, who, title, line, foot, night=False):
    """사진 한 장 (900x675): who = [(친구, [그림 번호])]. 추억 카드·같이 찍은 사진"""
    pm = QPixmap(900, 675); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.fillRect(pm.rect(), QColor("#ffffff")); box = QRectF(26, 26, 848, 455); g = QLinearGradient(box.topLeft(), box.bottomRight())
    for i, c in enumerate(("#3d3566", "#8a6aa8") if night else ("#ffdcea", "#dfe6ff")):
        g.setColorAt(i, QColor(c))
    p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(box, 18, 18); r = random.Random(title + foot)
    for _i in range(26):                                        # 동글동글한 빛
        s = r.uniform(6, 46); p.setBrush(QColor(255, 255, 255, r.randint(25, 80))); p.drawEllipse(QPointF(r.uniform(60, 840), r.uniform(60, 440)), s / 2, s / 2)
    n = len(who)
    for i, (c, fr) in enumerate(who):
        q = cut(app, c, fr)
        if not q.isNull():
            q = q.scaled(int(760 / n), 390, Qt.KeepAspectRatio, Qt.SmoothTransformation); x = 450 + (i - (n - 1) / 2) * 290
            p.setBrush(QColor(90, 40, 80, 45)); p.drawEllipse(QRectF(x - q.width() * .36, 452, q.width() * .72, 22)); p.drawPixmap(int(x - q.width() / 2), 464 - q.height(), q)
    f = QFont("Malgun Gothic"); f.setPixelSize(38); f.setBold(True); p.setFont(f); p.setPen(QColor("#4a3a44")); p.drawText(QRect(44, 496, 812, 54), Qt.AlignVCenter, title)
    f.setBold(False); f.setPixelSize(25); p.setFont(f); p.setPen(QColor("#5a3a4c")); p.drawText(QRect(44, 552, 812, 40), Qt.AlignVCenter, p.fontMetrics().elidedText(line, Qt.ElideRight, 812))
    f.setPixelSize(20); p.setFont(f); p.setPen(QColor("#7d6573")); p.drawText(QRect(44, 606, 812, 36), Qt.AlignVCenter, foot); p.end()
    return pm


class BondController:
    # ── 점수 ──
    def _aff_today(self, c):
        k = datetime.date.today().isoformat(); d = self.cfg.get("aff_day") or {}
        if d.get("d") != k:
            d = self.cfg["aff_day"] = {"d": k, "c": {}}
        return d["c"].setdefault(c, {})

    def aff_gain(self, b, kind):
        """kind: together(1분마다) | pat | ask | play — 하루 몫이 남았을 때만 오름"""
        t = self._aff_today(b.char)
        if kind == "together":
            t["m"] = t.get("m", 0) + 1; n = 1 if t["m"] % 60 == 0 and t["m"] <= 300 else 0
        elif kind == "pat":
            t["p"] = t.get("p", 0) + 1; n = 2 if t["p"] <= 3 else 0
        elif kind == "ask":
            n = 0 if t.get("a") else 1; t["a"] = 1
        else:
            n = 0 if t.get("g") else 2; t["g"] = 1
        if n:
            self.add_aff(b, n)
        return n

    def affinity_attend(self):
        """출석 한 바퀴·집중 한 번을 마침: 나와 있는 친구 모두"""
        for c in {b.char for b in self.buddies}:
            self.aff_gain(next(b for b in self.buddies if b.char == c), "play")

    def aff_today_text(self, c):
        t = self._aff_today(c); n = min(5, t.get("m", 0) // 60) + 2 * min(3, t.get("p", 0)) + t.get("a", 0) + 2 * t.get("g", 0)
        return f"오늘 +{n} (하루 {DAY_MAX}까지)"

    # ── 단계마다 생기는 것 ──
    def bond(self, c):
        return self.cfg.setdefault("bond", {}).setdefault(c, {"got": 0, "letters": [], "wait": []})

    def has(self, c, k):
        lv = self.aff_level(self.aff(c)); return any(x[0] == k for n in range(lv + 1) for x in UNLOCK[n])

    def nick(self, c):
        """별명이 있으면 별명"""
        n = ((self.cfg.get("bond") or {}).get(c) or {}).get("nick") if self.aff(c) >= 30 else None
        return n or (self.chars.get(c) or {}).get("label", c)

    def set_nick(self, c, s):
        self.bond(c)["nick"] = " ".join(str(s or "").split())[:12]; self.save_cfg()

    def edge_of(self, c):
        return ((self.cfg.get("bond") or {}).get(c) or {}).get("edge") if self.has(c, "edge") else None

    def my_call(self, c):
        return self.cfg.get("my_name") or CHAR_CALL.get(c) or ""

    def bond_level(self, c):
        """새로 넘은 단계 기억 + 편지 줄 세우기 → 새 단계들"""
        lv = self.aff_level(self.aff(c)); r = self.bond(c); new = list(range(r.get("got", 0) + 1, lv + 1))
        if new:
            r["got"] = lv; r["wait"] = r.get("wait", []) + [k for k in new if k in LETTER]
        return new

    def bond_start(self):
        for c in list(self.cfg.get("affinity") or {}):             # 이미 친한 친구는 켠 날 한꺼번에, 편지는 하루 한 통씩
            if c in self.chars and self.aff(c) >= 30:
                self.bond_level(c)
        QTimer.singleShot(14000, self.bond_greet); QTimer.singleShot(90000, self.memory_make)

    def _bond_free(self):
        return not (self.game_busy() or self.group or self.scene or self.quiet_now or getattr(self, "focus_phase", None) == "work") and self.idle_seconds() < 90

    def bond_greet(self):
        """하루 처음 켰을 때: 이름 불러 인사"""
        day = datetime.date.today().isoformat()
        if self.cfg.get("greet_day") == day or not self._bond_free():
            return
        bs = [b for b in self.buddies if b.surface and b.bubble is None and self.has(b.char, "greet")]
        if bs:
            b = max(bs, key=lambda x: self.aff(x.char)); me = self.my_call(b.char); self.cfg["greet_day"] = day; h = datetime.datetime.now().hour
            a, p = ("좋은 아침", "좋은 아침이에요") if 5 <= h < 11 else ("왔구나! 기다렸어", "오셨네요! 기다렸어요") if h < 18 else ("오늘도 수고했어", "오늘도 수고했어요")
            b.set("wave", 110); b.say((f"{me}, " if me else "") + tone(b.char, a, p) + "!", 150)

    def bond_minute(self):
        if self.idle_seconds() < 300:
            for c in {b.char for b in self.buddies if b.state not in ("balloon", "dig")}:
                self.aff_gain(next(b for b in self.buddies if b.char == c), "together")
        if self._bond_free():
            self.bond_anniv() or self.letter_due()

    # ── 편지 ──
    def letter_due(self):
        day = datetime.date.today().isoformat()
        if self.cfg.get("letter_day") == day:
            return False
        for b in self.buddies:
            w = ((self.cfg.get("bond") or {}).get(b.char) or {}).get("wait")
            if w and b.surface and b.isVisible() and not (b.bubble and b.bubble.sticky):
                self.cfg["letter_day"] = day; self.letter_write(b.char, w.pop(0)); return True
        return False

    def letter_text(self, c, k):
        s = (self.cfg.get("friend_stats") or {}).get(c) or {}
        return tone(c, *LETTER[k]).format(me=self.my_call(c) or tone(c, "너", "당신"), d=day_ko(s.get("first")), h=span(s.get("min")))

    def letter_write(self, c, k):
        base = self.letter_text(c, k)

        def put(text):
            self.bond(c).setdefault("letters", []).insert(0, {"k": k, "d": datetime.date.today().isoformat(), "text": text, "read": False}); self.save_cfg()
            b = next((x for x in self.buddies if x.char == c), None)
            if b is not None and b.surface:
                b.vx = 0; b.set("happy", 120); self.force_say(b, tone(c, "편지 썼어. 읽어 줄래?", "편지 썼어요. 읽어 줄래요?"), None, raw=True)
                self.say_buttons(b, [("읽을래", lambda: self.open_dex(c)), ("나중에", lambda: None)])
        if self.cfg.get("letter_claude") and self.claude_cli():
            self.claude_say(self.char_prompt(c, "").split("그리고 대답을 마치기 전에")[0] + f"\n\n나에게 보내는 짧은 편지를 네 말투로 세 줄만 써 줘. 편지 글만 답하고, 아래 글에 있는 사실만 써.\n{base}", lambda t: put(t or base))
        else:
            put(base)

    # ── 기념일 (단짝부터) ──
    def bond_anniv(self, today=None):
        today = today or datetime.date.today(); day = today.isoformat()
        for b in self.buddies:
            c = b.char
            if not self.has(c, "anniv") or not b.surface or (b.bubble and b.bubble.sticky) or self.bond(c).get("anniv") == day:
                continue
            try:
                first = datetime.date.fromisoformat(((self.cfg.get("friend_stats") or {}).get(c) or {}).get("first", ""))
            except ValueError:
                first = today
            n = (today - first).days; say = None
            if self.cfg.get("my_birthday") == today.strftime("%m-%d"):
                say = tone(c, "생일 축하해! 오늘은 제일 좋은 하루 보내", "생일 축하해요! 오늘은 제일 좋은 하루 보내세요")
            elif n and n % 100 == 0:
                say = tone(c, f"우리 만난 지 {n}일이야! 앞으로도 같이 있자", f"우리 만난 지 {n}일이에요! 앞으로도 같이 있어요")
            elif n > 300 and (first.month, first.day) == (today.month, today.day):
                say = tone(c, f"우리 만난 지 {today.year - first.year}년이야! 고마워", f"우리 만난 지 {today.year - first.year}년이에요! 고마워요")
            if say:
                self.bond(c)["anniv"] = day; me = self.my_call(c); b.vx = 0; b.set("cheer", 200); self.force_say(b, (f"{me}, " if me else "") + say + "!", None, raw=True); return True
        return False

    # ── 사진 ──
    def photo_dir(self):
        d = os.path.join(MCP_HOME, "photos"); os.makedirs(d, exist_ok=True); return d

    def photo_take(self, c, other=None):
        """기념사진: 이 친구(+ 같이 나와 있는 친구). 저장한 길"""
        now = datetime.datetime.now(); who = [(c, [F["photo"], F["cheer"], F["wave"]])]
        if other:
            who.append((other, [F["photo"], F["cheer"], F["wave"]]))
        names = " · ".join(self.nick(x) for x, _f in who); n = ((self.cfg.get("friend_stats") or {}).get(c) or {}).get("min", 0)
        pm = picture(self, who, names, f"함께한 시간 {span(n)}", f"{now.year}년 {now.month}월 {now.day}일", night=now.hour >= 19 or now.hour < 6)
        path = os.path.join(self.photo_dir(), now.strftime("%Y-%m-%d %H%M%S") + ".png"); pm.save(path)
        for b in self.buddies:
            if b.char in (c, other) and b.surface:
                b.vx = 0; b.set("cheer", 110)
        return path

    def photo_hang(self, path):
        """바탕화면 액자에 걸기: 걸어 둔 사진 액자가 있으면 그림만 바꿈"""
        it = next((x for x in self.wgcfg()["items"] if x["type"] == "friend" and (x.get("opts") or {}).get("img")), None)
        if it is None:
            it = self.widget_add("friend"); it.update(w=320, h=262)
        it.setdefault("opts", {})["img"] = path; self.save_cfg(); self.widget_open(it)
        return it

    # ── 추억 카드 ──
    def memory_make(self, today=None):
        """지난 달들의 카드: 일기에 남은 기록으로. 새로 만든 달들"""
        today = today or datetime.date.today(); cur = today.isoformat()[:7]; have = self.cfg.setdefault("memories", []); done = {m["ym"] for m in have}; by = {}
        for d in self.diary_list():
            by.setdefault(str(d.get("date", ""))[:7], []).append(d)
        new = []
        for ym in sorted(by):
            if len(ym) != 7 or ym >= cur or ym in done:
                continue
            s = {k: sum(int((d.get("stats") or {}).get(k) or 0) for d in by[ym]) for k in ("min", "game_min", "focus_n", "pats", "asks")}; who = {}
            for d in by[ym]:
                for c, m in ((d.get("stats") or {}).get("chars") or {}).items():
                    who[c] = who.get(c, 0) + m
            who = {c: m for c, m in who.items() if c in self.chars}
            if not who or not s["min"]:
                continue
            c = max(who, key=who.get); first = ((self.cfg.get("friend_stats") or {}).get(c) or {}).get("first", ""); prev = next((m["stats"] for m in reversed(have) if m["ym"] < ym), None)
            least = {"game_min": 300, "focus_n": 5, "pats": 20, "asks": 10}
            k = "first" if first[:7] == ym else max(least, key=lambda x: s[x] / max(least[x], (prev or {}).get(x, 0))); k = k if k == "first" or s[k] >= least[k] else "min"
            v = span(s[k]) if k in ("game_min", "min") else f"{s.get(k, 0)}번"; m = MEMO[k]
            have.append({"ym": ym, "char": c, "k": k, "title": m[0], "line": tone(c, m[1], m[2]).format(d=day_ko(first), v=v), "stats": s}); new.append(ym)
        if new:
            have.sort(key=lambda m: m["ym"]); del have[:-60]; self.save_cfg()
            last = (today.replace(day=1) - datetime.timedelta(days=1)).isoformat()[:7]
            b = next((x for x in self.buddies if x.char == have[-1]["char"] and x.surface), None)
            if last in new and b is not None and self._bond_free():
                self.force_say(b, tone(b.char, f"{int(last[5:])}월 추억 카드 나왔어!", f"{int(last[5:])}월 추억 카드 나왔어요!"), None, raw=True); self.say_buttons(b, [("볼래", self.open_memories), ("나중에", lambda: None)])
        return new

    def memory_pic(self, m):
        s = m["stats"]; foot = [f"함께한 시간 {span(s['min'])}"] + [f"{n} {v}" for n, v in (("게임", span(s["game_min"]) if s["game_min"] >= 60 else ""), ("집중", f"{s['focus_n']}번" if s["focus_n"] else ""), ("쓰다듬기", f"{s['pats']}번" if s["pats"] else "")) if v]
        y, mo = m["ym"].split("-")
        return picture(self, [(m["char"], [F[MEMO[m["k"]][3]]])], f"{int(mo)}월 · {m['title']}", m["line"], "   ·   ".join(foot[:3]) + f"   ·   {y}", night=m["k"] == "game_min")

    def open_memories(self):
        self.open_dex(); self.dex_win.show_memories()
