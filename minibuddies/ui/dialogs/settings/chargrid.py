"""캐릭터 고르기 — 그림 카드 격자 · 작품 목록 · 보기 칩 · 고른 친구 줄 · 친구 자세히 · 모니터 배치(끌어 놓기)"""

import os

from PyQt5.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QFontMetrics, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)
from minibuddies.ui import theme as th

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


def _thumb_src(app, char):
    """썸네일 원본 그림 경로와 그 칸 테두리 (없으면 None)"""
    data = app.chars.get(char) or {}
    d = data.get("dir") or ""
    meta = data.get("meta") or {}
    for n in (400, 0):
        p = os.path.join(d, f"{n}.png")
        if os.path.exists(p):
            return p, meta.get(n) or {}
    return None, {}


def _thumb_cache(char, src):
    """작은 그림 보관 파일 (원본이 바뀌면 이름이 바뀜) — %APPDATA%\\DesktopPet\\thumbs"""
    from minibuddies.runtime import MCP_HOME
    try:
        st = os.stat(src)
    except OSError:
        return None
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in char)
    return os.path.join(MCP_HOME, "thumbs", f"{safe}_{THUMB}_{int(st.st_mtime)}_{st.st_size}.png")


def _thumb_make(src, b):
    """원본 → 작은 그림 (QImage 라 다른 스레드에서도 됨)"""
    from PyQt5.QtGui import QImage
    img = QImage(src)
    if img.isNull():
        return None
    if all(k in b for k in ("top", "bottom", "left", "right")):
        W, H = img.width(), img.height()
        x0, x1 = int(b["left"] * W), int(b["right"] * W)
        y0, y1 = int(b["top"] * H), int(b["bottom"] * H)
        if x1 > x0 and y1 > y0:
            img = img.copy(x0, y0, x1 - x0, y1 - y0)
    return img.scaled(THUMB * 2, THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def thumb(app, char):
    """대기 첫 장을 잘라서 작은 그림 (그림 칸의 빈 곳은 meta 의 테두리 값으로 잘라 냄).
    한 번 만든 건 디스크에 보관 → 다음에 켜고 환경설정 처음 열 때도 큰 그림 118장을 다시 안 읽음"""
    if char in _thumbs:
        return _thumbs[char]
    pm = QPixmap()
    src, b = _thumb_src(app, char)
    if src:
        cache = _thumb_cache(char, src)
        if cache and os.path.exists(cache):
            pm = QPixmap(cache)
        if pm.isNull():
            img = _thumb_make(src, b)
            if img is not None:
                pm = QPixmap.fromImage(img)
                _thumb_save(cache, img)
    _thumbs[char] = pm
    return pm


def outfit_thumb(app, char, of):
    """옷 한 벌의 작은 그림"""
    from types import SimpleNamespace
    k = f"{char}@{of}"
    return thumb(SimpleNamespace(chars={k: (app.outfits.get(char) or {}).get(of) or {}}), k)


_previews = {}


def preview_frames(app, char):
    """마우스 올렸을 때 돌릴 걷기 몇 장 (300~307, 없으면 대기 0~7). LD·MMD 는 크고 번호가 달라 안 함"""
    if char in _previews:
        return _previews[char]
    out = []
    if not char.split("@")[0].endswith(("_ld", "_mmd")):
        data = app.chars.get(char) or {}
        d = data.get("dir") or ""
        meta = data.get("meta") or {}
        _src, b = _thumb_src(app, char)
        for rng in (range(300, 308), range(0, 8)):
            files = [os.path.join(d, f"{n}.png") for n in rng]
            if all(os.path.exists(f) for f in files[:4]):
                for f in files:
                    if os.path.exists(f):
                        img = _thumb_make(f, b)
                        if img is not None:
                            out.append(QPixmap.fromImage(img))
                break
    _previews[char] = out
    return out


def _thumb_save(cache, img):
    if not cache:
        return
    try:
        d = os.path.dirname(cache); os.makedirs(d, exist_ok=True)
        pre = os.path.basename(cache).rsplit("_", 3)[0] + "_"
        for f in os.listdir(d):                        # 같은 캐릭터의 예전 판은 지움
            if f.startswith(pre) and f != os.path.basename(cache) and f[len(pre):].split("_")[0].isdigit():
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    pass
        img.save(cache, "PNG")
    except Exception:
        pass


def thumbs_warm(app):
    """켜고 조금 뒤 뒤에서 썸네일 보관 파일을 미리 만들어 둠 (환경설정 첫 열기가 바로 뜨게)"""
    import threading
    jobs = []
    for c in list(app.chars):
        src, b = _thumb_src(app, c)
        cache = _thumb_cache(c, src) if src else None
        if cache and not os.path.exists(cache):
            jobs.append((cache, src, b))
    if not jobs:
        return 0

    def work():
        import time
        for cache, src, b in jobs:
            img = _thumb_make(src, b)
            if img is not None:
                _thumb_save(cache, img)
            time.sleep(0.02)                            # 펫이 버벅이지 않게 천천히
    threading.Thread(target=work, daemon=True).start()
    return len(jobs)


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
        self.many = QLabel(f"모습 {outfits}"); self.many.setObjectName("many"); top.addWidget(self.many)
        self.star = QLabel("★"); self.star.setObjectName("star"); self.star.setCursor(Qt.PointingHandCursor)
        self.star.setToolTip("즐겨찾기")
        self.star.mousePressEvent = self._star_press                # 이벤트 함수는 None 을 돌려줘야 함 (아니면 PyQt 가 끔)
        self.star.mouseReleaseEvent = self._star_release            # 별 누른 건 카드 고르기가 아님
        top.addWidget(self.star)
        self._pv, self._pvi = None, 0
        v.addLayout(top)
        self.many.setVisible(outfits > 1)            # 카드에 붙은 뒤에 보이기 (먼저 하면 작은 창이 번쩍)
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
        self.fav_paint()

    # ── 즐겨찾기 · 움직이는 미리보기 (4탄) ──
    def fav_paint(self):
        on = self.char in (self.app.fav_list() if hasattr(self.app, "fav_list") else [])
        self.star.setProperty("on", on); self.star.style().unpolish(self.star); self.star.style().polish(self.star)

    def _star_press(self, e):
        e.accept()
        self.fav_click()

    def _star_release(self, e):
        e.accept()

    def fav_click(self):
        if hasattr(self.app, "fav_toggle"):
            self.app.fav_toggle(self.char)
        self.fav_paint()

    def enterEvent(self, e):
        super().enterEvent(e)
        try:
            frames = preview_frames(self.app, self.char)
        except Exception:
            frames = []
        if len(frames) >= 2:
            self._pvf, self._pvi = frames, 0
            if self._pv is None:
                self._pv = QTimer(self, timeout=self._pv_step)
            self._pv.start(110)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        if self._pv is not None:
            self._pv.stop()
        self.pic.setPixmap(thumb(self.app, self.char))

    def _pv_step(self):
        self._pvi = (self._pvi + 1) % len(self._pvf)
        self.pic.setPixmap(self._pvf[self._pvi])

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
QLabel#many{font-size:8pt;color:#a83b65;border:1px solid #f0c3d6;border-radius:6px;padding:0 4px;background:white;}
QLabel#mon{font-size:8pt;color:white;background:#5b7fd6;border-radius:6px;padding:0 4px;}
QLabel#nm{font-size:9pt;color:#4a3a44;}
QLabel#star{color:#e3d0d8;font-size:11pt;padding:0 1px;}
QLabel#star[on="true"]{color:#f5b301;}
QPushButton#team{border:1px solid #f0c3d6;background:white;color:#9a4d6e;border-radius:12px;padding:3px 11px;min-height:20px;}
QPushButton#team[on="true"]{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}
QPushButton#more{background:transparent;border:none;color:#a83b65;text-decoration:underline;font-size:8.5pt;padding:0;min-height:0;}
QLabel#ghead{color:#c8467e;font-weight:bold;font-size:10.5pt;}
QPushButton#chip{border:1px solid #f0c3d6;background:white;color:#9a4d6e;border-radius:12px;padding:3px 11px;min-height:20px;}
QPushButton#chip:checked{background:#cf3f76;color:white;border-color:#cf3f76;}
QPushButton#tray{background:#fbe3ee;color:#8a3a5e;border:none;border-radius:11px;padding:2px 9px;min-height:0;font-size:9pt;}
QPushButton#tray:hover{background:#f7cfe0;}
QFrame#trayBox{background:white;border:1px solid #f3c6d8;border-radius:12px;}
QListWidget#frList{background:white;border:1px solid #f0c8dc;border-radius:10px;outline:0;padding:4px;}
QListWidget#frList::item{border-radius:8px;}
QListWidget#frList::item:selected{background:#ffd6ea;}
QListWidget#frList::item:hover{background:#fff0f7;}
QLabel#frName{color:#4a3a44;}
QLabel#frCnt{font-size:8pt;color:#a08494;background:#f7eef3;border-radius:9px;padding:0 6px;}
QLabel#frCnt[has="true"]{color:white;background:#cf3f76;font-weight:bold;}
"""


class Flow(QWidget):
    """카드를 창 폭에 맞춰 줄 바꿈 (칸 수 자동)"""

    def __init__(self):
        super().__init__()
        self.g = QGridLayout(self); self.g.setContentsMargins(0, 0, 0, 0); self.g.setSpacing(8)
        from PyQt5.QtWidgets import QSizePolicy
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)         # 줄 사이가 벌어지지 않게
        self.cards = []
        self.cols = 0

    def set_cards(self, cards):
        self.cards = cards
        self.relayout(force=True)

    avail = None                                   # 보이는 폭을 알려 주는 함수 (스크롤 창)
    cell = 0                                       # 칸 폭 (0 = 친구 카드 폭)

    def relayout(self, force=False):
        w = self.avail() if self.avail else 0
        if w <= 0:
            w = max(1, self.width() or (self.parentWidget().width() if self.parentWidget() else 600))
        cols = max(1, (w + 8) // ((self.cell or CARD_W) + 8))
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
        self.setFixedHeight(th.px(32))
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
        self.setMinimumWidth(th.px(380))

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


class FolderTile(QFrame):
    """탐색기 폴더처럼: 폴더 모양 + 안에 든 친구 작은 그림 3개 + 이름 + 고른 수. 누르면 들어감"""
    opened = pyqtSignal(object)
    W = 156

    def __init__(self, app, name, loc, members):
        super().__init__()
        self.loc, self.members, self.name_ = loc, members, name
        self.setObjectName("folder"); self.setFixedWidth(self.W); self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        v = QVBoxLayout(self); v.setContentsMargins(8, 8, 8, 6); v.setSpacing(3)
        self.pic = QLabel(); self.pic.setFixedHeight(th.px(76)); self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setPixmap(self._art(app))
        v.addWidget(self.pic)
        self.lab = QLabel(); self.lab.setObjectName("fdName"); self.lab.setAlignment(Qt.AlignCenter); self.lab.setWordWrap(True)
        self.lab.setFixedHeight(QFontMetrics(self.lab.font()).height() * 2 + 4)
        fm = QFontMetrics(self.lab.font())
        self.lab.setText(fm.elidedText(name, Qt.ElideRight, (self.W - 20) * 2 - 10))
        v.addWidget(self.lab)
        self.cnt = QLabel(); self.cnt.setObjectName("fdCnt"); self.cnt.setAlignment(Qt.AlignCenter)
        v.addWidget(self.cnt)
        self.setToolTip(name)

    def _art(self, app):
        w, h = self.W - 16, 76
        pm = QPixmap(w, h); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        # 폴더 모양 (탭 + 몸통)
        p.setPen(Qt.NoPen); p.setBrush(th.bg(QColor("#f7c6da")))
        p.drawRoundedRect(8, 6, 46, 16, 5, 5)
        p.setBrush(th.bg(QColor("#fbe0ec"))); p.drawRoundedRect(4, 14, w - 8, h - 16, 9, 9)
        # 안에 든 친구 3명
        pics = [thumb(app, c) for c in self.members[:3]]
        pics = [x for x in pics if not x.isNull()]
        n = len(pics)
        for i, src in enumerate(pics):
            sm = src.scaled(54, 54, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            cx = (w // 2) + (i - (n - 1) / 2) * 38
            p.drawPixmap(int(cx - sm.width() / 2), h - 4 - sm.height(), sm)
        p.end()
        return pm

    def set_count(self, on, total):
        self.cnt.setText(f"{total}명" + (f" · {on}명 고름" if on else ""))
        self.cnt.setProperty("has", bool(on))
        self.cnt.style().unpolish(self.cnt); self.cnt.style().polish(self.cnt)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.pos()):
            self.opened.emit(self.loc)
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.opened.emit(self.loc)
        else:
            super().keyPressEvent(e)


class _TreeBadge:
    """왼쪽 나무 한 줄의 '고른 수' — 예전 FrItem.set_count 자리"""

    def __init__(self, item, name):
        self.item, self.name = item, name

    def set_count(self, on, total):
        self.item.setText(0, self.name)
        self.item.setText(1, f"{on}/{total}" if on else str(total))
        f = self.item.font(1); f.setBold(bool(on)); self.item.setFont(1, f)
        self.item.setForeground(1, th.fg(QColor("#e86a9b") if on else QColor("#a08494")))
        self.item.setToolTip(0, f"{self.name} — {total}명 중 {on}명 고름")


EXPLORER_QSS = """
QFrame#folder{background:white;border:1.5px solid #f3d3e1;border-radius:12px;}
QFrame#folder:hover{border-color:#e86a9b;background:#fff8fb;}
QFrame#folder:focus{border-color:#e86a9b;}
QLabel#fdName{font-size:9.5pt;color:#4a3a44;font-weight:bold;}
QLabel#fdCnt{font-size:8.5pt;color:#a08494;}
QLabel#fdCnt[has="true"]{color:#e86a9b;font-weight:bold;}
QTreeWidget#frTree{background:white;border:1px solid #f0c8dc;border-radius:10px;outline:0;padding:4px;}
QTreeWidget#frTree::item{height:28px;border-radius:6px;}
QTreeWidget#frTree::item:selected{background:#ffd6ea;color:#4a3a44;}
QTreeWidget#frTree::item:hover{background:#fff0f7;}
QFrame#addr{background:white;border:1px solid #f0c8dc;border-radius:10px;}
QPushButton#nav{background:white;border:1px solid #f0c3d6;border-radius:8px;min-width:28px;max-width:28px;min-height:26px;padding:0;color:#9a4d6e;font-weight:bold;}
QPushButton#nav:disabled{color:#e3cbd6;border-color:#f6e3ec;}
QPushButton#crumb{background:transparent;border:none;color:#9a4d6e;padding:2px 4px;min-height:0;}
QPushButton#crumb:hover{background:#fff0f7;border-radius:6px;}
QPushButton#crumbLast{background:transparent;border:none;color:#c8467e;font-weight:bold;padding:2px 4px;min-height:0;}
QLabel#sep{color:#d3a9bd;}
QTreeWidget#det{background:white;border:1px solid #f0c8dc;border-radius:10px;outline:0;}
QTreeWidget#det::item{height:30px;}
QTreeWidget#det::item:selected{background:#ffe6f1;color:#4a3a44;}
"""


class CharGrid:
    """CharacterTabs 에 섞어 쓰는 캐릭터 화면 (self = 환경설정 창) — 윈도우 탐색기처럼:
    왼쪽 폴더 나무(작품 › 그룹) · 위 주소 줄(← → ↑) · 오른쪽 폴더/친구 카드 · 큰 아이콘/목록 보기"""

    def build_char_page(self):
        from PyQt5.QtWidgets import QLineEdit, QStackedWidget, QTreeWidget, QTreeWidgetItem
        app = self.app
        self.char_mon = {}
        self.fr_sections, self.tiles, self.tree_items = [], {}, {}
        self.view_mode = "all"
        self.view_kind = app.cfg.get("char_view", "icon")          # icon | list
        self.loc, self.hist, self.fwd = None, [], []
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0)
        w.setStyleSheet(CARD_QSS + EXPLORER_QSS)
        # ── 주소 줄: ← → ↑ · 경로 · 찾기 · 보기 ──
        top = QHBoxLayout(); top.setSpacing(6)
        self.nav_back = QPushButton("←"); self.nav_fwd = QPushButton("→"); self.nav_up = QPushButton("↑")
        for b, tip, fn in ((self.nav_back, "뒤로", self.go_back), (self.nav_fwd, "앞으로", self.go_fwd), (self.nav_up, "위 폴더로", self.go_up)):
            b.setObjectName("nav"); b.setToolTip(tip); b.clicked.connect(fn); top.addWidget(b)
        addr = QFrame(); addr.setObjectName("addr"); self.addr_h = QHBoxLayout(addr); self.addr_h.setContentsMargins(6, 1, 6, 1); self.addr_h.setSpacing(0)
        top.addWidget(addr, 1)
        self.pick_search = QLineEdit(); self.pick_search.setClearButtonEnabled(True); self.pick_search.setFixedWidth(th.px(260))
        self.pick_search.setPlaceholderText("🔍 친구 찾기 (초성도: ㅎㄹㄹㅇㅂ)")
        self.pick_search.textChanged.connect(lambda _=None: self.pick_filter())
        top.addWidget(self.pick_search)
        self.view_btn = QPushButton(); self.view_btn.setObjectName("chip"); self.view_btn.setFixedHeight(th.px(28)); self.view_btn.clicked.connect(self.toggle_view_kind)
        top.addWidget(self.view_btn)
        self.refresh_chars_btn = QPushButton("↻")
        self.refresh_chars_btn.setObjectName("nav")
        self.refresh_chars_btn.setAutoDefault(False)
        self.refresh_chars_btn.setToolTip("새로고침")
        self.refresh_chars_btn.setAccessibleName("새로고침")
        self.refresh_chars_btn.clicked.connect(self.refresh_character_list)
        top.addWidget(self.refresh_chars_btn)
        lay.addLayout(top)
        self.team_row = QHBoxLayout(); self.team_row.setSpacing(6)
        lay.addLayout(self.team_row)
        self.teams_fill()
        chips = QHBoxLayout(); chips.setSpacing(6)
        self.chip_group = QButtonGroup(w)
        for key, lab in (("all", "전체"), ("picked", "고른 친구만"), ("fav", "★ 즐겨찾기"), ("multi", "모습 여러 개"), ("big", "LD·MMD")):
            b = QPushButton(lab); b.setObjectName("chip"); b.setCheckable(True); b.setChecked(key == "all"); b.setFixedHeight(th.px(28))
            b.clicked.connect(lambda _=False, k=key: self.set_view(k))
            self.chip_group.addButton(b); chips.addWidget(b)
        chips.addStretch(1)
        self.loc_tools = QHBoxLayout(); self.loc_tools.setSpacing(6); chips.addLayout(self.loc_tools)
        self.loc_all = QPushButton("찾은 친구 모두 고르기"); self.loc_all.clicked.connect(self.loc_toggle_all); self.loc_all.setFixedHeight(th.px(28))
        self.loc_tools.addWidget(self.loc_all)
        self.loc_mon = None
        if len(QApplication.screens()) > 1:
            self.loc_mon = QComboBox(); self.loc_mon.setFixedHeight(th.px(28)); self.loc_mon.addItem("이 폴더 모니터: 기본", "")
            for n, lb in screen_list():
                self.loc_mon.addItem("이 폴더 모니터: " + lb, n)
            self.loc_mon.activated.connect(lambda _i: self.set_char_mon(self.loc_members(), self.loc_mon.currentData() or ""))
            self.loc_tools.addWidget(self.loc_mon)
        lay.addLayout(chips)
        self.pick_only = _Only(self)
        body = QHBoxLayout()
        # ── 왼쪽 폴더 나무 ──
        self.fr_tree = QTreeWidget(); self.fr_tree.setObjectName("frTree"); self.fr_tree.setFixedWidth(th.px(270))
        self.fr_tree.setHeaderHidden(True); self.fr_tree.setColumnCount(2); self.fr_tree.setIndentation(14)
        self.fr_tree.setColumnWidth(0, 196); self.fr_tree.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.fr_tree.header().setStretchLastSection(True)
        self.fr_list = self.fr_tree                                    # 예전 이름
        root = QTreeWidgetItem(["📂 모든 친구", ""]); root.setData(0, Qt.UserRole, None)
        self.fr_tree.addTopLevelItem(root); self.tree_root = root
        body.addWidget(self.fr_tree)
        # ── 오른쪽: 큰 아이콘(폴더 타일 + 카드) / 목록 ──
        self.right = QStackedWidget()
        page = QWidget(); self.pick_page = QVBoxLayout(page); self.pick_page.setContentsMargins(4, 0, 8, 0)
        self.tile_flow = Flow(); self.tile_flow.cell = FolderTile.W
        self.pick_page.addWidget(self.tile_flow)
        self.char_sections = QVBoxLayout()
        self.pick_page.addLayout(self.char_sections)
        self.pick_none = QLabel("찾는 친구가 없어요. 이름 일부나 초성으로도 찾아 보세요.")
        self.pick_none.setStyleSheet("color:#a07890;padding:30px;"); self.pick_none.setAlignment(Qt.AlignCenter); self.pick_none.hide()
        self.pick_page.addWidget(self.pick_none); self.pick_page.addStretch(1)
        self.pick_scroll = _Scroll(self._relayout_cards); self.pick_scroll.setWidgetResizable(True); self.pick_scroll.setWidget(page)
        self.pick_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.pick_scroll.setMinimumHeight(320)
        self.tile_flow.avail = lambda: self.pick_scroll.viewport().width() - 16
        self.right.addWidget(self.pick_scroll)
        # 목록 보기 (탐색기 '자세히')
        self.det = QTreeWidget(); self.det.setObjectName("det"); self.det.setRootIsDecorated(False)
        self.det.setHeaderLabels(["이름", "작품 · 그룹", "모습", "모니터"])
        self.det.setColumnWidth(0, 240); self.det.setColumnWidth(1, 260); self.det.setColumnWidth(2, 60)
        self.det.setIconSize(QSize(28, 28)); self.det.setSortingEnabled(True)
        self.det.itemChanged.connect(self._det_changed)
        self.det.itemDoubleClicked.connect(self._det_open)
        self.right.addWidget(self.det)
        body.addWidget(self.right, 1)
        lay.addLayout(body, 1)
        root.setExpanded(True)
        self.fr_tree.currentItemChanged.connect(lambda cur, _prev: cur is not None and self.go(cur.data(0, Qt.UserRole), from_tree=True))
        # 고른 친구 줄
        tray = QFrame(); tray.setObjectName("trayBox"); trl = QHBoxLayout(tray); trl.setContentsMargins(10, 6, 10, 6)
        self.pick_count = QLabel(); self.pick_count.setStyleSheet("color:#c8467e;font-weight:bold;")
        trl.addWidget(self.pick_count)
        self.tray_area = QScrollArea(); self.tray_area.setWidgetResizable(True); self.tray_area.setFixedHeight(th.px(34))
        self.tray_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded); self.tray_area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tray_inner = QWidget(); self.tray_h = QHBoxLayout(self.tray_inner); self.tray_h.setContentsMargins(0, 0, 0, 0); self.tray_h.setSpacing(4)
        self.tray_area.setWidget(self.tray_inner)
        trl.addWidget(self.tray_area, 1)
        if len(QApplication.screens()) > 1:
            mb = QPushButton("모니터 배치…"); mb.clicked.connect(self.open_monitor_dialog); trl.addWidget(mb)
        gb = QPushButton("친구 받기·지우기…"); gb.setToolTip("이 PC에 없는 친구 받기 · 안 쓰는 친구 지우기")
        gb.clicked.connect(lambda: self.app.open_char_picker()); trl.addWidget(gb)
        lay.addWidget(tray)
        self.pick_note = QLabel(""); self.pick_note.setStyleSheet("color:#a83b65;"); lay.addWidget(self.pick_note)
        self.pick_fr = None
        self._paint_view_btn()
        self.reload_char_cards()
        return w

    # ── 팀 (4탄) ──
    def teams_fill(self):
        row = self.team_row
        while row.count():
            it = row.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        lab = QLabel("팀"); lab.setStyleSheet("color:#c8467e;font-weight:bold;"); row.addWidget(lab)
        now = self.app.team_now()
        for t in self.app.teams_list():
            b = QPushButton(t["name"]); b.setObjectName("team"); b.setFixedHeight(th.px(28)); b.setProperty("on", t["name"] == now)
            b.setToolTip(", ".join(self.app.chars[c]["label"] for c in t["chars"] if c in self.app.chars) + "\n누르면 바로 바뀌어요 · 우클릭: 이름 바꾸기·지우기")
            b.clicked.connect(lambda _=False, n=t["name"]: self.team_click(n))
            b.setContextMenuPolicy(Qt.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda pos, n=t["name"], b=b: self.team_menu(n, b.mapToGlobal(pos)))
            row.addWidget(b)
        add = QPushButton("＋ 지금 고른 친구로 팀 만들기"); add.setObjectName("chip"); add.setFixedHeight(th.px(28))
        add.clicked.connect(self.team_new); row.addWidget(add)
        row.addStretch(1)

    def team_click(self, name):
        if self.app.team_apply(name):
            self.pick_set(self.app.team)
            self.group_labels()
            self.teams_fill()

    def _checked(self):
        return [c for c, cb in self.picks.items() if cb.isChecked()]

    def team_new(self):
        from PyQt5.QtWidgets import QInputDialog
        sel = self._checked()
        if not sel:
            self.pick_note.setText("먼저 친구를 한 명 이상 골라 주세요"); return
        name, ok = QInputDialog.getText(self, "팀 만들기", f"고른 친구 {len(sel)}명으로 팀을 만들어요. 팀 이름:",
                                        text=f"새 팀 {len(self.app.teams_list()) + 1}")
        if ok and self.app.team_save(name, sel):
            self.teams_fill()

    def team_menu(self, name, gpos):
        from PyQt5.QtWidgets import QInputDialog
        m = QMenu(self)
        a1 = m.addAction("이름 바꾸기…"); a2 = m.addAction("지금 고른 친구로 바꾸기"); m.addSeparator(); a3 = m.addAction("팀 지우기")
        a = m.exec_(gpos)
        if a is a1:
            new, ok = QInputDialog.getText(self, "팀 이름", "새 이름:", text=name)
            if ok:
                self.app.team_rename(name, new)
        elif a is a2 and self._checked():
            self.app.team_save(name, self._checked())
        elif a is a3:
            teams = [dict(t) for t in self.app.teams_list()]
            self.app.team_delete(name)
            self.app.undo_toast(f"'{name}' 팀을 지웠어요", lambda: (self.app.cfg.__setitem__("teams", teams), self.app.save_cfg()))
        self.teams_fill()

    def reload_char_cards(self):
        from PyQt5.QtWidgets import QTreeWidgetItem
        from minibuddies.authoring.pack_groups import layout
        from minibuddies.desktop import CHAR_SCREEN

        app = self.app
        sections = layout(app, app.roster)
        available = {c for _, groups in sections for _, _, members in groups for c in members}
        checked = {c: card.isChecked() for c, card in self.picks.items()}
        if any(checked.values()) and not any(checked.get(c) for c in available):
            checked.clear()
        self.char_mon = {c: self.char_mon.get(c, CHAR_SCREEN.get(c, "")) for c in available}
        expanded = {loc for loc, item in self.tree_items.items() if item.isExpanded()}

        self.tile_flow.set_cards([])
        for tile in self.tiles.values():
            tile.hide()
            tile.setParent(None)
            tile.deleteLater()
        while self.char_sections.count():
            widget = self.char_sections.takeAt(0).widget()
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        self.picks.clear()
        self.group_btns.clear()
        self.char_group, self.char_where = {}, {}
        self.fr_sections, self.tiles, self.tree_items = [], {}, {}
        root = self.tree_root
        blocked = self.fr_tree.blockSignals(True)
        root.takeChildren()
        all_mem = []
        for fname, groups in layout(app, app.roster):
            boxes = []
            fit = QTreeWidgetItem(["📁 " + fname, ""]); fit.setData(0, Qt.UserRole, (fname, None))
            root.addChild(fit); self.tree_items[(fname, None)] = fit
            fmem = []
            for title, sq, mem in groups:
                head = QWidget(); hl = QHBoxLayout(head); hl.setContentsMargins(0, 8, 0, 2)
                gt = fname if title == fname else f"{fname} › {title}"
                lab = QLabel(gt); lab.setObjectName("ghead"); hl.addWidget(lab)
                allb = QPushButton("모두 고르기"); allb.clicked.connect(lambda _=False, mem=mem: self.group_toggle(mem))
                self.group_btns.append((mem, allb)); hl.addWidget(allb)
                hl.addStretch(1)
                flow = Flow()
                flow.avail = self.tile_flow.avail
                cards = []
                for c in mem:
                    lab_c = self.character_pick_label(c)
                    card = CharCard(app, c, lab_c, len(app.outfits.get(c, {})))
                    card.setChecked(checked.get(c, c in app.team))
                    card.toggled.connect(lambda _=False: self.group_labels())
                    card.detail.connect(self.open_char_detail)
                    card._key = " ".join([lab_c, c, title, fname]).lower()
                    card.set_mon(self.char_mon.get(c, ""))
                    self.picks[c] = card
                    self.char_group[c] = title
                    self.char_where[c] = gt
                    cards.append(card)
                flow.set_cards(cards)
                self.char_sections.addWidget(head)
                self.char_sections.addWidget(flow)
                boxes.append((head, flow, mem, cards, None, title))
                fmem += mem
                if len(groups) > 1:
                    git = QTreeWidgetItem(["📁 " + title, ""]); git.setData(0, Qt.UserRole, (fname, title))
                    fit.addChild(git); self.tree_items[(fname, title)] = git
                    t = FolderTile(app, title, (fname, title), mem); t.opened.connect(self.go)
                    self.tiles[(fname, title)] = t
            t = FolderTile(app, fname, (fname, None), fmem); t.opened.connect(self.go)
            self.tiles[(fname, None)] = t
            all_mem += fmem
            self.fr_sections.append([fname, _TreeBadge(fit, "📁 " + fname), boxes, fit])
        self.all_members = all_mem

        for loc in expanded.intersection(self.tree_items):
            self.tree_items[loc].setExpanded(True)
        root.setExpanded(True)
        self.fr_tree.blockSignals(blocked)
        self.hist = [loc for loc in self.hist if loc is None or loc in self.tree_items]
        self.fwd = [loc for loc in self.fwd if loc is None or loc in self.tree_items]
        loc = self.loc
        if loc is not None and loc not in self.tree_items:
            loc = (loc[0], None) if (loc[0], None) in self.tree_items else None
        self.go(loc, push=False, clear_search=False)

    def _relayout_cards(self):
        if self.tile_flow.isVisible():
            self.tile_flow.relayout()
        for _fn, _fi, boxes, _it in getattr(self, "fr_sections", []):
            for b in boxes:
                if b[1].isVisible():
                    b[1].relayout()

    # ── 이동 (탐색기처럼) ──
    def _norm(self, loc):
        """그룹이 하나뿐인 작품은 그 작품 폴더 = 그 그룹"""
        if loc and loc[1] is None:
            for fname, _fi, boxes, _it in self.fr_sections:
                if fname == loc[0] and len(boxes) == 1:
                    return (fname, boxes[0][5])
        return loc

    def go(self, loc, push=True, from_tree=False, *, clear_search=True):
        if push and loc != self.loc:
            self.hist.append(self.loc); self.fwd = []
        self.loc = loc
        self.pick_fr = loc[0] if loc else None
        if clear_search and self.pick_search.text():
            self.pick_search.blockSignals(True); self.pick_search.clear(); self.pick_search.blockSignals(False)
        if not from_tree:
            it = self.tree_items.get(loc) if loc else self.tree_root
            if it is not None:
                self.fr_tree.blockSignals(True); self.fr_tree.setCurrentItem(it)
                if loc:
                    p = it.parent()
                    while p is not None:
                        p.setExpanded(True); p = p.parent()
                self.fr_tree.blockSignals(False)
        elif loc and loc in self.tree_items:
            self.tree_items[loc].setExpanded(True)
        self.pick_filter()

    def go_back(self):
        if self.hist:
            self.fwd.append(self.loc); self.go(self.hist.pop(), push=False)

    def go_fwd(self):
        if self.fwd:
            self.hist.append(self.loc); self.go(self.fwd.pop(), push=False)

    def go_up(self):
        loc = self.loc
        if not loc:
            return
        fname, title = loc
        n = self._norm((fname, None))
        self.go((fname, None) if title is not None and n == (fname, None) else None)

    def _crumbs(self, label=None):
        while self.addr_h.count():
            it = self.addr_h.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        parts = [("📂 모든 친구", None)]
        if label:
            parts.append((label, "x"))
        elif self.loc:
            fname, title = self.loc
            parts.append((fname, (fname, None)))
            if title is not None and self._norm((fname, None)) == (fname, None):
                parts.append((title, (fname, title)))
        for i, (txt, loc) in enumerate(parts):
            if i:
                sp = QLabel("›"); sp.setObjectName("sep"); self.addr_h.addWidget(sp)
            b = QPushButton(txt); b.setObjectName("crumbLast" if i == len(parts) - 1 else "crumb"); b.setCursor(Qt.PointingHandCursor)
            if loc != "x":
                b.clicked.connect(lambda _=False, loc=loc: self.go(loc))
            self.addr_h.addWidget(b)
        self.addr_h.addStretch(1)
        self.nav_back.setEnabled(bool(self.hist)); self.nav_fwd.setEnabled(bool(self.fwd)); self.nav_up.setEnabled(bool(self.loc))

    def toggle_view_kind(self):
        self.view_kind = "list" if self.view_kind == "icon" else "icon"
        self.app.cfg["char_view"] = self.view_kind
        self._paint_view_btn(); self.pick_filter()

    def _paint_view_btn(self):
        self.view_btn.setText("☰ 목록" if self.view_kind == "icon" else "▦ 큰 아이콘")
        self.view_btn.setToolTip("목록으로 보기" if self.view_kind == "icon" else "큰 아이콘으로 보기")

    # 보기
    def set_view(self, key):
        self.view_mode = key
        labs = {"all": "전체", "picked": "고른 친구만", "fav": "★ 즐겨찾기", "multi": "모습 여러 개", "big": "LD·MMD"}
        for b in self.chip_group.buttons():
            b.setChecked(b.text() == labs.get(key))
        self.pick_filter()

    def _match(self, card, q, mode):
        c = card.char
        k = card._key.replace(" ", "")
        ok = (not q or q in k or q in self._cho(k))
        if mode == "picked":
            ok = ok and card.isChecked()
        elif mode == "fav":
            ok = ok and c in self.app.fav_list()
        elif mode == "multi":
            ok = ok and len(self.app.outfits.get(c, {})) > 1
        elif mode == "big":
            ok = ok and c.split("@")[0].endswith(("_ld", "_mmd"))
        return ok

    def pick_filter(self):
        q = self.pick_search.text().strip().lower().replace(" ", "")
        mode = getattr(self, "view_mode", "all")
        flat = bool(q) or mode != "all"                 # 찾기·거르기 중엔 폴더 없이 맞는 친구를 다 보여 줌
        loc = self._norm(self.loc)
        tiles = []
        if not flat:
            if loc is None:
                tiles = [self.tiles[(f, None)] for f, _fi, _b, _it in self.fr_sections]
            elif loc[1] is None:
                tiles = [self.tiles[(loc[0], b[5])] for f, _fi, boxes, _it in self.fr_sections if f == loc[0] for b in boxes]
        for t in self.tiles.values():
            if t in tiles and t.parentWidget() is None:     # 부모 없는 채로 보이면 따로 창이 떴다 사라짐
                t.setParent(self.tile_flow)
            t.setVisible(t in tiles)
        self.tile_flow.set_cards(tiles); self.tile_flow.setVisible(bool(tiles))
        any_vis = bool(tiles)
        rows = []
        for fname, fi, boxes, item in self.fr_sections:
            sec_any = False
            for head, flow, mem, cards, mc, title in boxes:
                show_sec = flat or (loc is not None and loc[0] == fname and loc[1] == title)
                n = 0
                for card in cards:
                    if card.char not in self.picks:
                        card.hide(); continue
                    ok = self._match(card, q, mode)
                    sec_any = sec_any or ok
                    ok = ok and show_sec
                    card.setVisible(ok)
                    n += ok
                    if ok:
                        rows.append(card)
                head.setVisible(n > 0 and (flat or len(boxes) > 1 or True)); flow.setVisible(n > 0)
                flow.relayout(force=True)
                any_vis = any_vis or n > 0
            item.setHidden(bool(q) and not sec_any)
        self.pick_none.setVisible(not any_vis)
        self.pick_scroll.verticalScrollBar().setValue(0)
        if flat:
            self._crumbs("찾은 친구" if q else {"picked": "고른 친구만", "fav": "★ 즐겨찾기", "multi": "모습 여러 개", "big": "LD·MMD"}.get(mode, ""))
        else:
            self._crumbs()
        # 이 폴더 도구 (친구 카드가 보이는 폴더에서만)
        mem = self.loc_members()
        has_cards = bool(mem) and not tiles
        self.loc_all.setVisible(has_cards and flat)              # 폴더 안에서는 제목 옆 '모두 선택'을 씀
        if self.loc_mon is not None:
            self.loc_mon.setVisible(has_cards)
            if has_cards:
                vals = {self.char_mon.get(c, "") for c in mem}
                self.loc_mon.setCurrentIndex(max(0, self.loc_mon.findData(vals.pop())) if len(vals) == 1 else 0)
        self.right.setCurrentIndex(1 if self.view_kind == "list" else 0)
        if self.view_kind == "list":
            self._fill_det(tiles, rows)
        self.group_labels()

    def loc_members(self):
        """지금 보이는 친구들 (폴더 안 또는 찾은 결과)"""
        return [c for c, card in self.picks.items() if not card.isHidden() and card.isVisibleTo(self.pick_scroll.widget())] \
            if self.view_kind == "icon" else [c for c in getattr(self, "_det_chars", [])]

    def loc_toggle_all(self):
        self.group_toggle(self.loc_members())
        if self.view_kind == "list":
            self.pick_filter()

    # 목록 보기
    def _fill_det(self, tiles, cards):
        from PyQt5.QtWidgets import QTreeWidgetItem
        from PyQt5.QtGui import QIcon
        self.det.blockSignals(True); self.det.setSortingEnabled(False); self.det.clear()
        for t in tiles:
            on = sum(1 for c in t.members if c in self.picks and self.picks[c].isChecked())
            it = QTreeWidgetItem(["📁 " + t.name_, f"{len(t.members)}명" + (f" · {on}명 고름" if on else ""), "", ""])
            it.setData(0, Qt.UserRole, ("loc", t.loc))
            f = it.font(0); f.setBold(True); it.setFont(0, f)
            self.det.addTopLevelItem(it)
        self._det_chars = []
        for card in cards:
            c = card.char
            it = QTreeWidgetItem([card.text(), self.char_where.get(c, ""), str(len(self.app.outfits.get(c, {})) or 1),
                                  short_mon(self.char_mon.get(c, "")) or "기본"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Checked if card.isChecked() else Qt.Unchecked)
            pm = thumb(self.app, c)
            if not pm.isNull():
                it.setIcon(0, QIcon(pm))
            it.setData(0, Qt.UserRole, ("char", c))
            self.det.addTopLevelItem(it)
            self._det_chars.append(c)
        self.det.setSortingEnabled(True); self.det.blockSignals(False)

    def _det_changed(self, it, col):
        kind, v = it.data(0, Qt.UserRole) or (None, None)
        if kind == "char" and col == 0 and v in self.picks:
            self.picks[v].setChecked(it.checkState(0) == Qt.Checked)

    def _det_open(self, it, _col):
        kind, v = it.data(0, Qt.UserRole) or (None, None)
        if kind == "loc":
            self.go(v)
        elif kind == "char":
            self.open_char_detail(v)

    def pick_jump(self, item):
        """예전: 작품 목록 누르기"""
        for fname, fi, boxes, it in self.fr_sections:
            if it is item:
                self.view_mode = "all"
                for b in self.chip_group.buttons():
                    b.setChecked(b.text() == "전체")
                self.go((fname, None))
                return

    def group_labels(self):
        for mem, bt in getattr(self, "group_btns", []):
            full = all(self.picks[c].isChecked() for c in mem if c in self.picks)
            bt.setText("모두 해제" if full else "모두 고르기")
        for fname, fi, boxes, item in getattr(self, "fr_sections", []):
            cs = [card for b in boxes for card in b[3] if card.char in self.picks]
            fi.set_count(sum(cd.isChecked() for cd in cs), len(cs))
            for b in boxes:
                gi = self.tree_items.get((fname, b[5]))
                ms = [cd for cd in b[3] if cd.char in self.picks]
                on = sum(cd.isChecked() for cd in ms)
                if gi is not None:
                    _TreeBadge(gi, "📁 " + b[5]).set_count(on, len(ms))
                t = self.tiles.get((fname, b[5]))
                if t is not None:
                    t.set_count(on, len(ms))
            t = self.tiles.get((fname, None))
            if t is not None:
                t.set_count(sum(cd.isChecked() for cd in cs), len(cs))
        if hasattr(self, "tree_root"):
            tot = [cd for cd in self.picks.values()]
            _TreeBadge(self.tree_root, "📂 모든 친구").set_count(sum(cd.isChecked() for cd in tot), len(tot))
        if hasattr(self, "loc_all"):
            mem = self.loc_members()
            full = bool(mem) and all(self.picks[c].isChecked() for c in mem if c in self.picks)
            self.loc_all.setText("찾은 친구 모두 해제" if full else "찾은 친구 모두 고르기")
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
        if self.view_kind == "list":
            self.pick_filter()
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
