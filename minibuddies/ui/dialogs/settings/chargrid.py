"""캐릭터 고르기 — 그림 카드 격자 · 작품 목록 · 보기 칩 · 고른 친구 줄 · 친구 자세히 · 모니터 배치(끌어 놓기)"""

import os

from PyQt5.QtCore import QSize, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFontMetrics, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

CARD_W, THUMB = 118, 78
_thumbs = {}


def screen_list():
    """[(이름, 보이는 글자)] — 이름은 CHAR_SCREEN 에 저장하는 값"""
    out = []
    for i, sc in enumerate(QApplication.screens()):
        g = sc.geometry()
        out.append((sc.name(), f"모니터 {i + 1}" + (" (주)" if sc is QApplication.primaryScreen() else "")
                    + f"  {g.width()}x{g.height()}"))
    return out


def short_mon(name):
    for i, (n, _lab) in enumerate(screen_list()):
        if n == name:
            return f"모니터{i + 1}"
    return ""


def thumb(app, char):
    """대기 첫 장을 잘라서 작은 그림 (그림 칸의 빈 곳은 meta 의 테두리 값으로 잘라 냄)"""
    if char in _thumbs:
        return _thumbs[char]
    pm = QPixmap()
    data = app.chars.get(char) or {}
    d = data.get("dir") or ""
    meta = data.get("meta") or {}
    for n in (400, 0):
        p = os.path.join(d, f"{n}.png")
        if os.path.exists(p):
            src = QPixmap(p)
            if src.isNull():
                continue
            b = meta.get(n) or {}
            if all(k in b for k in ("top", "bottom", "left", "right")):
                W, H = src.width(), src.height()
                x0, x1 = int(b["left"] * W), int(b["right"] * W)
                y0, y1 = int(b["top"] * H), int(b["bottom"] * H)
                if x1 > x0 and y1 > y0:
                    src = src.copy(x0, y0, x1 - x0, y1 - y0)
            pm = src.scaled(THUMB * 2, THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            break
    _thumbs[char] = pm
    return pm


class CharCard(QFrame):
    """체크박스 대신 쓰는 카드 (isChecked·setChecked·toggled·setText 는 체크박스와 같게)"""
    toggled = pyqtSignal(bool)
    detail = pyqtSignal(str)

    def __init__(self, app, char, label, outfits=0):
        super().__init__()
        self.app, self.char, self._on = app, char, False
        self.setObjectName("card")
        self.setFixedWidth(CARD_W)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        v = QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 4); v.setSpacing(2)
        top = QHBoxLayout(); top.setSpacing(3)
        self.ck = QLabel(); self.ck.setFixedSize(18, 18); self.ck.setAlignment(Qt.AlignCenter); self.ck.setObjectName("ck")
        top.addWidget(self.ck); top.addStretch(1)
        self.mon = QLabel(); self.mon.setObjectName("mon"); self.mon.hide(); top.addWidget(self.mon)
        self.many = QLabel(f"모습 {outfits}"); self.many.setObjectName("many"); self.many.setVisible(outfits > 1); top.addWidget(self.many)
        v.addLayout(top)
        self.pic = QLabel(); self.pic.setFixedHeight(THUMB); self.pic.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        self.pic.setPixmap(thumb(app, char))
        v.addWidget(self.pic)
        self.name = QLabel(); self.name.setObjectName("nm"); self.name.setWordWrap(True); self.name.setAlignment(Qt.AlignCenter)
        self.name.setFixedHeight(QFontMetrics(self.name.font()).height() * 2 + 4)
        v.addWidget(self.name)
        self.more = QPushButton("자세히"); self.more.setObjectName("more"); self.more.setCursor(Qt.PointingHandCursor)
        self.more.clicked.connect(lambda: self.detail.emit(self.char))
        v.addWidget(self.more, alignment=Qt.AlignHCenter)
        self._key = ""
        self.setText(label)
        self.paint()

    # 체크박스 흉내
    def isChecked(self):
        return self._on

    def setChecked(self, on):
        on = bool(on)
        if on == self._on:
            return
        self._on = on
        self.paint()
        self.toggled.emit(on)

    def setText(self, label):
        import re
        self.label = re.sub(r"\s*\(\d+가지 모습\)$", "", label)
        self.name.setText(self.label)
        self.setToolTip(self.label)

    def text(self):
        return self.label

    def set_mon(self, name):
        t = short_mon(name) if name else ""
        self.mon.setText(t); self.mon.setVisible(bool(t))

    def paint(self):
        self.setProperty("on", self._on)
        self.ck.setText("✓" if self._on else "")
        self.style().unpolish(self); self.style().polish(self)
        for w in (self.ck,):
            w.style().unpolish(w); w.style().polish(w)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.setChecked(not self._on)
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.setChecked(not self._on)
        else:
            super().keyPressEvent(e)


CARD_QSS = """
QFrame#card{background:white;border:1.5px solid #f3d3e1;border-radius:12px;}
QFrame#card:hover{border-color:#e86a9b;}
QFrame#card[on="true"]{background:#fff3f8;border:2px solid #e86a9b;}
QLabel#ck{border:1px solid #e3a3bf;border-radius:5px;background:white;color:white;font-weight:bold;}
QFrame#card[on="true"] QLabel#ck{background:#e86a9b;border-color:#e86a9b;}
QLabel#many{font-size:8pt;color:#b0476f;border:1px solid #f0c3d6;border-radius:6px;padding:0 4px;background:white;}
QLabel#mon{font-size:8pt;color:white;background:#5b7fd6;border-radius:6px;padding:0 4px;}
QLabel#nm{font-size:9pt;color:#4a3a44;}
QPushButton#more{background:transparent;border:none;color:#b0476f;text-decoration:underline;font-size:8.5pt;padding:0;min-height:0;}
QLabel#ghead{color:#c8467e;font-weight:bold;font-size:10.5pt;}
QPushButton#chip{border:1px solid #f0c3d6;background:white;color:#9a4d6e;border-radius:12px;padding:3px 11px;min-height:0;}
QPushButton#chip:checked{background:#e86a9b;color:white;border-color:#e86a9b;}
QPushButton#tray{background:#fbe3ee;color:#8a3a5e;border:none;border-radius:11px;padding:2px 9px;min-height:0;font-size:9pt;}
QPushButton#tray:hover{background:#f7cfe0;}
QFrame#trayBox{background:white;border:1px solid #f3c6d8;border-radius:12px;}
QListWidget#frList{background:white;border:1px solid #f0c8dc;border-radius:10px;outline:0;padding:4px;}
QListWidget#frList::item{border-radius:8px;}
QListWidget#frList::item:selected{background:#ffd6ea;}
QListWidget#frList::item:hover{background:#fff0f7;}
QLabel#frName{color:#4a3a44;}
QLabel#frCnt{font-size:8pt;color:#a08494;background:#f7eef3;border-radius:9px;padding:0 6px;}
QLabel#frCnt[has="true"]{color:white;background:#e86a9b;font-weight:bold;}
"""


class Flow(QWidget):
    """카드를 창 폭에 맞춰 줄 바꿈 (칸 수 자동)"""

    def __init__(self):
        super().__init__()
        self.g = QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(8)
        self.cards = []
        self.cols = 0

    def set_cards(self, cards):
        self.cards = cards
        self.relayout(force=True)

    avail = None                                   # 보이는 폭을 알려 주는 함수 (스크롤 창)

    def relayout(self, force=False):
        w = self.avail() if self.avail else 0
        if w <= 0:
            w = max(1, self.width() or (self.parentWidget().width() if self.parentWidget() else 600))
        cols = max(1, (w + 8) // (CARD_W + 8))
        if cols == self.cols and not force:
            return
        self.cols = cols
        while self.g.count():
            self.g.takeAt(0)
        vis = [c for c in self.cards if not c.isHidden()]
        for i, c in enumerate(vis):
            self.g.addWidget(c, i // cols, i % cols, Qt.AlignLeft | Qt.AlignTop)
        for k in range(cols):
            self.g.setColumnStretch(k, 0)
        self.g.setColumnStretch(cols, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()


class FrItem(QWidget):
    """작품 목록 한 줄: 이름(한 줄, 넘치면 …) + 고른 수 배지"""

    def __init__(self, name):
        super().__init__()
        h = QHBoxLayout(self); h.setContentsMargins(8, 0, 6, 0); h.setSpacing(6)
        self.name = name
        self.lab = QLabel(); self.lab.setObjectName("frName")
        self.cnt = QLabel(); self.cnt.setObjectName("frCnt"); self.cnt.setAlignment(Qt.AlignCenter)
        h.addWidget(self.lab, 1); h.addWidget(self.cnt)
        self.setFixedHeight(32)
        self.setToolTip(name)

    def set_count(self, on, total):
        self.cnt.setText(f"{on} / {total}" if on else str(total))
        self.cnt.setProperty("has", bool(on))
        self.cnt.style().unpolish(self.cnt); self.cnt.style().polish(self.cnt)
        self.setToolTip(f"{self.name} — {total}명 중 {on}명 고름")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        fm = QFontMetrics(self.lab.font())
        self.lab.setText(fm.elidedText(self.name, Qt.ElideRight, max(20, self.lab.width())))


class CharDetail(QDialog):
    """친구 하나: 부르기 · 모니터 · 크기 · 모습 — 저장해야 반영 (취소하면 버림)"""

    def __init__(self, dlg, char):
        super().__init__(dlg)
        self.dlg, self.char = dlg, char
        app = dlg.app
        self.setWindowTitle(app.chars[char]["label"])
        self.setStyleSheet(dlg.styleSheet())
        v = QVBoxLayout(self)
        head = QHBoxLayout()
        pic = QLabel(); pic.setPixmap(thumb(app, char).scaledToHeight(90, Qt.SmoothTransformation)); head.addWidget(pic)
        nm = QLabel(f"<b style='font-size:13pt;color:#c8467e'>{app.chars[char]['label']}</b><br>"
                    f"<span style='color:#a08494'>{dlg.char_where.get(char, '')}</span>")
        head.addWidget(nm, 1); v.addLayout(head)
        grid = QGridLayout(); r = 0
        self.on = QCheckBox("부르기 (화면에 나와요)"); self.on.setChecked(dlg.picks[char].isChecked())
        grid.addWidget(self.on, r, 0, 1, 2); r += 1
        self.mon = None
        if len(QApplication.screens()) > 1:
            self.mon = QComboBox(); self.mon.addItem("기본 (화면 › 띄울 모니터)", "")
            for n, lab in screen_list():
                self.mon.addItem(lab, n)
            self.mon.setCurrentIndex(max(0, self.mon.findData(dlg.char_mon.get(char, ""))))
            grid.addWidget(QLabel("모니터"), r, 0); grid.addWidget(self.mon, r, 1); r += 1
        self.size = QSpinBox(); self.size.setRange(50, 300); self.size.setSingleStep(5); self.size.setSuffix(" %")
        self.size.setValue(int(dlg.cs_vals.get(char, 100)))
        self.size.setToolTip("이 친구만 (전체 크기에 곱해져요)")
        grid.addWidget(QLabel("크기"), r, 0); grid.addWidget(self.size, r, 1); r += 1
        self.outfit = None
        ofs = app.outfits.get(char) or {}
        if len(ofs) > 1:
            from minibuddies.catalog import OUTFIT_NAME
            self.outfit = QComboBox()
            for k, d in ofs.items():
                self.outfit.addItem(d.get("label") if d.get("label") and d.get("label") != app.chars[char]["label"]
                                    else OUTFIT_NAME.get(k, k), k)
            cur = dlg.outfit_box.get(char)
            cur = cur.currentData() if cur is not None else app.outfit.get(char)
            self.outfit.setCurrentIndex(max(0, self.outfit.findData(cur)))
            grid.addWidget(QLabel("모습"), r, 0); grid.addWidget(self.outfit, r, 1); r += 1
        v.addLayout(grid)
        bt = QHBoxLayout(); bt.addStretch(1)
        ok, no = QPushButton("저장"), QPushButton("취소")
        ok.setDefault(True); ok.clicked.connect(self.save); no.clicked.connect(self.reject)
        bt.addWidget(ok); bt.addWidget(no); v.addLayout(bt)
        self.setMinimumWidth(380)

    def save(self):
        d, c = self.dlg, self.char
        if not self.on.isChecked() and d.picks[c].isChecked() and sum(x.isChecked() for x in d.picks.values()) <= 1:
            self.on.setChecked(True)
            self.on.setText("부르기 — 한 명 이상은 골라 두어야 해요")
            return
        d.picks[c].setChecked(self.on.isChecked())
        if self.mon is not None:
            d.set_char_mon([c], self.mon.currentData() or "")
        if self.size.value() == 100:
            d.cs_vals.pop(c, None)
        else:
            d.cs_vals[c] = int(self.size.value())
        if self.outfit is not None:
            d.outfit_box[c] = _Val(self.outfit.currentData())
        self.accept()


class _Val:
    """apply() 가 콤보처럼 currentData() 로 읽는 값"""

    def __init__(self, v):
        self.v = v

    def currentData(self):
        return self.v


class MonList(QListWidget):
    """모니터 상자: 이름을 끌어다 놓기"""

    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setSpacing(2)
        self.setMinimumHeight(200)

    def dropEvent(self, e):
        src = e.source()
        if src is self:
            return e.ignore()
        super().dropEvent(e)


class MonitorDialog(QDialog):
    """모니터 배치: 모니터마다 상자, 이름을 끌어서 옮김 · 그룹 칩은 눌러서 모니터 고르기"""

    def __init__(self, dlg):
        super().__init__(dlg)
        self.dlg = dlg
        self.setWindowTitle("모니터 배치")
        self.setStyleSheet(dlg.styleSheet() + "QListWidget::item{background:#fff7fb;border:1px solid #f0c3d6;border-radius:9px;padding:3px 8px;}"
                           "QListWidget::item:selected{background:#ffd6ea;color:#7a2350;}")
        v = QVBoxLayout(self)
        v.addWidget(QLabel("이름을 끌어다 모니터 상자에 놓아요. 그룹 단추를 누르면 그룹이 통째로 옮겨져요."))
        picked = [c for c, cb in dlg.picks.items() if cb.isChecked()]
        groups = {}
        for c in picked:
            groups.setdefault(dlg.char_group.get(c, "기타"), []).append(c)
        gr = QHBoxLayout(); gr.addWidget(QLabel("그룹 통째로:"))
        self.lists = {}
        for g, mem in groups.items():
            b = QPushButton(f"{g} {len(mem)}"); b.setObjectName("chip")
            m = QMenu(b)
            m.addAction("기본 (띄울 모니터 따라감)", lambda mem=mem: self.move_all(mem, ""))
            for n, lab in screen_list():
                m.addAction(lab, lambda mem=mem, n=n: self.move_all(mem, n))
            b.setMenu(m); gr.addWidget(b)
        gr.addStretch(1); v.addLayout(gr)
        row = QHBoxLayout()
        for key, lab in [("", "기본 (띄울 모니터 따라감)")] + screen_list():
            col = QVBoxLayout(); t = QLabel(f"<b style='color:#9a4d6e'>{lab}</b>"); col.addWidget(t)
            lst = MonList(key); self.lists[key] = lst
            col.addWidget(lst); row.addLayout(col)
        v.addLayout(row)
        for c in picked:
            self.add(c, dlg.char_mon.get(c, "") if dlg.char_mon.get(c, "") in self.lists else "")
        bt = QHBoxLayout(); bt.addStretch(1)
        ok, no = QPushButton("저장"), QPushButton("취소"); ok.setDefault(True)
        ok.clicked.connect(self.save); no.clicked.connect(self.reject)
        bt.addWidget(ok); bt.addWidget(no); v.addLayout(bt)
        self.resize(260 + 220 * len(self.lists), 420)

    def add(self, c, key):
        it = QListWidgetItem(self.dlg.picks[c].text()); it.setData(Qt.UserRole, c)
        self.lists[key].addItem(it)

    def move_all(self, mem, key):
        for lst in self.lists.values():
            for i in range(lst.count() - 1, -1, -1):
                if lst.item(i).data(Qt.UserRole) in mem:
                    lst.takeItem(i)
        for c in mem:
            self.add(c, key)

    def save(self):
        for key, lst in self.lists.items():
            mem = [lst.item(i).data(Qt.UserRole) for i in range(lst.count())]
            self.dlg.set_char_mon(mem, key)
        self.accept()


class CharGrid:
    """CharacterTabs 에 섞어 쓰는 캐릭터 화면 (self = 환경설정 창)"""

    def build_char_page(self):
        from minibuddies.authoring.pack_groups import layout
        from minibuddies.desktop import CHAR_SCREEN
        app = self.app
        self.char_mon = {c: CHAR_SCREEN.get(c, "") for c in app.roster}
        self.char_group, self.char_where = {}, {}
        self.view_mode = "all"
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0)
        w.setStyleSheet(CARD_QSS)
        top = QHBoxLayout()
        from PyQt5.QtWidgets import QLineEdit
        self.pick_search = QLineEdit(); self.pick_search.setClearButtonEnabled(True)
        self.pick_search.setPlaceholderText("🔍 이름·작품·그룹으로 찾기  (초성도 돼요: ㅎㄹㄹㅇㅂ)")
        self.pick_search.textChanged.connect(lambda _=None: self.pick_filter())
        top.addWidget(self.pick_search, 1)
        self.chip_group = QButtonGroup(w)
        for key, lab in (("all", "작품별"), ("picked", "고른 친구만"), ("multi", "모습 여러 개"), ("big", "LD·MMD")):
            b = QPushButton(lab); b.setObjectName("chip"); b.setCheckable(True); b.setChecked(key == "all")
            b.clicked.connect(lambda _=False, k=key: self.set_view(k))
            self.chip_group.addButton(b); top.addWidget(b)
        self.pick_only = _Only(self)                          # 예전 '고른 친구만' 체크 자리
        lay.addLayout(top)
        body = QHBoxLayout()
        self.fr_list = QListWidget(); self.fr_list.setObjectName("frList"); self.fr_list.setFixedWidth(216)
        self.fr_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        body.addWidget(self.fr_list)
        page = QWidget(); self.pick_page = QVBoxLayout(page); self.pick_page.setContentsMargins(4, 0, 8, 0)
        self.fr_sections = []
        self.group_rows = []
        for fname, groups in layout(app, app.roster):
            boxes = []
            for title, sq, mem in groups:
                head = QWidget(); hl = QHBoxLayout(head); hl.setContentsMargins(0, 8, 0, 2)
                gt = fname if title == fname else f"{fname} › {title}"
                lab = QLabel(gt); lab.setObjectName("ghead"); hl.addWidget(lab)
                allb = QPushButton("모두 선택"); allb.clicked.connect(lambda _=False, mem=mem: self.group_toggle(mem))
                self.group_btns.append((mem, allb)); hl.addWidget(allb)
                hl.addStretch(1)
                mc = None
                if len(QApplication.screens()) > 1:
                    mc = QComboBox(); mc.addItem("모니터: 기본", "")
                    for n, lb in screen_list():
                        mc.addItem(lb, n)
                    vals = {self.char_mon.get(c, "") for c in mem}
                    mc.setCurrentIndex(max(0, mc.findData(vals.pop())) if len(vals) == 1 else 0)
                    mc.activated.connect(lambda _i, mem=mem, mc=mc: self.set_char_mon(mem, mc.currentData() or ""))
                    hl.addWidget(mc)
                flow = Flow()
                cards = []
                for c in mem:
                    lab_c = self.character_pick_label(c)
                    card = CharCard(app, c, lab_c, len(app.outfits.get(c, {})))
                    card.setChecked(c in app.team)
                    card.toggled.connect(lambda _=False: self.group_labels())
                    card.detail.connect(self.open_char_detail)
                    card._key = " ".join([lab_c, c, title, fname]).lower()
                    card.set_mon(self.char_mon.get(c, ""))
                    self.picks[c] = card
                    self.char_group[c] = title
                    self.char_where[c] = gt
                    cards.append(card)
                flow.set_cards(cards)
                self.pick_page.addWidget(head); self.pick_page.addWidget(flow)
                boxes.append((head, flow, mem, cards, mc))
                self.group_rows.append((mem, mc))
            it = QListWidgetItem(); fi = FrItem(fname); it.setSizeHint(QSize(190, 32))
            self.fr_list.addItem(it); self.fr_list.setItemWidget(it, fi)
            self.fr_sections.append([fname, fi, boxes, it])
        self.pick_none = QLabel("찾는 친구가 없어요. 이름 일부나 초성으로도 찾아 보세요.")
        self.pick_none.setStyleSheet("color:#a07890;padding:30px;"); self.pick_none.setAlignment(Qt.AlignCenter); self.pick_none.hide()
        self.pick_page.addWidget(self.pick_none); self.pick_page.addStretch(1)
        self.pick_scroll = _Scroll(self._relayout_cards); self.pick_scroll.setWidgetResizable(True); self.pick_scroll.setWidget(page)
        self.pick_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pick_scroll.setMinimumHeight(420)
        avail = lambda: self.pick_scroll.viewport().width() - 16
        for _fn, _fi, _boxes, _it in self.fr_sections:
            for _h, _flow, _m, _c, _mc in _boxes:
                _flow.avail = avail
        body.addWidget(self.pick_scroll, 1)
        lay.addLayout(body, 1)
        self.fr_list.itemClicked.connect(self.pick_jump)
        self.pick_fr = self.fr_sections[0][0] if self.fr_sections else None
        if self.fr_sections:
            self.fr_list.setCurrentItem(self.fr_sections[0][3])
        # 고른 친구 줄
        tray = QFrame(); tray.setObjectName("trayBox"); th = QHBoxLayout(tray); th.setContentsMargins(10, 6, 10, 6)
        self.pick_count = QLabel(); self.pick_count.setStyleSheet("color:#c8467e;font-weight:bold;")
        th.addWidget(self.pick_count)
        self.tray_area = QScrollArea(); self.tray_area.setWidgetResizable(True); self.tray_area.setFixedHeight(34)
        self.tray_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded); self.tray_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tray_inner = QWidget(); self.tray_h = QHBoxLayout(self.tray_inner); self.tray_h.setContentsMargins(0, 0, 0, 0); self.tray_h.setSpacing(4)
        self.tray_area.setWidget(self.tray_inner)
        th.addWidget(self.tray_area, 1)
        if len(QApplication.screens()) > 1:
            mb = QPushButton("모니터 배치…"); mb.clicked.connect(self.open_monitor_dialog); th.addWidget(mb)
        gb = QPushButton("캐릭터 받기·지우기…"); gb.setToolTip("이 PC에 없는 친구 받기 · 안 쓰는 친구 지우기")
        gb.clicked.connect(lambda: self.app.open_char_picker()); th.addWidget(gb)
        lay.addWidget(tray)
        self.pick_note = QLabel(""); self.pick_note.setStyleSheet("color:#b0476f;"); lay.addWidget(self.pick_note)
        self.pick_filter()
        return w

    def _relayout_cards(self):
        for _fn, _fi, boxes, _it in getattr(self, "fr_sections", []):
            for _h, flow, _m, _c, _mc in boxes:
                if flow.isVisible():
                    flow.relayout()

    # 보기
    def set_view(self, key):
        self.view_mode = key
        labs = {"all": "작품별", "picked": "고른 친구만", "multi": "모습 여러 개", "big": "LD·MMD"}
        for b in self.chip_group.buttons():
            b.setChecked(b.text() == labs.get(key))
        self.pick_filter()

    def pick_filter(self):
        q = self.pick_search.text().strip().lower().replace(" ", "")
        mode = getattr(self, "view_mode", "all")
        any_vis = False
        for fname, fi, boxes, item in self.fr_sections:
            fr_ok = bool(q) or mode != "all" or getattr(self, "pick_fr", None) in (None, fname)
            sec_any = False
            for head, flow, mem, cards, mc in boxes:
                n = 0
                for card in cards:
                    c = card.char
                    if c not in self.picks:
                        card.hide(); continue
                    k = card._key.replace(" ", "")
                    ok = (not q or q in k or q in self._cho(k))
                    if mode == "picked":
                        ok = ok and card.isChecked()
                    elif mode == "multi":
                        ok = ok and len(self.app.outfits.get(c, {})) > 1
                    elif mode == "big":
                        ok = ok and c.split("@")[0].endswith(("_ld", "_mmd"))
                    sec_any = sec_any or ok
                    ok = ok and fr_ok
                    card.setVisible(ok)
                    n += ok
                head.setVisible(n > 0); flow.setVisible(n > 0)
                flow.relayout(force=True)
                any_vis = any_vis or n > 0
            item.setHidden(bool(q) and not sec_any)
        self.pick_none.setVisible(not any_vis)
        self.pick_scroll.verticalScrollBar().setValue(0)
        self.group_labels()

    def pick_jump(self, item):
        for fname, fi, boxes, it in self.fr_sections:
            if it is item:
                self.pick_fr = fname
                self.pick_search.blockSignals(True); self.pick_search.clear(); self.pick_search.blockSignals(False)
                self.view_mode = "all"
                for b in self.chip_group.buttons():
                    b.setChecked(b.text() == "작품별")
                self.pick_filter()
                return

    def group_labels(self):
        for mem, bt in getattr(self, "group_btns", []):
            full = all(self.picks[c].isChecked() for c in mem if c in self.picks)
            bt.setText("모두 해제" if full else "모두 선택")
        for fname, fi, boxes, item in getattr(self, "fr_sections", []):
            cs = [card for head, flow, mem, cards, mc in boxes for card in cards if card.char in self.picks]
            fi.set_count(sum(cd.isChecked() for cd in cs), len(cs))
        if hasattr(self, "pick_count"):
            on = [c for c, cb in self.picks.items() if cb.isChecked()]
            self.pick_count.setText(f"고른 친구 {len(on)}명")
            self.fill_tray(on)

    def fill_tray(self, on):
        if not hasattr(self, "tray_h"):
            return
        while self.tray_h.count():
            it = self.tray_h.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        for c in on:
            key = self.char_mon.get(c, "")
            mon = short_mon(key) if key and len(QApplication.screens()) > 1 else ""
            b = QPushButton(f"{self.picks[c].text()}{' · ' + mon if mon else ''}  ✕"); b.setObjectName("tray")
            b.setToolTip("누르면 빼요"); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=c: self.unpick(c))
            self.tray_h.addWidget(b)
        self.tray_h.addStretch(1)

    def unpick(self, c):
        if sum(cb.isChecked() for cb in self.picks.values()) <= 1:
            self.pick_note.setText("한 명 이상은 골라 두어야 해요")
            return
        self.picks[c].setChecked(False)
        if self.view_mode == "picked":
            self.pick_filter()

    # 모니터
    def set_char_mon(self, mem, key):
        for c in mem:
            self.char_mon[c] = key
            if c in self.picks:
                self.picks[c].set_mon(key)
        for gm, mc in getattr(self, "group_rows", []):
            if mc is not None:
                vals = {self.char_mon.get(c, "") for c in gm}
                mc.setCurrentIndex(max(0, mc.findData(vals.pop())) if len(vals) == 1 else 0)
        self.group_labels()

    def open_monitor_dialog(self):
        MonitorDialog(self).exec_()

    def open_char_detail(self, c):
        CharDetail(self, c).exec_()
        self.group_labels()


class _Scroll(QScrollArea):
    """폭이 바뀌면 카드 칸 수 다시 맞추기"""

    def __init__(self, on_resize):
        super().__init__()
        self.on_resize = on_resize

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.on_resize()


class _Only:
    """예전 코드가 부르던 pick_only(체크박스) 자리 — 지금은 보기 칩"""

    def __init__(self, dlg):
        self.dlg = dlg

    def isChecked(self):
        return getattr(self.dlg, "view_mode", "all") == "picked"

    def setChecked(self, on):
        self.dlg.view_mode = "picked" if on else "all"

    def blockSignals(self, _b):
        return False
