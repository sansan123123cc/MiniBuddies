"""꼬마 집 (기획안 9탄): 따로 뜨던 창을 창 하나의 쪽으로. 오늘 · 브리핑 · 알림 · 일기 · 친구 · 이력 · 바뀐 것 (+ 설정으로 가기)

여는 곳(메뉴·말풍선·트레이)은 그대로 두고 open_inbox() 같은 것이 창을 만들어 home_show(쪽, 창) 에 넘김 → 여기 끼움.
크기·자리는 cfg.home_win {x, y, w, h}, 폭이 460 보다 좁으면 왼쪽 목록이 위의 그림 줄로. 좁게 접기 = 화면 오른쪽에 세우기
새 쪽을 더하면 PAGES 에 (열쇠, 그림, 이름, App 의 여는 함수)
"""

import datetime

from PyQt5 import sip
from PyQt5.QtCore import QRect, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QApplication, QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from minibuddies.controllers.assistant import briefdata as bd
from minibuddies.controllers.gameside import tone
from minibuddies.ui import theme as th

PAGES = (("today", "🏠", "오늘", "open_home"), ("brief", "📰", "브리핑", "open_briefing"), ("errand", "🧳", "맡긴 일", "open_errands"), ("mail", "✉️", "편지함", "open_mail"), ("inbox", "🔔", "알림", "open_inbox"), ("diary", "📔", "일기", "open_diary"), ("friends", "💗", "친구", "open_dex"), ("talk", "💬", "대화 기록", "open_claude_history"), ("new", "✨", "바뀐 것", "whatsnew_open"))
NARROW = 460
QSS = """
QWidget#home{background:#fff7fb;} QLabel{color:#4a3a44;} QWidget#nav{background:#fdeaf2;border-right:1px solid #f3c6d8;}
QPushButton[nav="1"]{text-align:left;background:transparent;border:none;border-radius:10px;padding:8px 10px;color:#4a3a44;font-size:10.5pt;} QPushButton[nav="1"]:hover{background:#fbdbe8;} QPushButton[nav="1"]:checked{background:#cf3f76;color:white;font-weight:bold;}
QPushButton[nar="1"]{text-align:center;padding:6px 4px;min-width:24px;font-size:12pt;}
QFrame#tile{background:white;border:1px solid #f3c6d8;border-radius:14px;} QFrame#tile:hover{background:#fff0f7;border-color:#e86a9b;}
QFrame#must{background:white;border:1px solid #f3c6d8;border-left:4px solid #cf3f76;border-radius:11px;}
"""


def clear(lay):
    while lay.count():
        x = lay.takeAt(0); w = x.widget()
        if w is not None:
            w.hide(); w.setParent(None); w.deleteLater()
        elif x.layout() is not None:
            clear(x.layout())


class Dot(QPushButton):
    """목록 단추 + 안 본 것 수"""
    n = 0

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.n:
            p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); f = p.font(); f.setPixelSize(th.px(11)); f.setBold(True); p.setFont(f); t = str(min(99, self.n)); w = max(th.px(18), p.fontMetrics().horizontalAdvance(t) + 10); nar = self.property("nar") == "1"; r = QRect(self.width() - w - (1 if nar else 7), 1 if nar else (self.height() - th.px(18)) // 2, w, th.px(18))
            p.setPen(Qt.NoPen); p.setBrush(QColor("#e8336d")); p.drawRoundedRect(r, 9, 9); p.setPen(QColor("white")); p.drawText(r, Qt.AlignCenter, t)


class Home(QWidget):
    def __init__(self, app):
        super().__init__(None, Qt.Window); from minibuddies.ui.dialogs.settings.dialog import settings_qss
        self.app = app; self.setObjectName("home"); self.setAttribute(Qt.WA_StyledBackground); self.setWindowTitle("꼬마 집"); self.setStyleSheet(settings_qss() + QSS); self.setMinimumSize(th.px(340), 420); self.cur = None; self.back, self.fwd = [], []; self.pages = {}; self.narrow = None
        self.root = QBoxLayout(QBoxLayout.LeftToRight, self); self.root.setContentsMargins(0, 0, 0, 0); self.root.setSpacing(0); self.nav = QWidget(); self.nav.setObjectName("nav"); self.nav.setAttribute(Qt.WA_StyledBackground); self.nl = QBoxLayout(QBoxLayout.TopToBottom, self.nav); self.nl.setSpacing(4); self.bt = {}
        for k, ic, name, fn in PAGES:
            b = Dot(f"{ic}  {name}"); b.setProperty("nav", "1"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setToolTip(name); b.clicked.connect(lambda _c=False, k=k: self.go(k)); self.nl.addWidget(b); self.bt[k] = b
        self.nl.addStretch(1); self.sb = Dot("⚙️  설정"); self.sb.setProperty("nav", "1"); self.sb.setToolTip("환경설정"); self.sb.setCursor(Qt.PointingHandCursor); self.sb.clicked.connect(lambda _c=False: app.open_settings()); self.nl.addWidget(self.sb); self.root.addWidget(self.nav)
        r = QWidget(); v = QVBoxLayout(r); v.setContentsMargins(12, 9, 12, 10); v.setSpacing(7); h = QHBoxLayout(); h.setSpacing(5); self.bb = QPushButton("‹"); self.fb = QPushButton("›")
        for b, t, fn in ((self.bb, "뒤로 (Alt+←)", self.go_back), (self.fb, "앞으로 (Alt+→)", self.go_fwd)):
            b.setFixedWidth(th.px(34)); b.setToolTip(t); b.setStyleSheet("font-size:13pt;padding:0 0 3px 0;"); b.clicked.connect(lambda _c=False, fn=fn: fn()); h.addWidget(b)
        self.tl = QLabel(); self.tl.setStyleSheet("font-size:13pt;font-weight:bold;padding-left:5px;"); h.addWidget(self.tl, 1); self.fold = QPushButton(); self.fold.clicked.connect(lambda _c=False: self.toggle()); h.addWidget(self.fold); v.addLayout(h); self.st = QStackedWidget(); v.addWidget(self.st, 1); self.root.addWidget(r, 1)
        self.saver = QTimer(self, singleShot=True, timeout=self.remember); self.place(); self.shape()

    # ── 쪽 ──
    def go(self, k):
        fn = next(f for p, _i, _n, f in PAGES if p == k); getattr(self.app, fn)()

    def put(self, k, w):
        """창 w 를 k 쪽에 끼우고 보여 줌"""
        old = self.pages.get(k)
        if old is not None and not sip.isdeleted(old[0]):
            if old[1] is w:
                self.show_page(k); return
            self.drop(k)
        if isinstance(w, QWidget):
            if hasattr(w, "home_mode"):
                w.home_mode()
            w.setAttribute(Qt.WA_DeleteOnClose, False); w.setWindowFlags(Qt.Widget); w.setMinimumSize(0, 0)
            if hasattr(w, "reject"):                          # Esc: 쪽만 사라지지 않고 집이 닫히게 (이벤트 함수는 None 을 돌려줘야 함)
                w.reject = lambda: (self.close(), None)[1]
        box = QScrollArea(); box.setWidgetResizable(True); box.setFrameShape(QFrame.NoFrame); box.setWidget(w); self.st.addWidget(box); self.pages[k] = (box, w); self.show_page(k)

    def drop(self, k):
        old = self.pages.pop(k, None)
        if old is not None and not sip.isdeleted(old[0]):
            if not sip.isdeleted(old[1]):
                old[1].close()
            self.st.removeWidget(old[0]); old[0].hide(); old[0].deleteLater()

    def show_page(self, k):
        if self.cur and self.cur != k and not getattr(self, "_hist", False):
            self.back.append(self.cur); del self.back[:-20]; self.fwd = []
        was, self.cur = self.cur, k; self.st.setCurrentWidget(self.pages[k][0]); self.pages[k][1].show()
        if was and was != k:                                  # 떠난 쪽은 치움 (돌아오면 새로 읽음)
            QTimer.singleShot(0, lambda: not sip.isdeleted(self) and was != self.cur and self.drop(was))
        for x, b in self.bt.items():
            b.setChecked(x == k)
        self.tl.setText(next(n for p, _i, n, _f in PAGES if p == k)); self.bb.setEnabled(bool(self.back)); self.fb.setEnabled(bool(self.fwd)); self.dots()

    def dots(self):
        n = len(self.app.inbox_unread()); self.bt["inbox"].n = 0 if self.cur == "inbox" else n; c = self.app.cfg.get("brief_card") or {}; self.bt["brief"].n = 1 if c.get("st") in ("ready", "later") and self.cur != "brief" else 0
        self.bt["friends"].n = 0 if self.cur == "friends" else sum(1 for r in (self.app.cfg.get("bond") or {}).values() for x in r.get("letters") or [] if not x.get("read"))
        self.bt["mail"].n = 0 if self.cur == "mail" else len(self.app.mail_todo())
        self.bt["errand"].n = 0 if self.cur == "errand" else len(self.app.errand_turns())
        for b in self.bt.values():
            b.update()

    def _walk(self, a, b):
        if a:
            k = a.pop(); b.append(self.cur); self._hist = True
            try:
                self.go(k)
            finally:
                self._hist = False
            self.bb.setEnabled(bool(self.back)); self.fb.setEnabled(bool(self.fwd))

    def go_back(self):
        self._walk(self.back, self.fwd)

    def go_fwd(self):
        self._walk(self.fwd, self.back)

    def keyPressEvent(self, e):
        if e.modifiers() & Qt.AltModifier and e.key() in (Qt.Key_Left, Qt.Key_Right):
            self.go_back() if e.key() == Qt.Key_Left else self.go_fwd(); return
        if e.key() == Qt.Key_Escape:
            self.close(); return
        super().keyPressEvent(e)

    def mousePressEvent(self, e):
        if e.button() in (Qt.BackButton, Qt.ForwardButton):
            self.go_back() if e.button() == Qt.BackButton else self.go_fwd(); return
        super().mousePressEvent(e)

    # ── 모양 · 자리 ──
    def shape(self):
        n = self.width() < th.px(NARROW)
        if n == self.narrow:
            return
        self.narrow = n; self.root.setDirection(QBoxLayout.TopToBottom if n else QBoxLayout.LeftToRight); self.nl.setDirection(QBoxLayout.LeftToRight if n else QBoxLayout.TopToBottom); self.nl.setContentsMargins(*((6, 5, 6, 5) if n else (9, 12, 9, 12)))
        self.nav.setMinimumWidth(0); self.nav.setMaximumWidth(16777215 if n else th.px(158)); self.nav.setMaximumHeight(th.px(48) if n else 16777215); self.nav.setMinimumWidth(0 if n else th.px(158))
        for (k, ic, name, _f), b in list(zip(PAGES, self.bt.values())) + [((0, "⚙️", "설정", 0), self.sb)]:
            b.setText(ic if n else f"{ic}  {name}"); b.setProperty("nar", "1" if n else ""); b.style().unpolish(b); b.style().polish(b)
        self.fold.setText("넓게" if n else "좁게 접기"); self.fold.setToolTip("" if n else "화면 오른쪽에 좁게 세워 둬요")
        if self.cur == "today":
            self.pages["today"][1].fill()

    def toggle(self):
        g = self.screen_now(); c = self.app.cfg.setdefault("home_win", {})
        if self.narrow:
            w = c.get("wide") or [th.px(980), 680]; w = [min(w[0], g.width() - 40), min(w[1], g.height() - 60)]; self.setGeometry(max(g.left() + 10, min(self.x(), g.right() - w[0] - 20)), max(g.top() + 34, min(self.y(), g.bottom() - w[1] - 10)), *w)
        else:
            c["wide"] = [self.width(), self.height()]; w = th.px(390); self.setGeometry(g.right() - w - 8, g.top() + 34, w, g.height() - 50)

    def screen_now(self):
        return (QApplication.screenAt(self.geometry().center()) or QApplication.primaryScreen()).availableGeometry()

    def place(self):
        """지난 자리. 그 모니터가 없으면 주 모니터 가운데, 게임 중인 모니터는 피함"""
        c = self.app.cfg.get("home_win") or {}; sc = next((s for s in QApplication.screens() if "x" in c and s.availableGeometry().intersected(QRect(c["x"], c["y"], c["w"], c["h"])).width() > 120), None); game = [QRect(*m) if not isinstance(m, QRect) else m for m in (getattr(self.app, "game_side", None) or {}).get("mons", []) if isinstance(m, (QRect, tuple, list)) and (isinstance(m, QRect) or len(m) == 4)]
        if sc is not None and not any(g.intersects(QRect(c["x"], c["y"], c["w"], c["h"])) for g in game):
            self.setGeometry(c["x"], c["y"], c["w"], c["h"]); return
        sc = next((s for s in [QApplication.primaryScreen()] + QApplication.screens() if not any(g.intersects(s.geometry()) for g in game)), QApplication.primaryScreen()); g = sc.availableGeometry(); w, h = min(c.get("w") or th.px(980), g.width() - 40), min(c.get("h") or 680, g.height() - 60); self.setGeometry(g.center().x() - w // 2, g.center().y() - h // 2, w, h)

    def remember(self):
        if self.isVisible() and not self.isMaximized():
            g = self.geometry(); self.app.cfg.setdefault("home_win", {}).update(x=g.x(), y=g.y(), w=g.width(), h=g.height()); self.app.save_cfg()

    def resizeEvent(self, e):
        super().resizeEvent(e); self.shape(); self.saver.start(800)

    def moveEvent(self, e):
        super().moveEvent(e); self.saver.start(800)

    def closeEvent(self, e):
        self.remember()
        for k in list(self.pages):
            self.drop(k)
        self.cur = None; self.back, self.fwd = [], []; super().closeEvent(e)


# ── 오늘 ──
def musts(app, now=None):
    """챙길 것 (다섯 개까지): 기한이 있는 것 · 매일 하는 것. [(열쇠, 그림, 글, 덧붙임, 단추, 하기)]"""
    now = now or datetime.datetime.now(); today = now.date(); out = []
    try:
        ds = bd.days(app.brief_dir()); rec = bd.load(app.brief_dir(), ds[0]) if ds else None
        for x in (bd.split(rec, today)[0] if rec else []):
            out.append(("b" + str(x.get("id") or x["title"]), "🎟️" if x.get("code") else "🗓️", x["title"], bd.due_text(x, today), "보기", lambda: app.open_briefing()))
    except Exception as e:
        app.ask_log(f"home: brief {e!r}")
    for r in app.cfg.get("reminders", []):
        t = datetime.datetime.fromtimestamp(r["at"])
        if t.date() == today:
            out.append((f"r{r['at']}", "⏰", r.get("text") or "알림", f"{t:%H:%M}에 알려 줘요", "", None))
    left = app.attend_sites(left_only=True) if (app.cfg.get("attend") or {}).get("sites") else []
    if left:
        out.append(("attend", "📅", f"출석 {len(left)}곳", " · ".join(s["name"] for s in left[:4]), "가자", app.attend_start))
    for k, g in app.games_cfg().items():
        if g.get("daily") and app.game_today(k, now) < 3:
            out.append(("g" + k, "🎮", g.get("name") or k, "오늘 아직 안 켰어요", "", None))
    ml = app.mail_todo()
    if ml:
        out.append(("mail" + ml[0]["id"], "✉️", f"메일 챙길 것 {len(ml)}개", str(ml[0].get("one") or ml[0]["subj"])[:40], "보기", app.open_mail))
    for j in app.errand_turns()[:2]:
        out.insert(0, ("e" + j["id"] + j["st"], "🧳", j["text"][:30], "네 차례예요" if j["st"] != "pause" else "멈춰 있어요", "보기", lambda j=j: app.open_errands(j["id"])))
    d = app.cfg.get("home_done") or {}; hid = d.get("k", []) if d.get("d") == today.isoformat() else []
    return [m for m in out if m[0] not in hid][:5]


def hello(app, now=None):
    """한 문장으로 오늘"""
    now = now or datetime.datetime.now(); b = app.brief_pet(); c = b.char if b is not None else ""; h = now.hour; s = (app.cfg.get("day_stats") or {}).get(now.date().isoformat()) or {}; me = app.my_call(c) if c else ""; m = s.get("min", 0)
    a = tone(c, *(("좋은 아침!", "좋은 아침이에요!") if 5 <= h < 11 else ("점심은 먹었어?", "점심은 드셨어요?") if h < 14 else ("오후도 힘내자!", "오후도 힘내요!") if h < 18 else ("저녁이야. 오늘도 수고했어!", "저녁이에요. 오늘도 수고했어요!") if 18 <= h < 23 else ("늦었네. 이제 자자!", "늦었어요. 이제 자요!")))
    bits = ([tone(c, f"오늘 {m // 60}시간 {m % 60}분 같이 있었어.", f"오늘 {m // 60}시간 {m % 60}분 같이 있었어요.")] if m >= 60 else []) + ([tone(c, f"집중은 {s['focus_n']}번 했어.", f"집중은 {s['focus_n']}번 했어요.")] if s.get("focus_n") else []) + ([tone(c, f"게임은 {s['game_min'] // 60}시간 했네.", f"게임은 {s['game_min'] // 60}시간 했네요.")] if s.get("game_min", 0) >= 60 else [])
    return c, (f"{me}, " if me else "") + a, " ".join(bits[:2])


def tiles(app):
    """[(그림, 이름, 지금 상태, 하기)]"""
    un = app.inbox_unread(); c = app.cfg.get("brief_card") or {}; top = max(app.friends_list(), key=app.aff, default=None); ds = app.diary_list(); n, m = app.focus_today(); import minibuddies.catalog as cat
    return [("📰", "브리핑", "새 소식이 있어요" if c.get("st") in ("ready", "later") else "오늘 것 읽었어요" if c.get("st") == "done" else "아직 안 찾았어요", app.open_briefing), ("🔔", "알림", f"안 본 것 {len(un)}개" if un else "다 봤어요", app.open_inbox),
            ("📔", "일기", f"{ds[0]['date'][5:7].lstrip('0')}월 {ds[0]['date'][8:].lstrip('0')}일 일기까지" if ds else "오늘 밤 11시에 써요", app.open_diary), ("💗", "친구", f"{app.nick(top)} · {cat.AFF_NAME[app.aff_level(app.aff(top))]}" if top else "아직 없어요", app.open_dex),
            ("⏱️", "집중", app.focus_label() or (f"오늘 {n}번 · {m}분" if n else "25분 시작하기"), lambda: app.focus_pause() if app.focus_label() else app.focus_start()), ("📸", "추억 카드", f"{len(app.cfg.get('memories') or [])}장" if app.cfg.get("memories") else "달이 바뀌면 생겨요", app.open_memories)]


class Tile(QFrame):
    def __init__(self, ic, name, sub, fn):
        super().__init__(); self.setObjectName("tile"); self.fn = fn; self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(th.px(76)); h = QHBoxLayout(self); h.setContentsMargins(13, 9, 11, 9); h.setSpacing(11); i = QLabel(ic); i.setStyleSheet("font-size:19pt;"); h.addWidget(i); t = QLabel(f"<b style='font-size:11pt'>{name}</b><br><span style='color:#7d6573'>{sub}</span>"); t.setWordWrap(True); h.addWidget(t, 1)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            QTimer.singleShot(0, self.fn)


class Today(QWidget):
    def __init__(self, app, home):
        super().__init__(); self.app, self.home = app, home; self.v = QVBoxLayout(self); self.v.setContentsMargins(4, 2, 4, 6); self.v.setSpacing(10); self.v.setAlignment(Qt.AlignTop); self.fill(); self.t = QTimer(self, timeout=self.again); self.t.start(30000)

    def again(self):
        if self.isVisible():
            self.fill(); self.home.dots()

    def fill(self):
        clear(self.v); a = self.app; c, t, more = hello(a); nar = bool(self.home.narrow); top = QWidget(); h = QHBoxLayout(top); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(14); ms = musts(a)
        if c:
            from minibuddies.controllers.bond import cut
            from minibuddies.catalog import F
            p = QLabel(); q = cut(a, c, [F["wave"] if ms else F["cheer"]]); p.setPixmap(q.scaled(th.px(150), th.px(84 if nar else 118), Qt.KeepAspectRatio, Qt.SmoothTransformation)); h.addWidget(p)
        la = QLabel(f"<b style='font-size:{13 if nar else 16}pt'>{t}</b>" + (f"<br><span style='font-size:10.5pt;color:#7d6573'>{more}</span>" if more else "")); la.setWordWrap(True); h.addWidget(la, 1); self.v.addWidget(top)
        if ms:
            self.v.addWidget(QLabel("<b>챙길 것</b>"))
        else:
            e = QLabel(tone(c, "오늘 챙길 건 다 했어!", "오늘 챙길 건 다 했어요!")); e.setObjectName("line"); e.setStyleSheet("background:white;border:1px solid #f3c6d8;border-radius:11px;padding:12px;"); self.v.addWidget(e)
        for k, ic, name, sub, lab, fn in ms:
            f = QFrame(); f.setObjectName("must"); r = QHBoxLayout(f); r.setContentsMargins(12, 7, 9, 7); x = QLabel(f"{ic}  <b>{name}</b> <span style='color:#7d6573'>{sub}</span>"); x.setWordWrap(True); r.addWidget(x, 1)
            if lab:
                b = QPushButton(lab); b.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;"); b.clicked.connect(lambda _c=False, fn=fn: QTimer.singleShot(0, fn)); r.addWidget(b)
            d = QPushButton("했어요"); d.setToolTip("오늘은 안 보여 줘요"); d.clicked.connect(lambda _c=False, k=k: self.done(k)); r.addWidget(d); self.v.addWidget(f)
        g = QWidget(); gl = QGridLayout(g); gl.setContentsMargins(0, 4, 0, 0); gl.setSpacing(9); n = 1 if nar else 3
        for i, x in enumerate(tiles(a)):
            gl.addWidget(Tile(*x), i // n, i % n)
        self.v.addWidget(g)

    def done(self, k):
        d = self.app.cfg.get("home_done") or {}; day = datetime.date.today().isoformat(); self.app.cfg["home_done"] = {"d": day, "k": (d.get("k", []) if d.get("d") == day else []) + [k]}; self.app.save_cfg(); QTimer.singleShot(0, self.fill)


class HomeController:
    def home_show(self, k, w):
        """창 w 를 꼬마 집의 k 쪽으로 (집이 닫혀 있으면 지난 자리에 엶)"""
        h = getattr(self, "home_win", None)
        if h is None:
            h = self.home_win = Home(self)
        elif not h.isVisible():
            h.place(); h.shape()
        h.put(k, w); h.show(); h.setWindowState(h.windowState() & ~Qt.WindowMinimized); h.raise_(); h.activateWindow()
        return h

    def home_has(self, k):
        """이미 떠 있는 그 쪽의 창 (없으면 None)"""
        h = getattr(self, "home_win", None); p = h.pages.get(k) if h is not None and h.isVisible() and h.cur == k else None
        return p[1] if p and not sip.isdeleted(p[1]) else None

    def home_again(self):
        """다시 켜지기 전에 열려 있었으면 그 쪽으로 다시"""
        k = self.cfg.pop("home_open", None)
        if k:
            self.save_cfg()
            if not self.game_busy():
                getattr(self, next((f for p, _i, _n, f in PAGES if p == k), "open_home"))()

    def open_home(self):
        h = getattr(self, "home_win", None) or Home(self); self.home_win = h; self.home_show("today", Today(self, h)); self.ask_log("home: open")
