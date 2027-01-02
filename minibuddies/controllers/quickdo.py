"""바로 시키기 (기획안 6탄 ④): 물어보기 칸·팔레트에 쓴 말이 '시키는 말'이면 Claude 를 거치지 않고 바로.

match(글, app, 펫) → 할 일 목록(맞는 것부터). 할 일 = {"id", "ic", "name", "sub", "run": fn() → 결과, "sure": Enter 로 바로 해도 되는지}
결과 = {"say": 말풍선 글, "undo": 취소 함수 또는 None, "keep": 눌러야 닫힘, "mem": 메모리 표} (없으면 말 없이)
- 되돌릴 수 있거나 보기만 하는 일만 넣음. AI 권한·연결·지우기 같은 건 일부러 없음(settings_talk 와 같은 원칙)
- 문장이 길거나 묻는 말(추천·방법…)이면 sure=False → Claude 줄이 먼저 오고 이건 눌러야 함
"""

import datetime
import os
import random
import re
import time

from PyQt5.QtCore import QTimer

from minibuddies.controllers.assistant import briefdata as bd
from minibuddies.controllers.gameside import fmt_mins, tone

ASKING = re.compile(r"추천|방법|하는법|는법|어떻게|뭐야|뭐지|무슨|누구|왜|언제부터|설명|알아봐|찾아봐|검색|번역|써줘|만들어|이유|까닭|무슨뜻")
# '확실한' 말 = 꾸밈말 + 시키는 말 + 말끝 으로만 된 것 ('숨어' 는 확실, '숨어 있는 맛집' 은 아님)
FILL = "(?:펫|너도|너를|너|좀|조금|더|한번|그냥|얼른|빨리|제발|잠깐만|잠깐|잠시|이제|지금|다시|야|얘|일단|혹시|우리|나|내|훨씬|아주|너무|모두|다)"
TAIL = ("(?:좀|해줄수있어|해줄래|해주라|해주세요|해주렴|해줘요|해줘|해봐|해라|해요|해|하자|하렴|줄수있어|줄래|줘라|줘요|줘|주라|주세요|주렴|볼래|봐|있어줘|있어봐|있어라|있어|있으렴|있을래|있자|"
        "으렴|어라|아라|렴|라|자|요|부탁해|부탁|할래|할게|하고싶어|하고싶다|돼|될까|되나|되니|제발|응|알겠지|알았지|면안돼|면안될까)")
KNUM = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10,
        "오": 5, "십": 10, "십오": 15, "이십": 20, "삼십": 30, "사십": 40, "사십오": 45, "오십": 50}
EXE_NAME = {"whale.exe": "웨일", "chrome.exe": "크롬", "msedge.exe": "엣지", "firefox.exe": "파이어폭스", "claude.exe": "Claude", "chatgpt.exe": "ChatGPT",
            "blender.exe": "블렌더", "discord.exe": "디스코드", "kakaotalk.exe": "카카오톡", "explorer.exe": "윈도우 탐색기", "code.exe": "VS Code",
            "steam.exe": "스팀", "steamwebhelper.exe": "스팀", "memory compression": "압축해 둔 메모리(윈도우)", "msedgewebview2.exe": "앱 속 브라우저(웹뷰)",
            "dwm.exe": "화면 그리기(윈도우)", "svchost.exe": "윈도우 서비스", "msmpeng.exe": "윈도우 백신", "vmmem": "WSL·가상 머신", "vmmemwsl": "WSL",
            "photoshop.exe": "포토샵", "obs64.exe": "OBS", "potplayermini64.exe": "팟플레이어", "nvcontainer.exe": "엔비디아", "searchhost.exe": "윈도우 검색",
            "nexonplug.exe": "넥슨 플러그", "wallpaper64.exe": "월페이퍼 엔진", "wallpaper32.exe": "월페이퍼 엔진", "": "꼬마 친구들"}


def squash(t):
    """띄어쓰기·부호를 뺀 글 (껐 다 켜!! → 껐다켜)"""
    return re.sub(r"[\s?!.,~…·'\"ㅠㅜㅋㅎ^;]+", "", str(t or "")).lower()


# ── 언제 ──
def _num(s):
    return int(s) if s and s.isdigit() else KNUM.get(s or "", 0)


_N = r"(\d+|" + "|".join(sorted(KNUM, key=len, reverse=True)) + ")"
REL = re.compile(rf"(?:{_N}\s*시간\s*(반)?\s*)?(?:{_N}\s*분\s*)?\s*(?:뒤|후|있다가?|이따가?)에?")
TIMER = re.compile(rf"{_N}\s*(분|시간)\s*(?:짜리\s*)?타이머")
ABS = re.compile(r"(오늘|내일|모레)?\s*(?:(\d{1,2})\s*월\s*(\d{1,2})\s*일(?:에)?)?\s*(오전|오후|아침|점심|낮|저녁|밤|새벽|[ap]\.?m\.?)?\s*"
                 r"(\d{1,2})\s*(?::\s*(\d{2})|시\s*(?:(\d{1,2})\s*분|(반))?)\s*([ap]\.?m\.?)?\s*(?:쯤|정각)?\s*에?", re.I)


def parse_when(t, now):
    """글에서 시각 찾기 → (시각, 그 부분을 뺀 글, '10분 뒤'처럼 지금부터 센 것인지). 없으면 None"""
    m = TIMER.search(t)
    if m:
        n = _num(m.group(1)) * (60 if m.group(2) == "시간" else 1)
        return (now + datetime.timedelta(minutes=n), (t[:m.start()] + " " + t[m.end():]).strip() or "타이머 끝!", True) if n else None
    for m in REL.finditer(t):
        if m.group(1) or m.group(3):
            n = _num(m.group(1)) * 60 + (30 if m.group(2) else 0) + _num(m.group(3))
            if 0 < n <= 7 * 1440:
                return now + datetime.timedelta(minutes=n), (t[:m.start()] + " " + t[m.end():]).strip(), True
    m = ABS.search(t)
    if not m:
        return None
    day, mon, dd, part, h, mi1, mi2, half, ap = m.groups()
    h, mi = int(h), int(mi1 or mi2 or (30 if half else 0))
    if h > 24 or mi > 59:
        return None
    part = (part or ap or "").lower().replace(".", "")
    if part in ("오후", "저녁", "낮", "점심", "밤", "pm") and h < 12 and not (part == "낮" and h in (10, 11)):
        h += 12
    elif part in ("밤", "오전", "새벽", "am") and h == 12:
        h = 24 if part == "밤" else 0
    base = now.date()
    if mon:
        try:
            base = datetime.date(now.year, int(mon), int(dd))
        except ValueError:
            return None
        if base < now.date():
            base = base.replace(year=now.year + 1)
    elif day:
        base += datetime.timedelta(days={"오늘": 0, "내일": 1, "모레": 2}[day])
    at = datetime.datetime.combine(base, datetime.time()) + datetime.timedelta(hours=h, minutes=mi)
    if not part and h < 12:                                       # '9시' — 오늘이면 다음에 오는 9시, 다른 날이면 7~11시는 아침·나머지는 낮
        if day in (None, "오늘") and not mon:
            at = next((x for x in (at, at + datetime.timedelta(hours=12), at + datetime.timedelta(days=1)) if x > now), at)
        elif h < 7:
            at += datetime.timedelta(hours=12)
    if at <= now:
        if mon or day:
            return None
        at += datetime.timedelta(days=1)
    return at, (t[:m.start()] + " " + t[m.end():]).strip(), False


def remind_what(rest):
    """'빨래 꺼내라고 알려 줘' → '빨래 꺼내기'"""
    s = re.sub(r"(?:좀\s*)?(?:알려|알림|알람|깨워|말해|불러|얘기해|이야기해|리마인드|예약|맞춰|울려).*$", "", rest).strip(" ,.~!?")
    s = re.sub(r"(?:이라고|라고는|다고는)$", "", s) if s.endswith("이라고") else re.sub(r"(?:으라고|라고)$", "기", s) if s.endswith("라고") else re.sub(r"다고$", "다", s)
    return re.sub(r"(?<=\S)\s*(?:을|를|좀)$", "", s.strip()).strip()


def gb(n):
    return f"{n / 1073741824:.1f}GB"


# ── 알아듣기 ──
class QuickDo:
    """한 번의 알아듣기: 글 t, 앱 a, 물어본 펫 b"""

    def __init__(self, app, b, text, now=None):
        self.a, self.b, self.t, self.now = app, b, str(text or "").strip(), now or datetime.datetime.now()
        lab = app.chars[b.char]["label"] if b is not None else ""
        self.t = re.sub(rf"^{re.escape(lab)}\s*(?:야|아|씨|님|,)?\s+", "", self.t) if lab else self.t      # '아리사야 노래 꺼 줘'
        self.z = squash(self.t)
        self.ask = bool(ASKING.search(self.z))
        self.char = b.char if b is not None else ""

    def act(self, id_, ic, name, sub, run, core=None, limit=40, ask_ok=False):
        """core = 시키는 말의 알맹이(정규식). 꾸밈말·말끝을 빼고 그것뿐이면 확실한 것"""
        sure = len(self.z) <= limit and (ask_ok or not self.ask)
        if core is not None:
            sure = sure and bool(re.fullmatch(f"{FILL}*(?:{core}){TAIL}*", self.z))
        return {"id": id_, "ic": ic, "name": name, "sub": sub, "run": run, "sure": sure}

    def has(self, pat):
        return re.search(pat, self.z)

    def say(self, casual, polite):
        return tone(self.char, casual, polite)

    def find(self):
        if len(self.z) < 1:
            return []
        out = []
        for fn in (self.why, self.memory, self.restart, self.update, self.remind, self.focus, self.brief, self.errand, self.mail, self.attend, self.night, self.watch, self.music, self.wall, self.game,
                   self.friend, self.outfit, self.size, self.quiet, self.stay, self.touch, self.light, self.settings):
            try:
                x = fn()
            except Exception as e:
                self.a.ask_log(f"quick do {fn.__name__}: {type(e).__name__} {e}"); x = None
            if x:
                out.append(x)
        return sorted(out, key=lambda x: not x["sure"])

    # 펫 자신
    def restart(self):
        core = r"(?:프로그램|앱|꼬마친구들)?(?:을|를)?(?:(?:껐다|껏다|꺼졌다)가?(?:다시)?켜|다시켜|켜|재시작|재부팅|리스타트)"
        if self.has(r"(껐다|껏다|꺼졌다)가?(다시)?켜|다시켜|재시작|재부팅|리스타트") and not self.has(r"컴퓨터|컴터|피시|피씨|pc|윈도우|노래|음악|배경|게임|타이머|알람|말풍선"):
            def run():
                self.a.cfg["hello_after"] = {"char": self.char, "t": time.time()}; self.a.save_cfg()
                QTimer.singleShot(900, self.a.restart_with_update)
                return {"say": self.say("금방 다시 올게~!", "금방 다시 올게요~!")}
            return self.act("restart", "🔄", "펫 다시 시작", "몇 초면 돼요. 제자리에 다시 나와요", run, core)

    def update(self):
        if self.has(r"업데이트|새버전") and self.has(r"해|확인|받|있|켜|깔"):
            if getattr(self.a, "upd_ready", None):
                return self.act("update", "⬆", "받아 둔 업데이트로 다시 시작", "새 버전 v" + self.a.upd_ready_ver(), lambda: self.a.upd_install("말로") and None, limit=16, ask_ok=True)
            return self.act("update", "⬆", "업데이트 확인하기", "새 버전이 있으면 받고 다시 시작해요", lambda: self.a.check_update(quiet=False), limit=16, ask_ok=True)

    def why(self):
        if self.has(r"왜|이유|자꾸|까닭|또") and self.has(r"꺼지|꺼졌|꺼져|튕|죽었|죽어|다시켜[졌지]|사라[졌지]") and not self.has(r"컴퓨터|컴터|모니터|노래|음악|게임|인터넷|와이파이|화면"):
            def run():
                text, _bad = self.a.boots_text()
                return {"say": text, "keep": True}
            return self.act("why", "🩺", "왜 꺼졌는지 보기", "펫이 남긴 기록에서", run, limit=30, ask_ok=True)

    def memory(self):
        if (self.has(r"램|메모리|ram|memory") and self.has(r"뭐|어디|왜|누가|많이|먹|쓰|꽉|찼|차있|확인|보여|봐|부족|잡아") or self.z in ("램", "메모리", "ram", "램확인")
                or self.has(r"컴퓨터|컴터|피시|피씨|pc|윈도우") and self.has(r"느려|느리|버벅|무거|렉")) and not self.has(r"추천|얼마짜리|가격|사야|살까|업그레이드"):
            return self.act("memory", "📊", "메모리 많이 쓰는 것 보기", "지금 재서 큰 것부터", lambda: self.a.quick_memory(self.char), ask_ok=True)

    def quiet(self):
        core = r"조용히|조용|쉿|닥쳐|시끄러워|시끄럽다|시끄럽네|말(?:좀)?(?:하지마|걸지마|그만)|입다물어?"
        if self.has(core):
            old = self.a.cfg.get("chat", 2)

            def run():
                self._chat(0)
                return {"say": self.say("응… 조용히 있을게", "네… 조용히 있을게요"), "undo": lambda: self._chat(old)}
            return self.act("quiet", "🤫", "조용히 있기", "혼잣말을 꺼요. 쓰다듬으면 반응은 해요", run, core)
        core = r"말해도|말많이|수다떨어|수다쟁이모드|말좀많이|떠들어도|떠들어"
        if self.has(core):
            old = self.a.cfg.get("chat", 2)

            def run():
                self._chat(2 if old < 2 else 3)
                return {"say": self.say("야호, 말해도 된다!", "야호, 말해도 된대요!"), "undo": lambda: self._chat(old)}
            return self.act("talk", "💬", "다시 말하기", "혼잣말을 " + ("보통으로" if old < 2 else "많이"), run, core)

    def _chat(self, v):
        self.a.cfg["chat"] = v; self.a.save_cfg(); self.a.quiet_tick()

    def stay(self):
        core = r"(?:제자리에|거기|그자리에|한자리에)?(?:좀)?가만(?:히|있어)|제자리에?(?:있어|모드)?|움직이지마|그만(?:움직여|돌아다녀)|얌전히|돌아다니지마|한자리에|거기있어|정신사나워"
        if self.has(core):
            old = bool(self.a.cfg.get("rest_mode", False))

            def run():
                self.a.set_rest(True)
                return {"say": self.say("여기 가만히 있을게~", "여기 가만히 있을게요~"), "undo": None if old else lambda: self.a.set_rest(False)}
            return self.act("stay", "🪑", "그 자리에 가만히 있기", "책 읽거나 게임하면서 안 돌아다녀요", run, core)
        core = r"(?:마음대로)?(?:움직여도|돌아다녀도|돌아다녀|움직여|놀아도|놀아|뛰어놀아)|산책해|산책가|산책하러가"
        if self.has(r"움직여|돌아다녀|마음대로놀|산책[해가하]|뛰어놀") and not self.has(r"배경|창|위젯"):
            rest, stay = bool(self.a.cfg.get("rest_mode")), bool(self.a.cfg.get("stay"))

            def put(r, s):
                self.a.set_rest(r); self.a.set_stay(s)

            def run():
                put(False, False)
                return {"say": self.say("신난다, 산책이다!", "신나요, 산책이다!"), "undo": (lambda: put(rest, stay)) if rest or stay else None}
            return self.act("roam", "🚶", "다시 돌아다니기", "제자리 모드·한 자리에 있기를 꺼요", run, core)

    def size(self):
        m = self.has(r"(크게|커져|키워|확대)|(작게|작아져|줄여|축소)")
        if m and not self.has(r"글자|글씨|말풍선|폰트|소리|볼륨|음량|창|위젯|화면|사진|이미지|메모리|램"):
            old = self.a.size; new = max(64, min(800, int(round(old * (1.25 if m.group(1) else 0.8) / 2) * 2)))

            def run():
                self.a.set_size(new)
                return {"say": self.say("짠!", "짠! 어때요?"), "undo": lambda: self.a.set_size(old)}
            return self.act("size", "🔍", "펫 " + ("크게" if m.group(1) else "작게"), f"{old} → {new}", run, r"(?:몸|크기|키|사이즈)?(?:을|를)?(?:좀)?(?:크게|커져|키워|확대|작게|작아져|줄여|축소)")

    def outfit(self):
        if not (self.has(r"옷|의상|코디|복장") and self.has(r"갈아|바꿔|바꾸|입어|입혀|딴거|다른")):
            return None
        a, c = self.a, self.char
        ofs = list(a.outfits.get(c, {}))
        if len(ofs) < 2:
            return None
        old = a.outfit.get(c)
        want = next((o for o in ofs if squash(a.outfit_label(c, o)) in self.z and o != old), None) or random.choice([o for o in ofs if o != old])

        def run():
            a.set_outfit(c, want)
            return {"say": "", "undo": lambda: a.set_outfit(c, old, say=False)}
        return self.act("outfit", "👗", "옷 갈아입기", a.outfit_label(c, want), run, r".{0,8}(?:옷|의상|코디|복장)(?:좀|을|으로|로)?(?:딴거|다른거|다른걸)?(?:으로|로)?(?:갈아입어|갈아|바꿔|바꾸|입어|입혀)")

    def friend(self):
        a = self.a
        best = None
        for c in a.roster or a.chars:
            z = squash((a.chars.get(c) or {}).get("label", ""))
            m = re.match(rf"{re.escape(z)}(이|야|아|도|랑|좀|를|을|하고)?(.*)$", self.z) if z else None
            if m and (best is None or len(z) > len(best[1])):
                best = (c, z, m.group(2))
        if not best:
            return None
        c, _z, tail = best; lab = a.chars[c]["label"]
        here = next((b for b in a.buddies if b.char == c and b.state not in ("balloon", "dig")), None)
        if re.match(r"(불러|부르|데려|나와|나오|소환|등장|보고싶|같이놀)", tail):
            def run():
                if here:
                    return {"say": self.say(f"{lab}? 벌써 와 있는데?", f"{lab}요? 벌써 와 있어요!")}
                old = list(a.team or [])
                if a.one_each and c not in old:
                    a.set_team(old + [c])
                else:
                    a.add(None, "drop", c)
                return {"say": self.say(f"{lab} 불렀어!", f"{lab} 불렀어요!"), "undo": (lambda: a.set_team(old)) if a.one_each and c not in old else None}
            return self.act("call", "📣", f"{lab} 부르기", "하늘에서 내려와요" if not here else "벌써 와 있어요", run, r".+")
        if here and len(a.buddies) > 1 and re.match(r"(보내|집에|들어가|그만|내보내|빼)", tail):
            return self.act("leave", "🎈", f"{lab} 보내기", "되돌리기 할 수 있어요", lambda: a.undo_leave(here), r".+")

    def touch(self):
        core = r"(?:터치|클릭)(?:를|을|좀)?(?:꺼|끄|안되게|통과|켜|되게)"
        m = self.has(r"(터치|클릭)(를|을|좀)?(꺼|끄|안되게|통과)|(터치|클릭)(를|을|좀)?(켜|되게)")
        if m:
            on = bool(m.group(1)); old = bool(self.a.cfg.get("passthru", False))

            def run():
                self.a.set_passthru(on)
                return {"say": self.say("이제 나를 통과해서 눌려!", "이제 저를 통과해서 눌려요!") if on else self.say("이제 만질 수 있어!", "이제 만질 수 있어요!"),
                        "undo": lambda: self.a.set_passthru(old)}
            return self.act("touch", "👆", "클릭 통과 " + ("켜기" if on else "끄기"), "펫 뒤의 창이 눌려요" if on else "펫을 만질 수 있어요", run, core)

    def light(self):
        if self.has(r"가볍게"):
            on = self.a.light_on()
            return self.act("light", "🪶", "펫 가볍게 돌리기", "덜 자주 그리고 기억해 둔 그림을 비워요",
                            lambda: (self.a.light_set(True), {"say": self.say("몸이 가벼워졌어~", "몸이 가벼워졌어요~"), "undo": None if on else lambda: self.a.light_set(False)})[1], r"(?:몸|펫)?(?:을)?가볍게(?:돌려|돌아)?")

    def game(self):
        core = r"숨어|숨겨|안보이게|게임모드(?:켜|시작)?|사라져|비켜"
        if self.has(core) and not self.has(r"숨바꼭질|끝|꺼|끄"):
            hk = self.a.hotkey_label("game")
            return self.act("hide", "🎮", "전부 숨기 (게임 모드)", (f"{hk} 를 누르면 돌아와요" if hk else "트레이 아이콘을 누르면 돌아와요"), lambda: QTimer.singleShot(300, lambda: self.a.game_mode(True)), core)

    def errand(self):
        core = r"(?:맡긴|시킨)(?:일|거|것)(?:들)?(?:보여|보기|열어|어떻게됐어|어디까지했어|다했어|목록)?|일감(?:보여|보기|목록|열어)?"
        if re.fullmatch(f"{FILL}*(?:{core}){TAIL}*[?]?", self.z):
            return self.act("errand", "🧳", "맡긴 일 보기", "하는 중인 것과 끝난 것", self.a.open_errands, ask_ok=True)

    def mail(self):
        r = self.a.mail_reply_find(self.t)
        if r:
            return self.act("mail_reply", "✉️", f"{r[0]['name'][:14]} 메일에 답장 쓰기", "초안만 써 둬요. 보내기는 직접 눌러요", lambda: self.a.mail_reply_open(*r), limit=60, ask_ok=True)
        if self.a.mail_match(self.z):
            on = bool(self.a.mail_accts())
            return self.act("mail", "✉️", "메일에서 찾아보기" if on else "편지함에 메일 붙이기", "편지함의 메일만 보고 대답해요" if on else "네이버와 지메일을 한곳에서 봐요", lambda: self.a.mail_ask(self.b, self.t), limit=28, ask_ok=True)

    def attend(self):
        if self.has(r"출석|출첵|출체"):
            row = self.a.attend_row()
            sub = row[1] + " · " + row[2] if row else "오늘은 다 했어요" if self.a.attend_sites() else "환경설정 › 알림·노래에서 사이트를 더해 주세요"
            return self.act("attend", "📅", "출석하러 가기", sub, lambda: self.a.attend_start() and None, r"(?:오늘)?(?:출석체크|출석|출첵|출체)(?:을|를|좀)?(?:하자|하러가자|가자|해|시작|돌자)?", ask_ok=True)

    def night(self):
        core = r"(?:나|이제|나이제|그만)?(?:(?:자러)(?:갈게|간다|갈래|가야지|갈께)|잘게|잘래|잔다|자야지|잘자|굿나잇|굿나잍|안녕히주무세요|잘자요)"
        if self.has(core) and not self.has(r"재워|재우|잘자라|노래"):
            return self.act("night", "🌙", "잘 자 준비하기", "남은 것을 확인하고, 끝나면 컴퓨터를 재우거나 꺼요", lambda: QTimer.singleShot(200, lambda: self.a.night_open(self.b)), core, ask_ok=True)

    def watch(self):
        core = r"(?:이거|이것|이창|저거|지금이거|그거|받는거|다운로드)?(?:다)?(?:끝나면|되면|받으면|나오면|완료되면|뽑으면)(?:좀)?(?:알려|말해|불러|얘기해)|(?:이창|이거|저거)(?:좀)?(?:지켜|봐)"
        if self.has(core):
            return self.act("watch", "👀", "끝나면 알려 주기", "앞에 있는 창을 지켜봐요", lambda: QTimer.singleShot(400, lambda: self.a.watch_front(self.b)), core, ask_ok=True)

    # 소리·배경
    def music(self):
        if not self.has(r"노래|음악|뮤직|브금|bgm|재생목록"):
            return None
        a = self.a; noun = r".{0,12}(?:노래|음악|뮤직|브금|bgm|재생목록)(?:를|을|좀|은|는)?(?:이제|좀)?"
        if self.has(r"(꺼|끄|멈|그만|정지|스톱|stop)"):
            on = getattr(a, "music_on", None)

            def run():
                if not getattr(a, "music_on", None):
                    return {"say": self.say("지금 내가 튼 노래는 없는데?", "지금 제가 튼 노래는 없어요")}
                a.stop_music(say=False)
                return {"say": self.say("껐어. 쉿…", "껐어요. 쉿…")}
            return self.act("music_off", "🎵", "노래 끄기", f"지금 나오는 것: {on}" if on else "펫이 튼 노래가 없어요", run, noun + r"(?:꺼|끄|멈춰|그만|정지|스톱|stop)(?:틀어)?")
        lst = a.music_list()
        if self.has(r"(틀|켜|재생|들려|듣고|play)") and lst and not self.has(r"추천"):
            it = next((x for x in lst if squash(x.get("name")) and squash(x.get("name")) in self.z), None) or random.choice(lst)
            return self.act("music_on", "🎵", "노래 틀기", it.get("name") or "내 재생목록", lambda: a.play_music(it) and None, noun + r"(?:아무거나|하나)?(?:틀어|켜|재생|들려|play)")

    def wall(self):
        if not self.has(r"배경|바탕화면|월페이퍼"):
            return None
        a = self.a; on = bool(a.wcfg().get("on")); noun = r"(?:배경화면|바탕화면|배경|월페이퍼)(?:을|를|좀|은)?(?:이제|좀)?"
        if self.has(r"(바꿔|바꾸|딴거|다른|랜덤|무작위|아무거나)") and not self.has(r"색|글자"):
            return self.act("wall", "🖼", "배경 바꾸기", "가진 배경 중에서 아무거나 (되돌리기 가능)", lambda: a.wall_undoable(a.wall_random) and None,
                            r"(?:다른|딴)?" + noun + r"(?:딴거|다른거|다른걸|랜덤|무작위|아무거나)?(?:로|으로)?(?:바꿔|바꾸)?")
        if on and self.has(r"(멈|정지|스톱|일시)"):
            return self.act("wall_stop", "⏸", "배경 멈추기", "그림은 그대로 보여요", lambda: (a.wall_pause_all(True), {"say": self.say("배경 멈췄어!", "배경 멈췄어요!"), "undo": lambda: a.wall_pause_all(False)})[1], noun + r"(?:멈춰|정지|스톱|일시정지|일시멈춤)")
        if on and self.has(r"(다시|계속)(틀|움직|재생|켜)|재생"):
            return self.act("wall_go", "▶", "배경 다시 움직이기", "", lambda: (a.wall_pause_all(False), {"say": self.say("다시 움직여!", "다시 움직여요!")})[1], noun + r"(?:다시|계속)?(?:틀어|움직여|재생|켜)")
        if on and self.has(r"(꺼|끄|없애)"):
            def back():
                a.wcfg()["on"] = True; a.save_cfg(); a.wall_apply_all()
            return self.act("wall_off", "🖼", "배경 끄기", "고른 배경은 남겨 둬요", lambda: (a.wall_off(), {"say": self.say("배경 껐어!", "배경 껐어요!"), "undo": back})[1], noun + r"(?:꺼|끄|없애)")

    # 시간
    def remind(self):
        if not self.has(r"(알려|깨워|말해|불러|얘기해|울려|맞춰)(줘|줄|주|라|$)|알림|알람|리마인드|타이머"):
            return None
        got = parse_when(self.t, self.now)
        if not got:
            return None
        at, rest, rel = got; what = remind_what(rest)
        clock = f"{at.hour % 12 or 12}:{at:%M}"
        label = f"{fmt_mins(round((at - self.now).total_seconds() / 60))} 뒤({clock})" if rel else f"{bd.when_day(at, self.now)} {bd.part_of_day(at.hour)} {clock}"
        a, who = self.a, self.char

        def run():
            r = a.add_reminder(what or "시간 됐어요!", minutes=(at - self.now).total_seconds() / 60, who=who) if rel else \
                a.add_reminder(what or "시간 됐어요!", at=at.strftime("%Y-%m-%d %H:%M"), who=who)
            if not r:
                return {"say": self.say("시각을 못 알아들었어…", "시각을 못 알아들었어요…")}
            return {"say": self.say(f"{label}에 부를게!", f"{label}에 부를게요!") + (f" ({what})" if what else ""), "undo": lambda: self._unremind(r)}
        return self.act("remind", "⏰", f"{label}에 알림", what or "무엇을 알려 줄지 적으면 같이 말해요", run, limit=60, ask_ok=True)

    def _unremind(self, r):
        self.a.cfg["reminders"] = [x for x in self.a.cfg.get("reminders", []) if x is not r and x != r]; self.a.save_cfg()

    def focus(self):
        if not self.has(r"집중|뽀모도로|공부모드"):
            return None
        a = self.a
        if a.focus_phase and self.has(r"(끝|그만|꺼|끄|멈|취소)"):
            return self.act("focus_off", "⏱", "집중 모드 끝내기", a.focus_label(), lambda: a.focus_stop() and None, r"(?:집중|공부|뽀모도로)(?:모드)?(?:을|를)?(?:끝|끝내|그만|꺼|끄|멈춰|취소)")
        m = re.search(r"(\d{1,3})분", self.z)
        if self.has(r"시작|할게|하자|해줘|켜|모드|할래|해보") or m or self.z == "집중":
            n = max(5, min(180, int(m.group(1)))) if m else a.focus_default()[0]
            return self.act("focus", "⏱", f"집중 {n}분 시작", "그동안 조용히 있다가 끝나면 불러요", lambda: a.focus_start(n, 5 if n <= 30 else 10) and None,
                            r"(?:\d{1,3}분(?:만|동안|간)?)?(?:집중|공부모드|뽀모도로)(?:모드)?(?:을|를)?(?:\d{1,3}분(?:만|동안|간)?)?(?:시작|켜)?")

    # 소식·창
    def brief(self):
        if not self.has(r"브리핑|(오늘|새|무슨)소식|오늘뉴스"):
            return None
        a = self.a
        if self.has(r"(다시|지금|새로)?(받|찾)") and a.brief_keys():
            return self.act("brief_get", "📰", "지금 브리핑 찾기", "1~3분쯤 걸려요 (Claude 사용량이 들어요)", lambda: a.start_briefing(force=True), limit=16)
        if self.has(r"보여|볼래|보자|읽어|열어|띄워|줘|있") or len(self.z) <= 5:
            def run():
                if (a.cfg.get("brief_card") or {}).get("st") in ("ready", "later") and a.brief_show(self.b):
                    return None
                a.open_briefing()
            return self.act("brief", "📰", "브리핑 보기", "찾아 둔 관심사 소식", run, limit=14, ask_ok=True)

    def settings(self):
        m = re.match(r"(.*?)(환경)?설정(창)?(을|좀)?(열|보여|켜|어디|띄워)", self.z)
        if m:
            q = m.group(1)
            return self.act("settings", "⚙", "환경설정 열기", f"'{q}' 찾기" if q else "", lambda: self.a.open_settings_search(q) if q else self.a.open_settings(), limit=20, ask_ok=True)


class QuickDoController:
    def quick_match(self, text, b=None):
        """쓴 글에 맞는 바로 할 일들 (확실한 것부터)"""
        b = b or self.brief_pet()
        return QuickDo(self, b, text).find() if self.cfg.get("quick_do", True) else []

    def quick_run(self, act, b):
        """바로 하기 → 결과 말풍선 (+ [취소])"""
        self.ask_log(f"quick do: {act['id']}")
        try:
            r = act["run"]()
        except Exception as e:
            self.ask_log(f"quick do error: {act['id']} {type(e).__name__} {e}")
            r = {"say": tone(getattr(b, "char", ""), "앗, 잘 안 됐어…", "앗, 잘 안 됐어요…")}
        if not isinstance(r, dict):
            return
        if b not in self.buddies or not b.isVisible():
            b = self.brief_pet()
        if b is None:
            return
        b.user_t = time.monotonic()
        if r.get("mem"):
            from minibuddies.ui.dialogs.memcard import MemCard
            self.mem_card = MemCard(self, b, r["mem"]); return
        if r.get("say"):
            b.say_lock = 0
            if r.get("keep"):
                self.force_say(b, r["say"], None, raw=True)
            else:
                b.say(r["say"], 420, force=True)
        if r.get("undo") and b.bubble is not None:
            def undo(fn=r["undo"]):
                fn(); self.ask_log(f"quick do: undo {act['id']}")
                if b in self.buddies:
                    b.say(tone(b.char, "되돌렸어!", "되돌렸어요!"), 120, force=True)
            self.say_buttons(b, [("취소", undo)], life_ms=20000)
        elif r.get("undo"):
            self.undo_toast(act["name"], r["undo"])

    def quick_memory(self, char=""):
        """메모리를 많이 쓰는 프로그램 (지금 잰 것)"""
        from minibuddies import procinfo
        top, miss = procinfo.top_memory(procinfo.tree(os.getpid(), procinfo.parents()))
        if not top:
            return {"say": tone(char, "지금은 잴 수가 없어…", "지금은 잴 수가 없어요…")}
        games = self.games_cfg()
        rows = []
        for exe, n in top:
            k = exe.lower()
            rows.append((EXE_NAME.get(k) or (games.get(k) or {}).get("name") or re.sub(r"\.exe$", "", exe, flags=re.I), n, exe == ""))
        total, used = procinfo.ram()
        big = rows[0][0]
        return {"mem": {"rows": rows, "total": total, "used": used, "miss": miss,
                        "say": tone(char, f"{bd.josa(big, '이', '가')} 제일 많이 먹고 있어!", f"{bd.josa(big, '이', '가')} 제일 많이 먹고 있어요!")}}

    def hello_after(self):
        """'껐다 켜'로 다시 켜진 뒤 한마디"""
        h = self.cfg.pop("hello_after", None)
        if not h:
            return
        self.save_cfg()
        b = next((x for x in self.buddies if x.char == h.get("char")), None) or self.brief_pet()
        if b is not None and time.time() - h.get("t", 0) < 180:
            b.set("cheer", 90)
            b.say(tone(b.char, "다녀왔어! 새로 켰어~ 아까 그 자리 맞지?", "다녀왔어요! 새로 켰어요~ 아까 그 자리 맞죠?"), 300, force=True)
