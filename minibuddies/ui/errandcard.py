"""맡긴 일을 보여 주는 칸(JobView)과 화면 구석의 작은 카드(Dock). JobView 는 꼬마 집에서도 그대로 씀

JobView.refresh() 는 달라진 게 있을 때만 다시 그림. 사람이 글을 쓰는 중이면 쓰던 글을 옮겨 둠
AI·웹에서 온 글은 전부 PlainText 로 (글 속의 태그가 그림이나 링크가 되지 않게)
"""

import os

from PyQt5 import sip
from PyQt5.QtCore import QPoint, Qt, QTimer, QUrl
from PyQt5.QtGui import QColor, QCursor, QDesktopServices, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea, QVBoxLayout, QWidget

from minibuddies.controllers.inbox import when_text
from minibuddies.errand import gate, store
from minibuddies.ui import theme as th
from minibuddies.ui.flow import FlowLayout

QSS = """
QLabel{color:#4a3a44;} QLabel#sub{color:#7d6573;font-size:9pt;} QLabel#big{font-size:11.5pt;font-weight:bold;}
QFrame#opt{background:#fff7fb;border:1px solid #f3c6d8;border-radius:11px;} QFrame#opt:hover{background:#fdeaf2;border-color:#e86a9b;}
QLabel#tag{background:#dff4e8;color:#1d6a45;border-radius:8px;padding:1px 8px;font-size:8.5pt;font-weight:bold;}
QLabel#no{background:#fbe3ee;color:#a83b65;border-radius:11px;font-weight:bold;} QLabel#now{background:#cf3f76;color:white;border-radius:11px;font-weight:bold;} QLabel#ok{background:#dff4e8;color:#1d6a45;border-radius:11px;font-weight:bold;}
QLabel#odd{background:#fff4f0;border:1px solid #f2c7b5;border-radius:10px;padding:7px 10px;color:#a33a1c;} QFrame#rows{background:#fff7fb;border:1px solid #f3c6d8;border-radius:11px;}
QLineEdit{background:white;border:1px solid #f3c6d8;border-radius:9px;padding:6px 9px;color:#4a3a44;} QLineEdit:focus{border-color:#cf3f76;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:9px;padding:5px 11px;} QPushButton:hover{background:#f7cfe0;}
QScrollBar:vertical{background:transparent;width:9px;margin:0;} QScrollBar::handle:vertical{background:#e8a7c2;border-radius:4px;min-height:30px;} QScrollBar::add-line,QScrollBar::sub-line{height:0;} QScrollBar::add-page,QScrollBar::sub-page{background:transparent;}
QPushButton#pri{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;} QPushButton#link{background:transparent;border:none;color:#a83b65;text-decoration:underline;padding:1px 2px;text-align:left;}
"""
STATE = {"queue": "차례를 기다려요", "work": "하는 중", "ask": "물어볼 게 있어요", "gate": "허락을 기다려요", "hand": "네 차례예요", "pause": "멈춰 있어요", "done": "끝났어요", "end": "그만뒀어요"}
DAYS = "월화수목금토일"


def rep_text(r):
    d = r["days"]; h, m = map(int, r["at"].split(":")); t = f"{'아침' if h < 12 else '오후'} {h if h <= 12 else h - 12}시" + (f" {m}분" if m else ""); return ("매일 " if len(d) == 7 else "평일 " if d == [0, 1, 2, 3, 4] else "매주 " + "·".join(DAYS[x] for x in d) + "요일 ") + t


class Opt(QFrame):
    """고르는 것 하나"""
    def __init__(self, x, fn):
        super().__init__(); self.fn = fn; self.setObjectName("opt"); self.setCursor(Qt.PointingHandCursor); v = QVBoxLayout(self); v.setContentsMargins(12, 8, 10, 8); v.setSpacing(2); h = QHBoxLayout(); v.addLayout(h); n = QLabel(x["name"]); n.setTextFormat(Qt.PlainText); n.setWordWrap(True); n.setStyleSheet("font-weight:bold;"); h.addWidget(n, 1)
        if x.get("best"):
            t = QLabel("추천"); t.setObjectName("tag"); h.addWidget(t, 0, Qt.AlignTop)
        if x.get("why"):
            w = QLabel(x["why"]); w.setObjectName("sub"); w.setTextFormat(Qt.PlainText); w.setWordWrap(True); v.addWidget(w)
        if x.get("url"):
            v.addWidget(link(gate.host_of(x["url"]) + " 에서 보기", x["url"]), 0, Qt.AlignLeft)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            QTimer.singleShot(0, self.fn)


def link(text, url):
    b = QPushButton(text); b.setObjectName("link"); b.setCursor(Qt.PointingHandCursor); b.setToolTip(url); b.clicked.connect(lambda _c=False: gate.host_of(url) and QDesktopServices.openUrl(QUrl(url))); return b


def plain(text, name="", sel=False):
    w = QLabel(text); w.setTextFormat(Qt.PlainText); w.setWordWrap(True); w.setObjectName(name)
    if sel:
        w.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return w


class JobView(QWidget):
    def __init__(self, app, jid, close=None):
        super().__init__(); self.app, self.jid, self.close_fn = app, jid, close; self.key = None; self.log_on = False; self.typed = ""; self.setStyleSheet(QSS); self.v = QVBoxLayout(self); self.v.setContentsMargins(0, 0, 0, 0); self.v.setSpacing(8); self.v.setAlignment(Qt.AlignTop); self.refresh()

    def job(self):
        return self.app.errands.get(self.jid)

    def refresh(self, force=False):
        j = self.job()
        if j is None:
            return
        k = repr([j.get(x) for x in ("st", "steps", "n", "note", "pend", "res", "why", "mem", "files", "ans")]) + str(self.log_on and len(j["log"])) + str(len(self.app.errand_reps()))
        if k == self.key and not force:
            return
        from minibuddies.ui.dialogs.home import clear
        self.key = k; self.ed = None; clear(self.v); self.steps(j); getattr(self, "s_" + j["st"])(j); self.tail(j)

    # ── 부품 ──
    def row(self, *bs):
        """단추 줄. (글, 하기, 눈에 띄게)"""
        f = FlowLayout(6)
        for t, fn, *p in bs:
            b = QPushButton(t); b.setObjectName("pri" if p and p[0] else ""); b.clicked.connect(lambda _c=False, fn=fn: QTimer.singleShot(0, fn)); f.addWidget(b)
        w = QWidget(); w.setLayout(f); self.v.addWidget(w); return w

    def write(self, hint, lab, fn):
        """한 줄 쓰는 칸 + 단추"""
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); e = self.ed = QLineEdit(self.typed); e.setPlaceholderText(hint); e.textEdited.connect(lambda t: setattr(self, "typed", t)); go = lambda: e.text().strip() and (setattr(self, "typed", ""), QTimer.singleShot(0, lambda t=e.text(): fn(t))) and None; e.returnPressed.connect(go); b = QPushButton(lab); b.clicked.connect(lambda _c=False: go()); h.addWidget(e, 1); h.addWidget(b); self.v.addWidget(w)

    def steps(self, j):
        if not j["steps"] or j["st"] == "done":
            return
        g = QGridLayout(); g.setContentsMargins(0, 0, 0, 0); g.setHorizontalSpacing(9); g.setVerticalSpacing(5); s = th.px(22)
        for i, t in enumerate(j["steps"], 1):
            on = i == j["n"]; m = QLabel("✓" if i < j["n"] else {"ask": "?", "gate": "!", "hand": "✋", "pause": "‖"}.get(j["st"], str(i)) if on else str(i)); m.setObjectName("ok" if i < j["n"] else "now" if on else "no"); m.setFixedSize(s, s); m.setAlignment(Qt.AlignCenter); g.addWidget(m, i, 0, Qt.AlignTop); w = plain(t + (f"\n{j['note']}" if on and j["note"] and j["st"] == "work" else "")); w.setStyleSheet("font-weight:bold;" if on else "color:#7d6573;" if i > j["n"] else ""); g.addWidget(w, i, 1)
        g.setColumnStretch(1, 1); self.v.addLayout(g)

    # ── 상태마다 ──
    def s_queue(self, j):
        self.v.addWidget(plain("한꺼번에 셋까지 해요. 앞의 일이 끝나면 시작해요.", "sub")); self.row(("그만둘래", lambda: self.app.errand_hold(j, "end")))

    def s_work(self, j):
        if not j["steps"]:
            self.v.addWidget(plain("어떻게 할지 생각하고 있어요…", "sub"))
        self.row(("멈춰", lambda: self.app.errand_hold(j)))

    def s_ask(self, j):
        q = j["pend"]; self.v.addWidget(plain(q["text"], "big")); a = self.app
        for x in q.get("options") or []:
            self.v.addWidget(Opt(x, lambda x=x: a.errand_answer(j, x["name"])))
        self.write("다른 대답을 써도 돼요", "보내기", lambda t: a.errand_answer(j, t)); self.row(("네가 골라 줘", lambda: a.errand_answer(j, "네가 보기에 좋은 걸로 알아서 정해 줘.")), ("그만둘래", lambda: a.errand_hold(j, "end")))

    def s_gate(self, j):
        q = j["pend"]; self.v.addWidget(plain("이대로 해도 되는지 봐 주세요", "sub")); self.v.addWidget(plain(q["text"], "big")); f = QFrame(); f.setObjectName("rows"); g = QGridLayout(f); g.setContentsMargins(12, 8, 10, 8); g.setHorizontalSpacing(12); g.setVerticalSpacing(5); g.setColumnStretch(1, 1)
        for i, (k, t) in enumerate(q.get("rows") or []):
            g.addWidget(plain(k, "sub"), i, 0, Qt.AlignTop); g.addWidget(plain(t, sel=True), i, 1)
        self.v.addWidget(f); a = self.app; many = q.get("many"); self.row(("응, 해 줘", lambda: a.errand_allow(j), True), *([(f"{q['site']}에서는 이 일 동안 알아서", lambda: a.errand_allow(j, True))] if many else []), ("하지 마", lambda: a.errand_deny(j)))
        if any(k == "펫의 말" for k, _t in q.get("rows") or []) and "‘" not in q["text"] and q["kind"] == "post":
            self.v.addWidget(plain("무엇을 누르는지 이름을 못 읽었어요. 웨일 화면을 한 번 보고 눌러 주세요.", "odd"))
        self.write("고칠 게 있으면 써 주세요", "고쳐서 해 줘", lambda t: a.errand_deny(j, t))

    def s_hand(self, j):
        q = j["pend"]; a = self.app; self.v.addWidget(plain(q["text"], "big"))
        if q.get("where"):
            self.v.addWidget(plain(q["where"], "sub"))
        self.v.addWidget(plain("돈, 비밀번호, 카드는 펫이 보지도 넣지도 않아요.", "sub")); self.row(("다 했어", lambda: a.errand_did(j), True), ("그만둘래", lambda: a.errand_hold(j, "end")))

    def s_pause(self, j):
        from minibuddies.controllers.errands import WHY
        a = self.app; w = j["why"]; self.v.addWidget(plain(WHY.get(w, WHY["err"]) + (f"\n{j['note']}" if j["note"] else ""), "" if w in ("you", "off", "size") else "odd"))
        if w == "lost":
            self.row(("처음부터 다시", lambda: a.errand_go(j), True), ("그만둘래", lambda: a.errand_hold(j, "end")))
        else:
            self.row(("더 해 줘" if w == "size" else "이어서 해", lambda: a.errand_go(j), True), ("그만둘래", lambda: a.errand_hold(j, "end")))
            if w in ("you", "size", "off"):
                self.write("바꿀 게 있으면 써 주세요", "이렇게 해 줘", lambda t: a.errand_go(j, t))

    def s_end(self, j):
        self.v.addWidget(plain("그만둔 일이에요.", "sub")); self.row(("다시 해 줘", lambda: self.app.errand_go(j)),)

    def s_done(self, j):
        r = j["res"] or {}; a = self.app; self.v.addWidget(plain(r.get("text") or r.get("say") or "다 했어요.", sel=True))
        for x in r.get("items") or []:
            f = QFrame(); f.setObjectName("rows"); v = QVBoxLayout(f); v.setContentsMargins(12, 7, 10, 7); v.setSpacing(1); n = plain(x["name"], sel=True); n.setStyleSheet("font-weight:bold;"); v.addWidget(n)
            if x["sub"]:
                v.addWidget(plain(x["sub"], "sub", sel=True))
            if x["url"]:
                v.addWidget(link(gate.host_of(x["url"]) + " 에서 보기", x["url"]), 0, Qt.AlignLeft)
            self.v.addWidget(f)
        if r.get("unsure"):
            self.v.addWidget(plain("확인 못 한 것: " + r["unsure"], "odd"))
        if j["files"]:
            fs = [p for p in j["files"] if os.path.exists(p)]
            self.row(*[("📄 " + os.path.basename(p), lambda p=p: QDesktopServices.openUrl(QUrl.fromLocalFile(p))) for p in fs], *([("폴더 열기", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(fs[0]))))] if fs else []))
        if j["mem"]:
            f = QFrame(); f.setObjectName("rows"); v = QVBoxLayout(f); v.setContentsMargins(12, 8, 10, 8); v.addWidget(plain(f"기억해 둘까요?  “{j['mem']}”")); h = QHBoxLayout(); v.addLayout(h)
            for t, y in (("응, 기억해", True), ("아니", False)):
                b = QPushButton(t); b.clicked.connect(lambda _c=False, y=y: QTimer.singleShot(0, lambda: a.errand_mem(j, y))); h.addWidget(b)
            h.addStretch(1); self.v.addWidget(f)
        self.write("이어서 더 시켜도 돼요", "더 해 줘", lambda t: a.errand_go(j, t)); rep = [x for x in a.errand_reps() if x["text"] == j["text"]]
        self.row(("복사", lambda: QApplication.clipboard().setText("\n".join([r.get("text") or ""] + [f"{x['name']} · {x['sub']} {x['url']}".strip(" ·") for x in r.get("items") or []]))), ("되풀이: " + rep_text(rep[0]) if rep else "되풀이하기…", lambda: self.rep_menu(j)), *([("닫기", self.close_fn)] if self.close_fn else []))

    def rep_menu(self, j):
        a = self.app; m = QMenu(self); old = [x for x in a.errand_reps() if x["text"] == j["text"]]; import datetime
        if old:
            m.addAction("이제 그만 되풀이", lambda: a.errand_rep_drop(old[0]["id"]))
        else:
            d = datetime.date.today().weekday()
            for t, ds in (("매일", range(7)), ("평일마다", range(5)), (f"매주 {DAYS[d]}요일", [d])):
                s = m.addMenu(t)
                for at in ("08:00", "09:00", "12:00", "18:00", "21:00"):
                    s.addAction(rep_text({"days": [0], "at": at}).split("요일 ")[1], lambda ds=list(ds), at=at: a.errand_rep_add(j, ds, at))
        m.exec_(QCursor.pos())

    def tail(self, j):
        """한 일 · 기억 · 맡긴 때"""
        h = QHBoxLayout(); lo = [x for x in j["log"] if x[1]]; b = QPushButton(("▾" if self.log_on else "▸") + f" 한 일 {len(lo)}"); b.setObjectName("link"); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c=False: QTimer.singleShot(0, self.flip)); h.addWidget(b); h.addStretch(1); t = ([f"기억 {len(j['used'])}개 씀"] if j["used"] else []) + [when_text(j["t0"])]; h.addWidget(plain(" · ".join(t), "sub")); self.v.addLayout(h)
        if self.log_on:
            import datetime
            self.v.addWidget(plain("\n".join(f"{datetime.datetime.fromtimestamp(x):%H:%M}  {y}" for x, y in lo[-60:]) or "아직 없어요", "sub", sel=True))

    def flip(self):
        self.log_on = not self.log_on; self.refresh(True)


class Dock(QWidget):
    """화면 구석의 카드. 일이 여럿이면 위의 줄에서 고름. 끌어서 옮기고, [–] 로 접고, ✕ 로 치워도 일은 계속함"""
    def __init__(self, app):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint); self.app = app; self.cur = None; self.view = None; self.fold = False; self.seen = set(); self.grab_ = None
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setStyleSheet("QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;background:transparent;}" + QSS); self.setFixedWidth(th.px(390)); v = QVBoxLayout(self); v.setContentsMargins(14, 10, 12, 12); v.setSpacing(8)
        h = QHBoxLayout(); h.setSpacing(4); v.addLayout(h); self.ttl = plain(""); self.ttl.setStyleSheet("font-weight:bold;"); h.addWidget(self.ttl, 1); self.fb = QPushButton("–"); self.ob = QPushButton("꼬마 집"); self.xb = QPushButton("✕"); self.fb.setToolTip("접기"); self.ob.setToolTip("꼬마 집에서 크게 보기"); self.xb.setToolTip("치우기 (일은 계속해요)")
        for b, fn in ((self.ob, lambda: (self.hide(), app.open_errands(self.cur))), (self.fb, self.flip), (self.xb, self.hide)):
            b.setStyleSheet("background:transparent;border:none;color:#7d6573;padding:2px 6px;"); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c=False, fn=fn: fn()); h.addWidget(b, 0, Qt.AlignTop)
        self.tabs = QWidget(); self.tl = FlowLayout(5); self.tabs.setLayout(self.tl); v.addWidget(self.tabs); self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.sc.setFrameShape(QFrame.NoFrame); self.sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.sc.setStyleSheet("QScrollArea{background:transparent;border:none;}"); v.addWidget(self.sc)

    def jobs(self):
        js = [j for j in self.app.errands.jobs if j["st"] in store.LIVE or j["st"] == "pause" and j["why"] != "off" or j["id"] == self.cur]; js.sort(key=lambda j: (j["st"] not in store.TURN, -j["t0"])); return js[:6]

    def pick(self, jid):
        j = self.app.errands.get(self.cur)
        if jid != self.cur and j is not None and j["st"] in store.TURN and j["st"] != "pause" and self.isVisible() and self.app.errands.get(jid)["st"] not in store.TURN:
            return                                                                     # 대답하는 중인데 다른 일이 시작됐다고 넘기지 않음
        self.cur = jid

    def flip(self):
        self.fold = not self.fold; self.refresh(True)

    def refresh(self, force=False):
        j = self.app.errands.get(self.cur)
        if j is None or j["st"] == "end":
            js = [x for x in self.jobs() if x["st"] != "end"]; j = js[0] if js else None; self.cur = j["id"] if j else None
        if j is None:
            self.hide(); return
        c = self.app.chars.get(j["char"]) or {}; t = f"🧳 {j['text'].splitlines()[0]}" + (f"  ·  {STATE[j['st']]}" if self.fold else ""); self.ttl.setWordWrap(False); self.ttl.setMinimumWidth(10); self.ttl.setText(self.ttl.fontMetrics().elidedText(t, Qt.ElideMiddle if self.fold else Qt.ElideRight, self.width() - th.px(150))); self.ttl.setToolTip(j["text"][:600] + (f"\n{c.get('label')}가 해요" if c else "")); js = self.jobs(); ks = [(x["id"], x["st"]) for x in js]
        if ks != getattr(self, "ks", None) or force:
            self.ks = ks
            while self.tl.count():
                w = self.tl.takeAt(0).widget(); w.hide(); w.setParent(None); w.deleteLater()
            for x in js if len(js) > 1 else []:
                b = QPushButton(("✋ " if x["st"] in store.TURN else "✓ " if x["st"] == "done" else "") + x["text"].splitlines()[0][:9] + ("…" if len(x["text"]) > 9 else "")); b.setToolTip(x["text"][:200]); b.setStyleSheet("padding:2px 8px;font-size:8.5pt;" + ("background:#cf3f76;color:white;" if x["id"] == j["id"] else "")); b.clicked.connect(lambda _c=False, i=x["id"]: QTimer.singleShot(0, lambda: (setattr(self, "cur", i), self.refresh(True)))); self.tl.addWidget(b)
        self.tabs.setVisible(len(js) > 1 and not self.fold)
        if self.view is None or sip.isdeleted(self.view) or self.view.jid != j["id"]:
            self.view = JobView(self.app, j["id"], close=self.hide); self.sc.setWidget(self.view)
        else:
            self.view.refresh()
        self.sc.setVisible(not self.fold); self.fb.setText("+" if self.fold else "–"); QTimer.singleShot(0, self.fit); self.fit()

    def pop(self):
        """앞으로 (다른 창의 글쓰기를 안 끊게 앞 창은 안 뺏음)"""
        self.fold = False; self.refresh(True)
        if self.cur:
            self.show(); self.raise_(); self.fit()

    def hideEvent(self, e):
        j = self.app.errands.get(self.cur)
        if j is not None and j["st"] in ("done", "end"):
            self.cur = None
        super().hideEvent(e)

    def fit(self):
        if sip.isdeleted(self):
            return
        b = next((x for x in self.app.buddies), None); g = (QApplication.screenAt(self.geometry().center()) if self.isVisible() else None) or (b.screen_() if b is not None and hasattr(b, "screen_") else None) or QApplication.primaryScreen(); g = g.availableGeometry(); w = self.width() - 26
        if self.view is not None and not self.fold:
            self.view.setFixedWidth(w - 4); self.view.layout().activate(); h = self.view.layout().heightForWidth(w - 4) if self.view.layout().hasHeightForWidth() else self.view.sizeHint().height(); self.sc.setFixedHeight(min(max(h, 20) + 2, int(g.height() * .72)))
            if h > int(g.height() * .72):
                self.view.setFixedWidth(w - 16)
        self.layout().activate(); self.setFixedHeight(self.layout().heightForWidth(self.width()) if self.layout().hasHeightForWidth() else self.layout().sizeHint().height()); p = self.app.cfg.get("errand_pos"); m = 14
        r, bt = (p if p else (0, 0)); self.move(max(g.left() + 4, min(g.right() - self.width() - m - r, g.right() - self.width() - 4)), max(g.top() + 4, min(g.bottom() - self.height() - m - bt, g.bottom() - self.height() - 4)))
        if not self.isVisible() and self.cur and not self.app.game_busy() and getattr(self, "want", True) and self.cur not in self.seen:
            self.seen.add(self.cur); self.show(); self.raise_()

    # ── 끌기 ──
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.grab_ = e.globalPos() - self.pos()

    def mouseMoveEvent(self, e):
        if self.grab_ is not None:
            self.move(e.globalPos() - self.grab_)

    def mouseReleaseEvent(self, e):
        if self.grab_ is not None:
            self.grab_ = None; g = (QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()).availableGeometry(); self.app.cfg["errand_pos"] = [max(-10, g.right() - self.width() - 14 - self.x()), max(-10, g.bottom() - self.height() - 14 - self.y())]; self.app.save_cfg()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); q = QPainterPath(); q.addRoundedRect(1, 1, self.width() - 2, self.height() - 2, 15, 15); p.fillPath(q, th.bg(QColor("#ffffff"))); p.setPen(QPen(th.edge(), 1.6)); p.drawPath(q)
