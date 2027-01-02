"""출석 한 바퀴 (기획안 7탄): 날짜가 바뀌고 컴퓨터 앞에 있으면 한 번 물어보고, 출석 화면을 하나씩 열어 줌.

- 출석 버튼은 사용자가 직접 누름. 펫은 기본 브라우저로 화면만 열고, 로그인 정보나 화면 속 내용은 안 읽음 (세 사이트 다 약관이 자동 접속을 막음)
- 했는지는 [했어, 다음]으로 앎. 연속 날짜는 펫이 센 것이라 사이트와 다를 수 있음
- 묻기: 그날 처음 자리에 있을 때 → [30분 뒤에] 한 번 더 → 밤 11시 30분에 안 했으면 한 번. 하루 세 번까지, [오늘은 쉴래]면 내일까지 조용
- 목록은 처음에 비어 있음. 아는 이름이나 주소를 넣으면 나머지를 채워 줌(KNOWN)
cfg["attend"] = {on, mode "one"|"all", at "00:05", sites [{id, name, url, hint, reward, on, log [날짜] 60개}],
                 day {date, asks, next, skip, late, left [id]}}
"""

import datetime
import re
import time

from PyQt5.QtCore import Qt, QTimer, QUrl
from PyQt5.QtGui import QCursor, QDesktopServices
from PyQt5.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies.controllers.gameside import tone

AT, LATE, KEEP, MAX_ASK = "00:05", (23, 30), 60, 3
# 이름만 쳐도 채워지는 곳: (이름, 다르게 부르는 말, 주소, 누를 것, 받는 것)
KNOWN = (
    ("크랙", "crack 뤼튼", "https://crack.wrtn.ai/cracker?tab=free", "‘무료로 받기’에서 출석을 눌러 주세요", "크래커 350"),
    ("바베챗", "babechat", "https://babechat.ai/prochat", "출석하기를 눌러 주세요", "프로챗 600"),
    ("챗플", "chatple", "https://chatple.live/attendance", "오늘 칸을 눌러 주세요", "플링 500"),
    ("호요랩", "hoyolab 원신 젠존제", "https://www.hoyolab.com", "출석 체크를 눌러 주세요", ""),
)
QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;color:#4a3a44;background:transparent;}
QFrame#bar{background:#fffafc;border:2px solid #e86a9b;border-radius:16px;}
QLabel#n{background:#fbe3ee;color:#a83b65;border-radius:10px;padding:3px 9px;font-weight:bold;} QLabel#nm{font-size:12pt;font-weight:bold;}
QLabel#sub{color:#7d6573;font-size:9pt;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:10px;padding:6px 12px;}
QPushButton:hover{background:#f7cfe0;}
QPushButton#pri{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;padding:7px 16px;}
"""


def today(now=None):
    return (now or datetime.datetime.now()).date().isoformat()


def streak(log, now=None):
    """오늘(아직이면 어제)까지 이어진 날 수"""
    have = set(log or []); d = (now or datetime.datetime.now()).date()
    if d.isoformat() not in have:
        d -= datetime.timedelta(days=1)
    n = 0
    while d.isoformat() in have:
        n += 1; d -= datetime.timedelta(days=1)
    return n


def host(url):
    h = QUrl(url).host().lower()
    return h[4:] if h.startswith("www.") else h


def parse_sites(text):
    """붙여 넣은 글 → 사이트들. 주소나 아는 이름, 여러 개면 쉼표·줄바꿈으로"""
    out = []
    for raw in re.split(r"[,\n]+", text or ""):
        t = raw.strip()
        if not t:
            continue
        z = t.lower().replace(" ", "")
        k = next((k for k in KNOWN if z == k[0] or z in k[1].split()), None)
        if k is None and re.fullmatch(r"(https?://)?[\w-]+(\.[\w-]+)+([/?#]\S*)?", t, re.I):
            url = t if re.match(r"https?://", t, re.I) else "https://" + t
            k = next((k for k in KNOWN if host(k[2]) == host(url)), None)
            k = (k[0], "", url, k[3], k[4]) if k else (host(url), "", url, "출석 버튼을 눌러 주세요", "")
        if k:
            out.append({"id": f"{host(k[2])}{int(time.time() * 1000) % 10 ** 7}{len(out)}", "name": k[0], "url": k[2], "hint": k[3], "reward": k[4], "on": True, "log": []})
    return out


class AttendBar(QWidget):
    """브라우저 위에 작게 떠 있는 안내 띠. 다 돌면 그 자리에서 결과 카드가 됨"""

    def __init__(self, app):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.app = app; self._drag = None
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(QSS)
        v = QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 6)
        self.box = QFrame(); self.box.setObjectName("bar"); v.addWidget(self.box)
        self.lay = QHBoxLayout(self.box); self.lay.setContentsMargins(14, 10, 12, 10); self.lay.setSpacing(12)
        self.home = None

    def fill(self, *parts):
        while self.lay.count():
            it = self.lay.takeAt(0); w = it.widget()
            if w:
                w.hide(); w.deleteLater()
        for p in parts:
            self.lay.addWidget(p, 1 if isinstance(p, QWidget) and p.property("wide") else 0, Qt.AlignVCenter)
        self.layout().activate(); self.adjustSize(); self.place()

    @staticmethod
    def label(text, name=""):
        w = QLabel(text); w.setObjectName(name); return w

    def words(self, *rows):
        w = QWidget(); w.setProperty("wide", True); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(1)
        for t, n in rows:
            v.addWidget(self.label(t, n))
        return w

    @staticmethod
    def button(text, fn, pri=False):
        b = QPushButton(text); b.setObjectName("pri" if pri else ""); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c=False: fn()); return b

    def step(self, i, n, s):
        a = self.app
        self.fill(self.label(f"{i} / {n}", "n"), self.words((s["name"], "nm"), (s.get("hint") or "출석 버튼을 눌러 주세요", ""), ("로그인이 풀렸으면 로그인하거나 건너뛰어도 돼요", "sub")),
                  self.button("건너뛰기", lambda: a.attend_next(False)), self.button("했어, 다음" if i < n else "했어, 끝", lambda: a.attend_next(True), True),
                  self.button("✕", a.attend_stop))

    def result(self, rows, note):
        self.fill(self.label("📅"), self.words(("출석 끝!", "nm"), *[(r, "") for r in rows], (note, "sub")), self.button("닫기", self.close))
        QTimer.singleShot(15000, self.close)

    def place(self):
        if self.home is None:
            self.home = (QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()).name(); moved = False
        else:
            moved = getattr(self, "_moved", False)
        if not moved:
            sc = next((s for s in QApplication.screens() if s.name() == self.home), QApplication.primaryScreen()); g = sc.availableGeometry()
            self.move(g.center().x() - self.width() // 2, g.bottom() - self.height() - 24)

    def mousePressEvent(self, e):
        self._drag = e.globalPos() - self.pos()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self._moved = True; self.move(e.globalPos() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


class AttendController:
    attend_bar = None
    attend_run = None                        # {"left": [id], "n": 전체, "done": [id]}

    def attend_cfg(self):
        c = self.cfg.get("attend")
        if not isinstance(c, dict):
            c = self.cfg["attend"] = {}
        for k, v in (("on", True), ("mode", "one"), ("at", AT), ("sites", [])):
            c.setdefault(k, v)
        return c

    def attend_day(self, now=None):
        """오늘 것 (날짜가 바뀌면 새로 — 지난 날 것은 안 물음)"""
        c = self.attend_cfg(); d = today(now)
        if (c.get("day") or {}).get("date") != d:
            c["day"] = {"date": d, "asks": 0, "next": 0, "skip": False, "late": False, "left": []}
        return c["day"]

    def attend_sites(self, left_only=False, now=None):
        d = today(now)
        return [s for s in self.attend_cfg()["sites"] if s.get("on", True) and not (left_only and d in (s.get("log") or []))]

    def attend_due(self, now=None):
        """지금 물어볼 까닭: '' | 'first' | 'again' | 'late' | 'resume'"""
        now = now or datetime.datetime.now(); c = self.attend_cfg(); ts = now.timestamp()
        if not c["on"] or not self.attend_sites(True, now) or self.attend_run:
            return ""
        d = self.attend_day(now)
        if d["left"] and not d.get("resumed"):
            return "resume"
        if d["skip"] or d["asks"] >= MAX_ASK:
            return ""
        h, m = [int(x) for x in str(c["at"]).split(":")[:2]]
        if (now.hour, now.minute) < (h, m):
            return ""
        if not d["asks"]:
            return "first"
        if d["next"]:
            return "again" if ts >= d["next"] else ""
        return "late" if (now.hour, now.minute) >= LATE and not d["late"] else ""

    def attend_minute(self):
        """1분마다"""
        try:
            self._attend_check()
        except Exception as e:
            self.ask_log(f"attend: {type(e).__name__} {e}")

    def _attend_check(self):
        if self.attend_run and self.game_busy():                 # 하다가 게임을 켬: 남은 곳을 기억했다가 끝난 뒤에
            self.attend_day().update(left=list(self.attend_run["left"]), resumed=False); self.attend_run = None
            self.attend_bar and self.attend_bar.close(); self.save_cfg()
            return
        if self.game_busy() or self.quiet_now == "meet" or getattr(self, "focus_phase", None) == "work" or self.idle_seconds() > 120:
            return
        why = self.attend_due()
        if not why:
            return
        b = next((x for x in self.buddies if x.surface and x.isVisible() and not (x.bubble and x.bubble.sticky)), None)
        if b is None:
            return
        self.attend_ask(b, why)

    def attend_ask(self, b, why):
        d = self.attend_day(); n = len(d["left"]) or len(self.attend_sites(True))
        d["asks"] += 1; d["next"] = 0
        if datetime.datetime.now().timetuple()[3:5] >= LATE:
            d["late"] = True
        lost = [s["name"] for s in self.attend_sites(True) if streak(s.get("log")) >= 3]
        if why == "resume":
            d["resumed"] = True
            txt = tone(b.char, f"아까 하던 출석 {n}곳 남았어. 이어서 갈까?", f"아까 하던 출석 {n}곳 남았어요. 이어서 갈까요?")
        elif why == "late":
            tail = f" {lost[0]} {streak(next(s for s in self.attend_sites(True) if s['name'] == lost[0]).get('log'))}일째 이어 온 거" if lost else ""
            txt = tone(b.char, f"곧 자정이야! 출석 아직 안 했어.{tail + ' 끊겨!' if tail else ''}", f"곧 자정이에요! 출석 아직 안 했어요.{tail + ' 끊겨요!' if tail else ''}")
        else:
            txt = tone(b.char, f"출석하러 갈까? {n}곳이야", f"출석하러 갈까요? {n}곳이에요")
        self.save_cfg()
        self.force_say(b, txt, None, raw=True)
        btn = [("가자", self.attend_start)]
        if why == "first":
            def later():
                self.attend_day()["next"] = time.time() + 1800; self.save_cfg()
            btn.append(("30분 뒤에", later))

        def skip():
            self.attend_day().update(skip=True, left=[]); self.save_cfg()
            if b in self.buddies:
                b.say(tone(b.char, "응, 오늘은 쉬자~", "네, 오늘은 쉬어요~"), 100, force=True)
        btn.append(("오늘은 쉴래", skip))
        self.say_buttons(b, btn)
        self.ask_log(f"attend: 물어봄 ({why}, {n}곳)")

    # ── 한 바퀴 ──
    def attend_start(self, every=False):
        """every = 오늘 이미 한 곳도 다시"""
        d = self.attend_day()
        ids = [i for i in d["left"] if any(s["id"] == i for s in self.attend_sites(True))] or [s["id"] for s in self.attend_sites(not every)]
        d["left"] = []
        if not ids:
            b = self.brief_pet()
            if b:
                b.say(tone(b.char, "오늘 출석은 다 했어!", "오늘 출석은 다 했어요!") if self.attend_sites() else
                      tone(b.char, "출석할 곳이 없어. 환경설정 › 알림·노래에서 더해 줘", "출석할 곳이 없어요. 환경설정 › 알림·노래에서 더해 주세요"), 160, force=True)
            return False
        self.attend_run = {"left": ids, "n": len(ids), "done": []}
        try:
            self.attend_bar and self.attend_bar.close()
        except RuntimeError:
            pass
        self.attend_bar = AttendBar(self)
        if self.attend_cfg()["mode"] == "all":
            for k, i in enumerate(ids):
                QTimer.singleShot(k * 500, lambda u=self._attend_site(i)["url"]: self.attend_open(u))
        self._attend_show()
        self.ask_log(f"attend: 시작 {len(ids)}곳")
        return True

    def _attend_site(self, i):
        return next((s for s in self.attend_cfg()["sites"] if s["id"] == i), None)

    @staticmethod
    def attend_open(url):
        if str(url).lower().startswith(("http://", "https://")):
            QDesktopServices.openUrl(QUrl(url))

    def _attend_show(self):
        r = self.attend_run
        s = self._attend_site(r["left"][0])
        if s is None:                                            # 도는 중에 목록에서 지움
            return self.attend_next(False)
        if self.attend_cfg()["mode"] != "all":
            self.attend_open(s["url"])
        self.attend_bar.step(r["n"] - len(r["left"]) + 1, r["n"], s)
        self.attend_bar.show(); self.attend_bar.raise_()

    def attend_next(self, done):
        r = self.attend_run
        if not r:
            return
        i = r["left"].pop(0); s = self._attend_site(i)
        if done and s is not None:
            log = s.setdefault("log", []); d = today()
            if d not in log:
                log.append(d)
            del log[:-KEEP]; r["done"].append(i); self.save_cfg()
            if getattr(self, "affinity_attend", None):
                self.affinity_attend()
        if r["left"]:
            self._attend_show()
        else:
            self._attend_end()

    def _attend_end(self):
        r, self.attend_run = self.attend_run, None
        done = [s for s in (self._attend_site(i) for i in r["done"]) if s]
        if not self.attend_sites(True):
            self.attend_day()["left"] = []
        else:
            self.attend_day()["skip"] = True                      # 일부러 건너뛴 곳은 오늘 다시 안 물음
        self.save_cfg()
        if not done:
            self.attend_bar.close(); return
        rows = [f"✓ {s['name']}" + (f" · {s['reward']}" if s.get("reward") else "") + f" · {streak(s['log'])}일째" for s in done]
        self.attend_bar.result(rows, "며칠째인지는 펫이 센 거라 사이트와 다를 수 있어요")
        b = self.brief_pet()
        self.inbox_add("attend", b, "출석: " + ", ".join(f"{s['name']} {streak(s['log'])}일째" for s in done))
        if b and b.surface:
            b.set("cheer", 60)
        self.ask_log(f"attend: 끝 {len(done)}/{r['n']}")

    def attend_stop(self):
        """✕: 남은 곳은 오늘 다시 안 물음 (말로 시키거나 패널에서 이어 할 수 있음)"""
        r, self.attend_run = self.attend_run, None
        if r:
            self.attend_day()["skip"] = True; self.save_cfg()
        self.attend_bar and self.attend_bar.close()

    def attend_row(self):
        """빠른 패널 한 줄 (남은 곳이 있을 때만)"""
        al, left = self.attend_sites(), self.attend_sites(True)
        if not al or not left or not self.attend_cfg()["on"]:
            return None
        return ("📅", f"출석 {len(al) - len(left)}/{len(al)}", ", ".join(s["name"] for s in left[:4]) + " 남았어요", "가자")
