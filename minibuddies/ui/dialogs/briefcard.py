"""앉으면 뜨는 브리핑 카드 · '나중에' 접은 편지 · 카드와 창이 같이 쓰는 소식 한 줄 (기획안 6탄 ②)."""

import datetime

from PyQt5.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)
from minibuddies.ui import theme as th

from minibuddies.controllers.assistant import briefdata as bd
from minibuddies.controllers.gameside import tone

QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:9.5pt;color:#4a2f40;background:transparent;}
QLabel#hd{font-size:12pt;font-weight:bold;color:#3f2735;} QLabel#sub{color:#7d6573;font-size:8.5pt;}
QLabel#sec{color:#c23f72;font-weight:bold;font-size:9.5pt;}
QLabel#title{font-weight:bold;color:#3f2735;} QLabel#line{color:#8a6a7a;font-size:8.5pt;}
QLabel#due,QLabel#tag,QLabel#soon{border-radius:6px;padding:1px 6px;font-size:8.5pt;font-weight:bold;}
QLabel#due{background:#fff0c2;color:#9a6a00;} QLabel#soon{background:#ffd3de;color:#c2255c;} QLabel#tag{background:#fbe3ee;color:#c0487a;}
QLabel#code{background:#fbe3ee;color:#8a2f5a;border-radius:5px;padding:1px 6px;font-family:Consolas,'D2Coding',monospace;font-size:9pt;}
QFrame#row{background:white;border:1px solid #f3d3e0;border-radius:11px;}
QFrame#ans{background:#fff5f9;border:none;border-radius:8px;} QFrame#ans QLabel{color:#5a3a4c;font-size:9pt;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:8px;padding:4px 10px;font-size:9pt;}
QPushButton:hover{background:#f7cfe0;} QPushButton:disabled{color:#c9a3b5;background:#fdf3f7;}
QPushButton[on="1"]{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}
QPushButton#pri{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;padding:7px 14px;font-size:9.5pt;} QPushButton#pri:hover{background:#dd5a8d;}
QPushButton#pad{padding:7px 14px;font-size:9.5pt;}
QPushButton#x{background:transparent;border:none;color:#7d6573;font-size:11pt;padding:0 6px;} QPushButton#x:hover{color:#5a3a4c;}
QPushButton#link{background:transparent;border:none;color:#a83b65;text-decoration:underline;padding:0;font-size:8.5pt;text-align:left;}
QScrollArea{border:none;background:transparent;}
QScrollBar:vertical{width:8px;background:transparent;margin:0;} QScrollBar::handle:vertical{background:#f0c3d6;border-radius:4px;min-height:24px;}
QScrollBar::add-line,QScrollBar::sub-line{height:0;}
"""


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


class _Title(QLabel):
    """누르면 자세한 내용을 펼치는 제목"""
    def __init__(self, text, fn):
        super().__init__(text); self.fn = fn
        self.setObjectName("title"); self.setWordWrap(True); self.setCursor(Qt.PointingHandCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.fn()


class NewsRow(QFrame):
    """소식 한 줄. due = 챙길 것(날짜 딱지·복사·알려 줘), 아니면 새 소식(더 알려 줘). win = 창에서는 '이런 거 더·그만'도"""
    def __init__(self, app, rec, x, due, win=False, resized=None):
        super().__init__(); self.setObjectName("row")
        self.app, self.rec, self.x, self.resized = app, rec, x, resized or (lambda: None)
        today = datetime.date.today()
        v = QVBoxLayout(self); v.setContentsMargins(11, 7, 9, 8); v.setSpacing(4)
        top = QHBoxLayout(); top.setSpacing(8); v.addLayout(top)
        l1 = QHBoxLayout(); l1.setSpacing(7); top.addLayout(l1, 1)
        if due:
            t, soon = bd.due_text(x, today); chip = QLabel(t); chip.setObjectName("soon" if soon else "due")
        else:
            chip = QLabel(bd.topic_tag(x["topic"])); chip.setObjectName("tag")
        chip.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed); l1.addWidget(chip, 0, Qt.AlignVCenter)
        ti = _Title(_esc(x["title"]) + (" <span style='color:#7d6573;font-weight:normal'>후속</span>" if x.get("follow") else "")
                    + (" <span style='color:#e86a9b'>●</span>" if x.get("new") else ""), self.toggle)
        l1.addWidget(ti, 1, Qt.AlignVCenter)
        l2 = QHBoxLayout(); l2.setSpacing(7); v.addLayout(l2)
        if x["code"]:
            c = QLabel(x["code"]); c.setObjectName("code"); c.setTextInteractionFlags(Qt.TextSelectableByMouse); l2.addWidget(c, 0, Qt.AlignTop)
        bits = [_esc(x["line"])] if x["line"] else []
        if not x["official"]:
            bits.append("팬 사이트·커뮤니티 정보")
        if x["url"]:
            bits.append(f"<a href=\"{_esc(x['url'])}\" style='color:#a83b65'>{_esc(bd.host_of(x['url']))}</a>")
        ln = QLabel(" · ".join(bits)); ln.setObjectName("line"); ln.setWordWrap(True); ln.setOpenExternalLinks(True); l2.addWidget(ln, 1)
        bt = QHBoxLayout(); bt.setSpacing(5); top.addLayout(bt)
        self.btn = {}
        if x["code"]:
            self.add(bt, "copy", "복사", self.copy)
        if due:
            at = (rec.get("bell") or {}).get(x["id"])
            self.add(bt, "bell", "알려 줘", self.bell)
            if at:
                self.mark("bell", "✓ " + bd.at_text(datetime.datetime.fromtimestamp(at), datetime.datetime.now(), short=True), True)
        else:
            self.add(bt, "more", "더 알려 줘", self.toggle)
        if win and not due:
            self.add(bt, "like_more", "이런 거 더", lambda: self.like("more")); self.add(bt, "like_less", "그만", lambda: self.like("less"))
            self.like_marks((rec.get("like") or {}).get(x["id"]))
        self.ans = None

    def add(self, lay, k, lab, fn):
        b = QPushButton(lab); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c: fn())
        lay.addWidget(b, 0, Qt.AlignVCenter); self.btn[k] = b

    def mark(self, k, text, on):
        b = self.btn[k]; b.setText(text); b.setProperty("on", "1" if on else ""); b.style().unpolish(b); b.style().polish(b)
        self.resized()

    def copy(self):
        QApplication.clipboard().setText(self.x["code"]); self.app.ask_log("brief: 쿠폰 복사")
        self.mark("copy", "✓ 복사됨", True)
        QTimer.singleShot(2500, lambda: self._safe(lambda: self.mark("copy", "복사", False)))

    def bell(self):
        t = self.app.brief_bell(self.rec, self.x)
        self.mark("bell", "✓ " + t if t else "알려 줘", bool(t))
        at = (self.rec.get("bell") or {}).get(self.x["id"])
        self.btn["bell"].setToolTip(bd.at_text(datetime.datetime.fromtimestamp(at), datetime.datetime.now()) + "에 펫이 말해 줘요 — 다시 누르면 취소" if at else "")

    def like(self, v):
        self.like_marks(self.app.brief_like(self.rec, self.x, v))

    def like_marks(self, v):
        self.mark("like_more", "✓ 이런 거 더" if v == "more" else "이런 거 더", v == "more")
        self.mark("like_less", "✓ 그만" if v == "less" else "그만", v == "less")

    def _safe(self, fn):
        try:
            fn()
        except RuntimeError:                  # 그 사이 닫힌 카드
            pass

    def toggle(self):
        """자세히 펼치기·접기 — 이미 받아 둔 글이라 바로 나오고 사용량도 안 듦. 그 아래 '더 찾아보기'만 Claude 가 함"""
        if self.ans is not None:
            self.ans.hide(); self.ans.deleteLater(); self.ans = None
            if "more" in self.btn:
                self.mark("more", "더 알려 줘", False)
            self.resized(); return
        self.ans = QFrame(); self.ans.setObjectName("ans")
        a = QVBoxLayout(self.ans); a.setContentsMargins(10, 8, 10, 8); a.setSpacing(5)
        t = QLabel(_esc(self.x["detail"] or self.x["line"] or "더 적힌 내용이 없어요")); t.setWordWrap(True); t.setTextInteractionFlags(Qt.TextSelectableByMouse)
        a.addWidget(t)
        self.dug = QLabel(); self.dug.setWordWrap(True); self.dug.setTextInteractionFlags(Qt.TextSelectableByMouse); self.dug.hide(); a.addWidget(self.dug)
        self.dig_btn = QPushButton("더 찾아보기 (Claude가 이 소식만 검색)"); self.dig_btn.setObjectName("link"); self.dig_btn.setCursor(Qt.PointingHandCursor)
        self.dig_btn.clicked.connect(self.dig); a.addWidget(self.dig_btn)
        got = (self.rec.get("more") or {}).get(self.x["id"])
        if got:
            self.show_dug(got, True)
        self.layout().addWidget(self.ans)
        if "more" in self.btn:
            self.mark("more", "접기", False)
        self.resized()

    def show_dug(self, text, ok):
        self.dug.setText(("<b style='color:#c23f72'>더 찾아본 것</b><br>" if ok else "") + _esc(text).replace("\n", "<br>")); self.dug.show()
        self.dig_btn.setVisible(not ok); self.dig_btn.setEnabled(True); self.dig_btn.setText("다시 찾아보기")
        self.resized()

    def dig(self):
        self.dig_btn.setEnabled(False); self.dig_btn.setText("찾는 중이에요… (1분쯤 걸려요)")

        def done(text, ok):
            self._safe(lambda: self.ans is not None and self.show_dug(text, ok))
        if self.app.brief_dig(self.rec, self.x, done) is False:
            self.show_dug("Claude Code가 깔려 있어야 더 찾아볼 수 있어요.", False)
        self.resized()


def _sec(text):
    s = QLabel(text); s.setObjectName("sec"); return s


def quiet_line(rec, due, news):
    """'조용한 곳: 캐릭터 AI채팅 · 웹소설은 챙길 것만'"""
    bits = [" · ".join(bd.topic_tag(k) for k in rec.get("quiet") or [])] if rec.get("quiet") else []
    only = [k for k in rec.get("keys") or [] if any(x["topic"] == k for x in due) and not any(x["topic"] == k for x in news)]
    return ("조용한 곳: " + bits[0]) if bits and not only else " / ".join((["조용한 곳: " + bits[0]] if bits else []) + [bd.josa(bd.topic_tag(k), "은", "는") + " 챙길 것만" for k in only])


class BriefCard(QWidget):
    W = 480

    def __init__(self, app, b, rec, back=False):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.app, self.b, self.rec, self.how = app, b, rec, ""
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(QSS); self.setFixedWidth(self.W)
        self.grab_at, self.moved = None, False
        today = datetime.date.today(); due, news = bd.split(rec, today)
        v = QVBoxLayout(self); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(8)
        hd = QHBoxLayout(); hd.setSpacing(10); v.addLayout(hd)
        av = QLabel(); av.setFixedSize(42, 42); av.setAlignment(Qt.AlignCenter)
        av.setStyleSheet("background:#fbe3ee;border:1px solid #f3c6d8;border-radius:21px;")
        try:
            from minibuddies.ui.dialogs.settings.chargrid import thumb
            pm = thumb(app, b.char)
            if not pm.isNull():
                av.setPixmap(pm.scaledToHeight(38, Qt.SmoothTransformation))
        except Exception:
            pass
        hd.addWidget(av)
        ht = QVBoxLayout(); ht.setSpacing(1); hd.addLayout(ht, 1)
        h = QLabel(tone(b.char, "어서 와! 그동안 온 소식이야", "어서 와요~ 그동안 온 소식이에요") if back else tone(b.char, "오늘 소식 찾아 뒀어!", "오늘 소식 찾아 뒀어요!"))
        h.setObjectName("hd"); ht.addWidget(h)
        at = datetime.datetime.fromtimestamp(rec.get("at") or 0)
        n = [f"새 소식 {len(news)}"] * bool(news) + [f"챙길 것 {len(due)}"] * bool(due)
        s = QLabel(f"{bd.day_text(at.date(), today) + ' ' if at.date() != today else ''}{bd.hour_text(at.replace(minute=0))}에 찾아 뒀어요" + "".join(" · " + x for x in n))
        s.setObjectName("sub"); ht.addWidget(s)
        x = QPushButton("✕"); x.setObjectName("x"); x.clicked.connect(lambda: self.finish("done")); hd.addWidget(x, 0, Qt.AlignTop)
        self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); v.addWidget(self.sc)
        self.body = QWidget(); bv = QVBoxLayout(self.body); bv.setContentsMargins(0, 0, 0, 0); bv.setSpacing(6); self.sc.setWidget(self.body)
        if due:
            bv.addWidget(_sec("⏰ 챙길 것"))
            for it in due[:4]:
                bv.addWidget(NewsRow(app, rec, it, True, resized=self.fit_later))
        if news:
            bv.addWidget(_sec("새 소식"))
            for it in news[:2 if len(due) > 1 else 3]:
                bv.addWidget(NewsRow(app, rec, it, False, resized=self.fit_later))
        if rec.get("text"):                               # Claude 가 칸을 안 나눠 줌 → 앞의 두 줄만
            t = QLabel(_esc("\n".join([l for l in rec["text"].split("\n") if l.strip().startswith("-")][:2]) or rec["text"][:300])); t.setWordWrap(True); bv.addWidget(t)
        q = quiet_line(rec, due, news)
        if q:
            ql = QLabel(_esc(q)); ql.setObjectName("sub"); ql.setWordWrap(True); bv.addWidget(ql)
        ml = app.mail_todo() if hasattr(app, "mail_todo") else []
        if ml:
            mb = QPushButton(f"✉️ 메일 챙길 것 {len(ml)}"); mb.setObjectName("pad"); mb.setToolTip("\n".join(str(m.get("one") or m["subj"]) for m in ml[:3])); mb.clicked.connect(lambda: app.open_mail()); bv.addWidget(mb)
        ft = QHBoxLayout(); ft.setSpacing(7); v.addLayout(ft)
        total = len(rec["items"])
        r = QPushButton(f"다 읽기 ({total}개)" if total else "다 읽기"); r.setObjectName("pri"); r.clicked.connect(self.read_all); ft.addWidget(r)
        la = QPushButton("나중에"); la.setObjectName("pad"); la.clicked.connect(lambda: self.finish("later")); ft.addWidget(la)
        ft.addStretch(1)
        self.fit(); self.show()
        self.t = QTimer(self, timeout=self.watch); self.t.start(150)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath(); path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 16, 16)
        p.fillPath(path, th.bg(QColor(255, 247, 251, 252))); p.setPen(QPen(th.line(QColor(232, 106, 155, 110)), 1.4)); p.drawPath(path)

    # ── 크기·자리 ──
    def fit_later(self):
        QTimer.singleShot(0, lambda: self._alive() and self.fit())

    def _alive(self):
        try:
            self.isVisible(); return True
        except RuntimeError:
            return False

    def fit(self):
        """내용 높이에 맞추되 화면을 넘으면 안에서 스크롤"""
        scr = self.b.scr(); w = self.W - 32
        lay = self.body.layout(); room = scr.height() - 24 - 150
        for pad in (0, 12):                               # 스크롤이 생기면 오른쪽을 비워 줄과 겹치지 않게
            lay.setContentsMargins(0, 0, pad, 0); lay.activate()
            need = lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else self.body.sizeHint().height()
            if need <= room:
                break
        self.sc.setFixedHeight(int(max(40, min(need, room))))
        self.layout().activate()
        self.setFixedHeight(self.layout().totalSizeHint().height())
        self.place()

    def place(self):
        if self.moved:
            return
        b, sc = self.b, self.b.scr()
        w, h = self.width(), self.height()
        y = int(b.fy + b.S * 0.1 - h)
        x = int(b.cx - w / 2)
        if y < sc.top() + 4:                              # 머리 위가 좁으면 옆에
            y = max(sc.top() + 4, int(sc.bottom() - h - 8))
            side = b.S * 0.42
            x = int(b.cx + side) if b.cx + side + w <= sc.right() - 4 else int(b.cx - side - w)
        x = max(sc.left() + 4, min(x, sc.right() - w - 4))
        if self.pos() != QPoint(x, y):
            self.move(x, y)

    def watch(self):
        a, b = self.app, self.b
        if a.game_busy() or a.quiet_now == "meet":        # 게임·회의가 시작됨 → 치웠다가 끝나면 다시
            self.finish("ready"); return
        if b not in a.buddies or b.state in ("balloon", "dig"):
            nb = a.brief_pet()
            b.pin = False
            if nb is None:
                self.finish("later"); return
            self.b = nb; nb.pin = True
        self.place()

    # ── 끌어서 옮기기 ──
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.grab_at = e.globalPos() - self.pos()

    def mouseMoveEvent(self, e):
        if self.grab_at is not None and e.buttons() & Qt.LeftButton:
            self.moved = True; self.move(e.globalPos() - self.grab_at)

    def mouseReleaseEvent(self, e):
        self.grab_at = None

    # ── 닫기 ──
    def read_all(self):
        day = self.rec["day"]
        self.finish("done"); self.app.open_briefing(day)

    def finish(self, how):
        if self.how:
            return
        self.how = how; self.t.stop() if hasattr(self, "t") else None
        self.app.brief_closed(how, self.b); self.close()

    def closeEvent(self, e):
        if not self.how:                                  # 다른 길로 닫힘(프로그램 끝 등): 다음에 다시
            self.how = "ready"; self.app.brief_closed("ready", self.b)
        super().closeEvent(e)


class Envelope(QWidget):
    """접어 둔 브리핑: 펫 옆 편지. 누르면 펼침, 우클릭은 치우기"""
    def __init__(self, app, b, n):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.app, self.b, self.n = app, b, n
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setFixedSize(58, 48); self.setCursor(Qt.PointingHandCursor); self.setToolTip("접어 둔 브리핑 — 누르면 펼쳐요")
        self.t = QTimer(self, timeout=self.follow); self.t.start(120); self.follow()

    def follow(self):
        b = self.b
        if b not in self.app.buddies or not b.isVisible() or self.app.brief_card_open():
            self.hide(); return
        sc = b.scr(); x, y = int(b.cx + b.S * 0.24), int(b.fy + b.S * 0.36)      # 어깨 옆 (머리 위 말풍선과 안 겹치게)
        if x + self.width() > sc.right():
            x = int(b.cx - b.S * 0.24 - self.width())
        if self.pos() != QPoint(x, y):
            self.move(x, max(sc.top(), y))
        if not self.isVisible():
            self.show()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(3, 12, 44, 31)
        path = QPainterPath(); path.addRoundedRect(r, 5, 5)
        p.fillPath(path, th.bg(QColor("#fffafc"))); p.setPen(QPen(th.line(QColor("#c23f72")), 2)); p.drawPath(path)
        p.drawPolyline(QPointF(r.left() + 2, r.top() + 3), QPointF(r.center().x(), r.top() + 18), QPointF(r.right() - 2, r.top() + 3))
        if self.n:
            p.setPen(Qt.NoPen); p.setBrush(th.bg(QColor("#e8336d"))); p.drawEllipse(QRectF(35, 2, 21, 21))
            f = QFont(self.font()); f.setPixelSize(th.px(12)); f.setBold(True); p.setFont(f); p.setPen(th.fg(QColor("white")))
            p.drawText(QRectF(35, 2, 21, 20), Qt.AlignCenter, str(min(self.n, 99)))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.app.brief_show(self.b)
        elif e.button() == Qt.RightButton:
            m = QMenu(); m.addAction("펼치기", lambda: self.app.brief_show(self.b)); m.addAction("치우기", self.drop); m.exec_(e.globalPos())

    def drop(self):
        self.app.cfg["brief_card"]["st"] = "done"; self.app.save_cfg(); self.app.brief_envelope()
