"""바뀐 것 눌러 보기 (기획안 23탄): 큰 변화는 작은 무대에서 직접 해 보고 [이대로] / [예전처럼]

무대 네 틀 (whatsnew.json 의 stage.t): press(누르기) · steps(단계 고르기) · monitors(모니터 둘) · rows(카드)
"""

from PyQt5.QtCore import QPointF, QRect, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget

from minibuddies.ui import theme as th
from minibuddies.ui.dialogs.settings.cards import small

PICK = "QPushButton{background:white;text-align:left;padding:9px 11px;border:1px solid #f3c6d8;border-radius:11px;color:#4a3a44;} QPushButton:hover{background:#fff0f7;} QPushButton:checked{background:#fdeaf2;border:2px solid #cf3f76;font-weight:bold;}"
CHIP = "QPushButton{background:white;color:#9a4d6e;padding:5px 12px;border-radius:12px;} QPushButton:checked{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}"
RING = (("🎈", "놀자"), ("👗", "옷"), ("💬", "물어보기"), ("⋯", "더 보기"), ("⚙️", "설정"), ("🎮", "게임"))


class Stage(QWidget):
    """작은 바탕화면. 진짜 바탕화면의 펫은 건드리지 않음"""

    def __init__(self, app, s, done):
        super().__init__(); from minibuddies.widgets.desk import big_pic
        self.s, self.done, self.on, self.x, self.app = s, done, False, 0.0, app; self.setFixedHeight(th.px(250)); self.setMouseTracking(True)
        c = next((b.char for b in app.buddies), None) or next(iter(app.chars)); self.c = c; self.pm = big_pic(app, c); self.pick = 0; self.dark = False
        self.t = QTimer(self, timeout=self.slide); self.t.setInterval(16); v = QVBoxLayout(self); v.setContentsMargins(14, 10, 14, 12); t = s["t"]
        if t == "press":
            self.setCursor(Qt.PointingHandCursor); v.addStretch(1)
            if s["how"] == "type":
                self.ed = QLineEdit(); self.ed.setPlaceholderText(s["hint"]); self.ed.setFixedWidth(th.px(250)); self.ed.textEdited.connect(lambda *_: self.act()); v.addWidget(self.ed, 0, Qt.AlignHCenter)
        elif t == "steps":
            r = QHBoxLayout(); r.addStretch(1); self.bs = []
            for i, x in enumerate(s["items"]):
                b = QPushButton(x["n"]); b.setCheckable(True); b.setAutoDefault(False); b.setChecked(i == 0); b.setStyleSheet(CHIP); b.clicked.connect(lambda _c=False, i=i: self.step(i)); r.addWidget(b); self.bs.append(b)
            r.addStretch(1); v.addLayout(r); v.addStretch(1)
        elif t == "monitors":
            v.addStretch(1); self.go = QPushButton(s["button"]); self.go.setAutoDefault(False); self.go.clicked.connect(self.act); v.addWidget(self.go, 0, Qt.AlignHCenter)
        else:
            for icon, text, label, after in s["rows"]:
                f = QFrame(); f.setStyleSheet("QFrame{background:white;border:1px solid #f3c6d8;border-radius:10px;} QLabel{border:none;background:transparent;}"); h = QHBoxLayout(f); h.setContentsMargins(11, 5, 7, 5); la = QLabel(f"{icon}  {text}"); la.setWordWrap(True); h.addWidget(la, 1)
                if label:
                    b = QPushButton(label); b.setAutoDefault(False); b.clicked.connect(lambda _c=False, la=la, b=b, icon=icon, after=after: (la.setText(f"{icon}  {after}"), b.hide(), self.done())); h.addWidget(b)
                v.addWidget(f)
            v.addStretch(1)

    def step(self, i):
        self.pick = i
        for k, b in enumerate(self.bs):
            b.setChecked(k == i)
        self.update(); self.done()

    def act(self):
        if self.s["t"] == "press" and self.s["how"] == "type":
            self.t.start(); self.on = True
        else:
            self.on = not self.on
        if self.s["t"] == "monitors":
            self.go.setText(self.s["button2"] if self.on else self.s["button"])
        self.update(); self.done()

    def slide(self):
        self.x = min(1.0, self.x + .05); self.update()
        if self.x >= 1:
            self.t.stop()

    def pet_rect(self, x=None, h=None):
        h = h or th.px(130); q = self.pm; w = h * q.width() / max(1, q.height()) if not q.isNull() else h
        return QRectF((self.width() / 2 if x is None else x) - w / 2, self.height() - h - th.px(14), w, h)

    def mousePressEvent(self, e):
        if self.s["t"] != "press" or not self.pet_rect().adjusted(-15, -15, 15, 15).contains(QPointF(e.pos())):
            return
        if self.s["how"] == {Qt.LeftButton: "click", Qt.RightButton: "right"}.get(e.button()):
            self.act()

    def contextMenuEvent(self, e):
        e.accept()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform); s = self.s; it = s["items"][self.pick] if s["t"] == "steps" else {}
        g = QLinearGradient(0, 0, 0, self.height())
        for i, c in enumerate(("#2b2440", "#4b3a5e") if it.get("night") else ("#dfe8ff", "#ffe6f0")):
            g.setColorAt(i, QColor(c) if it.get("night") or not th.dark() else th.bg(QColor(c)))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(QRectF(self.rect()), 14, 14); f = p.font(); f.setPixelSize(th.px(13)); p.setFont(f)
        if s["t"] == "press":
            way = s["how"] == "type"; r = self.pet_rect(self.width() / 2 + (self.x * self.width() * .33 if way else 0)); p.drawPixmap(r, self.pm, QRectF(self.pm.rect()))
            if not self.on or way:
                self.say(p, s["say"] if self.on else s["hint"] if not way else s["hint0"], QPointF(self.width() / 2, th.px(34)), not self.on)
            elif s["show"] == "ring":
                self.ring(p, r)
            else:
                self.card(p, r)
        elif s["t"] == "steps":
            q = self.pm
            if "fit" in it:                                            # 옷: 진짜 그 옷 그림
                from minibuddies.ui.dialogs.settings.chargrid import outfit_thumb
                who = self.c if len(self.app.outfits.get(self.c, {})) > it["fit"] else next((c for c, o in self.app.outfits.items() if len(o) > it["fit"]), None)
                q = outfit_thumb(self.app, who, list(self.app.outfits[who])[it["fit"]]) if who else q
            h = th.px(130); w = h * q.width() / max(1, q.height()); p.drawPixmap(QRectF(self.width() * .24 - w / 2, self.height() - h - th.px(14), w, h), q, QRectF(q.rect())); box = QRectF(self.width() * .42, th.px(70), self.width() * .52, self.height() - th.px(100))
            dark = it.get("night"); p.setPen(QPen(QColor("#5c4560") if dark else th.line(QColor("#f3c6d8")), 1)); p.setBrush(QColor("#2f2436") if dark else th.bg(QColor("white"))); p.drawRoundedRect(box, 12, 12); p.setPen(QColor("#f3e6ee") if dark else th.fg(QColor("#4a3a44"))); p.drawText(box.adjusted(14, 10, -14, -10), int(Qt.AlignVCenter | Qt.TextWordWrap), it["text"])
        elif s["t"] == "monitors":
            w = (self.width() - th.px(54)) / 2; hh = th.px(158)
            for i in range(2):
                m = QRectF(th.px(18) + i * (w + th.px(18)), th.px(14), w, hh); game = self.on and i == 0; p.setPen(QPen(QColor("#7d6573"), 3)); p.setBrush(QColor("#1e2a44") if game else th.bg(QColor("#fff8fb"))); p.drawRoundedRect(m, 9, 9)
                p.setPen(QColor("#cfe0ff") if game else th.fg(QColor("#7d6573"))); p.drawText(m.adjusted(10, 7, -10, 0), Qt.AlignTop | Qt.AlignHCenter, s["left"] if game else s["right"] if self.on else f"모니터 {i + 1}")
                if not game:
                    from minibuddies.controllers.bond import cut
                    q = cut(self.app, self.c, range(108, 116)) if self.on else self.pm; h = th.px(100); qw = h * q.width() / max(1, q.height()); p.drawPixmap(QRectF(m.center().x() - qw / 2, m.bottom() - h - 5, qw, h), q, QRectF(q.rect()))

    def say(self, p, t, c, dash=False):
        w = p.fontMetrics().horizontalAdvance(t) + 28; r = QRectF(c.x() - w / 2, c.y() - th.px(16), w, th.px(32)); p.setPen(QPen(QColor("#cf3f76"), 1.5, Qt.DashLine if dash else Qt.SolidLine)); p.setBrush(th.bg(QColor("white"))); p.drawRoundedRect(r, 13, 13); p.setPen(th.fg(QColor("#a83b65"))); p.drawText(r, Qt.AlignCenter, t)

    def ring(self, p, r):
        import math
        c = QPointF(r.center().x(), r.bottom() - th.px(25)); d = th.px(23)
        for i, (ic, name) in enumerate(RING):
            a = math.pi * (1 - i / 5); q = QPointF(c.x() + math.cos(a) * th.px(190), c.y() - math.sin(a) * th.px(155)); p.setPen(QPen(QColor("#e86a9b"), 1.5)); p.setBrush(th.bg(QColor("white"))); p.drawEllipse(q, d, d); p.setPen(th.fg(QColor("#4a3a44"))); p.drawText(QRectF(q.x() - d, q.y() - d, 2 * d, 2 * d), Qt.AlignCenter, ic); p.drawText(QRectF(q.x() - 50, q.y() + d, 100, th.px(18)), Qt.AlignCenter, name)

    def card(self, p, r):
        b = QRectF(r.right() + 10, r.top() - th.px(30), th.px(170), th.px(128)); path = QPainterPath(); path.addRoundedRect(b, 12, 12); p.fillPath(path, th.bg(QColor("#fff0f7"))); p.setPen(QPen(QColor("#e86a9b"), 1)); p.drawPath(path); a = self.app; lv = a.aff_level(a.aff(self.c)); y = b.y() + 10
        for t, col in ((a.nick(self.c), "#4a3a44"), ("♥" * (lv + 1) + "♡" * (4 - lv), "#e86a9b"), ("지금 · 가만히 쉬는 중", "#7d6573")):
            p.setPen(th.fg(QColor(col))); p.drawText(QRectF(b.x() + 12, y, b.width() - 20, th.px(20)), Qt.AlignVCenter, t); y += th.px(23)
        for i, t in enumerate(("물어보기", "쓰다듬기")):
            q = QRectF(b.x() + 12 + i * th.px(76), y + 4, th.px(70), th.px(25)); p.setPen(QPen(th.line(QColor("#f3c6d8")), 1)); p.setBrush(th.bg(QColor("#fbe3ee"))); p.drawRoundedRect(q, 8, 8); p.setPen(th.fg(QColor("#a83b65"))); p.drawText(q, Qt.AlignCenter, t)


class NewCard(QDialog):
    """큰 변화 네 개까지 + 접어 둔 자잘한 것. everything=True 면 '예전처럼 모아 보기'부터"""

    def __init__(self, app, bigs, lines, parent=None, everything=False):
        super().__init__(parent, Qt.Window | (Qt.WindowStaysOnTopHint if parent is None else Qt.Widget)); from minibuddies.ui.dialogs.settings.dialog import settings_qss
        self.app, self.bigs, self.seen = app, bigs, set(); self.setWindowTitle("바뀐 것"); self.setAttribute(Qt.WA_DeleteOnClose); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setStyleSheet(settings_qss()); self.resize(*th.size(880, 500)); v = QVBoxLayout(self); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(10)
        h = QHBoxLayout(); self.tl = QLabel(); h.addWidget(self.tl, 1); self.tabs = {}
        for k, t in (("big", "눌러 보기"), ("old", "예전처럼 모아 보기"), ("text", "글로 보기")):
            b = QPushButton(t); b.setCheckable(True); b.setAutoDefault(False); b.setStyleSheet(CHIP); b.clicked.connect(lambda _c=False, k=k: self.view(k)); h.addWidget(b); self.tabs[k] = b
        v.addLayout(h); self.st = QStackedWidget(); v.addWidget(self.st, 1); self.pages = {}
        # 눌러 보기
        w = QWidget(); r = QHBoxLayout(w); r.setContentsMargins(0, 0, 0, 0); r.setSpacing(14); left = QVBoxLayout(); left.setSpacing(7); r.addLayout(left); self.bt = []
        for i, b in enumerate(bigs[:4]):
            x = QPushButton(); x.setCheckable(True); x.setAutoDefault(False); x.setFixedWidth(th.px(250)); x.setStyleSheet(PICK); x.setCursor(Qt.PointingHandCursor); x.clicked.connect(lambda _c=False, i=i: self.pick(i)); left.addWidget(x); self.bt.append(x)
        left.addStretch(1)
        if lines:
            more = QPushButton(f"▸ 자잘한 것 {len(lines)}개"); more.setAutoDefault(False); more.setFixedWidth(th.px(250)); more.clicked.connect(lambda: self.view("text")); left.addWidget(more)
        self.right = QVBoxLayout(); self.right.setSpacing(9); box = QWidget(); box.setLayout(self.right); r.addWidget(box, 1); self.pages["big"] = self.st.addWidget(w)
        # 예전처럼 모아 보기
        s = QScrollArea(); s.setWidgetResizable(True); self.oldbox = QWidget(); self.ol = QVBoxLayout(self.oldbox); self.ol.setAlignment(Qt.AlignTop); s.setWidget(self.oldbox); self.pages["old"] = self.st.addWidget(s)
        from minibuddies.whatsnew import full_text, load_notes
        s = QScrollArea(); s.setWidgetResizable(True); t = QLabel(("\n".join("  · " + x for x in lines) + "\n\n" if lines else "") + full_text(load_notes())); t.setWordWrap(True); t.setAlignment(Qt.AlignTop); t.setMargin(12); t.setTextFormat(Qt.PlainText); s.setWidget(t); self.pages["text"] = self.st.addWidget(s)
        self.foot = QWidget(); h = QHBoxLayout(self.foot); h.setContentsMargins(0, 0, 0, 0); h.addWidget(small("닫아도 환경설정 › 업데이트 › 바뀐 것 보기에 그대로 있어요."), 1); c = QPushButton("닫기"); c.setAutoDefault(False); c.clicked.connect(self.close); h.addWidget(c); v.addWidget(self.foot)
        self.tabs["big"].setVisible(bool(bigs)); self.cur = 0
        if bigs:
            self.pick(0)
        self.view("old" if everything and bigs else "big" if bigs else "text")

    def view(self, k):
        for x, b in self.tabs.items():
            b.setChecked(x == k)
        if k == "old":
            self.fill_old()
        self.tl.setText({"big": "<b style='font-size:14pt'>새로워졌어요. 눌러 보세요</b>", "old": "<b style='font-size:14pt'>바뀐 움직임 되돌리기</b>", "text": "<b style='font-size:14pt'>그동안 바뀐 것</b>"}[k]); self.st.setCurrentIndex(self.pages[k])

    def mark(self):
        for i, x in enumerate(self.bt):
            b = self.bigs[i]; x.setChecked(i == self.cur); x.setText(f"{'✓' if b['id'] in self.seen else '●'}  {b['title']}" + ("\n     예전처럼 쓰는 중" if self.app.big_is_old(b) else ""))

    def pick(self, i):
        self.cur = i; b = self.bigs[i]
        while self.right.count():
            x = self.right.takeAt(0); w = x.widget()
            if w is not None:
                w.hide(); w.setParent(None); w.deleteLater()
        self.stage = Stage(self.app, b["stage"], lambda: (self.seen.add(b["id"]), self.mark())); self.right.addWidget(self.stage)
        t = QLabel(f"<b style='font-size:13pt'>{b['title']}</b><br><span style='line-height:150%'>{b['line']}</span>"); t.setWordWrap(True); self.right.addWidget(t); self.right.addStretch(1); w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
        old = self.app.big_is_old(b)
        if b.get("old"):
            k = QPushButton("이대로 쓸래요" if not old else "새것으로 바꾸기"); k.setAutoDefault(False); k.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;padding:7px 14px;"); k.clicked.connect(lambda: self.choose(b, False)); h.addWidget(k); o = QPushButton("지금은 예전 방식이에요" if old else "예전처럼"); o.setAutoDefault(False); o.setEnabled(not old); o.setToolTip(b["was"]); o.clicked.connect(lambda: self.choose(b, True)); h.addWidget(o)
        else:
            h.addWidget(small(b.get("why", "")), 1)
        h.addStretch(1)
        if b.get("go"):
            g = QPushButton(b["go"][0]); g.setAutoDefault(False); g.clicked.connect(lambda: self.app.big_go(b)); h.addWidget(g)
        self.right.addWidget(w); self.mark()

    def choose(self, b, old):
        if old != self.app.big_is_old(b):
            self.app.big_set(b, old)
        self.seen.add(b["id"])
        nxt = next((i for i, x in enumerate(self.bigs[:4]) if x["id"] not in self.seen), None)
        self.pick(nxt if nxt is not None and not old else self.cur)                     # 이대로 = 다음 것으로, 예전처럼 = 바뀐 걸 보여 줌

    def fill_old(self):
        while self.ol.count():
            w = self.ol.takeAt(0).widget()
            if w is not None:
                w.hide(); w.setParent(None); w.deleteLater()
        for b in self.bigs:
            old = self.app.big_is_old(b); f = QFrame(); f.setObjectName("r"); f.setStyleSheet("QFrame#r{background:white;border:1px solid #f3c6d8;border-radius:11px;}"); h = QHBoxLayout(f); h.setContentsMargins(13, 8, 10, 8); t = QLabel(f"<b>{b['title']}</b><br><span style='color:#7d6573'>{'예전엔: ' + b['was'] if b.get('old') else b.get('why', '')}</span>"); t.setWordWrap(True); h.addWidget(t, 1)
            if b.get("old"):
                k = QPushButton("새것으로" if old else "예전처럼"); k.setAutoDefault(False); k.clicked.connect(lambda _c=False, b=b, old=old: (self.app.big_set(b, not old), self.fill_old(), self.mark())); h.addWidget(k)
            self.ol.addWidget(f)

    def home_mode(self):
        """꼬마 집 안에서는 닫기와 안내가 필요 없음"""
        self.foot.hide()

    def place(self):
        """펫이 있는 모니터 오른쪽 아래"""
        b = next(iter(self.app.buddies), None); g = b.scr() if b is not None else QApplication.primaryScreen().availableGeometry(); g = QRect(g); self.resize(min(self.width(), g.width() - 40), min(self.height(), g.height() - 60)); self.move(g.right() - self.width() - 24, g.bottom() - self.height() - 54)


def mark_settings(dlg):
    """환경설정에 분홍 '새로': 왼쪽 목록의 칸 + 그 안의 줄. 칸에 들어가 보면 목록 표시가 사라지고, 다음에 열 땐 줄 표시도 없음"""
    from minibuddies.ui.dialogs.settings.find import entries
    from PyQt5.QtWidgets import QFormLayout, QGroupBox
    app, tabs = dlg.app, dlg.tabs; ms = app.new_marks()
    if not ms:
        return
    tabs.nav.fresh = {m["tab"] for m in ms.values()}; es = entries(tabs)
    for m in ms.values():
        e = next((e for e in es if m["mark"] and e["tab"] == m["tab"] and e["name"].startswith(m["mark"])), None); w = e["w"] if e else None
        if w is not None and not isinstance(w, (QGroupBox, QLabel, QPushButton)):      # 고르기 칸이면 그 줄의 이름표에
            w = next((f.labelForField(w) for f in tabs.findChildren(QFormLayout) if f.labelForField(w)), None)
        if isinstance(w, QGroupBox):
            w.setTitle(w.title() + "  새로")
        elif isinstance(w, QLabel):
            w.setText(w.text() + "  <span style='background-color:#cf3f76;color:white;font-size:8pt;font-weight:bold'>&nbsp;새로&nbsp;</span>")
        elif isinstance(w, QPushButton):
            w.setText(w.text() + "  새로")
    dlg._fresh_was = set()

    def seen(i):
        t = tabs.tabText(i)
        if t in tabs.nav.fresh and dlg.isVisible():
            tabs.nav.fresh.discard(t); app.new_marks_seen({t}); tabs.nav.viewport().update()

    def later(i):
        QTimer.singleShot(1200, lambda: _quiet(lambda: tabs.currentIndex() == i and seen(i)))
    tabs.currentChanged.connect(later); later(tabs.currentIndex())


def _quiet(fn):
    try:
        fn()
    except RuntimeError:                                # 그 사이 창이 닫힘
        pass
