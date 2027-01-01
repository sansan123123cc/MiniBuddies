"""환경설정 › 위젯 — 위젯 고르기(갤러리) · 둔 위젯 목록 · 모두 잠그기. 바꾸면 바로 반영 (확인 안 눌러도 됨)"""

from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
    QWidget,
)

from minibuddies.widgets import desk

ICON = {"clock": "🕒", "calendar": "📅", "weather": "⛅", "sys": "🖥", "memo": "📝", "todo": "✅", "dday": "🎯",
        "music": "🎵", "friend": "🖼", "alarm": "⏰", "launcher": "🚀"}
LAYER = {"desk": "바탕화면", "normal": "보통", "top": "맨 위"}

QSS = """
QFrame#wcard{background:white;border:1.5px solid #f3d3e1;border-radius:12px;}
QFrame#wcard:hover{border-color:#e86a9b;}
QLabel#wic{font-size:22pt;}
QLabel#wnm{font-weight:bold;color:#4a3a44;}
QLabel#wds{color:#8a7080;font-size:8.5pt;}
QFrame#wrow{background:white;border:1px solid #f3d3e1;border-radius:10px;}
"""


class WidgetsTab:
    def tab_widgets(self):
        app = self.app
        w = QWidget(); v = QVBoxLayout(w); w.setStyleSheet(QSS)
        top = QHBoxLayout()
        self.wg_on = QCheckBox("위젯 쓰기"); self.wg_on.setChecked(bool(app.wgcfg().get("on")))
        self.wg_on.toggled.connect(lambda on: (app.widgets_show(on), self.wg_fill()))
        top.addWidget(self.wg_on)
        hk = app.hotkey_label("lock")
        tip = QLabel("<span style='color:#8a7080'>위젯을 우클릭하면 설정·색·투명도·정리하기가 나와요." + (f" <b>{hk}</b> = 모두 잠그기/풀기." if hk else "")
                     + " 풀려 있으면 끌어서 옮기고, 오른쪽 아래 모서리로 크기를 바꿔요.</span>")
        tip.setWordWrap(True); top.addWidget(tip, 1)      # 줄을 안 바꾸면 창보다 넓어져서 오른쪽 [+ 더하기]가 잘림
        lk = QPushButton("모두 잠그기/풀기"); lk.clicked.connect(lambda: (app.widgets_lock_all(), self.wg_fill())); top.addWidget(lk)
        v.addLayout(top)
        sn = QCheckBox("끌 때 화면 가장자리·다른 위젯에 자석처럼 붙기 (Alt 를 누르고 끌면 안 붙음)")
        sn.setChecked(bool(app.cfg.get("widget_snap", True)))
        sn.toggled.connect(lambda on: (app.cfg.__setitem__("widget_snap", on), app.save_cfg()))
        v.addWidget(sn)
        # 갤러리
        gal = QGroupBox("위젯 더하기"); gv = QVBoxLayout(gal)
        mh = QHBoxLayout(); mh.addWidget(QLabel("놓을 모니터"))
        self.wg_mon = QComboBox()
        for i, sc in enumerate(QApplication.screens()):
            g = sc.geometry()
            self.wg_mon.addItem(f"모니터 {i + 1}" + (" (주)" if sc is QApplication.primaryScreen() else "") + f"  {g.width()}x{g.height()}", sc.name())
        mh.addWidget(self.wg_mon); mh.addStretch(1); gv.addLayout(mh)
        grid = QGridLayout(); grid.setSpacing(8)
        for i, (k, (name, desc, _sz)) in enumerate(desk.TYPES.items()):
            card = QFrame(); card.setObjectName("wcard"); ch = QHBoxLayout(card); ch.setContentsMargins(10, 8, 10, 8)
            ic = QLabel(ICON.get(k, "▫")); ic.setObjectName("wic"); ch.addWidget(ic)
            tv = QVBoxLayout(); nm = QLabel(name); nm.setObjectName("wnm"); ds = QLabel(desc); ds.setObjectName("wds"); ds.setWordWrap(True)
            tv.addWidget(nm); tv.addWidget(ds); ch.addLayout(tv, 1)
            b = QPushButton("+ 더하기"); b.clicked.connect(lambda _=False, k=k: (app.widget_add(k, self.wg_mon.currentData()), self.wg_fill()))
            ch.addWidget(b)
            grid.addWidget(card, i // 3, i % 3)
        card = QFrame(); card.setObjectName("wcard"); ch = QHBoxLayout(card); ch.setContentsMargins(10, 8, 10, 8)
        ic = QLabel("📊"); ic.setObjectName("wic"); ch.addWidget(ic)
        tv = QVBoxLayout(); nm = QLabel("AI 사용량"); nm.setObjectName("wnm")
        ds = QLabel("Claude·NovelAI 사용량 창 (따로 뜨는 창, 작업 표시줄에 안 나옴)"); ds.setObjectName("wds"); ds.setWordWrap(True)
        tv.addWidget(nm); tv.addWidget(ds); ch.addLayout(tv, 1)
        b = QPushButton("열기"); b.clicked.connect(lambda: app.open_usage()); ch.addWidget(b)
        n = len(desk.TYPES)
        grid.addWidget(card, n // 3, n % 3)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        gv.addLayout(grid)
        v.addWidget(gal)
        # 둔 위젯
        box = QGroupBox("바탕화면에 둔 위젯"); self.wg_list = QVBoxLayout(box); self.wg_list.setSpacing(6)
        v.addWidget(box)
        v.addStretch(1)
        self.wg_fill()
        return w

    def wg_fill(self):
        app = self.app
        lay = self.wg_list
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        items = app.wgcfg().get("items", [])
        if not items:
            lb = QLabel("아직 없어요. 위에서 + 더하기를 눌러 보세요."); lb.setStyleSheet("color:#a07890;padding:8px;"); lay.addWidget(lb)
            return
        scr = {sc.name(): i + 1 for i, sc in enumerate(QApplication.screens())}
        for it in items:
            iid = it["id"]
            row = QFrame(); row.setObjectName("wrow"); h = QHBoxLayout(row); h.setContentsMargins(10, 4, 10, 4)
            name = desk.TYPES.get(it["type"], (it["type"],))[0]
            h.addWidget(QLabel(f"{ICON.get(it['type'], '▫')} <b>{name}</b>"))
            sub = f"모니터 {scr.get(it.get('mon'), '?')} · {LAYER.get(it.get('layer', 'desk'))} · {desk.THEME_NAME.get(it.get('theme'), '')}" \
                  f" · 투명도 {it.get('opacity', 100)}%" + (" · 🔒" if it.get("lock") else "")
            sl = QLabel(sub); sl.setStyleSheet("color:#8a7080;"); h.addWidget(sl, 1)
            th = QComboBox()
            for k, lab in desk.THEME_NAME.items():
                th.addItem(lab, k)
            th.setCurrentIndex(max(0, th.findData(it.get("theme", "pink"))))
            th.activated.connect(lambda _i, iid=iid, th=th: (app.widget_set(iid, theme=th.currentData()), self.wg_fill()))
            h.addWidget(th)
            ly = QComboBox()
            for k, lab in LAYER.items():
                ly.addItem(lab, k)
            ly.setCurrentIndex(max(0, ly.findData(it.get("layer", "desk"))))
            ly.activated.connect(lambda _i, iid=iid, ly=ly: (app.widget_set(iid, layer=ly.currentData()), self.wg_fill()))
            h.addWidget(ly)
            for txt, fn in (("설정…", lambda _=False, iid=iid: app.widget_settings(iid)),
                            ("🔒" if not it.get("lock") else "🔓", lambda _=False, iid=iid, it=it: (app.widget_set(iid, lock=not it.get("lock")), self.wg_fill())),
                            ("지우기", lambda _=False, iid=iid: (app.widget_remove(iid), self.wg_fill()))):
                b = QPushButton(txt); b.clicked.connect(fn); h.addWidget(b)
            lay.addWidget(row)
