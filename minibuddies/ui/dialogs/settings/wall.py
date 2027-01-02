"""환경설정 › 배경화면 — 디스플레이 · 큰 썸네일 격자 · 오른쪽 자세히 (바꾸면 바로 반영)"""

import os

from PyQt5.QtCore import QSize, Qt, QTimer
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (
    QButtonGroup, QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem, QPushButton, QSizePolicy, QSlider, QSpinBox,
    QVBoxLayout, QWidget, QMenu, QWidgetAction,
)
from minibuddies.ui import theme as th
from minibuddies.ui.flow import FlowLayout

from minibuddies.runtime import BASE
from minibuddies.wallpaper import library as lib

TYPE_NAME = {"video": "동영상", "image": "그림", "gif": "GIF", "web": "웹", "scene": "장면", "application": "앱"}
TW, TH = 168, 105
WALL_QSS = """
QFrame#disp{background:#2a2f36;border:2px solid #f0d6e2;border-radius:9px;}
QFrame#disp[on="true"]{border:2px solid #e86a9b;}
QLabel#dlab{background:rgba(0,0,0,150);color:white;font-size:8pt;padding:1px 6px;border-bottom-right-radius:6px;}
QListWidget#wgrid{background:transparent;border:none;}
QListWidget#wgrid::item{border-radius:10px;padding:2px;color:#4a3a44;}
QListWidget#wgrid::item:selected{background:#ffd6ea;color:#7a2350;}
QFrame#wdet{background:white;border:1px solid #f3c6d8;border-radius:12px;}
QLabel#tag{background:#fbe3ee;color:#8a3a5e;border-radius:7px;padding:1px 7px;font-size:8.5pt;}
QLabel#tagok{background:#e4f6ec;color:#2f7a52;border-radius:7px;padding:1px 7px;font-size:8.5pt;}
QPushButton#chip{border:1px solid #f0c3d6;background:white;color:#9a4d6e;border-radius:12px;padding:3px 11px;min-height:0;}
QPushButton#chip:checked{background:#cf3f76;color:white;border-color:#cf3f76;}
"""


def _ph(text, w=TW, h=TH):
    pm = QPixmap(w, h); pm.fill(QColor("#e9c7e8"))
    p = QPainter(pm); p.setPen(QColor("white")); f = p.font(); f.setBold(True); p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, text); p.end()
    return pm


def _cover(path, w=TW, h=TH):
    pm = QPixmap(path) if path and os.path.exists(path) else QPixmap()
    if pm.isNull():
        return None
    pm = pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    return pm.copy((pm.width() - w) // 2, (pm.height() - h) // 2, w, h)


_TAIL = {"ld", "mmd", "제미니", "gem", "sd"}


def _friend_names(app):
    """고른 친구 이름들 → 배경 제목에서 찾을 말 ("도로시 제미니"·"마리안 LD" → "도로시"·"마리안")"""
    out = set()
    for c in list(getattr(app, "team", None) or []):
        ent = (app.chars or {}).get(c) or {}
        labs = [ent.get("label") or ""]
        for of in ((getattr(app, "outfits", None) or {}).get(c) or {}).values():
            labs.append((of or {}).get("label") or "")
        for lab in labs:
            w = [x for x in lab.replace("(", " ").replace(")", " ").split() if x]
            while len(w) > 1 and w[-1].lower() in _TAIL:
                w.pop()
            if w:
                out.add(" ".join(w))
    return [n for n in out if len(n) >= 2]


class DropList(QListWidget):
    """파일을 끌어다 놓으면 내 배경에 더함"""

    def __init__(self, on_files):
        super().__init__()
        self.on_files = on_files
        self.setAcceptDrops(True)

    def dragEnterEvent(self, e):
        e.acceptProposedAction() if e.mimeData().hasUrls() else super().dragEnterEvent(e)

    def dragMoveEvent(self, e):
        e.acceptProposedAction() if e.mimeData().hasUrls() else super().dragMoveEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasUrls():
            self.on_files([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
            e.acceptProposedAction()
        else:
            super().dropEvent(e)


class WallpaperTab:
    def tab_wall(self):
        app = self.app
        self.wsel_mon = None
        self.wq = ""
        self.wtype = "all"
        w = QWidget(); w.setStyleSheet(WALL_QSS); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0)
        # 상태
        st = QHBoxLayout()
        self.w_status = QLabel(); self.w_status.setWordWrap(True); st.addWidget(self.w_status, 1)
        self.w_install = QPushButton("부품 설치"); self.w_install.clicked.connect(lambda: app.usage_install())
        st.addWidget(self.w_install)
        self.w_on = QCheckBox("배경화면 쓰기"); self.w_on.setChecked(bool(app.wcfg().get("on")))
        self.w_on.toggled.connect(self.wall_toggle); st.addWidget(self.w_on)
        v.addLayout(st)
        # 디스플레이
        dbox = QGroupBox("디스플레이"); dl = QVBoxLayout(dbox)
        top = QHBoxLayout()
        self.w_mode = QComboBox()
        for k, lab in (("each", "모니터마다 따로"), ("span", "여러 모니터에 이어서 한 장 (분할)"), ("dup", "모든 모니터 같은 배경 (복제)")):
            self.w_mode.addItem(lab, k)
        self.w_mode.setCurrentIndex(max(0, self.w_mode.findData(app.wcfg().get("mode", "each"))))
        self.w_mode.activated.connect(self.wall_mode)
        top.addWidget(self.w_mode); top.addStretch(1)
        offb = QPushButton("이 모니터 배경 끄기"); offb.clicked.connect(lambda: self.wall_do_off()); top.addWidget(offb)
        dl.addLayout(top)
        self.w_disp_row = QHBoxLayout(); dl.addLayout(self.w_disp_row)
        v.addWidget(dbox)
        # 찾기 막대
        bar = FlowLayout(6)
        self.w_search = QLineEdit(); self.w_search.setPlaceholderText("🔍 배경 이름·태그로 찾기"); self.w_search.setClearButtonEnabled(True)
        self.w_search.textChanged.connect(lambda t: (setattr(self, "wq", t), self.wall_filter()))
        self.w_search.setMinimumWidth(th.px(240)); bar.addWidget(self.w_search)
        self.w_sort = QComboBox()
        for k, lab in (("new", "최신 순"), ("old", "오래된 순"), ("name", "이름 순"), ("src", "출처 순"), ("char", "내 친구 나오는 배경 먼저")):
            self.w_sort.addItem(lab, k)
        self.w_sort.setCurrentIndex(max(0, self.w_sort.findData(app.wcfg().get("sort", "new"))))
        self.w_sort.activated.connect(lambda _i: (app.wcfg().__setitem__("sort", self.w_sort.currentData()), app.save_cfg(), self.wall_fill()))
        bar.addWidget(self.w_sort)
        for lab, fn in (("+ 파일", self.wall_add_files), ("+ 폴더", self.wall_add_folder), ("📁 폴더 관리", self.wall_folders_menu),
                        ("↻", lambda: self.wall_fill(True))):
            b = QPushButton(lab); b.clicked.connect(fn); bar.addWidget(b)
        v.addLayout(bar)
        chips = QHBoxLayout(); self.w_chips = QButtonGroup(w)
        for k, lab in (("all", "전체"), ("video", "동영상"), ("image", "그림·GIF"), ("web", "웹"), ("scene", "장면")):
            b = QPushButton(lab); b.setObjectName("chip"); b.setCheckable(True); b.setChecked(k == "all"); b.setMinimumHeight(26)
            b.clicked.connect(lambda _=False, k=k: (setattr(self, "wtype", k), self.wall_filter()))
            self.w_chips.addButton(b); chips.addWidget(b)
        chips.addStretch(1); v.addLayout(chips)
        # 격자 + 자세히
        body = QHBoxLayout()
        self.w_grid = DropList(self.wall_files_dropped); self.w_grid.setObjectName("wgrid")
        self.w_grid.setViewMode(QListView.IconMode); self.w_grid.setIconSize(QSize(TW, TH)); self.w_grid.setGridSize(QSize(TW + 14, TH + 40))
        self.w_grid.setResizeMode(QListView.Adjust); self.w_grid.setMovement(QListView.Static); self.w_grid.setWordWrap(True)
        self.w_grid.setUniformItemSizes(True); self.w_grid.setMinimumHeight(330)
        self.w_grid.itemClicked.connect(self.wall_pick)
        self.w_grid.currentItemChanged.connect(lambda cur, _p: cur and self.wall_detail(cur.data(Qt.UserRole)))
        body.addWidget(self.w_grid, 1)
        from PyQt5.QtWidgets import QScrollArea
        self.w_det = QFrame(); self.w_det.setObjectName("wdet")
        self.w_det_l = QVBoxLayout(self.w_det)
        det_sa = QScrollArea(); det_sa.setWidgetResizable(True); det_sa.setWidget(self.w_det)
        det_sa.setFixedWidth(th.px(300)); det_sa.setMinimumHeight(420); det_sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.w_det.setMaximumWidth(th.px(284))                     # 내용이 길어도 칸 폭 안에서 줄어들게 (오른쪽이 잘리지 않게)
        self.w_grid.setMinimumHeight(420)
        body.addWidget(det_sa)
        v.addLayout(body, 1)
        # 재생 · 자동 바꾸기
        wc = app.wcfg()
        pbox = QGroupBox("재생"); pf = QVBoxLayout(pbox)
        for key, lab in (("mouse", "바탕화면 클릭·마우스를 웹 배경에 넘겨주기"), ("pause_fullscreen", "게임·전체화면 창이 있으면 그 모니터 배경 멈추기"),
                         ("pause_covered", "최대화한 창에 가려지면 그 모니터 배경 멈추기 (가벼워짐)"),
                         ("pause_battery", "노트북 배터리로 쓸 때 멈추기")):
            cb = QCheckBox(lab); cb.setChecked(bool(wc.get(key, key == "pause_covered"))); cb.toggled.connect(lambda on, k=key: self.wall_cfg(k, on)); pf.addWidget(cb)
        fr = FlowLayout(9); fr.addWidget(QLabel("웹·장면 배경 부드러움"))
        fps = self.wall_fps_cb = QComboBox()
        for n, lab in ((15, "15fps (아주 가볍게)"), (24, "24fps"), (30, "30fps (추천)"), (60, "60fps (부드럽게)"), (0, "제한 없음")):
            fps.addItem(lab, n)
        cur = int(wc.get("fps", 30) or 0); fps.setCurrentIndex(max(0, fps.findData(cur)))
        fps.currentIndexChanged.connect(lambda i, c=fps: (app.wall_set_fps(c.itemData(i)), self.wall_status()))
        fr.addWidget(fps); fr.addWidget(QLabel("낮을수록 그래픽카드를 덜 써요 · 동영상 배경은 그대로"))
        pf.addLayout(fr)
        v.addWidget(pbox)
        rbox = QGroupBox("자동 바꾸기"); rf = FlowLayout(12); rbox.setLayout(rf); rf.setContentsMargins(10, 8, 10, 8)
        rot = QCheckBox("정해진 시간마다 다른 배경으로"); rot.setChecked(bool(wc.get("rotate"))); rot.toggled.connect(lambda on: self.wall_cfg("rotate", on))
        rf.addWidget(rot)
        mins = QSpinBox(); mins.setRange(5, 1440); mins.setSuffix(" 분마다"); mins.setValue(int(wc.get("rotate_min", 60)))
        mins.valueChanged.connect(lambda x: self.wall_cfg("rotate_min", int(x))); rf.addWidget(mins)
        mt = QCheckBox("고른 친구와 어울리는 배경 먼저"); mt.setChecked(bool(wc.get("match", True))); mt.toggled.connect(lambda on: self.wall_cfg("match", on))
        rf.addWidget(mt)
        nxt = QPushButton("아무거나"); nxt.clicked.connect(lambda: (app.wall_undoable(lambda: app.wall_random(self.wsel_mon if app.wcfg().get("mode") == "each" else None)), self.wall_disp()))
        rf.addWidget(nxt)
        v.addWidget(rbox)
        QTimer.singleShot(0, lambda: self.wall_fill())
        return w

    # ── 상태·디스플레이 ──
    def wall_status(self):
        app = self.app
        ready = app.usage_ready()
        items = getattr(app, "wall_items", [])
        n_f = sum(1 for it in items if it["src"] == "folder"); n_my = len(items) - n_f
        nf = len(app.wcfg().get("folders") or [])
        txt = ("<b>동영상·그림·GIF·웹 배경을 펫이 직접 틀어요.</b><br>"
               + f"내 배경 {n_my}개" + (f" + 더한 폴더 {nf}곳에서 {n_f}개" if nf else " · '+ 폴더'로 배경 폴더를 더할 수 있어요"))
        if lib.engine_assets_ready(BASE):
            txt += "<br>장면 배경 효과·파티클 부품: <b>펫 안에 있음</b> — 월페이퍼 엔진을 지워도 장면 배경이 돌아가요 (받은 배경 파일은 지우면 같이 없어지니 그대로 두세요)"
        elif getattr(app, "wall_importing", False):
            txt += "<br>장면 배경 부품을 펫 안으로 가져오는 중…"
        if not ready:
            txt += "<br><span style='color:#c8467e'>배경을 틀려면 작은 브라우저 부품(pywebview)을 한 번 설치해야 해요 →</span>"
        self.w_status.setText(txt)
        self.w_install.setVisible(not ready)

    def wall_disp(self):
        app = self.app
        while self.w_disp_row.count():
            it = self.w_disp_row.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        wc = app.wcfg()
        mons = app.wall_monitors()
        if self.wsel_mon not in [m[0] for m in mons]:
            self.wsel_mon = mons[0][0] if mons else None
        for name, lab, res in mons:
            iid = wc["mon"].get(name) if wc.get("mode") == "each" else (wc.get("span") if wc.get("mode") == "span" else wc["mon"].get(mons[0][0]))
            item = app.wall_item(iid) if iid else None
            f = QFrame(); f.setObjectName("disp"); f.setFixedSize(220, 128)
            f.setProperty("on", wc.get("mode") != "each" or name == self.wsel_mon)
            f.setCursor(Qt.PointingHandCursor)
            pic = QLabel(f); pic.setGeometry(2, 2, 216, 124); pic.setAlignment(Qt.AlignCenter)
            cov = _cover(item.get("preview") or (item["path"] if item and item["type"] in ("image", "gif") else ""), 216, 124) if item else None
            if cov is not None:
                pic.setPixmap(cov)
            else:
                pic.setText(TYPE_NAME.get(item["type"], "") if item else "원래 배경 (펫 배경 없음)"); pic.setStyleSheet("color:white;")
            if item and not wc.get("on"):
                pic.setGraphicsEffect(None)
                off = QLabel("꺼짐", f); off.setStyleSheet("background:rgba(0,0,0,150);color:white;padding:2px 8px;border-radius:6px;"); off.move(170, 6); off.adjustSize()
            tl = QLabel(f, objectName="dlab"); tl.setText(f"{lab} · {res}"); tl.move(2, 2); tl.adjustSize()
            if tl.width() > 214:                                 # 칸보다 길면 … 로 줄임
                tl.setText(tl.fontMetrics().elidedText(f"{lab} · {res}", Qt.ElideRight, 200)); tl.setFixedWidth(th.px(214))
            tl.setToolTip(f"{lab} · {res}")
            skey = "*span*" if wc.get("mode") == "span" else name      # 한 장으로 걸치기면 소리는 하나
            mute = bool(wc["mute"].get(skey))
            v = app.wall_vol(skey)
            sb = QPushButton(("🔇" if mute or not v else "🔊") + ("" if mute else f" {v}"), f); sb.setGeometry(6, 98, 54, 24)
            sb.setToolTip("이 화면 소리 — 누르면 크기 조절")
            sb.setStyleSheet("font-size:8pt;padding:0;")
            sb.clicked.connect(lambda _=False, k=skey, b=sb: self.wall_vol_menu(k, b))
            if item:
                nm = QLabel(f); nm.setStyleSheet("color:white;font-size:8pt;background:rgba(0,0,0,110);padding:0 4px;")
                nm.setText(nm.fontMetrics().elidedText(item["title"], Qt.ElideRight, 140)); nm.setToolTip(item["title"])
                nm.setMaximumWidth(th.px(150)); nm.move(64, 104); nm.adjustSize()
            f.mousePressEvent = lambda e, n=name: self._wall_pick_mon(n)   # 이벤트 함수는 None 을 돌려줘야 함 (튜플이면 PyQt 가 프로그램을 끔)
            self.w_disp_row.addWidget(f)
        self.w_disp_row.addStretch(1)

    def _wall_pick_mon(self, n):
        self.wsel_mon = n
        self.wall_disp()

    def wall_vol_menu(self, key, btn):
        """화면(모니터)마다 소리 크기 — 칸의 🔊 누르면 뜨는 작은 막대"""
        app = self.app
        m = QMenu(self)
        box = QWidget(); hl = QHBoxLayout(box); hl.setContentsMargins(10, 6, 10, 6)
        sl = QSlider(Qt.Horizontal); sl.setRange(0, 100); sl.setFixedWidth(th.px(160))
        sl.setValue(app.wall_vol(key))
        lab = QLabel(f"{sl.value()}%"); lab.setFixedWidth(th.px(40))
        mt = QPushButton("🔇" if app.wcfg()["mute"].get(key) else "🔈"); mt.setFixedWidth(th.px(34)); mt.setToolTip("음소거")

        def changed(v):
            lab.setText(f"{v}%"); app.wall_set_vol(key, v)
        sl.valueChanged.connect(changed)
        mt.clicked.connect(lambda: (app.wall_mute(key, not app.wcfg()["mute"].get(key)), m.close()))
        hl.addWidget(mt); hl.addWidget(sl); hl.addWidget(lab)
        wa = QWidgetAction(m); wa.setDefaultWidget(box); m.addAction(wa)
        m.aboutToHide.connect(lambda: QTimer.singleShot(0, self.wall_disp))
        m.exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    # ── 격자 ──
    def wall_fill(self, rescan=False):
        app = self.app
        items = list(app.wall_scan(force=rescan))
        key = self.w_sort.currentData()
        if key in ("new", "old"):                       # 받은(더한) 때 기준
            items.sort(key=lambda it: (it.get("mtime", 0), it["title"].lower()), reverse=(key == "new"))
        elif key == "src":
            items.sort(key=lambda it: (it["src"] != "my", it["title"].lower()))
        elif key == "char":
            names = _friend_names(app)
            items.sort(key=lambda it: (not lib.mentions(it, names), it["title"].lower()))
        else:
            items.sort(key=lambda it: it["title"].lower())
        self.w_grid.clear()
        add = QListWidgetItem(QIcon(_ph("+ 동영상·GIF·그림\n끌어다 놓기")), "파일로 배경 만들기")
        add.setData(Qt.UserRole, "__add__"); self.w_grid.addItem(add)
        self.w_items = {}
        for it in items:
            li = QListWidgetItem(QIcon(_ph(TYPE_NAME.get(it["type"], ""))), it["title"])
            li.setData(Qt.UserRole, it["id"]); li.setToolTip(f"{it['title']}\n{TYPE_NAME.get(it['type'], '')} · {'📁 ' + os.path.basename(os.path.dirname(it['folder'].rstrip(chr(92) + '/'))) if it['src'] == 'folder' else '내 배경'}")
            self.w_grid.addItem(li); self.w_items[it["id"]] = (it, li)
        self._wall_thumb_q = list(self.w_items.values())
        QTimer.singleShot(0, self._wall_thumbs)
        self.wall_status(); self.wall_disp(); self.wall_filter()
        cur = app.wcfg()["mon"].get(self.wsel_mon) if self.wsel_mon else None
        self.wall_detail(cur if cur in self.w_items else (items[0]["id"] if items else None))

    def _wall_thumbs(self):
        """썸네일은 조금씩 나눠서 (배경이 수백 개라도 창이 안 멈추게)"""
        q = getattr(self, "_wall_thumb_q", [])
        for _ in range(12):
            if not q:
                return
            it, li = q.pop(0)
            src = it.get("preview") or (it["path"] if it["type"] in ("image", "gif") else "")
            pm = _cover(src)
            if pm is not None:
                try:
                    li.setIcon(QIcon(pm))
                except RuntimeError:
                    return
        QTimer.singleShot(15, self._wall_thumbs)

    def wall_filter(self):
        q = self.wq.strip().lower()
        for i in range(self.w_grid.count()):
            li = self.w_grid.item(i); iid = li.data(Qt.UserRole)
            if iid == "__add__":
                continue
            it = self.w_items[iid][0]
            ok = (self.wtype == "all" or it["type"] == self.wtype or (self.wtype == "image" and it["type"] in ("image", "gif")))
            ok = ok and (not q or q in (it["title"] + " " + " ".join(it["tags"])).lower())
            li.setHidden(not ok)

    def wall_pick(self, li):
        iid = li.data(Qt.UserRole)
        if iid == "__add__":
            return self.wall_add_files()
        self.wall_apply(iid)

    def wall_apply(self, iid, all_mons=False):
        app = self.app
        mon = "*all*" if all_mons else (self.wsel_mon or "")
        app.wall_undoable(lambda: app.wall_set(mon, iid))
        if not self.w_on.isChecked():
            self.w_on.blockSignals(True); self.w_on.setChecked(True); self.w_on.blockSignals(False)
        self.wall_disp(); self.wall_status()

    # ── 자세히 ──
    def wall_detail(self, iid):
        lay = self.w_det_l
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
            elif it.layout():
                self._clear(it.layout())
        if not iid or iid not in getattr(self, "w_items", {}):
            lay.addWidget(QLabel("배경을 고르면 자세히 보여요")); lay.addStretch(1); return
        app = self.app
        it = self.w_items[iid][0]
        big = QLabel(); big.setFixedSize(256, 160); big.setMinimumHeight(160); big.setAlignment(Qt.AlignCenter)
        cov = _cover(it.get("preview") or (it["path"] if it["type"] in ("image", "gif") else ""), 256, 160)
        big.setPixmap(cov if cov is not None else _ph(TYPE_NAME.get(it["type"], ""), 256, 160))
        lay.addWidget(big)
        t = QLabel(f"<b>{it['title']}</b>"); t.setWordWrap(True); lay.addWidget(t)
        src = QLabel(); src.setStyleSheet("color:#a08494;")
        full = ("📁 " + it["folder"]) if it["src"] == "folder" else "📁 내 배경"
        src.setText(src.fontMetrics().elidedText(full, Qt.ElideMiddle, 250)); src.setToolTip(full)   # 긴 경로는 가운데를 … 로 (칸 밖으로 안 넘치게)
        lay.addWidget(src)
        if it["type"] in ("scene", "application"):
            play = "펫이 그림 (정지 + 마우스 깊이감)" if it["type"] == "scene" else "미리보기 그림으로"
            click = "마우스 따라 깊이감" if it["type"] == "scene" else "아직 안 됨"
        else:
            play = "펫이 재생"
            props = it.get("props") or {}
            click = "됨" if it["type"] == "web" else "없음"
            if any("mouse" in k.lower() or "parallax" in k.lower() for k in props):
                click = "마우스 따라 움직임"
        tags = QHBoxLayout(); tags.setSpacing(4)
        tags2 = QHBoxLayout(); tags2.setSpacing(4)                        # 두 줄로 (한 줄이면 칸 밖으로 넘침)
        for i, (txt, ok) in enumerate(((TYPE_NAME.get(it["type"], it["type"]), False), (play, False),
                                       ("클릭·반응: " + click, click not in ("없음", "아직 안 됨")))):
            lb = QLabel(txt); lb.setObjectName("tagok" if ok else "tag"); (tags if i < 2 else tags2).addWidget(lb)
        tags.addStretch(1); lay.addLayout(tags); tags2.addStretch(1); lay.addLayout(tags2)
        btns = QHBoxLayout()
        mode = app.wcfg().get("mode", "each")
        b1 = QPushButton("모든 모니터에 틀기" if mode != "each" else f"이 모니터에 틀기"); b1.setDefault(True)
        b1.clicked.connect(lambda: self.wall_apply(iid)); btns.addWidget(b1)
        if mode == "each" and len(app.wall_monitors()) > 1:
            b2 = QPushButton("모든 모니터"); b2.clicked.connect(lambda: self.wall_apply(iid, True)); btns.addWidget(b2)
        lay.addLayout(btns)
        # 이 배경 설정
        wc = app.wcfg()
        g = QGridLayout(); r = 0
        g.addWidget(QLabel("<b style='color:#c23f72'>이 배경 설정</b>"), r, 0, 1, 2); r += 1
        if it["type"] in ("video", "web"):
            g.addWidget(QLabel("소리"), r, 0)
            g.addWidget(QLabel("<span style='color:#888'>위 화면 칸의 🔊 에서 화면마다 따로</span>"), r, 1); r += 1
        if it["type"] in ("video",):
            sp = QDoubleSpinBox(); sp.setRange(0.25, 2.0); sp.setSingleStep(0.25); sp.setSuffix(" 배"); sp.setValue(float(wc["speed"].get(iid, 1.0)))
            sp.valueChanged.connect(lambda x: self.wall_item_cfg(iid, "speed", float(x)))
            g.addWidget(QLabel("재생 속도"), r, 0); g.addWidget(sp, r, 1); r += 1
        props = {k: p for k, p in (it.get("props") or {}).items()
                 if isinstance(p, dict) and k != "schemecolor" and p.get("type") in ("bool", "slider", "combo", "color", "textinput")}
        if props and it["type"] == "web":
            g.addWidget(QLabel("<b style='color:#c23f72'>이 배경의 설정</b>"), r, 0, 1, 2); r += 1
            cur = dict(lib.default_props(it)); cur.update(wc["props"].get(iid) or {})
            for k, p in list(props.items())[:14]:
                lab = QLabel(str(p.get("text") or k).replace("ui_browse_properties_", "")); lab.setWordWrap(True)
                wdg = self._prop_widget(iid, k, p, cur.get(k))
                if wdg is not None:
                    g.addWidget(lab, r, 0); g.addWidget(wdg, r, 1); r += 1
        lay.addLayout(g)
        lay.addStretch(1)

    def _prop_widget(self, iid, key, p, val):
        t = p.get("type")
        if t == "bool":
            w = QCheckBox(); w.setChecked(bool(val)); w.toggled.connect(lambda on: self.wall_prop(iid, key, bool(on))); return w
        if t == "slider":
            w = QDoubleSpinBox(); lo, hi = float(p.get("min", 0)), float(p.get("max", 100))
            w.setRange(lo, hi); w.setDecimals(0 if float(p.get("step", 1) or 1) >= 1 else 2); w.setSingleStep(float(p.get("step", 1) or 1))
            w.setValue(float(val if val is not None else lo)); w.valueChanged.connect(lambda x: self.wall_prop(iid, key, x)); return w
        if t == "combo":
            w = QComboBox()
            for o in p.get("options") or []:
                w.addItem(str(o.get("label", o.get("value"))), o.get("value"))
            w.setCurrentIndex(max(0, w.findData(val))); w.activated.connect(lambda _i: self.wall_prop(iid, key, w.currentData())); return w
        if t == "color":
            w = QPushButton("색 고르기")
            def pick():
                try:
                    r, g_, b = [float(x) for x in str(val or "1 1 1").split()[:3]]
                except Exception:
                    r = g_ = b = 1.0
                c = QColorDialog.getColor(QColor.fromRgbF(r, g_, b), self)
                if c.isValid():
                    self.wall_prop(iid, key, f"{c.redF():.3f} {c.greenF():.3f} {c.blueF():.3f}")
            w.clicked.connect(pick); return w
        if t == "textinput":
            w = QLineEdit(str(val or "")); w.editingFinished.connect(lambda: self.wall_prop(iid, key, w.text())); return w
        return None

    @staticmethod
    def _clear(layout):
        while layout.count():
            it = layout.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
            elif it.layout():
                WallpaperTab._clear(it.layout())

    # ── 값 저장 (바로 반영) ──
    def wall_cfg(self, key, val, replay=False):
        self.app.wcfg()[key] = val; self.app.save_cfg()
        if replay:
            self.app.wall_apply_all()
        self.wall_status()

    def wall_item_cfg(self, iid, key, val, live=None):
        wc = self.app.wcfg()
        wc[key][iid] = val; self.app.save_cfg()
        self._wall_replay(iid, live, val)

    def wall_prop(self, iid, key, val):
        wc = self.app.wcfg()
        wc["props"].setdefault(iid, {})[key] = val; self.app.save_cfg()
        self._wall_replay(iid)

    def _wall_replay(self, iid, live=None, val=None):
        """그 배경을 틀고 있는 모니터에 다시 보냄 (소리는 끊기지 않게 바로)"""
        app = self.app; wc = app.wcfg()
        if not wc.get("on"):
            return
        mons = [m for m, cur in wc["mon"].items() if cur == iid] + (["*span*"] if wc.get("span") == iid and wc.get("mode") == "span" else [])
        for m in mons:
            if live == "volume":
                app.wall_send(cmd="volume", mon=m, value=0 if wc["mute"].get(m) else int(val))
        if live != "volume":
            if not hasattr(self, "_wall_deb"):
                self._wall_deb = QTimer(self); self._wall_deb.setSingleShot(True); self._wall_deb.timeout.connect(app.wall_apply_all)
            self._wall_deb.start(600)

    def wall_toggle(self, on):
        app = self.app
        if on:
            app.wcfg()["on"] = True; app.save_cfg(); app.wall_apply_all()
        else:
            app.wall_off()
        self.wall_disp()

    def wall_mode(self, _i):
        app = self.app
        app.wcfg()["mode"] = self.w_mode.currentData(); app.save_cfg()
        if app.wcfg().get("on"):
            for m, _l, _r in app.wall_monitors():
                app.wall_send(cmd="off", mon=m)
            app.wall_send(cmd="off", mon="*span*")
            app.wall_apply_all()
        self.wall_disp()
        cur = self.w_grid.currentItem()
        if cur:
            self.wall_detail(cur.data(Qt.UserRole))

    def wall_do_off(self):
        app = self.app
        if app.wcfg().get("mode") == "each" and self.wsel_mon:
            app.wall_off(self.wsel_mon)
        else:
            app.wall_off()
        self.wall_disp()

    # ── 파일 더하기 ──
    def wall_files_dropped(self, paths):
        added = 0
        last = None
        for p in paths:
            try:
                it = lib.add_file(BASE, p)
            except Exception:
                it = None
            if it:
                added += 1; last = it["id"]
        if added:
            self.wall_fill(True)
            if last:
                self.wall_apply(last)

    def wall_add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "배경으로 쓸 파일", "", "동영상·그림 (*.mp4 *.webm *.mov *.mkv *.m4v *.gif *.png *.jpg *.jpeg *.bmp *.webp)")
        if fs:
            self.wall_files_dropped(fs)

    def wall_folders_menu(self):
        """더한 폴더 보기·빼기"""
        from PyQt5.QtWidgets import QMenu
        from PyQt5.QtGui import QCursor
        fl = self.app.wcfg().setdefault("folders", [])
        m = QMenu(self)
        if not fl:
            a = m.addAction("더한 폴더가 없어요"); a.setEnabled(False)
        for d in list(fl):
            sub = m.addMenu("📁 " + d)
            sub.addAction("목록에서 빼기 (파일은 그대로)", lambda d=d: (fl.remove(d), self.app.save_cfg(), self.wall_fill(True)))
            sub.addAction("탐색기로 열기", lambda d=d: os.startfile(d) if hasattr(os, "startfile") else None)
        m.addSeparator(); m.addAction("+ 폴더 더하기…", self.wall_add_folder)
        m.addAction("장면 배경 부품 다시 가져오기", lambda: self.app.wall_engine_import(force=True))
        m.addAction("창작마당 배경을 펫 폴더로 옮기기", self.wall_move_ws)
        m.exec_(QCursor.pos())

    def wall_move_ws(self):
        app = self.app
        if getattr(app, "wall_moving", False):
            return
        for m in [x[0] for x in app.wall_monitors()] + ["*span*"]:
            app.wall_send(cmd="off", mon=m)                # 틀고 있는 파일은 못 옮기니 잠깐 끔
        self.w_status.setText("창작마당 배경을 펫 폴더로 옮기는 중…")
        QTimer.singleShot(2000, lambda: app.wall_move_workshop(then=lambda: (app.wall_apply_all(), self.wall_fill(True))))

    def wall_add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "배경 폴더 더하기 (안의 동영상·그림·웹 배경을 목록에)")
        if d:
            fl = self.app.wcfg().setdefault("folders", [])
            if d not in fl:
                fl.append(d); self.app.save_cfg()
            self.wall_fill(True)
