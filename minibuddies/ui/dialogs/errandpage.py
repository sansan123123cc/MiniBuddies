"""꼬마 집 › 맡긴 일: 맡기기 · 일감 목록 · 나에 대해 아는 것 · 되풀이하는 일"""

from PyQt5 import sip
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from minibuddies.controllers.inbox import when_text
from minibuddies.errand import store
from minibuddies.ui import theme as th
from minibuddies.ui.errandcard import QSS, STATE, JobView, plain, rep_text

MORE = "QFrame#job{background:white;border:1px solid #f3c6d8;border-radius:13px;} QFrame#job[turn='1']{border:2px solid #cf3f76;} QPushButton#seg{border-radius:12px;padding:4px 13px;background:white;color:#4a3a44;} QPushButton#seg:checked{background:#cf3f76;color:white;font-weight:bold;}"
TRY = ("이번 주말 비 안 오는 날 골라서 집 근처 나들이 세 곳 견줘 줘", "27인치 모니터 받침대 배송비까지 더해서 싼 곳 셋 찾아 줘", "요즘 볼만한 단편 애니 다섯 개 골라서 표로 정리해 줘")


class Head(QFrame):
    """일감 하나. 누르면 펼쳐짐"""
    def __init__(self, win, j):
        super().__init__(); self.win, self.j = win, j; self.setObjectName("job"); self.v = QVBoxLayout(self); self.v.setContentsMargins(14, 9, 10, 10); self.v.setSpacing(7); self.top = QWidget(); self.top.setCursor(Qt.PointingHandCursor); h = QHBoxLayout(self.top); h.setContentsMargins(0, 0, 0, 0); self.v.addWidget(self.top); self.t = plain(j["text"]); self.t.setStyleSheet("font-weight:bold;"); self.s = plain("", "sub"); c = QVBoxLayout(); c.setSpacing(1); c.addWidget(self.t); c.addWidget(self.s); h.addLayout(c, 1); self.x = QPushButton("지우기"); self.x.setObjectName("link"); self.x.clicked.connect(lambda _c=False: QTimer.singleShot(0, lambda: win.app.errand_drop(self.j))); h.addWidget(self.x, 0, Qt.AlignTop); self.top.mouseReleaseEvent = self.hit; self.view = None

    def hit(self, e):
        self.win.pick(None if self.win.cur == self.j["id"] else self.j["id"])

    def show_(self):
        j = self.j; on = self.win.cur == j["id"]; c = self.win.app.chars.get(j["char"]) or {}; lab = self.win.app.nick(j["char"]) if c else ""; self.setProperty("turn", "1" if j["st"] in store.TURN else ""); self.style().unpolish(self); self.style().polish(self); t = j["text"].splitlines()[0]; self.t.setText(j["text"] if on else t[:70] + ("…" if len(t) > 70 else "")); n = f" {j['n']}/{len(j['steps'])}" if j["st"] == "work" and j["steps"] else ""; self.s.setText(" · ".join(x for x in (STATE[j["st"]] + n, lab, when_text(j["t0"])) if x)); self.x.setVisible(j["st"] not in ("work", "ask", "gate", "hand"))
        if on and self.view is None:
            self.view = JobView(self.win.app, j["id"]); self.v.addWidget(self.view)
        elif not on and self.view is not None:
            w, self.view = self.view, None; w.hide(); w.setParent(None); w.deleteLater()
        elif self.view is not None:
            self.view.refresh()


class ErrandWindow(QWidget):
    def __init__(self, app):
        super().__init__(); self.app, self.cur, self.tab, self.rows = app, None, 0, {}; self.setWindowTitle("맡긴 일"); self.setStyleSheet(QSS + MORE); v = QVBoxLayout(self); v.setContentsMargins(2, 0, 2, 4); v.setSpacing(9); v.setAlignment(Qt.AlignTop); w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); self.ed = QLineEdit(); self.ed.setPlaceholderText("맡길 일을 쓰세요"); self.ed.returnPressed.connect(self.go); self.bt = QPushButton("맡기기"); self.bt.setObjectName("pri"); self.bt.clicked.connect(lambda _c=False: self.go()); h.addWidget(self.ed, 1); h.addWidget(self.bt); v.addWidget(w); self.need = plain("", "odd"); v.addWidget(self.need)
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); g = QButtonGroup(self); self.sg = []
        for i, t in enumerate(("일감", "나에 대해 아는 것", "되풀이하는 일")):
            b = QPushButton(t); b.setObjectName("seg"); b.setCheckable(True); b.setChecked(i == 0); g.addButton(b); b.clicked.connect(lambda _c=False, i=i: self.show_tab(i)); h.addWidget(b); self.sg.append(b)
        h.addStretch(1); v.addWidget(w); self.body = QVBoxLayout(); self.body.setSpacing(8); v.addLayout(self.body)
        js = self.sorted(); self.cur = js[0]["id"] if js and js[0]["st"] in store.TURN else None; self.show_tab(0)

    def sorted(self):
        return sorted(self.app.errands.jobs, key=lambda j: (j["st"] not in store.TURN, j["st"] not in store.LIVE, -j["t0"]))

    def go(self):
        t = self.ed.text().strip()
        if not t:
            self.ed.setFocus(); return
        if not self.app.errand_ready():
            return
        self.ed.clear(); j = self.app.errand_new(t); self.cur = j["id"]
        if self.app.er_dock is not None:                                   # 여기서 보고 있으니 구석 카드는 치움
            self.app.er_dock.hide()
        self.sg[0].setChecked(True); self.show_tab(0)

    def pick(self, jid):
        self.cur = jid
        if self.tab:
            self.sg[0].setChecked(True); self.show_tab(0)
        else:
            self.refresh()

    def show_tab(self, i):
        from minibuddies.ui.dialogs.home import clear
        self.tab = i; self.rows = {}; self.ids = None; clear(self.body); (self.list, self.mem, self.rep)[i]()

    def refresh(self):
        if sip.isdeleted(self):
            return
        ok = self.app.errand_ready(); self.need.setVisible(not ok); self.need.setText("" if ok else "맡긴 일은 꺼져 있어요. 환경설정 › 맡기는 일에서 켤 수 있어요." if self.app.claude_cli() else "일을 맡기려면 Claude Code가 깔려 있고 로그인돼 있어야 해요. 방법은 환경설정 › AI 대화에 있어요."); self.bt.setEnabled(ok)
        if self.tab == 0:
            if [j["id"] for j in self.sorted()] != self.ids:
                self.show_tab(0); return
            for r in self.rows.values():
                r.show_()
        elif self.tab == 2:
            self.show_tab(2)

    def list(self):
        js = self.sorted(); self.ids = [j["id"] for j in js]
        for j in js:
            r = self.rows[j["id"]] = Head(self, j); self.body.addWidget(r)
        if not js:
            self.body.addWidget(plain("찾고, 견주고, 정리하는 일을 맡겨 보세요. 펫이 걸음을 나눠서 하고, 정해야 할 때만 물어봐요.", "")); self.body.addWidget(plain("이런 일을 맡길 수 있어요", "sub"))
            for t in TRY:
                b = QPushButton(t); b.setStyleSheet("text-align:left;background:white;padding:9px 12px;"); b.clicked.connect(lambda _c=False, t=t: (self.ed.setText(t), self.ed.setFocus())); self.body.addWidget(b)
        self.refresh()

    def mem(self):
        s = self.app.errands; self.need.hide(); self.body.addWidget(plain("일을 맡을 때 펫이 참고해요. 몰래 적지 않고, 한 번 물어본 것만 있어요.", "sub"))
        if not self.app.errand_cfg()["mem"]:
            self.body.addWidget(plain("기억은 지금 꺼져 있어요. 환경설정 › 맡기는 일에서 켤 수 있어요.", "odd"))
        for m in list(s.mem):
            f = QFrame(); f.setObjectName("job"); h = QHBoxLayout(f); h.setContentsMargins(13, 7, 9, 7); c = QCheckBox(); c.setChecked(bool(m.get("on"))); c.setToolTip("끄면 안 써요"); c.toggled.connect(lambda on, m=m: (m.update(on=on), s.mem_save())); h.addWidget(c); t = plain(m["text"]); h.addWidget(t, 1); h.addWidget(plain(f"{when_text(m['t'])} · {m['src']}", "sub")); x = QPushButton("지우기"); x.setObjectName("link"); x.clicked.connect(lambda _c=False, m=m: QTimer.singleShot(0, lambda: self.forget(m))); h.addWidget(x); self.body.addWidget(f)
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 4, 0, 0); e = QLineEdit(); e.setPlaceholderText("직접 적기. 예: 조용한 식당을 좋아함"); b = QPushButton("적어 두기"); note = plain("", "odd")

        def add():
            if not e.text().strip():
                return
            if s.mem_add(e.text(), "직접 적음"):
                self.show_tab(1)
            else:
                note.setText("이건 기억하지 않아요. 비밀번호, 카드, 연락처, 건강 이야기는 적지 않아요." if store.NEVER.search(e.text()) else "이미 있어요."); note.show()
        e.returnPressed.connect(add); b.clicked.connect(lambda _c=False: add()); h.addWidget(e, 1); h.addWidget(b); self.body.addWidget(w); self.body.addWidget(note); note.hide()

    def forget(self, m):
        s = self.app.errands; i = s.mem.index(m); s.mem.remove(m); s.mem_save(); self.show_tab(1); self.app.undo_toast("잊었어요", lambda: (s.mem.insert(i, m), s.mem_save(), not sip.isdeleted(self) and self.tab == 1 and self.show_tab(1)))

    def rep(self):
        self.need.hide(); rs = self.app.errand_reps(); self.body.addWidget(plain("때가 되면 펫이 저절로 해 두고 말해 줘요. PC가 켜져 있어야 해요." if rs else "되풀이하는 일이 없어요. 끝난 일감에서 [되풀이하기…]를 누르면 생겨요.", "sub"))
        for r in rs:
            f = QFrame(); f.setObjectName("job"); h = QHBoxLayout(f); h.setContentsMargins(13, 8, 9, 8); c = QVBoxLayout(); t = plain(r["text"]); t.setStyleSheet("font-weight:bold;"); c.addWidget(t); c.addWidget(plain(rep_text(r), "sub")); h.addLayout(c, 1); x = QPushButton("그만하기"); x.clicked.connect(lambda _c=False, i=r["id"]: QTimer.singleShot(0, lambda: self.app.errand_rep_drop(i))); h.addWidget(x); self.body.addWidget(f)
