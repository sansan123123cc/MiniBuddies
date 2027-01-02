"""한 칸 (기획안 8탄): 물어보기 + 무엇이든 찾기를 같은 칸으로.

따닥 = 펫 머리 위, 단축키(Win+Alt+Space) = 화면 가운데. 내용은 똑같음
맨 윗줄(Enter): 시키는 말뿐이면 바로 하기 > 물음이면 AI 에게 > 이름이 맞는 것(할 일·친구·설정·배경) > 안 맞으면 AI 에게. ↑↓ 로 고름
빈 칸: 지금 할 만한 것 셋(시각·출석·못 본 알림) + 최근에 한 것 둘. 켜고 끄는 설정은 Enter 로 바로(되돌리기), [설정 열기]는 따로
되돌릴 수 없는 일(지우기·끄기)은 한 번 더. 길게 붙여 넣은 글은 찾지 않고 묻기만
"""

import datetime
import re
import time

from PyQt5.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from minibuddies.controllers.askbox import QSS
from minibuddies.controllers.palette import Items, cho, match
from minibuddies.errand.prompt import jobish
from minibuddies.ui import hangul, theme as th

ASK = re.compile(r"[?？]\s*$|왜\b|왜 |어떻게|어떡|뭐야|뭔데|뭐가|무슨|누구|얼마|언제|어디|알려\s*줘|설명|추천|정리해|번역|요약|써\s*줘|(?:까|나요|니|냐|는지)[?？]?\s*$")
DANGER = re.compile(r"지우기|삭제|종료|모두 보내|전부 보내|초기화|끄기$")
ICON = {"할 일": "▶️", "친구": "🧸", "설정": "⚙️", "배경화면": "🌄"}
ORDER = ("할 일", "친구", "설정", "배경화면")
LONG = 90


def bubble_path(w, h):
    """말풍선 모양 (아래 꼬리)"""
    path = QPainterPath(); path.addRoundedRect(QRectF(1, 1, w - 2, h - 12), 16, 16)
    tp = QPainterPath(); tp.addPolygon(QPolygonF([QPointF(w / 2 - 9, h - 12), QPointF(w / 2 + 9, h - 12), QPointF(w / 2, h - 2)]))
    return path.united(tp)


def is_question(q):
    return bool(ASK.search(q)) or len(q.split()) >= 5


def fit(i, q):
    """이름이 얼마나 맞나 (작을수록 먼저, None = 안 맞음)"""
    if not match(i, q):
        return None
    a, b = i["label"].lower().replace(" ", ""), q.lower().replace(" ", "")
    return 0 if a.startswith(b) else 1 if b in a else 2 if all("ㄱ" <= ch <= "ㅎ" for ch in b) and cho(a).startswith(b) else 3


class DoRow(QFrame):
    """할 일 한 줄. 켜져 있으면(on) Enter 로"""

    def __init__(self, r, on, fn):
        super().__init__(); self.setObjectName("do"); self.fn, self.r = fn, r; self.setCursor(Qt.PointingHandCursor)
        h = QHBoxLayout(self); h.setContentsMargins(10, 4, 9, 4); h.setSpacing(9); i = QLabel(r["ic"]); i.setObjectName("ic"); i.setFixedWidth(th.px(22)); h.addWidget(i)
        t = QVBoxLayout(); t.setSpacing(0); h.addLayout(t, 1); self.nm = QLabel(r["name"]); self.nm.setObjectName("nm"); t.addWidget(self.nm); s = r.get("sub") or ""; self.sb = QLabel(s if len(s) <= 52 else s[:51] + "…"); t.addWidget(self.sb); self.sb.setVisible(bool(s))
        if r.get("open"):
            o = QPushButton("설정 열기"); o.setObjectName("link"); o.setFocusPolicy(Qt.NoFocus); o.clicked.connect(r["open"]); h.addWidget(o)
        self.k = QLabel("Enter"); self.k.setObjectName("key"); h.addWidget(self.k, 0, Qt.AlignVCenter); self.light(on)

    def light(self, on):
        self.setProperty("on", "1" if on else ""); self.k.setVisible(on); self.style().unpolish(self); self.style().polish(self)
        if self.r.get("faded"):
            self.nm.setStyleSheet("color:#7d6573;")

    def warn(self):
        self.nm.setText(self.r["name"] + " — 한 번 더 누르면 해요"); self.nm.setStyleSheet("color:#c0392b;")

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.fn()


class _Edit(QPlainTextEdit):
    def __init__(self, box):
        super().__init__(); self.box = box

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.box.enter(); return
        if k == Qt.Key_Escape:
            self.box.close(); return
        if k in (Qt.Key_Down, Qt.Key_Up) and "\n" not in self.toPlainText():
            self.box.move_sel(1 if k == Qt.Key_Down else -1); return
        super().keyPressEvent(e)

    def inputMethodEvent(self, e):
        """한글을 조합하는 중: 여기서 창 크기·자리·줄을 바꾸면 윈도우가 조합을 끊어서 자모로 쪼개짐 → 적어만 두고 look_soon 이 나중에"""
        self.box.ime = True
        try:
            super().inputMethodEvent(e)
        finally:
            self.box.ime = False
        self.box.pre = e.preeditString(); self.box.look_soon()              # 한글은 마지막 글자가 아직 안 들어와 있음 ('껐다켜'의 '켜')


class OneBox(Items, QWidget):
    def __init__(self, app, b, center=False):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.app, self.b, self.center = app, b, center; self.items = None; self.window_only = False; self.sel = 0; self.armed = None; self._key = None; self.rows = []; self.ime = False; self.pre = ""; self.soon = QTimer(self, singleShot=True, timeout=self.look)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_DeleteOnClose); self.setStyleSheet(QSS); self.setFixedWidth(th.px(600 if center else 470)); self.room = 8 if center else 5; self.most = 6 if center else 4
        v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 12 if center else 22); v.setSpacing(7); hd = QHBoxLayout(); lab = app.nick(b.char) if b is not None else ""
        h = QLabel("무엇이든 쓰세요" if center or not lab else f"{lab}에게"); h.setObjectName("hd"); hd.addWidget(h); hd.addStretch(1); self.hidden = app.ask_will_hide(); eng = app.ask_engine()
        m = QLabel("시키기 · 찾기 · 물어보기" + (" ·" if self.hidden and eng == "claude" and b is not None else "")); m.setObjectName("mode"); hd.addWidget(m)
        if self.hidden and eng == "claude" and b is not None:
            lk = QPushButton("Claude 창으로 묻기"); lk.setObjectName("link"); lk.setCursor(Qt.PointingHandCursor); lk.clicked.connect(lambda: (setattr(self, "window_only", True), self.send())); hd.addWidget(lk)
        v.addLayout(hd); self.ed = _Edit(self); self.ed.setFixedHeight(th.px(44 if center else 56)); self.ed.setPlaceholderText("예: 노래 꺼 줘 · 비 오는 배경 · ㅈㅈ(초성) · 궁금한 것"); self.ed.setPlainText((app.cfg.get("ask_drafts") or {}).get(self.who(), "")); v.addWidget(self.ed)
        self.ttl = QLabel(); self.ttl.setObjectName("tip"); v.addWidget(self.ttl); v.setAlignment(self.ttl, Qt.AlignTop); self.ttl.setMinimumHeight(self.ttl.fontMetrics().height() + 2)
        self.area = QWidget(); self.dos = QVBoxLayout(self.area); self.dos.setContentsMargins(0, 0, 0, 0); self.dos.setSpacing(5); self.dos.setAlignment(Qt.AlignTop); v.addWidget(self.area)
        self.more = QLabel("이렇게도 말해 보세요\n노래 꺼 줘 · 10분 뒤에 알려 줘 · 배경 바꿔 줘", self.area); self.more.setObjectName("tip"); self.more.setAlignment(Qt.AlignCenter); self.more.setWordWrap(True)
        ft = QHBoxLayout(); hk = app.hotkey_label("palette"); tip = QLabel("↑↓ 고르기 · Enter 하기 · Esc 닫기" + (f" · 어디서든 {hk}" if hk else "")); tip.setObjectName("tip"); ft.addWidget(tip, 1); cl = QPushButton("닫기"); cl.clicked.connect(self.close); ft.addWidget(cl); v.addLayout(ft); v.addStretch(1)
        self.ed.textChanged.connect(self.keep); self.ed.textChanged.connect(self.typed); self.follow = QTimer(self, timeout=self.place)
        if not center:
            self.follow.start(120)
        c = self.ed.textCursor(); c.movePosition(c.End); self.ed.setTextCursor(c); self.look(); self.fix(); self.place()

    def who(self):
        return self.b.char if self.b is not None else "_"

    def q(self):
        """쓴 글 + 아직 조합 중인 글자"""
        t, n = self.ed.toPlainText(), self.ed.textCursor().position(); return hangul.fix(t[:n] + self.pre + t[n:]).strip()

    def typed(self):
        self.look_soon() if self.ime else self.look()

    def look_soon(self):
        self.soon.start(260 if self.pre else 70)                    # 조합 중이면 손이 잠깐 멈췄을 때만 줄을 다시

    def fix(self):
        """창 크기를 못 박음. 줄 수가 바뀔 때마다 창이 커졌다 작아지면 쓰는 칸이 위아래로 튐"""
        r = DoRow({"ic": "💬", "name": "가", "sub": "가", "kind": "ask"}, True, lambda: None); h = r.sizeHint().height(); r.deleteLater(); self.area.setFixedHeight(self.most * (h + 5) - 5); self.layout().activate(); self.setFixedHeight(self.layout().sizeHint().height())

    # ── 줄 만들기 ──
    def ask_row(self, q):
        a = self.app; eng = {"codex": "ChatGPT", "gemini": "Gemini"}.get(a.ask_engine(), "Claude")
        r = {"ic": "💬", "name": f"{eng}에게 물어보기", "sub": "말풍선으로 대답해요" if self.hidden else "창이 열려요", "run": self.send, "keep": True, "kind": "ask"}
        if self.b is None:
            r.update(sub="화면에 친구가 있어야 물어볼 수 있어요", faded=True)
        elif eng == "Claude" and (a.cfg.get("limit") or {}).get("until", 0) > time.time():
            w = a.limit_when(); r.update(sub=f"지금은 한도를 다 썼어요{' · ' + w + '에 풀려요' if w else ''}", faded=True)
        return r

    def job_row(self, q):
        """끝까지 맡기기 (28탄). 맡길 만한 말이면 맨 위, 아니면 물어보기 밑에"""
        a = self.app
        if len(q) < 6 or not a.errand_ready():
            return []
        b = a._er_who(self.b); n = a.nick(b.char) if b is not None else ""
        return [{"ic": "🧳", "name": f"{n}에게 맡기기" if n else "맡기기", "sub": "여러 걸음을 알아서 하고, 정할 때만 물어봐요", "kind": "job", "run": lambda: a.errand_new(q, self.b)}]

    def act_row(self, x):
        return {"ic": x["ic"], "name": x["name"], "sub": x["sub"], "kind": "act", "run": lambda: self.app.quick_run(x, self.b if self.b is not None else self.app.brief_pet()), "rec": ["말", self.q() or x["name"]]}

    def item_row(self, i):
        from minibuddies.controllers.settings_talk import value_of
        r = {"ic": ICON[i["group"]], "name": i["label"], "sub": i["path"], "run": i["run"], "kind": i["group"], "rec": ["칸", self.key(i)], "danger": bool(DANGER.search(i["label"])) and i["group"] == "할 일"}; s = i.get("set")
        if s:
            try:
                v = s[3](self.app); now = value_of(self.app, s)
            except Exception:
                return r
            r["sub"] = f"지금 {now}" + (f" · 설정 › {s[6]}" if s[6] else "")
            if isinstance(v, bool):
                r.update(name=f"{i['label']} {'끄기' if v else '켜기'}", open=lambda: self.go(i["run"]), run=lambda: self.flip(s, v), rec=None)
        return r

    def flip(self, s, v):
        """켜고 끄는 설정은 바로 + 되돌리기"""
        a = self.app; s[5](a, not v); a.undo_toast(f"{s[1]}: {'끔' if v else '켬'}", lambda: s[5](a, v))

    def match_rows(self, q):
        if self.items is None:
            self.items = self.collect()
        got = [(f, ORDER.index(i["group"]), n, i) for n, i in enumerate(self.items) for f in [fit(i, q)] if f is not None]; got.sort(key=lambda x: (x[0], x[1], len(x[3]["label"]), x[2])); only = all("ㄱ" <= ch <= "ㅎ" for ch in q.replace(" ", ""))
        return [x[0] for x in got], [self.item_row(x[3]) for x in got if only or x[0] < 3 or len(q) >= 2][:self.room + 3]

    def make(self, q):
        a = self.app
        if not q:
            return self.empty()
        ask = self.ask_row(q)
        if len(q) > LONG or "\n" in q:
            return "", [ask] + self.job_row(q)
        try:
            acts = a.quick_match(q, self.b)
        except Exception as e:
            a.ask_log(f"quick do: {type(e).__name__} {e}"); acts = []
        sure = [self.act_row(x) for x in acts if x["sure"]][:2]; maybe = [self.act_row(x) for x in acts if not x["sure"]][:1]; fits, its = self.match_rows(q); names = {r["name"] for r in sure + maybe}; its = [r for r in its if r["name"] not in names]; n = self.room; job = self.job_row(q); first = bool(job) and jobish(q)
        if sure:
            rows = sure + its[:n - 2] + [ask]
        elif first:
            rows = job + [ask] + maybe + its[:n - 2]
        elif is_question(q):
            rows = [ask] + maybe + job + its[:n - 2]
        elif fits and fits[0] <= 2:
            rows = its[:n - 1] + maybe + [ask]
        else:
            rows = [ask] + maybe + job + its[:n - 2]
        return "", rows

    def empty(self):
        """빈 칸: 지금 할 만한 것 셋 + 최근에 한 것 둘"""
        rows = [{**r, "kind": "tip"} for r in suggest(self.app, self)][:3]; names = {r["name"] for r in rows}; rec = []
        for k, t in self.app.cfg.get("one_recent") or []:
            if k == "말":
                rec.append({"ic": "🕘", "name": t, "sub": "최근에 한 것", "run": lambda t=t: self.again(t), "keep": True, "kind": "rec"})
            else:
                if self.items is None:
                    self.items = self.collect()
                i = next((i for i in self.items if self.key(i) == t), None)
                if i:
                    rec.append({**self.item_row(i), "ic": "🕘"})
        return "지금 할 만한 것", rows + [r for r in rec if r["name"] not in names][:2]

    def again(self, t):
        self.ed.setPlainText(t); c = self.ed.textCursor(); c.movePosition(c.End); self.ed.setTextCursor(c); self.ed.setFocus()

    def look(self):
        """쓴 글에 맞춰 줄을 다시"""
        self.soon.stop(); q = self.q(); ttl, rows = self.make(q)
        while len(rows) > self.most:                                # 물어보기 줄은 꼭 남김
            del rows[-2 if rows[-1]["kind"] == "ask" else -1]
        key = (q, [(r["name"], r.get("sub")) for r in rows])
        if key == self._key:
            return
        self.app.hangul.mark("줄 다시 그림"); self._key = key; self.rows = rows; self.sel = 0; self.armed = None; self.ttl.setText(ttl or "이렇게 할 수 있어요")
        while self.dos.count():
            w = self.dos.takeAt(0).widget()
            if w is self.more:
                w.hide()
            elif w:
                w.hide(); w.deleteLater()
        self.ws = []
        for n, r in enumerate(rows):
            w = DoRow(r, n == 0 and bool(q), lambda n=n: self.pick(n)); self.dos.addWidget(w); self.ws.append(w)
        if len(rows) < self.most:
            self.dos.addWidget(self.more); self.more.show()
        self.update()

    def move_sel(self, d):
        if not self.rows:
            return
        first = not self.q() and not any(w.property("on") for w in self.ws)          # 빈 칸에서 처음 ↓ = 첫 줄
        self.sel = 0 if first else (self.sel + d) % len(self.rows); self.armed = None
        for n, w in enumerate(self.ws):
            w.nm.setText(w.r["name"]); w.light(n == self.sel)

    # ── 하기 ──
    def enter(self):
        self.look()
        if not self.q() and not any(w.property("on") for w in self.ws):
            self.ed.setPlaceholderText("쓰거나 아래에서 골라 주세요"); return
        self.pick(self.sel)

    def pick(self, n):
        r = self.rows[n]
        if r.get("danger") and self.armed != n:
            self.armed = n; self.sel = n
            for k, w in enumerate(self.ws):
                w.light(k == n)
            self.ws[n].warn(); return
        if r.get("faded") and r["kind"] == "ask" and self.b is None:
            return
        if r.get("rec"):
            rec = self.app.cfg.get("one_recent") or []; self.app.cfg["one_recent"] = [r["rec"]] + [x for x in rec if x != r["rec"]][:3]
        self.app.ask_log(f"one box: {r['kind']}" + (f" {r['name']}" if r["kind"] not in ("ask", "act", "rec") else ""))
        r["run"]() if r.get("keep") else self.go(r["run"])

    def go(self, fn):
        """칸을 닫고 하기 (모아 둔 메뉴는 다 할 때까지 붙잡아 둠)"""
        self.done(); app = self.app

        def run():
            try:
                fn()
            except Exception as ex:            # 고른 일이 실패해도 펫은 안 꺼지게
                app.ask_log(f"one box: failed {ex!r}")
            try:
                self.close()
            except RuntimeError:
                pass
        QTimer.singleShot(0, run)

    def done(self):
        self.soon.stop(); self.pre = ""; self.ed.blockSignals(True); self.ed.clear(); self.app.cfg.setdefault("ask_drafts", {}).pop(self.who(), None); self.follow.stop(); self.hide(); self.app._asking = False

    def send(self):
        q = self.q()
        if not q:
            self.ed.setStyleSheet("border:1px solid #e5484d;"); self.ed.setPlaceholderText("물어볼 말을 적어 줘~"); self.ed.setFocus(); return
        if self.b is None or self.b not in self.app.buddies:
            return
        b, win, app = self.b, self.window_only, self.app; self.done(); app.ask_log("ask box: send"); app.ask_send(b, q, force_window=win); self.close()

    def keep(self):
        self.app.cfg.setdefault("ask_drafts", {})[self.who()] = self.ed.toPlainText()[:2000]

    # ── 창 ──
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w, h = self.width(), self.height(); path = QPainterPath()
        if self.center:
            path.addRoundedRect(QRectF(1, 1, w - 2, h - 2), 16, 16)
        else:
            path = bubble_path(w, h)
        p.fillPath(path, th.bg(QColor(255, 255, 255, 252))); p.setPen(QPen(th.edge(), 2)); p.drawPath(path)

    def place(self):
        if self.center:
            if not getattr(self, "_at", None):
                g = (QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()).availableGeometry(); self._at = QPoint(g.center().x() - self.width() // 2, g.top() + int(g.height() * 0.16))
            self.move(self._at); return
        b = self.b
        if b not in self.app.buddies:
            self.close(); return
        if self.pre:                                                # 글자를 조합하는 중에는 창을 안 옮김
            return
        sc = b.scr(); x = max(sc.left() + 4, min(int(b.cx - self.width() / 2), sc.right() - self.width() - 4)); y = max(sc.top() + 4, int(b.fy + b.S * 0.12 - self.height()))
        if (self.pos() - QPoint(x, y)).manhattanLength() > 3:          # 펫이 숨 쉬며 조금씩 흔들리는 건 안 따라감
            self.app.hangul.mark("칸 옮김"); self.move(x, y)

    def showEvent(self, e):
        super().showEvent(e); QTimer.singleShot(0, lambda: self._alive(lambda: (self.activateWindow(), self.ed.setFocus())))

    def changeEvent(self, e):
        if e.type() == QEvent.ActivationChange and getattr(self, "center", False):
            if self.isActiveWindow():
                self._was_active = True
            elif self.isVisible() and getattr(self, "_was_active", False):   # 한 번 앞에 왔다가 다른 데를 누르면 닫음
                QTimer.singleShot(150, lambda: self._alive(lambda: self.isActiveWindow() or self.close()))
        super().changeEvent(e)

    @staticmethod
    def _alive(fn):
        try:                                   # 그새 닫혀 지워졌을 수 있음 (PyQt 는 타이머 안 오류로 프로그램을 끔)
            fn()
        except RuntimeError:
            pass

    def closeEvent(self, e):
        self.app.save_cfg(); self.app._asking = False
        for k in ("ask_box", "palette"):
            if getattr(self.app, k, None) is self:
                setattr(self.app, k, None)
        super().closeEvent(e)


def suggest(app, box=None, now=None):
    """지금 할 만한 것들 (까닭과 함께). 앞의 셋만 씀"""
    now = now or datetime.datetime.now(); h = now.hour; out = []; add = lambda ic, name, sub, run, **k: out.append({"ic": ic, "name": name, "sub": sub, "run": run, **k}); b = getattr(box, "b", None)

    def act(t, why):
        x = next((x for x in app.quick_match(t, b) if x["sure"]), None)
        if x:
            add(x["ic"], x["name"], why, lambda: app.quick_run(x, b or app.brief_pet()))

    def fill(ic, t, why):
        add(ic, t, why, lambda: box.again(t), keep=True)
    if h >= 23 or h < 4:
        act("자러 갈게", "늦었어요. 남은 일을 보고 컴퓨터를 꺼 줘요")
    left = app.attend_sites(left_only=True) if (app.cfg.get("attend") or {}).get("sites") else []
    if left:
        add("📅", f"출석 {len(left)}곳 하러 가기", "오늘 아직 안 했어요", app.attend_start)
    ml = app.mail_todo()
    if ml:
        add("✉️", f"메일 챙길 것 {len(ml)}개 보기", str(ml[0].get("one") or ml[0]["subj"])[:40], app.open_mail)
    un = app.inbox_unread()
    if un:
        add("🔔", f"못 본 알림 {len(un)}개 보기", str(un[-1].get("text", ""))[:40], app.open_inbox)
    if (app.cfg.get("brief_card") or {}).get("day") == now.date().isoformat() and 5 <= h < 13:
        act("브리핑 보여 줘", "오늘 것을 찾아 뒀어요")
    if 9 <= h < 23 and not app.focus_label():
        act("집중 25분 시작", "펫도 조용히 있을게요")
    if app.cfg.get("music_dance", True) and getattr(app, "now_playing", None):
        act("노래 멈춰", "노래가 나오고 있어요")
    fill("⏰", "10분 뒤에 알려 줘", "시간과 할 일은 바꿔 쓸 수 있어요"); act("배경 바꿔 줘", "마음에 드는 게 나올 때까지"); act("램 뭐가 먹어?", "느릴 때 눌러 보세요")
    return out
