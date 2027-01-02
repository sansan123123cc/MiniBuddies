"""꼬마 집 › 편지함: 여러 계정을 한 줄에. 읽기만 (치우기·초안은 2·3단계)"""

import datetime
import threading
import time
import urllib.parse

from PyQt5 import sip
from PyQt5.QtCore import QRect, QRectF, QSize, Qt, QTimer, QUrl
from PyQt5.QtGui import QColor, QDesktopServices, QFont, QPainter, QPen
from PyQt5.QtWidgets import QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget

from minibuddies.controllers.inbox import when_text
from minibuddies.controllers.mail import WEB, due_text, err_text, line
from minibuddies.mail import imap, letter, secret
from minibuddies.ui import theme as th
from minibuddies.ui.flow import FlowLayout

KINDS = (("do", "✋", "챙길 것"), ("money", "📦", "돈 · 주문"), ("read", "📰", "읽을거리"), ("ad", "🗑️", "광고"))
EMPTY = {"do": "다 챙겼어요!", "money": "결제나 주문 메일이 없어요", "read": "읽을거리가 없어요", "ad": "광고가 없어요"}
QSS = """
QPushButton#acct{background:white;border:1px solid #f3c6d8;border-radius:13px;padding:4px 11px;color:#4a3a44;}
QPushButton#pile{background:white;border:1px solid #f3c6d8;border-radius:12px;} QPushButton#pile:hover{background:#fff0f7;} QPushButton#pile:checked{border:2px solid #cf3f76;}
QListWidget#mails{background:transparent;border:none;outline:0;} QFrame#paper{background:white;border:1px solid #f3c6d8;border-radius:13px;}
QLabel#one{background:#fff0f7;border-radius:10px;padding:8px 11px;color:#4a3a44;} QLabel#odd{background:#fff4f0;border:1px solid #f2c7b5;border-radius:10px;padding:8px 11px;color:#a33a1c;}
"""


def size_text(n):
    return f"{n / 1048576:.1f}MB" if n >= 1048576 else f"{max(1, n // 1024)}KB"


class Pile(QPushButton):
    """갈래 하나: 그림 · 이름 · 수"""
    def __init__(self, ic, name):
        super().__init__(); self.setObjectName("pile"); self.setCheckable(True); self.setCursor(Qt.PointingHandCursor); self.setStyleSheet(f"QPushButton#pile{{min-height:{th.px(56)}px;max-height:{th.px(56)}px;padding:0;}}"); self.setMinimumWidth(th.px(84)); g = QVBoxLayout(self); g.setContentsMargins(11, 6, 8, 6); g.setSpacing(0); self.a = QLabel(f"{ic} {name}"); self.a.setStyleSheet("color:#7d6573;font-size:9pt;"); self.n = QLabel("0"); self.n.setStyleSheet("font-size:15pt;font-weight:bold;")
        for x in (self.a, self.n):
            x.setAttribute(Qt.WA_TransparentForMouseEvents); g.addWidget(x)


class Row(QStyledItemDelegate):
    def __init__(self, win):
        super().__init__(win); self.w = win

    def sizeHint(self, o, i):
        return QSize(120, th.px(58))

    def paint(self, p, o, i):
        m = i.data(Qt.UserRole); r = QRectF(o.rect).adjusted(1, 2, -3, -3); on = bool(o.state & QStyle.State_Selected); p.save(); p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(th.line(QColor("#e86a9b" if on else "#f3c6d8")), 1)); p.setBrush(th.bg(QColor("#fdeaf2" if on else "#fff0f7" if o.state & QStyle.State_MouseOver else "#ffffff"))); p.drawRoundedRect(r, 11, 11); x = int(r.x()) + 11; y = int(r.y()) + th.px(8)
        p.setPen(Qt.NoPen)
        for c in self.w.dots(m):
            p.setBrush(QColor(c)); p.drawEllipse(QRectF(x, y + th.px(5), th.px(9), th.px(9))); x += th.px(12)
        f = QFont(o.font); f.setPointSizeF(th.pt(10.5)); f.setBold(True); p.setFont(f); p.setPen(th.fg(QColor("#4a3a44"))); w = int(r.right()) - x - 10; p.drawText(QRect(x + 2, y, w, th.px(20)), Qt.AlignVCenter, p.fontMetrics().elidedText(line(m), Qt.ElideRight, w))
        f.setPointSizeF(th.pt(9)); f.setBold(False); p.setFont(f); t = ("~ " + due_text(m["till"]) if m.get("till") else when_text(m["ts"])); tw = p.fontMetrics().horizontalAdvance(t) + 4; x = int(r.x()) + 11; y += th.px(22)
        p.setPen(th.fg(QColor("#a83b65" if m.get("till") else "#7d6573"))); p.drawText(QRect(int(r.right()) - tw - 9, y, tw, th.px(18)), Qt.AlignVCenter | Qt.AlignRight, t); p.setPen(th.fg(QColor("#7d6573"))); w = int(r.width()) - tw - 32; p.drawText(QRect(x, y, w, th.px(18)), Qt.AlignVCenter, p.fontMetrics().elidedText(m["name"], Qt.ElideRight, w)); p.restore()


class MailWindow(QWidget):
    def __init__(self, app, ids=None):
        super().__init__(); self.app, self.off, self.k, self.ids, self.cur, self.narrow, self.body, self.reading = app, set(), "do", None, None, None, {}, False; self.setStyleSheet(QSS); self.setWindowTitle("편지함"); v = QVBoxLayout(self); v.setContentsMargins(2, 0, 2, 2); v.setSpacing(9)
        self.hello = QWidget(); hv = QVBoxLayout(self.hello); hv.setSpacing(12); hv.setAlignment(Qt.AlignTop); t = QLabel("<b style='font-size:15pt'>네이버와 지메일을 한곳에서 봐요</b><br><br>계정을 몇 개든 붙이면 펫이 15분마다 보고, <b>챙길 것만</b> 골라서 한 줄로 알려 줘요.<br>펫은 읽기만 해요. 보내거나 지우지 않고, 메일 속 링크도 누르지 않아요."); t.setWordWrap(True); hv.addWidget(t)
        r = FlowLayout(8); hv.addLayout(r)
        for k, n in (("naver", "네이버 붙이기"), ("gmail", "지메일 붙이기")):
            b = QPushButton(n); b.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;padding:9px 16px;"); b.clicked.connect(lambda _c=False, k=k: app.mail_add(k)); r.addWidget(b)
        v.addWidget(self.hello)
        self.main = QWidget(); mv = QVBoxLayout(self.main); mv.setContentsMargins(0, 0, 0, 0); mv.setSpacing(9); v.addWidget(self.main, 1); top = QHBoxLayout(); mv.addLayout(top); self.ac = FlowLayout(6); top.addLayout(self.ac, 1); self.at = QLabel(); self.at.setStyleSheet("color:#7d6573;font-size:9pt;"); top.addWidget(self.at, 0, Qt.AlignTop); self.again = QPushButton("↻"); self.again.setToolTip("지금 새 메일 보기"); self.again.clicked.connect(lambda _c=False: app.mail_check()); top.addWidget(self.again, 0, Qt.AlignTop)
        self.bad = QLabel(); self.bad.setObjectName("odd"); self.bad.setWordWrap(True); self.bad.linkActivated.connect(lambda i: app.mail_add((app.mail_acct(i) or {}).get("kind", "naver"), again=i)); mv.addWidget(self.bad)
        self.piles = QWidget(); pg = QGridLayout(self.piles); pg.setContentsMargins(0, 0, 0, 0); pg.setSpacing(7); self.pb = {}; g = QButtonGroup(self)
        for i, (k, ic, n) in enumerate(KINDS):
            b = Pile(ic, n); b.clicked.connect(lambda _c=False, k=k: self.pile(k)); g.addButton(b); pg.addWidget(b, 0, i); self.pb[k] = b
        mv.addWidget(self.piles); self.only_bar = QWidget(); ob = QHBoxLayout(self.only_bar); ob.setContentsMargins(0, 0, 0, 0); self.only_l = QLabel(); ob.addWidget(self.only_l, 1); b = QPushButton("전체 보기"); b.clicked.connect(lambda _c=False: self.only(None)); ob.addWidget(b); mv.addWidget(self.only_bar)
        h = QHBoxLayout(); h.setSpacing(9); mv.addLayout(h, 1); lv = QVBoxLayout(); self.left = QWidget(); self.left.setLayout(lv); lv.setContentsMargins(0, 0, 0, 0); self.lst = QListWidget(); self.lst.setObjectName("mails"); self.lst.setItemDelegate(Row(self)); self.lst.setMouseTracking(True); self.lst.setVerticalScrollMode(QListWidget.ScrollPerPixel); self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.lst.currentItemChanged.connect(lambda i, _o: i and not self._fill and self.open(i.data(Qt.UserRole))); self.lst.itemClicked.connect(lambda i: self.narrow and self.open(i.data(Qt.UserRole))); lv.addWidget(self.lst, 1)
        self.none = QLabel(); self.none.setAlignment(Qt.AlignCenter); self.none.setStyleSheet("color:#7d6573;padding:26px 10px;"); lv.addWidget(self.none); h.addWidget(self.left, 5); self.paper = QFrame(); self.paper.setObjectName("paper"); pv = QVBoxLayout(self.paper); pv.setContentsMargins(0, 0, 0, 0); self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.sc.setFrameShape(QFrame.NoFrame); self.sc.setStyleSheet("QScrollArea{background:transparent;border:none;}"); pv.addWidget(self.sc); h.addWidget(self.paper, 7); self._fill = False
        self.clock = QTimer(self, timeout=self.when); self.clock.start(20000); self.only(ids) if ids else self.mail_refresh()

    def dots(self, m):
        return [a["color"] for a in self.app.mail_accts() if a["id"] in {p[0] for p in m["at"]}]

    # ── 목록 ──
    def only(self, ids):
        self.ids = set(ids) if ids else None; self.cur = None; self.mail_refresh()

    def pile(self, k):
        self.k, self.ids, self.cur, self.reading = k, None, None, False; self.mail_refresh()

    def items(self):
        s = self.app.mails
        return [m for m in s.items(done=True) if m["id"] in self.ids] if self.ids else s.items(self.k, self.off)

    def mail_refresh(self):
        a = self.app; ac = a.mail_accts(); self.hello.setVisible(not ac); self.main.setVisible(bool(ac))
        if not ac:
            return
        while self.ac.count():
            w = self.ac.takeAt(0).widget(); w.hide(); w.setParent(None); w.deleteLater()
        self.off &= {x["id"] for x in ac}
        for x in ac:
            b = QPushButton(f"  {x['name']}"); b.setObjectName("acct"); b.setCheckable(True); b.setChecked(x["id"] not in self.off); b.setStyleSheet("" if x["id"] not in self.off else "QPushButton#acct{background:transparent;border-style:dashed;color:#7d6573;}"); b.setIcon(self.spot(x["color"], x["id"] in a.mails.err or x["id"] in self.off)); b.setToolTip("누르면 이 계정을 잠깐 빼고 봐요"); b.clicked.connect(lambda on, i=x["id"]: (self.off.discard(i) if on else self.off.add(i), QTimer.singleShot(0, self.mail_refresh))); self.ac.addWidget(b)
        b = QPushButton("+ 붙이기"); b.setObjectName("acct"); b.setCheckable(False); b.setStyleSheet("text-decoration:none;color:#a83b65;"); b.clicked.connect(lambda _c=False: a.mail_add()); self.ac.addWidget(b)
        er = [(x, a.mails.err[x["id"]]["k"]) for x in ac if x["id"] in a.mails.err]; self.bad.setVisible(bool(er)); self.bad.setText("<br>".join(f"<b>{x['name']}</b> {err_text(k, x)}" + (f" — <a href='{x['id']}' style='color:#a83b65'>다시 붙이기</a>" if k in ("pw", "off", "key") else "") for x, k in er))
        for k, b in self.pb.items():
            b.n.setText(str(len(a.mails.items(k, self.off)))); b.setChecked(k == self.k and not self.ids)
        self.only_bar.setVisible(bool(self.ids)); L = self.items(); self.only_l.setText(f"<b>고른 메일 {len(L)}통</b>"); self._fill = True; self.lst.clear(); keep = self.cur["id"] if self.cur else None; row = 0
        for i, m in enumerate(L[:150]):
            it = QListWidgetItem(); it.setData(Qt.UserRole, m); it.setToolTip(m["subj"]); self.lst.addItem(it); row = i if m["id"] == keep else row
        self.none.setVisible(not L); self.lst.setVisible(bool(L)); busy = getattr(a, "mail_busy", False); self.none.setText("메일을 보고 있어요…" if busy and not a.mails.m else EMPTY.get(self.k, "")); self.again.setEnabled(not busy); self._fill = False; self.when()
        if L:
            self.lst.setCurrentRow(row) if not self.narrow or self.reading else None
        else:
            self.cur = None; self.reading = False
        if L and (not self.narrow or self.reading):
            self.open(L[row])
        elif not L:
            self.show_paper(None)
        self.shape(True)

    @staticmethod
    def spot(c, bad):
        from PyQt5.QtGui import QIcon, QPixmap
        p = QPixmap(20, 20); p.fill(Qt.transparent); q = QPainter(p); q.setRenderHint(QPainter.Antialiasing); q.setPen(QPen(QColor(c), 3)); q.setBrush(Qt.NoBrush if bad else QColor(c)); q.drawEllipse(3, 3, 14, 14); q.end(); return QIcon(p)

    def when(self):
        a = self.app; t = [a.mails.seen_at.get(x["id"], 0) for x in a.mail_accts()]; n = int((time.time() - min(t)) / 60) if t and min(t) else None; self.at.setText("보는 중…" if getattr(a, "mail_busy", False) else "" if n is None else "방금 봄" if n < 1 else f"{n}분 전에 봄" if n < 60 else f"{n // 60}시간 전에 봄")

    # ── 읽기 ──
    def open(self, m):
        new = self.cur is None or self.cur["id"] != m["id"]; self.cur = m; self.reading = True; self.shape(True)
        if new or self.sc.widget() is None or sip.isdeleted(self.sc.widget()) or getattr(self, "_shown", None) != (m["id"], m.get("k"), m.get("done"), m.get("one")):
            self.show_paper(m)
        if m["id"] not in self.body:
            self.body[m["id"]] = None; a = self.app; ac = [(dict(a.mail_acct(p[0])), p) for p in m["at"] if a.mail_acct(p[0])]; make = a.mail_make

            def run():
                got = ("net",)
                for x, p in ac:
                    try:
                        got = imap.whole(x, secret.get(x["id"]), p[1], p[2], make); break
                    except imap.MailError as e:
                        got = (e.kind,)
                    except Exception:
                        got = ("net",)
                a.uiq.put(lambda: self.got(m, got))
            threading.Thread(target=run, daemon=True).start()

    def got(self, m, got):
        if sip.isdeleted(self):
            return
        self.body[m["id"]] = got
        if self.cur and self.cur["id"] == m["id"]:
            self.show_paper(m)
        if len(got) == 1:                                          # 실패는 다시 눌렀을 때 또 해 보게
            self.body.pop(m["id"], None)

    def show_paper(self, m):
        w = QWidget(); w.setObjectName("in"); w.setStyleSheet("QWidget#in{background:transparent;}"); v = QVBoxLayout(w); v.setContentsMargins(15, 12, 13, 13); v.setSpacing(7); self._shown = (m["id"], m.get("k"), m.get("done"), m.get("one")) if m else None

        def la(t, css="", name="", plain=True, pick=True):
            x = QLabel(); x.setTextFormat(Qt.PlainText if plain else Qt.RichText); x.setText(t); x.setWordWrap(True); x.setObjectName(name); x.setStyleSheet(css) if css else None
            if pick:
                x.setTextInteractionFlags(Qt.TextSelectableByMouse)
            v.addWidget(x); return x
        if m is None:
            la("", pick=False); v.addStretch(1); self.sc.setWidget(w); return
        a = self.app; ac = [x for x in a.mail_accts() if x["id"] in {p[0] for p in m["at"]}]; got = self.body.get(m["id"])
        if self.narrow:
            b = QPushButton("‹ 목록으로"); b.clicked.connect(lambda _c=False: self.to_list()); v.addWidget(b, 0, Qt.AlignLeft)
        la(" · ".join([x["name"] for x in ac] + [when_text(m["ts"])]), "color:#7d6573;font-size:9pt;"); la(m["subj"], "font-size:12.5pt;font-weight:bold;"); la(f"{m['name']}  <{m['adr']}>", "color:#7d6573;font-size:9pt;")
        if m.get("one"):
            la("한 줄로  " + m["one"] + (f"  ({due_text(m['till'])})" if m.get("till") else ""), name="one")
        bt = FlowLayout(6); btn = lambda t, fn, pri=False: (lambda b: (b.clicked.connect(lambda _c=False: QTimer.singleShot(0, fn)), b.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;") if pri else None, bt.addWidget(b)))(QPushButton(t))
        if m["k"] == "do":
            btn("다시 챙길 것으로" if m.get("done") else "챙겼어요", lambda: a.mail_done(m, not m.get("done")), not m.get("done"))
        if m.get("till") and (datetime.date.fromisoformat(m["till"]) - datetime.date.today()).days >= 2:
            on = m["id"] in (getattr(a, "_mail_bell", None) or set()); btn("✓ 전날 알려 줄게요" if on else "전날 알려 줘", lambda: None if on else self.bell(m))
        if ac:
            btn(("네이버" if ac[0]["kind"] == "naver" else "지메일") + "에서 열기", lambda: self.web(m, ac[0]))
        btn("갈래 바꾸기 ▾", lambda: self.move_menu(m)); v.addLayout(bt)
        if got is None:
            la("본문을 가져오고 있어요…", "color:#7d6573;padding:14px 0;", pick=False)
        elif len(got) == 1:
            la({"gone": "메일함에서 지웠거나 옮긴 메일이에요."}.get(got[0], "본문을 못 가져왔어요. 인터넷을 보고 다시 눌러 주세요."), "color:#a33a1c;padding:14px 0;", pick=False)
        else:
            text, links, att = got
            for t in letter.odd(m, text, links):
                la("⚠ " + t, name="odd")
            if att:
                la("📎 " + ", ".join(f"{n} ({size_text(z)})" for n, z in att[:8]) + " — 여기서는 안 열려요", "color:#7d6573;font-size:9pt;")
            la(text[:20000] or "글이 없는 메일이에요. 그림만 있으면 여기서는 안 보여요.", "font-size:10.5pt;padding-top:4px;")
        v.addStretch(1); self.sc.setWidget(w); self.sc.verticalScrollBar().setValue(0)

    def to_list(self):
        self.reading = False; self.cur = None; self.lst.clearSelection(); self.shape(True)

    def bell(self, m):
        d = datetime.date.fromisoformat(m["till"]) - datetime.timedelta(days=1); self.app.add_reminder(f"{line(m)} — 내일까지야", at=f"{d:%Y-%m-%d} 10:00"); self.app._mail_bell = (getattr(self.app, "_mail_bell", None) or set()) | {m["id"]}; self.show_paper(m)

    def web(self, m, x):
        url = WEB[x["kind"]]
        if x["kind"] == "gmail":
            url += "?authuser=" + urllib.parse.quote(x["addr"]) + ("#search/" + urllib.parse.quote("rfc822msgid:" + m["mid"].strip("<>"), safe="") if m.get("mid") else "")
        QDesktopServices.openUrl(QUrl(url))

    def move_menu(self, m):
        q = QMenu(self)
        for k, ic, n in KINDS:
            x = q.addAction(f"{ic} {n}"); x.setCheckable(True); x.setChecked(m["k"] == k); x.triggered.connect(lambda _c=False, k=k: self.app.mail_move(m, k))
        q.addSeparator(); x = q.addAction("같은 곳에서 온 메일도 앞으로 거기로 가요"); x.setEnabled(False); from PyQt5.QtGui import QCursor
        q.popup(QCursor.pos())

    # ── 모양 ──
    def shape(self, force=False):
        n = self.width() < th.px(600)
        if n == self.narrow and not force:
            return
        was, self.narrow = self.narrow, n; self.left.setVisible(not n or not self.reading); self.paper.setVisible(not n or self.reading); self.piles.setVisible(not (n and self.reading))
        for i, (k, _ic, _n) in enumerate(KINDS):
            g = self.piles.layout(); g.removeWidget(self.pb[k]); g.addWidget(self.pb[k], i // 2 if n else 0, i % 2 if n else i)
        if was is not None and was != n:
            if self.cur is not None:
                self.show_paper(self.cur)
            elif not n and self.lst.count():
                QTimer.singleShot(0, self.mail_refresh)

    def resizeEvent(self, e):
        super().resizeEvent(e); self.shape()
