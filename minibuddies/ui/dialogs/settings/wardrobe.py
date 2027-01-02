"""환경설정 › 의상: 옷장 (기획안 14탄). 친구 → 무대에서 입혀 보기 → 입히기. 횟수·상황별 옷은 [확인]/[적용] 때 저장
친구는 모두 나옴: 갈아입을 옷이 있는 친구 먼저, 한 벌뿐인 친구는 아래. 좁으면 옷 그림 칸이 무대 아래로 내려감(shape)"""

import copy
import os

from PyQt5.QtCore import QRect, QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPixmap
from PyQt5.QtWidgets import QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget

from minibuddies.catalog import F
from minibuddies.controllers.wardrobe import FREQ, SITU
from minibuddies.ui import theme as th
from minibuddies.ui.dialogs.settings.cards import small
from minibuddies.ui.dialogs.settings.chargrid import outfit_thumb, thumb
from minibuddies.ui.flow import FlowLayout

POSE = (("서기", lambda m: [F["walk"][0]]), ("걷기", lambda m: [f for f in range(300, 308) if f in m] or [f for f in F["walk"] if f in m]), ("인사", lambda m: [F["wave"]]), ("기뻐하기", lambda m: [F["happy"]]), ("책 읽기", lambda m: [F["read"]]))
PICK = "QToolButton{background:#fff8fb;border:2px solid #f3c6d8;border-radius:12px;padding:5px;color:#4a3a44;} QToolButton:hover{border-color:#e86a9b;} QToolButton:checked{border-color:#cf3f76;background:#fdeaf2;font-weight:bold;}"


LIST = ("QListWidget{border:1px solid #f3c6d8;border-radius:12px;background:#fffafc;outline:none;padding:4px;} QListWidget::item{padding:4px;border-radius:9px;color:#4a3a44;}"
        "QListWidget::item:hover{background:#fff0f7;} QListWidget::item:selected{background:#fbe3ee;color:#a83b65;}")


def face(pm, n=44):
    """그림을 같은 크기 네모 가운데에 (줄마다 글자가 나란하게), 골라도 파랗게 안 물들게"""
    q = QPixmap(n, n); q.fill(Qt.transparent)
    if not pm.isNull():
        s = pm.scaled(n, n, Qt.KeepAspectRatio, Qt.SmoothTransformation); p = QPainter(q); p.drawPixmap((n - s.width()) // 2, n - s.height(), s); p.end()
    ic = QIcon(q); ic.addPixmap(q, QIcon.Selected)
    return ic


class Stage(QWidget):
    """고른 옷의 그림만 그때 읽어서 보여 줌"""

    def __init__(self):
        super().__init__(); self.setMinimumSize(th.px(190), 300); self.pix, self.i, self.key = [], 0, None
        self.t = QTimer(self, timeout=self.step); self.t.setInterval(110)

    def show_frames(self, d, frames):
        if self.key == (d, tuple(frames)):
            return
        self.key = (d, tuple(frames)); self.pix = [p for p in (QPixmap(os.path.join(d, f"{f}.png")) for f in frames) if not p.isNull()]; self.i = 0
        self.t.start() if len(self.pix) > 1 else self.t.stop()
        self.update()

    def step(self):
        self.i += 1; self.update()

    def hideEvent(self, e):
        self.t.stop(); self.pix, self.key = [], None; super().hideEvent(e)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        g = QLinearGradient(0, 0, 0, self.height()); g.setColorAt(0, th.bg(QColor("#fde3ef"))); g.setColorAt(1, th.bg(QColor("#fff8fb"))); p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(self.rect(), 14, 14)
        p.setBrush(QColor(200, 110, 155, 70)); p.drawEllipse(QRect(self.width() // 2 - 75, self.height() - 34, 150, 20))
        if self.pix:
            q = self.pix[self.i % len(self.pix)]; s = min(self.width(), self.height()) - 16; r = q.scaled(s, s, Qt.KeepAspectRatio, Qt.SmoothTransformation); p.drawPixmap((self.width() - r.width()) // 2, self.height() - r.height() - 14, r)


class Wardrobe(QWidget):
    def __init__(self, app, dlg):
        super().__init__(); self.app = app; c = app.cfg
        self.freq = {x: app.outfit_freq(x) for x in app.outfits}; self.star = copy.deepcopy(c.get("outfit_star") or {}); self.only = list(c.get("outfit_staronly") or [])
        self.rules = copy.deepcopy(c.get("outfit_rules") or {}); self.order = app.outfit_order(); self.c = None; self.o = None
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8); top = self.top = QGridLayout(); top.setSpacing(10); top.setColumnStretch(1, 1); v.addLayout(top, 1); self.narrow = None
        lw = QWidget(); lw.setFixedWidth(th.px(176)); ll = QVBoxLayout(lw); ll.setContentsMargins(0, 0, 0, 0); ll.setSpacing(6); self.find = QLineEdit(); self.find.setPlaceholderText("친구 찾기 (ㄹㅈ)"); self.find.setClearButtonEnabled(True); self.find.setProperty("nosearch", True); self.find.textChanged.connect(self.sift); ll.addWidget(self.find); top.addWidget(lw, 0, 0, 2, 1)
        self.lst = QListWidget(); self.lst.setIconSize(QSize(38, 38)); self.lst.setVerticalScrollMode(QListWidget.ScrollPerPixel); self.lst.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.lst.setStyleSheet(LIST); self.lst.setProperty("nosearch", True); ll.addWidget(self.lst, 1)
        mid = QVBoxLayout(); top.addLayout(mid, 0, 1); r = QHBoxLayout(); self.nm = QLabel(); self.nm.setProperty("nosearch", True); r.addWidget(self.nm, 1); self.st = QPushButton("☆"); self.st.setAutoDefault(False); self.st.setProperty("nosearch", True); self.st.setFixedWidth(th.px(40)); self.st.setToolTip("좋아하는 옷으로 표시"); self.st.clicked.connect(self.toggle_star); r.addWidget(self.st); mid.addLayout(r)
        self.stage = Stage(); mid.addWidget(self.stage, 1); self.poses = FlowLayout(5); mid.addLayout(self.poses); self.pg = QButtonGroup(self)
        for i, (n, _f) in enumerate(POSE):
            b = QPushButton(n); b.setCheckable(True); b.setAutoDefault(False); b.setProperty("nosearch", True); b.setChecked(i == 1); b.setStyleSheet("QPushButton:checked{background:#cf3f76;color:white;border-color:#cf3f76;}"); self.pg.addButton(b, i); self.poses.addWidget(b)
        self.pg.buttonClicked.connect(lambda *_: self.draw())
        self.wear = QPushButton("이 옷 입히기"); self.wear.setAutoDefault(False); self.wear.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;padding:8px;"); self.wear.clicked.connect(self.put_on); mid.addWidget(self.wear)
        self.side = QWidget(); rt = QVBoxLayout(self.side); rt.setContentsMargins(0, 0, 0, 0); sa = self.sa = QScrollArea(); sa.setWidgetResizable(True); sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); sa.setStyleSheet("QScrollArea{border:1px solid #f3c6d8;border-radius:12px;}"); self.box = QWidget(); self.grid = FlowLayout(7); self.grid.setContentsMargins(7, 7, 7, 7); self.box.setLayout(self.grid); sa.setWidget(self.box); rt.addWidget(sa, 1)
        r = QHBoxLayout(); r.addWidget(QLabel("알아서 갈아입기")); self.fq = QComboBox()
        for k, n, _s in FREQ:
            self.fq.addItem(n, k)
        self.fq.setProperty("find", "가끔 알아서 옷 갈아입기 이 모습 고정 횟수"); self.fq.currentIndexChanged.connect(lambda *_: self.c and self.freq.__setitem__(self.c, self.fq.currentData())); r.addWidget(self.fq, 1); rt.addLayout(r)
        self.so = QCheckBox("★ 표시한 옷만"); self.so.toggled.connect(self.toggle_only); rt.addWidget(self.so)
        # 상황별 옷
        self.rule_on = QCheckBox("상황에 맞춰 갈아입기"); self.rule_on.setChecked(bool(c.get("outfit_rule_on"))); self.rule_on.setProperty("find", "비 오는 날 밤 집중 주말 옷 상황별"); v.addWidget(self.rule_on)
        self.rbox = QWidget(); rl = QVBoxLayout(self.rbox); rl.setContentsMargins(0, 0, 0, 0); rl.setSpacing(6); v.addWidget(self.rbox); self.rrow = QHBoxLayout(); self.rrow.setSpacing(8); rl.addLayout(self.rrow)
        r = QHBoxLayout(); r.addWidget(small("둘이 겹치면 왼쪽 것이 먼저예요. 상황이 끝나면 입던 옷으로 돌아와요."), 1); cp = QPushButton("다른 친구도 비슷하게"); cp.setAutoDefault(False); cp.setToolTip("같은 이름의 옷이 있으면 같은 상황에 입혀요"); cp.clicked.connect(self.copy_rules); r.addWidget(cp); rl.addLayout(r)
        self.rule_on.toggled.connect(self.rbox.setVisible); self.rbox.setVisible(self.rule_on.isChecked())
        team = app.friends_list(); here = {b.char for b in app.buddies}; who = [x for x in app.chars if app.chars[x]]; who.sort(key=lambda x: (x not in here, x not in team, app.chars[x]["label"])); many = [x for x in who if len(self.ofs(x)) > 1]; one = [x for x in who if len(self.ofs(x)) < 2]; self.todo = []
        for ttl, xs in ((f"옷 여러 벌 · {len(many)}명", many), (f"옷 한 벌 · {len(one)}명", one)):
            if xs:
                it = QListWidgetItem(ttl); it.setFlags(Qt.NoItemFlags); it.setForeground(th.fg(QColor("#a83b65"))); f = it.font(); f.setPointSizeF(th.pt(9)); f.setBold(True); it.setFont(f); self.lst.addItem(it)
            for x in xs:
                it = QListWidgetItem(app.chars[x]["label"] + (f" · {len(self.ofs(x))}벌" if xs is many else "")); it.setData(Qt.UserRole, x); it.setSizeHint(QSize(0, max(46, th.px(44)))); self.lst.addItem(it); self.todo.append(it)
        self.ic = QTimer(self, timeout=self.icons); self.ic.start(0)                      # 그림은 창이 뜬 뒤에 몇 개씩
        self.lst.currentItemChanged.connect(lambda it, *_: it and it.data(Qt.UserRole) and self.load(it.data(Qt.UserRole)))
        self.shape(True)
        if who:
            self.pick((many or one)[0])
        v.addWidget(small("새 옷은 창작마당에서 찾을 수 있어요."))

    def ofs(self, c):
        """그 친구의 옷들. 의상 폴더가 없으면 지금 모습 하나 (열쇠 '')"""
        return self.app.outfits.get(c) or {"": self.app.chars[c]}

    def pic(self, c, o):
        return outfit_thumb(self.app, c, o) if o else thumb(self.app, c)

    def icons(self):
        for it in self.todo[:6]:
            c = it.data(Qt.UserRole); it.setIcon(face(self.pic(c, self.app.outfit.get(c) if c in self.app.outfits else "")))
        del self.todo[:6]
        if not self.todo:
            self.ic.stop()

    def sift(self, t):
        """친구 찾기: 글자나 초성"""
        from minibuddies.controllers.palette import cho
        t = t.strip().lower().replace(" ", ""); ini = bool(t) and all("ㄱ" <= ch <= "ㅎ" for ch in t)
        for i in range(self.lst.count()):
            it = self.lst.item(i); c = it.data(Qt.UserRole); n = self.app.chars[c]["label"].lower().replace(" ", "") if c else ""
            it.setHidden(bool(t) and not (c and (t in cho(n) if ini else t in n)))

    def minimumSizeHint(self):                                                          # 좁아질 수 있는 데까지 (지금 모양의 너비로 못 박히지 않게)
        return QSize(th.px(176 + 10 + 200), super().minimumSizeHint().height() + (th.px(40) if self.narrow else 0))

    def sizeHint(self):                                                                 # 길어지지 않게: 꼭 필요한 높이만
        return QSize(th.px(880), self.minimumSizeHint().height())

    def hasHeightForWidth(self):
        return False

    def resizeEvent(self, e):
        super().resizeEvent(e); self.shape()

    def shape(self, first=False):
        """좁으면 옷 그림 칸을 무대 아래로"""
        n = not first and self.width() < th.px(176 + 20 + 330 + 268)
        if n == self.narrow:
            return
        self.narrow = n; self.top.removeWidget(self.side); self.side.setMinimumWidth(0 if n else th.px(268)); self.side.setMaximumWidth(16777215 if n else th.px(268)); self.sa.setMinimumHeight(th.px(150) if n else 0)
        self.top.addWidget(self.side, 1, 1) if n else self.top.addWidget(self.side, 0, 2, 2, 1); self.top.setRowStretch(0, 3); self.top.setRowStretch(1, 1 if n else 0)

    def pick(self, c):
        for i in range(self.lst.count()):
            if self.lst.item(i).data(Qt.UserRole) == c:
                self.lst.setCurrentRow(i); self.lst.scrollToItem(self.lst.item(i))

    def load(self, c):
        self.c, self.o = c, self.app.outfit.get(c)
        self.fq.blockSignals(True); self.fq.setCurrentIndex(self.fq.findData(self.freq.get(c, "some"))); self.fq.blockSignals(False)
        self.so.blockSignals(True); self.so.setChecked(c in self.only); self.so.blockSignals(False)
        if c not in self.app.outfits:
            self.o = ""
        while self.grid.count():
            w = self.grid.takeAt(0).widget(); w.hide(); w.setParent(None); w.deleteLater()
        self.bt = {}; g = QButtonGroup(self.box); self._g = g
        for o in self.ofs(c):
            b = QToolButton(); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setCheckable(True); b.setProperty("nosearch", True); b.setIcon(QIcon(self.pic(c, o))); b.setIconSize(QSize(th.px(88), th.px(84))); b.setStyleSheet(PICK); b.setCursor(Qt.PointingHandCursor); b.setFixedWidth(th.px(116))
            b.clicked.connect(lambda _c=False, o=o: self.try_on(o)); g.addButton(b); self.grid.addWidget(b); self.bt[o] = b
        many = len(self.bt) > 1; self.fq.setEnabled(many); self.so.setEnabled(many); self.st.setVisible(many); self.fill_rules(); self.draw()

    def try_on(self, o):
        self.o = o; self.draw()

    def draw(self):
        a, c, o = self.app, self.c, self.o
        if not c:
            return
        rec = self.ofs(c)[o]; m = rec.get("meta") or {}; only = len(self.ofs(c)) < 2; on = only or a.outfit.get(c) == o; name = lambda x: a.outfit_label(c, x) if x else a.chars[c]["label"]; star = o in self.star.get(c, [])
        self.nm.setText(f"<b style='font-size:12pt'>{name(o)}</b>  <span style='color:{'#2a7f4b' if on else '#9a6a00'}'>{'이 옷 한 벌이에요' if only else '입고 있어요' if on else '입혀 보는 중'}</span>")
        self.st.setText("★" if star else "☆"); self.wear.setEnabled(not on); self.wear.setText("갈아입을 옷이 없어요" if only else "입고 있어요" if on else "이 옷 입히기")
        for i, (_n, f) in enumerate(POSE):
            fr = [x for x in f(m) if x in m]; self.pg.button(i).setVisible(bool(fr))
        k = self.pg.checkedId(); fr = [x for x in POSE[k][1](m) if x in m] or [0]; self.stage.show_frames(rec["dir"], fr)
        for x, b in self.bt.items():
            b.setChecked(x == o); b.setText(name(x) + (" · 지금" if x and a.outfit.get(c) == x else "") + (" ★" if x in self.star.get(c, []) else ""))

    def toggle_star(self):
        s = self.star.setdefault(self.c, []); s.remove(self.o) if self.o in s else s.append(self.o); self.draw()

    def toggle_only(self, on):
        self.only = [x for x in self.only if x != self.c] + ([self.c] if on else [])

    def put_on(self):
        a, c, o = self.app, self.c, self.o; old = a.outfit.get(c)
        if (c, o) == ("dorothy", "doro") and not a.cfg.get("doro_ok"):                # 전혀 다른 모습: 한 번만 확인
            from PyQt5.QtWidgets import QMessageBox
            if QMessageBox.question(self, "도로롱", "도로롱은 원래 모습과 많이 달라요. 입힐까요?", QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
                return
            a.cfg["doro_ok"] = True
        a.set_outfit(c, o)
        a.undo_toast(f"{a.chars[c]['label']} 옷을 갈아입혔어요", lambda: (a.set_outfit(c, old, say=False), self._safe_draw()))
        self.draw(); QTimer.singleShot(3500, self._safe_draw)                           # 변신 연출이 끝난 뒤 한 번 더
        self.lst.currentItem().setIcon(face(outfit_thumb(a, c, o)))

    def _safe_draw(self):
        try:
            self.draw()
        except RuntimeError:                                                            # 그 사이 창을 닫았음
            pass

    # ── 상황별 ──
    def fill_rules(self):
        while self.rrow.count():
            w = self.rrow.takeAt(0).widget(); w.hide(); w.setParent(None); w.deleteLater()
        a, c = self.app, self.c; names = {k: (i, n) for k, i, n in SITU}
        for n, k in enumerate(self.order):
            w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(3); r = QHBoxLayout(); lab = QLabel(f"{names[k][0]} {names[k][1]}"); lab.setProperty("nosearch", True); r.addWidget(lab, 1)
            if n:
                b = QPushButton("←"); b.setAutoDefault(False); b.setProperty("nosearch", True); b.setFixedWidth(26); b.setStyleSheet("padding:1px 0;"); b.setToolTip("더 먼저"); b.clicked.connect(lambda _c=False, n=n: self.up(n)); r.addWidget(b)
            v.addLayout(r); cb = QComboBox(); cb.setProperty("nosearch", True); cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(5); cb.setEnabled(len(self.ofs(c)) > 1); cb.setIconSize(QSize(34, 34)); cb.addItem("안 정함", "")
            for o in a.outfits.get(c) or {}:
                cb.addItem(QIcon(outfit_thumb(a, c, o)), a.outfit_label(c, o), o)
            cb.setCurrentIndex(max(0, cb.findData((self.rules.get(c) or {}).get(k, "")))); cb.currentIndexChanged.connect(lambda _i, k=k, cb=cb: self.rule(k, cb.currentData())); v.addWidget(cb); self.rrow.addWidget(w, 1)

    def rule(self, k, o):
        r = self.rules.setdefault(self.c, {})
        r.update({k: o}) if o else r.pop(k, None)

    def up(self, n):
        self.order[n - 1], self.order[n] = self.order[n], self.order[n - 1]; self.fill_rules()

    def copy_rules(self):
        """같은 이름의 옷이 있는 친구에게 같은 규칙을"""
        a = self.app; mine = self.rules.get(self.c) or {}; n = 0
        for x, ofs in a.outfits.items():
            if x != self.c and len(ofs) > 1:
                by = {a.outfit_label(x, o): o for o in ofs}; got = {k: o if o in ofs else by.get(a.outfit_label(self.c, o)) for k, o in mine.items()}; got = {k: o for k, o in got.items() if o}
                if got:
                    self.rules[x] = {**(self.rules.get(x) or {}), **got}; n += 1
        self.sender().setText(f"{n}명에게 옮겼어요" if n else "같은 옷이 있는 친구가 없어요")

    def apply(self):
        c = self.app.cfg
        for x, k in self.freq.items():
            if k != self.app.outfit_freq(x):
                self.app.outfit_freq_set(x, k)
        c.update(outfit_star={k: v for k, v in self.star.items() if v}, outfit_staronly=self.only, outfit_rules={k: v for k, v in self.rules.items() if v}, outfit_order=self.order, outfit_rule_on=self.rule_on.isChecked())
