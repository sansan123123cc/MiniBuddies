"""매일 하는 게임 챙기기 (기획안 6탄 ③): 전체화면 게임을 오늘 얼마나 했는지 세고, 안 한 날 초기화 전에 한 번 알려 줌.

- 게임 안 정보는 안 읽음. 전체화면 창이 앞에 있던 시간(1분마다)만 셈 — 30분 넘게 자리를 비웠으면 안 셈
- 처음 10분 넘게 한 게임은 끝난 뒤 한 번 물어봄: "매일 하는 게임이야?" → cfg.games[exe]["daily"] = True/False
- 하루는 그 게임 초기화 시각부터. 초기화 90분 전부터, 컴퓨터 앞에 있고 아직 3분도 안 했으면 하루 한 번(+ '30분 뒤' 한 번)
cfg["games"] = {"zenlesszonezero.exe": {name, reset "05:00", daily None|True|False, asks, told 날짜, snooze 시각, log {날짜: 분} 14일}}
"""

import datetime
import time

from minibuddies.controllers.gameside import fmt_mins, tone

# 아시아 서버 초기화는 UTC+8 새벽 4시 = 한국 시간 새벽 5시
KNOWN = {"zenlesszonezero.exe": "젠레스 존 제로", "genshinimpact.exe": "원신", "starrail.exe": "붕괴: 스타레일",
         "client-win64-shipping.exe": ""}                       # 명조 등 언리얼 게임 공통 이름 → 창 제목을 씀
RESET = "05:00"
NOT_GAME = {
    "whale.exe", "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "iexplore.exe",
    "potplayermini64.exe", "potplayermini.exe", "potplayer64.exe", "vlc.exe", "mpc-hc64.exe", "mpc-hc.exe", "mpc-be64.exe", "kmplayer64.exe",
    "kmplayer.exe", "gom.exe", "mpv.exe", "netflix.exe", "applicationframehost.exe", "microsoft.photos.exe", "photos.exe", "explorer.exe",
    "powerpnt.exe", "winword.exe", "excel.exe", "acrobat.exe", "mstsc.exe", "vmware-vmx.exe", "virtualboxvm.exe", "obs64.exe",
    "blender.exe", "code.exe", "photoshop.exe", "claude.exe", "chatgpt.exe", "discord.exe", "kakaotalk.exe", "zoom.exe", "teams.exe",
    "ms-teams.exe", "lockapp.exe", "logonui.exe", "python.exe", "pythonw.exe", "wallpaper32.exe", "wallpaper64.exe", "nvidia overlay.exe",
    "screenclippinghost.exe", "snippingtool.exe", "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
}
ASK_MIN, DONE_MIN, BEFORE = 10, 3, 90       # 물어보기까지 한 시간(분) · 했다고 치는 분 · 초기화 몇 분 전부터
KEEP_DAYS = 14


def parse_hm(s, default=RESET):
    try:
        h, m = [int(x) for x in str(s).split(":")[:2]]
        if 0 <= h < 24 and 0 <= m < 60:
            return h, m
    except (TypeError, ValueError):
        pass
    return parse_hm(default) if s != default else (5, 0)


def game_day(reset, now=None):
    """초기화 시각부터 하루로 친 날짜"""
    h, m = parse_hm(reset)
    return ((now or datetime.datetime.now()) - datetime.timedelta(hours=h, minutes=m)).date().isoformat()


def next_reset(reset, now=None):
    now = now or datetime.datetime.now()
    h, m = parse_hm(reset)
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > now else t + datetime.timedelta(days=1)


class GamesController:
    game_played = 0                         # 이번에 켠 뒤 실제로 한 분

    def games_cfg(self):
        g = self.cfg.setdefault("games", {})
        return g if isinstance(g, dict) else self.cfg.update(games={}) or self.cfg["games"]

    def game_name(self, exe=None, title=None):
        """게임 이름 (브라우저·동영상처럼 게임이 아니면 빈 글자)"""
        exe = (self.game_exe if exe is None else exe) or ""
        title = (self.game_title if title is None else title) or ""
        k = exe.lower()
        if not k or k in NOT_GAME:
            return ""
        saved = (self.games_cfg().get(k) or {}).get("name")
        return saved or KNOWN.get(k) or title[:30].strip() or exe[:-4]

    def game_today(self, k, now=None):
        g = self.games_cfg().get(k) or {}
        return int((g.get("log") or {}).get(game_day(g.get("reset", RESET), now), 0))

    def games_minute(self):
        """1분마다 (friends_minute 가 부름)"""
        try:
            self._games_count()
            self._games_check()
        except Exception as e:
            self.ask_log(f"games: {type(e).__name__} {e}")

    def _games_front(self):
        """지금 앞에 있는 게임의 exe (없으면 빈 글자)"""
        if not getattr(self, "game_by_auto", 0) or self.game_lock:
            return ""
        from minibuddies.wallpaper import desktop_win as dw
        return self.game_exe.lower() if dw.fullscreen_app()[1] and self.game_name() else ""

    def _games_count(self):
        k = self._games_front()
        if not k or self.idle_seconds() >= 1800:
            return
        g = self.games_cfg().setdefault(k, {"name": self.game_name(), "reset": RESET, "daily": None, "log": {}})
        log = g.setdefault("log", {})
        d = game_day(g.get("reset", RESET))
        log[d] = int(log.get(d, 0)) + 1
        for old in sorted(log)[:-KEEP_DAYS]:
            log.pop(old, None)
        self.game_played += 1

    # ── 처음 한 번 물어보기 ──
    def games_should_ask(self):
        k = self.game_exe.lower()
        g = self.games_cfg().get(k) or {}
        return bool(g) and self.game_played >= ASK_MIN and g.get("daily") is None and g.get("asks", 0) < 3

    def games_ask(self, b):
        """게임을 끝낸 뒤: 매일 하는 게임인지 (안 누르고 닫으면 다음에 또, 세 번까지)"""
        k = self.game_exe.lower(); g = self.games_cfg()[k]
        g["asks"] = g.get("asks", 0) + 1
        h, m = parse_hm(g.get("reset", RESET))
        when = f"{'새벽' if h < 6 else '오전' if h < 12 else '오후'} {h if h <= 12 else h - 12}시" + (f" {m}분" if m else "")
        txt = f"{g['name']} {fmt_mins(self.game_played)}! " + tone(b.char, f"매일 하는 게임이야? 안 한 날 {when} 초기화 전에 알려 줄까?",
                                                                 f"매일 하는 게임이에요? 안 한 날 {when} 초기화 전에 알려 줄까요?")

        def put(v):
            g["daily"] = v; self.save_cfg()
            self.ask_log(f"games: {k} daily={v}")
            if b in self.buddies:
                b.say(tone(b.char, "알았어! 내가 챙길게", "알겠어요! 제가 챙길게요") if v else tone(b.char, "응, 안 물어볼게~", "네, 안 물어볼게요~"), 120, force=True)
        self.force_say(b, txt, None, raw=True)
        self.say_buttons(b, [("응, 알려 줘", lambda: put(True)), ("아니", lambda: put(False))])

    def say_buttons(self, b, buttons, life_ms=10 ** 8):
        """방금 띄운 말풍선 위에 버튼 줄"""
        if b in self.buddies and b.bubble is not None:
            from minibuddies.controllers.askbox import ActionBar
            ActionBar(self, b, b.bubble, buttons, life_ms=life_ms, close_bubble=True)

    # ── 출석 ──
    def games_due(self, now=None):
        """지금 알려 줄 게임 [(exe, 남은 분)]"""
        now = now or datetime.datetime.now(); out = []
        for k, g in self.games_cfg().items():
            if not g.get("daily"):
                continue
            left = (next_reset(g.get("reset", RESET), now) - now).total_seconds() / 60
            day = game_day(g.get("reset", RESET), now)
            if left > BEFORE or self.game_today(k, now) >= DONE_MIN or g.get("told") == day:
                continue
            if g.get("snooze", 0) > now.timestamp():
                continue
            out.append((k, int(left)))
        return out

    def _games_check(self):
        old = getattr(self, "_games_bub", None)
        if old and time.time() > old[2]:                            # 초기화가 지났으면 말풍선 치우기
            b, bub, _t = old; self._games_bub = None
            if b in self.buddies and b.bubble is bub:
                b.bubble.close(); b.bubble_closed()
        if self.game_on or self.quiet_now == "meet" or getattr(self, "focus_phase", None) == "work" or self.idle_seconds() > 300:
            return
        due = self.games_due()
        if not due or self._games_front() in [k for k, _l in due]:
            return
        b = next((x for x in self.buddies if x.surface and x.isVisible() and not (x.bubble and x.bubble.sticky)), None)
        if b is None:
            return
        k, left = due[0]; g = self.games_cfg()[k]
        g["told"] = game_day(g.get("reset", RESET)); self.save_cfg()
        h, m = parse_hm(g.get("reset", RESET))
        ltxt = fmt_mins(left) if left else "곧"
        self.force_say(b, tone(b.char, f"오늘 {g['name']} 안 켰어! {h}시{f' {m}분' if m else ''}에 초기화야 ({ltxt} 남음)",
                               f"오늘 {g['name']} 안 켰어요! {h}시{f' {m}분' if m else ''}에 초기화예요 ({ltxt} 남음)"), None, raw=True)
        b.set("surprise", 30) if b.surface else None
        self._games_bub = (b, b.bubble, time.time() + left * 60)
        btn = [("오늘은 됐어", lambda: None)]
        if left > 35 and not g.get("snoozed") == g["told"]:
            def later():
                g["snoozed"] = g["told"]; g["told"] = ""; g["snooze"] = time.time() + 1800; self.save_cfg()
            btn.insert(0, ("30분 뒤에 다시", later))
        self.say_buttons(b, btn)
        self.ask_log(f"games: {k} 출석 알림 ({left}분 남음)")
