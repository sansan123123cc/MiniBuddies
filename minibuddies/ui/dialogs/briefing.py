"""Daily briefing display."""

import datetime
import os
import re
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QSplitter, QStackedWidget, QStyledItemDelegate,
    QTextBrowser, QVBoxLayout, QWidget,
)
from minibuddies.ui import theme as th

from minibuddies.controllers.assistant import briefdata as bd


def brief_html(text):
    """브리핑 글 → 보기 좋은 HTML (■ 제목, - 항목, 출처 링크)"""
    import html as _h
    url_re = re.compile(r"https?://[^\s)\]]+")

    def link(t):
        t = _h.escape(t)
        t = re.sub(r"\(출처:\s*(https?://[^\s)]+)\)", lambda m: '<a href="%s" style="color:#c45a8a;font-size:11px">[출처]</a>' % m.group(1), t)
        return url_re.sub(lambda m: m.group(0) if 'href="' + m.group(0) in t else '<a href="%s" style="color:#c45a8a">%s</a>' % (m.group(0), m.group(0)), t)
    out, in_ul = [], False
    lines = text.replace("\r", "").split("\n")
    for i, ln in enumerate(lines):
        st = ln.strip()
        if not st:
            if in_ul:
                out.append("</ul>"); in_ul = False
            continue
        if i == 0 and st.startswith("관심사 브리핑"):
            out.append('<h2 style="color:#c23f72;margin:0 0 2px 0">%s</h2>' % _h.escape(st)); continue
        if st.startswith("키워드:"):
            out.append('<div style="color:#9a8592;font-size:12px;margin-bottom:8px">%s</div>' % _h.escape(st)); continue
        if st.startswith("■") or st.startswith("##") or st.startswith("────"):
            if in_ul:
                out.append("</ul>"); in_ul = False
            out.append('<h3 style="color:#4a3a44;border-bottom:1px solid #f3c6d8;padding-bottom:2px;margin:14px 0 4px 0">%s</h3>'
                       % _h.escape(st.lstrip("■#─ ").rstrip("─ ")))
            continue
        if st.startswith("- ") or st.startswith("• "):
            if not in_ul:
                out.append('<ul style="margin:2px 0 2px -18px">'); in_ul = True
            out.append('<li style="margin-bottom:5px">%s</li>' % link(st[2:])); continue
        if in_ul:
            out.append("</ul>"); in_ul = False
        out.append('<p style="margin:3px 0">%s</p>' % link(st))
    if in_ul:
        out.append("</ul>")
    return ('<div style="font-family:\'Malgun Gothic\';font-size:14px;line-height:150%%;color:#4a3a44">%s</div>' % "".join(out))


class _DotDelegate(QStyledItemDelegate):
    """안 읽은 날엔 오른쪽에 빨간 점"""
    def paint(self, p, opt, idx):
        super().paint(p, opt, idx)
        if idx.data(Qt.UserRole + 1):
            p.save(); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen); p.setBrush(QColor("#e8336d"))
            r = opt.rect; p.drawEllipse(QRectF(r.right() - 16, r.center().y() - 3, 7, 7)); p.restore()


class BriefingWindow(QWidget):
    """왼쪽: 날짜(안 읽은 날 빨간 점) · 오른쪽: 챙길 것 → 새 소식 → 조용한 곳. 칸으로 안 나뉜 예전 날은 글 그대로"""
    def __init__(self, app):
        super().__init__(None, Qt.Window)
        from minibuddies.ui.dialogs.briefcard import QSS
        self.app = app
        self.setObjectName("briefwin")
        self.setWindowTitle("관심사 브리핑")
        self.setStyleSheet(QSS + "QWidget#briefwin{background:#FFF7FA;} QWidget#page{background:#ffffff;}"
                           "QListWidget{background:#fff;border:1px solid #f3c6d8;border-radius:10px;padding:5px;font-size:10pt;outline:0;}"
                           "QListWidget::item{padding:8px 10px;border-radius:8px;color:#a0506f;} QListWidget::item:hover{background:#fdf0f5;}"
                           "QListWidget::item:selected{background:#cf3f76;color:white;font-weight:bold;}"
                           "QTextBrowser{background:#fff;border:1px solid #f3c6d8;border-radius:10px;padding:10px;}"
                           "QScrollArea#rows{background:#fff;border:1px solid #f3c6d8;border-radius:10px;}"
                           "QCheckBox{font-size:9.5pt;} QCheckBox::indicator{width:14px;height:14px;border:1px solid #e0a3bd;border-radius:4px;background:white;}"
                           "QCheckBox::indicator:checked{background:#e86a9b;border-color:#e86a9b;} QSplitter::handle{background:transparent;}")
        v = QVBoxLayout(self); v.setContentsMargins(12, 12, 12, 12); v.setSpacing(9)
        sp = QSplitter(Qt.Horizontal)
        self.lst = QListWidget(); self.lst.setMaximumWidth(th.px(190)); self.lst.setMinimumWidth(th.px(140)); self.lst.setItemDelegate(_DotDelegate(self.lst))
        self.rows = QScrollArea(); self.rows.setObjectName("rows"); self.rows.setWidgetResizable(True); self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view = QTextBrowser(); self.view.setOpenExternalLinks(True)
        self.stack = QStackedWidget(); self.stack.addWidget(self.rows); self.stack.addWidget(self.view)
        sp.addWidget(self.lst); sp.addWidget(self.stack); sp.setStretchFactor(0, 0); sp.setStretchFactor(1, 1); sp.setSizes([180, 10000])
        v.addWidget(sp, 1)
        h = QHBoxLayout()
        b1 = QPushButton("지금 다시 받기"); b1.clicked.connect(lambda: self.app.start_briefing(force=True))
        b2 = QPushButton("폴더 열기"); b2.clicked.connect(self.open_dir)
        self.b3 = b3 = QPushButton("닫기"); b3.clicked.connect(self.close)
        self.top = QCheckBox("항상 위"); self.top.toggled.connect(self.set_top)
        h.addWidget(b1); h.addWidget(b2); h.addWidget(self.top); h.addStretch(1); h.addWidget(b3)
        v.addLayout(h)
        self.lst.currentItemChanged.connect(lambda it, _old: it and self.show_day(it.data(Qt.UserRole)))
        g = self.app.cfg.get("brief_geo")
        if g and len(g) == 4:
            self.setGeometry(*g)
        else:
            self.resize(*th.size(900, 640))

    def home_mode(self):
        """꼬마 집 안에서는 창 단추가 필요 없음"""
        self.b3.hide(); self.top.hide()

    def set_top(self, on):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, bool(on)); self.show()

    def reload(self, select=None):
        folder = self.app.brief_dir(); today = datetime.date.today()
        ds = bd.days(folder)
        self.lst.blockSignals(True); self.lst.clear()
        for d in ds:
            rec = bd.load(folder, d) if len(self.lst) < 14 else None
            it = QListWidgetItem(bd.day_text(datetime.date.fromisoformat(d), today))
            it.setData(Qt.UserRole, d); it.setData(Qt.UserRole + 1, bool(rec and not rec.get("seen"))); it.setToolTip(d)
            self.lst.addItem(it)
        self.lst.blockSignals(False)
        if not ds:
            self.view.setHtml("<p style='font-size:12pt'><b>아직 찾아 둔 브리핑이 없어요</b></p><p>좋아하는 것을 환경설정 › AI 대화 › 관심사 브리핑에 적어 두면, 컴퓨터 앞에 앉을 때쯤 소식을 찾아 둬요.<br>아래 [지금 다시 받기]를 누르면 바로 찾아요.</p>"); self.stack.setCurrentWidget(self.view)
        if ds:
            day = (select or ds[0])[:10]
            self.lst.setCurrentRow(ds.index(day) if day in ds else 0)
            self.show_day(self.lst.currentItem().data(Qt.UserRole))

    def show_day(self, day):
        if not day:
            return
        folder = self.app.brief_dir(); rec = bd.load(folder, day)
        d = datetime.date.fromisoformat(day)
        self.setWindowTitle(f"관심사 브리핑 — {d.month}월 {d.day}일")
        if rec is None or rec.get("text") or not (rec["items"] or rec.get("quiet")):        # 예전 날 · 칸으로 안 나뉜 날
            try:
                with open(os.path.join(folder, day + ".txt"), encoding="utf-8-sig") as f:
                    txt = f.read()
            except Exception as e:
                txt = "못 읽었어요: %s" % e
            self.view.setHtml(brief_html(txt)); self.stack.setCurrentWidget(self.view)
        else:
            self.rows.setWidget(self.page(rec)); self.stack.setCurrentWidget(self.rows)
        if rec is not None and not rec.get("seen"):
            rec["seen"] = True
            try:
                bd.save(folder, rec)
            except OSError:
                pass
            it = self.lst.currentItem()
            if it is not None and it.data(Qt.UserRole) == day:
                it.setData(Qt.UserRole + 1, False)

    def page(self, rec):
        from minibuddies.ui.dialogs.briefcard import NewsRow, _sec, quiet_line
        w = QWidget(); w.setObjectName("page"); v = QVBoxLayout(w); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(7)
        today = datetime.date.today()
        due, news = bd.split(rec, today)
        over = [x for x in news if x.get("date")]                            # 날짜가 지난 것은 소식 아래로
        if due:
            v.addWidget(_sec("⏰ 챙길 것"))
            for x in due:
                v.addWidget(NewsRow(self.app, rec, x, True, win=True))
        if news:
            v.addWidget(_sec("새 소식"))
            for x in [x for x in news if x not in over] + over:
                v.addWidget(NewsRow(self.app, rec, x, False, win=True))
        q = quiet_line(rec, due, news)
        if q:
            ql = QLabel(q); ql.setObjectName("sub"); ql.setWordWrap(True); v.addWidget(ql)
        v.addStretch(1)
        return w

    def open_dir(self):
        try:
            os.startfile(self.app.brief_dir())
        except Exception:
            pass

    def closeEvent(self, e):
        g = self.geometry()
        self.app.cfg["brief_geo"] = [g.x(), g.y(), g.width(), g.height()]
        self.app.save_cfg()
        super().closeEvent(e)
