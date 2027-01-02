"""다 되면 알려 줘 (기획안 18탄): 창이 하는 일이 끝나면 펫이 말해 줌.

맡기기: 펫을 창 위에 놓기(처음 세 번은 물어보고, 그 뒤엔 Shift 를 누르고 놓을 때만) · 메뉴 '앞에 있는 창 지켜봐' · '이거 끝나면 알려 줘'
보는 방법(kind)
  file  받는 중 표시 파일(.crdownload …)이 사라지고 30초   — 확실
  exit  프로그램이 꺼짐                                     — 확실
  title 창 제목의 NN% 가 100 이 되거나 사라짐              — 확실
  idle  바쁘던 프로그램이 1분 동안 한가함                   — '끝난 것 같아'
  area  화면 한 곳의 그림이 바뀌다가 20초 동안 그대로       — '끝난 것 같아' (작은 그림 두 장의 차이만 보고 바로 버림)
2초마다 봄. 다섯 개까지, 12시간 지나면 그만. 켜 둔 동안만 기억함.
"""

import os
import re
import time

from PyQt5.QtCore import QPoint, QRect, Qt, QTimer, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter, QPen
from PyQt5.QtWidgets import QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies import winwatch as ww
from minibuddies.controllers.gameside import fmt_mins, tone

EVERY, MAX, LIMIT, STUCK = 2, 5, 12 * 3600, 600
PCT = re.compile(r"(?<!\d)(\d{1,3}(?:\.\d+)?)\s*%")
HOW = {"file": "받는 중인 파일을 봐요", "exit": "프로그램이 꺼지는지 봐요", "title": "창 제목의 %를 봐요", "idle": "프로그램이 한가해지는지 봐요", "area": "화면 한 곳이 멈추는지 봐요"}


def size_text(n):
    return f"{n / 1e9:.1f}GB" if n >= 1e9 else f"{n / 1e6:.0f}MB" if n >= 1e6 else f"{max(1, n // 1000)}KB"


def title_pct(t):
    m = PCT.search(t or "")
    return float(m.group(1)) if m and float(m.group(1)) <= 100 else None


def short(w):
    """창 이름 짧게: '그림 뽑기 - 프로그램' → '그림 뽑기'"""
    t = PCT.sub("", w["title"]).strip(" -–—·|[]()")
    t = re.split(r"\s+[-–—|]\s+", t)[0].strip() or w["exe"][:-4]
    return t if len(t) <= 18 else t[:17] + "…"


class Job:
    """지켜보는 일 하나. look() 이 None(계속) 또는 (종류, 확실한지) 를 돌려줌"""

    def __init__(self, kind, name, now, **k):
        self.kind, self.name, self.t0, self.win = kind, name, now, k.get("win")
        self.pid = k.get("pid") or (self.win or {}).get("pid"); self.files = dict(k.get("files") or {}); self.area = k.get("area")
        self.text, self.pct, self.moved, self.last, self.calm, self.stuck_told = "", None, now, None, None, False
        self.seen = bool(k.get("seen", kind != "area")); self.need = {"idle": 60, "area": 20, "file": 30, "title": 20}.get(kind, 0); self.hist = []

    def still(self, now, same):
        """same 이 need 초 이어졌나"""
        if not same:
            self.calm = None; return False
        self.calm = now if self.calm is None else self.calm
        return now - self.calm >= self.need

    def look(self, now, W=ww, grab=None):
        k = self.kind
        if k != "exit" and self.win and not W.alive(self.win["hwnd"]) and k != "file":
            return "closed", False
        if k == "file":
            have = dict(W.downloads()); left = {p: have[p] for p in self.files if p in have}
            if left:
                n = sum(left.values())
                if n != self.last:
                    self.last, self.moved = n, now
                self.hist = [h for h in self.hist if now - h[0] < 60] + [(now, n)]
                v = (n - self.hist[0][1]) / max(1, now - self.hist[0][0])
                self.text = f"{size_text(n)} 받음" + (f" · 초당 {size_text(int(v))}" if v > 1000 else ""); self.calm = None
                return ("stuck", False) if now - self.moved > STUCK and not self.stuck_told else None
            self.text = "마무리하는 중"
            return ("done", True) if self.still(now, True) else None
        if k == "exit":
            self.text = fmt_mins((now - self.t0) // 60) + "째"
            return None if W.pid_alive(self.pid) else ("done", True)
        if k == "title":
            p = title_pct(W.title(self.win["hwnd"]))
            if p is not None:
                if p != self.pct:
                    self.moved = now; self.hist = [h for h in self.hist if now - h[0] < 300] + [(now, p)]
                self.pct = p; eta = ""
                if len(self.hist) > 1 and self.hist[-1][1] > self.hist[0][1]:
                    s = (100 - p) * (self.hist[-1][0] - self.hist[0][0]) / (self.hist[-1][1] - self.hist[0][1]); eta = f" · {fmt_mins(max(1, s // 60))}쯤 남음"
                self.text = f"{p:g}%" + eta
                if p < 100:
                    self.calm = None
                    return ("stuck", False) if now - self.moved > STUCK and not self.stuck_told else None
            return ("done", True) if self.still(now, p is None or p >= 100) else None
        if k == "idle":
            c = W.cpu_secs(self.pid)
            if c is None:
                return "done", True
            old, self.last = self.last, (now, c)
            if old is None or now <= old[0]:
                return None
            use = (c - old[1]) / (now - old[0]) * 100
            self.text = "바쁘게 도는 중" if use >= 8 else "한가해졌나 보는 중"
            return ("done", False) if self.still(now, use < 8) else None
        if W.hidden(self.win["hwnd"]):
            self.text = "창이 내려가 있어서 잠깐 멈춤"; self.calm = self.last = None; return None
        g = grab(self.area) if grab else None
        if g is None:
            return None
        same = self.last is not None and sum(abs(a - b) for a, b in zip(g, self.last)) / max(1, len(g)) < 1.2
        if self.last is not None and not same:
            self.seen = True
        self.last = g; self.text = "바뀌는 중" if not same else "멈췄나 보는 중" if self.seen else "바뀌길 기다리는 중"
        return ("done", False) if self.still(now, same and self.seen) else None


def grab_area(rect):
    """화면 한 곳을 24x24 흑백으로 (비교만 하고 바로 버림)"""
    sc = QApplication.screenAt(rect.center()) or QApplication.primaryScreen(); o = sc.geometry().topLeft()
    im = sc.grabWindow(0, rect.x() - o.x(), rect.y() - o.y(), rect.width(), rect.height()).toImage()
    if im.isNull():
        return None
    im = im.scaled(24, 24, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return [((c >> 16 & 255) + (c >> 8 & 255) + (c & 255)) // 3 for c in (im.pixel(x, y) for y in range(24) for x in range(24))]


class Frame(QWidget):
    """펫을 끌 때 놓을 창에 노란 테두리"""

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)

    def paintEvent(self, e):
        p = QPainter(self); p.setPen(QPen(QColor("#ffd34d"), 5)); p.drawRoundedRect(self.rect().adjusted(3, 3, -3, -3), 9, 9)


class Picker(QWidget):
    """화면 한 곳을 네모로 그리기 (Esc = 그만)"""

    def __init__(self, sc, done):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_DeleteOnClose); self.done, self.a, self.r = done, None, None
        self.setGeometry(sc.geometry()); self.setCursor(Qt.CrossCursor); self.show(); self.activateWindow(); self.setFocus()

    def paintEvent(self, e):
        p = QPainter(self); p.fillRect(self.rect(), QColor(20, 10, 20, 90)); f = p.font(); f.setPixelSize(20); f.setBold(True); p.setFont(f); p.setPen(QColor("white"))
        p.drawText(self.rect().adjusted(0, 60, 0, 0), Qt.AlignHCenter | Qt.AlignTop, "끝나면 멈추는 곳을 끌어서 네모로 그려 주세요\n그림이 바뀌는지만 보고, 읽거나 저장하지 않아요 · Esc로 그만")
        if self.r:
            p.setCompositionMode(QPainter.CompositionMode_Clear); p.fillRect(self.r, Qt.transparent); p.setCompositionMode(QPainter.CompositionMode_SourceOver); p.setPen(QPen(QColor("#ffd34d"), 3)); p.drawRect(self.r)

    def mousePressEvent(self, e):
        self.a = e.pos()

    def mouseMoveEvent(self, e):
        if self.a is not None:
            self.r = QRect(self.a, e.pos()).normalized(); self.update()

    def mouseReleaseEvent(self, e):
        r = self.r; self.close()
        if r is not None and r.width() > 20 and r.height() > 20:
            self.done(r.translated(self.geometry().topLeft()))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()


class WatchController:
    W = ww

    def watch_start(self):
        self.jobs = []
        self.wt_ = QTimer(timeout=self.watch_tick); self.wt_.setInterval(EVERY * 1000)
        self.watch_badge, self.watch_frame = None, None
        self.wb_ = QTimer(timeout=self._badge_follow); self.wb_.setInterval(250)

    # ── 맡기기 ──
    def watch_ask_ok(self):
        return self.cfg.get("watch_drop", True) and (int(self.cfg.get("watch_asks", 0)) < 3 or bool(QGuiApplication.keyboardModifiers() & Qt.ShiftModifier))

    def watch_drag(self, b, pos, over=False):
        """펫을 끄는 중: 놓을 수 있는 창에 테두리"""
        f = self.watch_frame
        if over or not self.watch_ask_ok() or self.game_busy():
            if f is not None:
                f.hide()
            return
        if time.monotonic() - getattr(self, "_wd_t", 0) < .12:
            return
        self._wd_t = time.monotonic(); w = self.W.under(pos.x(), pos.y())
        if f is None:
            f = self.watch_frame = Frame()
        if w is None:
            f.hide(); return
        l, t, r, bt = w["rect"]; k = f.devicePixelRatioF() or 1
        f.setGeometry(int(l / k) - 2, int(t / k) - 2, int((r - l) / k) + 4, int((bt - t) / k) + 4)
        if not f.isVisible():
            f.show()

    def watch_drop(self, b, pos):
        """펫을 창 위에 놓음"""
        self.watch_drag(b, pos, over=True)
        if not self.watch_ask_ok() or self.game_busy():
            return
        w = self.W.under(pos.x(), pos.y())
        if w:
            self.cfg["watch_asks"] = int(self.cfg.get("watch_asks", 0)) + 1; self.save_cfg()
            QTimer.singleShot(500, lambda: self.watch_offer(w, b))

    def watch_front(self, b=None):
        """앞에 있는 창을 맡김 (메뉴·말로)"""
        w = next(iter(self.W.windows()), None); b = b or self.brief_pet()
        if b is None:
            return
        if w is None:
            b.say(tone(b.char, "지켜볼 창이 안 보여", "지켜볼 창이 안 보여요"), 140, force=True); return
        self.watch_offer(w, b)

    def watch_kind(self, w):
        """알맞은 방법 먼저 고르기: 받는 중 → 제목의 % → 바쁜 프로그램 → 모름"""
        fs = self.W.downloads()
        if fs and w["exe"].lower() in self.W.BROWSER:
            return "file", fs
        if title_pct(w["title"]) is not None:
            return "title", None
        a = self.W.cpu_secs(w["pid"]); t = time.perf_counter(); time.sleep(.25); z = self.W.cpu_secs(w["pid"])
        if a is not None and z is not None and (z - a) / max(.05, time.perf_counter() - t) > .3 and w["exe"].lower() not in self.W.BROWSER:
            return "idle", None
        return "", None

    def watch_offer(self, w, b):
        if b not in self.buddies:
            return
        k, fs = self.watch_kind(w); nm = short(w)
        if len(self.jobs) >= MAX:
            b.say(tone(b.char, "다섯 개까지만 볼 수 있어…", "다섯 개까지만 볼 수 있어요…"), 140, force=True); return
        area = lambda: self.watch_area(w, b, nm)
        if k == "file":
            n = len(fs); q = (f"받는 것{f' {n}개' if n > 1 else ''} 다 받으면 알려 줄까?", f"받는 것{f' {n}개' if n > 1 else ''} 다 받으면 알려 줄까요?")
            btn = [("응, 알려 줘", lambda: self.watch_add(Job("file", "받는 것", time.time(), files=dict(fs)), b))]
        elif k:
            q = (f"‘{nm}’ 끝나면 알려 줄까?", f"‘{nm}’ 끝나면 알려 줄까요?")
            btn = [("응, 알려 줘", lambda: self.watch_add(Job(k, nm, time.time(), win=w), b)), ("화면 한 곳 보기", area)]
        else:
            q = (f"‘{nm}’ 어디를 보고 있으면 돼?", f"‘{nm}’ 어디를 보고 있으면 돼요?")
            btn = [("화면 한 곳 그리기", area), ("꺼지면 알려 줘", lambda: self.watch_add(Job("exit", nm, time.time(), win=w), b))]
        self.force_say(b, tone(b.char, *q), None, raw=True)
        self.say_buttons(b, btn + [("아니", lambda: None)])

    def watch_area(self, w, b, nm):
        self._picker = Picker(QApplication.screenAt(QPoint(*[int(v) for v in ((w["rect"][0] + w["rect"][2]) / 2, (w["rect"][1] + w["rect"][3]) / 2)])) or QApplication.primaryScreen(),
                              lambda r: self.watch_add(Job("area", nm, time.time(), win=w, area=r), b))

    def watch_add(self, job, b=None):
        self.jobs.append(job); self.wt_.start(); self.wb_.start(); b = b or self.brief_pet()
        if b is not None and b in self.buddies:
            b.say(tone(b.char, "알았어, 지켜볼게!", "알겠어요, 지켜볼게요!"), 120, force=True)
            self.watch_pet = b
        self.ask_log(f"watch: {job.kind} 시작"); self.watch_tick()

    def watch_stop(self, job):
        if job in self.jobs:
            self.jobs.remove(job)
        if not self.jobs:
            self.wt_.stop(); self.wb_.stop()
            if self.watch_badge is not None:
                self.watch_badge.close(); self.watch_badge = None

    # ── 보기 ──
    def watch_tick(self):
        now = time.time()
        for j in list(self.jobs):
            try:
                r = j.look(now, self.W, grab_area)
            except Exception as e:
                self.ask_log(f"watch: {type(e).__name__} {e}"); r = None
            if r is None and now - j.t0 > LIMIT:
                r = ("long", False)
            if r:
                self.watch_say(j, *r)

    def watch_say(self, j, what, sure):
        b = self.brief_pet()
        if b is None:                                       # 펫이 다 숨어 있으면 나올 때까지 기다림
            return
        c, n = b.char, j.name; go = []
        if what == "stuck":
            j.stuck_told = True
            text = tone(c, f"{n}, 10분째 그대로야. 멈춘 것 같아", f"{n}, 10분째 그대로예요. 멈춘 것 같아요")
        else:
            self.watch_stop(j)
            if what == "done":
                took = fmt_mins(max(1, (time.time() - j.t0) // 60))
                text = tone(c, f"{n} 끝났어! {took} 걸렸어", f"{n} 끝났어요! {took} 걸렸어요") if sure else tone(c, f"{n} 끝난 것 같아!", f"{n} 끝난 것 같아요!")
            elif what == "closed":
                text = tone(c, f"{n} 창이 닫혔어. 끝난 거야?", f"{n} 창이 닫혔어요. 끝난 거예요?")
            else:
                text = tone(c, f"{n} 아직도 안 끝났어. 이제 그만 볼게", f"{n} 아직도 안 끝났어요. 이제 그만 볼게요")
            if j.kind == "file" and what == "done":
                go.append(("폴더 열기", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(next(iter(j.files), ""))))))
            if what == "done" and not sure:
                def again():
                    j.need *= 2; j.calm = None; j.t0 = time.time(); self.cfg["watch_wrong"] = int(self.cfg.get("watch_wrong", 0)) + 1; self.jobs.append(j); self.wt_.start(); self.wb_.start()
                go.append(("아직이야", again))
            if what == "done" and getattr(self, "night_done", None):
                self.night_done(n)
        if j.win and what in ("done", "stuck") and j.kind != "file" and self.W.alive(j.win["hwnd"]):
            go.insert(0, ("창 보기", lambda: self.W.front(j.win["hwnd"])))
        self.ask_log(f"watch: {j.kind} {what}{' 확실' if sure else ''}")
        self.force_say(b, text, None, raw=True, log="remind")
        if b.surface and not self.game_busy():
            b.set("cheer", 90)
        if go and b.bubble is not None and not self.game_busy():
            self.say_buttons(b, go + [("확인", lambda: None)])

    def _badge_follow(self):
        """지켜보는 펫 머리 위에 작은 글 (👀 62%)"""
        if not self.jobs:
            return
        from minibuddies.controllers.quiet import Moon
        b = getattr(self, "watch_pet", None)
        b = b if b in self.buddies else self.brief_pet()
        if b is None:
            return
        self.watch_pet = b; j = self.jobs[0]
        t = "👀 " + (f"{j.pct:g}%" if j.pct is not None else "지켜보는 중") + (f" 외 {len(self.jobs) - 1}" if len(self.jobs) > 1 else "")
        m = self.watch_badge
        if m is None or m.text != t or m.b is not b:
            if m is not None:
                m.close()
            m = self.watch_badge = Moon(b, t)
        m.follow()

    def watch_row(self):
        """빠른 패널 한 줄"""
        if not getattr(self, "jobs", None):
            return None
        return ("👀", f"지켜보는 중 {len(self.jobs)}", " · ".join(f"{j.name} {j.text}".strip() for j in self.jobs[:2]), "보기")

    def open_watch(self):
        """지켜보는 중 목록"""
        from minibuddies.ui.dialogs.settings.dialog import settings_qss
        from minibuddies.ui.dialogs.settings.cards import small
        d = self._watch_win = QDialog(None, Qt.Window); d.setWindowTitle("지켜보는 중"); d.setStyleSheet(settings_qss()); v = QVBoxLayout(d); v.setSpacing(8)
        box = QVBoxLayout(); v.addLayout(box); rows = {}

        def fill():
            if list(rows) != [id(j) for j in self.jobs]:
                while box.count():
                    w = box.takeAt(0).widget()
                    if w:
                        w.hide(); w.deleteLater()
                rows.clear()
                for j in self.jobs:
                    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); lab = QLabel(); h.addWidget(lab, 1)
                    x = QPushButton("그만 보기"); x.setAutoDefault(False); x.clicked.connect(lambda _c=False, j=j: (self.watch_stop(j), fill())); h.addWidget(x); box.addWidget(w); rows[id(j)] = lab
                if not self.jobs:
                    box.addWidget(QLabel("지금은 지켜보는 게 없어요"))
            for j in self.jobs:
                rows[id(j)].setText(f"<b>{j.name}</b> · {j.text or '보는 중'}<br><span style='color:#7d6573;font-size:9pt'>{HOW[j.kind]} · {fmt_mins((time.time() - j.t0) // 60)}째</span>")
        t = QTimer(d, timeout=fill); t.start(1000); fill()
        b = QPushButton("앞에 있는 창 지켜봐 달라고 하기"); b.setAutoDefault(False); b.clicked.connect(lambda: (d.close(), QTimer.singleShot(300, self.watch_front))); v.addWidget(b)
        if getattr(self, "night_open", None):
            n = QPushButton("모두 끝나면 컴퓨터 끄기…"); n.setAutoDefault(False); n.clicked.connect(lambda: (d.close(), self.night_open())); v.addWidget(n)
        ck = QCheckBox("펫을 창 위에 놓으면 물어보기"); ck.setChecked(self.cfg.get("watch_drop", True)); ck.toggled.connect(lambda on: (self.cfg.__setitem__("watch_drop", on), self.save_cfg())); v.addWidget(ck)
        v.addWidget(small("처음 세 번은 물어보고, 그 뒤에는 Shift를 누른 채 놓을 때만 물어봐요"))
        d.setMinimumWidth(420); d.show(); d.raise_(); d.activateWindow()
