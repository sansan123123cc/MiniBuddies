"""환경설정 맨 위 '자주 쓰는 것' (기획안 ④): 여러 목록에 흩어진 것을 한 장에.

따로 저장하지 않음 — 크기·수다스러운 정도·말풍선·전체화면 게임 모드·지난번 자리·자동 실행은 원래 칸과 서로 이어서 같이 움직이고
([확인]/[적용] 때 원래 칸 값으로 저장), 배경 부드러움·집중 기본 시간은 바꾸면 바로 반영(원래 칸도 같음).

아래 '바로 가기'는 여기서 못 바꾸는 것들: 지금 상태를 보여 주고, 누르면 그 칸을 펼쳐서 반짝.
(예전 '자주 찾는 것' 버튼은 누르면 위 찾기 칸에 글자가 들어가고 결과가 위에 떠서, 무슨 버튼인지 알 수 없었음)
"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QSpinBox,
    QVBoxLayout, QWidget,
)

SEG = ("QPushButton{border:1px solid #f3c6d8;background:white;color:#9a4d6e;border-radius:9px;padding:4px 6px;}"
       "QPushButton:hover{background:#fdeaf2;}"
       "QPushButton:checked{background:#e86a9b;color:white;font-weight:bold;border-color:#e86a9b;}")
TILE = ("QPushButton{background:white;border:1px solid #f3c6d8;border-radius:11px;text-align:left;padding:0;min-height:52px;}"
        "QPushButton:hover{background:#fff4f8;border-color:#e86a9b;}")


def _link(a, b):
    """체크박스 두 개를 서로 같게"""
    a.toggled.connect(lambda on: b.isChecked() != on and b.setChecked(on))
    b.toggled.connect(lambda on: a.isChecked() != on and a.setChecked(on))


def _card_sub(title):
    """그 칸 요약 카드의 '지금 상태' 글"""
    return lambda d: next((c.sub.text() for c in getattr(d, "cards", []) if c.title.text().startswith(title)), "")


def _wall_sub(d):
    w = d.app.wcfg()
    if not w.get("on"):
        return "꺼져 있어요"
    return "잠깐 멈춤" if getattr(d.app, "wall_paused", False) else "켜짐 · 배경 고르기, 멈춤, 모니터마다 따로"


def _key_sub(d):
    k = [d.app.hotkey_label(x) for x in ("palette", "game")]
    return " · ".join(x for x in k if x) or "꺼져 있어요"


# (그림, 이름, 칸, 그 칸에서 펼칠 카드, 지금 상태)
TILES = (
    ("📰", "관심사 브리핑", "AI 대화", "관심사 브리핑", _card_sub("관심사 브리핑")),
    ("⏰", "알림 시각", "알림·노래", "알림 시각", _card_sub("알림 시각")),
    ("🎮", "매일 하는 게임", "알림·노래", "매일 하는 게임", _card_sub("매일 하는 게임")),
    ("💬", "물어보기", "AI 대화", "캐릭터에게 물어보기", _card_sub("캐릭터에게 물어보기")),
    ("🌄", "배경화면", "배경화면", None, _wall_sub),
    ("⌨️", "단축키", "단축키", None, _key_sub),
)


class Tile(QPushButton):
    def __init__(self, icon, name):
        super().__init__()
        self.setStyleSheet(TILE); self.setCursor(Qt.PointingHandCursor); self.setAutoDefault(False)
        h = QHBoxLayout(self); h.setContentsMargins(12, 6, 12, 6); h.setSpacing(9)
        ic = QLabel(icon); ic.setStyleSheet("font-size:13pt;"); h.addWidget(ic)
        t = QVBoxLayout(); t.setSpacing(0)
        nm = QLabel(name); nm.setStyleSheet("font-weight:bold;")
        self.sub = QLabel(); self.sub.setStyleSheet("color:#8a7080;font-size:9pt;"); self.sub.setMinimumWidth(10)
        t.addWidget(nm); t.addWidget(self.sub); h.addLayout(t, 1)
        go = QLabel("›"); go.setStyleSheet("color:#d0588a;font-size:14pt;"); h.addWidget(go)
        for w in (self, ic, nm, self.sub, go):
            w.setProperty("nosearch", True)
            if w is not self:
                w.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.full = ""

    def set_sub(self, text):
        self.full = text; self.setToolTip(text); self.fit()

    def fit(self):
        self.sub.setText(self.sub.fontMetrics().elidedText(self.full, Qt.ElideRight, max(40, self.width() - 84)))

    def resizeEvent(self, e):
        super().resizeEvent(e); self.fit()


class QuickTab:
    def tab_quick(self):
        app = self.app
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        f = QFormLayout(); f.setVerticalSpacing(9); v.addLayout(f)
        if getattr(self, "sl", None) is not None:              # 캐릭터 크기 ↔ 캐릭터 탭 슬라이더
            sl = QSlider(Qt.Horizontal); sl.setRange(self.sl.minimum(), self.sl.maximum()); sl.setValue(self.sl.value())
            sp = QSpinBox(); sp.setRange(self.sl.minimum(), self.sl.maximum()); sp.setSuffix(" px"); sp.setKeyboardTracking(False)
            sp.setValue(self.sl.value()); sl.setProperty("nosearch", True); sp.setProperty("nosearch", True)
            sl.valueChanged.connect(lambda x: (self.sl.value() != x and self.sl.setValue(x), sp.value() != x and sp.setValue(x)))
            sp.valueChanged.connect(lambda x: sl.value() != x and sl.setValue(x))
            self.sl.valueChanged.connect(lambda x: sl.value() != x and sl.setValue(x))
            row = QHBoxLayout(); row.addWidget(sl, 1); row.addWidget(sp)
            f.addRow(_same("캐릭터 크기"), row)
        if getattr(self, "chat_grp", None) is not None:        # 수다스러운 정도 ↔ 움직임·놀이 탭 버튼
            from minibuddies.controllers.quiet import CHAT_NAMES
            from minibuddies.ui.dialogs.settings.quiet_tab import CHAT_SUB
            row = QHBoxLayout(); row.setSpacing(6)
            g = self.q_chat = QButtonGroup(w); g.setExclusive(True)
            for i, n in enumerate(CHAT_NAMES):
                b = QPushButton(n); b.setCheckable(True); b.setStyleSheet(SEG); b.setToolTip(CHAT_SUB[i]); b.setAutoDefault(False)
                b.setChecked(self.chat_grp.checkedId() == i); b.setProperty("nosearch", True)
                g.addButton(b, i); row.addWidget(b, 1); _link(b, self.chat_grp.button(i))
            f.addRow(_same("수다스러운 정도"), row)
        fl = QComboBox()                                         # 집중 모드 기본 시간 (바로 반영)
        for m, r in ((25, 5), (50, 10), (90, 15)):
            fl.addItem(f"{m}분 집중 · {r}분 쉬기", m)
        fl.setCurrentIndex(max(0, fl.findData(int(app.cfg.get("focus_len", 25) or 25))))
        fl.currentIndexChanged.connect(lambda i: (app.cfg.__setitem__("focus_len", fl.itemData(i)), app.save_cfg()))
        f.addRow("집중 모드 기본 시간", fl)
        if app.wcfg().get("on") or getattr(self, "wall_fps_cb", None) is not None:   # 배경 부드러움 (바로 반영)
            wf = QComboBox(); wf.setProperty("nosearch", True)
            for n, lab in ((15, "15fps (아주 가볍게)"), (24, "24fps"), (30, "30fps (추천)"), (60, "60fps (부드럽게)"), (0, "제한 없음")):
                wf.addItem(lab, n)
            wf.setCurrentIndex(max(0, wf.findData(int(app.wcfg().get("fps", 30) or 0))))

            def wset(i):
                app.wall_set_fps(wf.itemData(i))
                o = getattr(self, "wall_fps_cb", None)
                if o is not None and o.currentData() != wf.itemData(i):
                    o.blockSignals(True); o.setCurrentIndex(max(0, o.findData(wf.itemData(i)))); o.blockSignals(False)
            wf.currentIndexChanged.connect(wset)
            o = getattr(self, "wall_fps_cb", None)
            if o is not None:
                o.currentIndexChanged.connect(lambda i: wf.currentData() != o.itemData(i) and (wf.blockSignals(True), wf.setCurrentIndex(max(0, wf.findData(o.itemData(i)))), wf.blockSignals(False)))
            f.addRow(_same("배경화면 부드러움"), wf)
        for attr, lab in (("bb", "말풍선 보이기"),
                          ("game_auto", "전체화면 게임·동영상이 켜지면 알아서 게임 모드 (배경 멈추고 말풍선·터치 버튼 숨김)"),
                          ("remember_pos", "다시 켜면 지난번 그 자리에서 시작"),
                          ("au", "윈도우 켤 때 같이 켜기")):
            orig = getattr(self, attr, None)
            if orig is None:
                continue
            cb = QCheckBox(lab); cb.setChecked(orig.isChecked()); _link(cb, orig); cb.setProperty("nosearch", True)   # 찾기엔 원래 칸이 나옴
            f.addRow("", cb)
        # 바로 가기
        hd = QLabel("바로 가기"); hd.setStyleSheet("color:#d0588a;font-weight:bold;padding-top:6px;"); hd.setProperty("nosearch", True)
        v.addWidget(hd)
        g = QGridLayout(); g.setSpacing(8); v.addLayout(g)
        self.q_tiles = []
        for i, (ic, nm, tab, card, sub) in enumerate(TILES):
            t = Tile(ic, nm); t.clicked.connect(lambda _c, tab=tab, card=card: self.settings_goto(tab, card))
            g.addWidget(t, i // 3, i % 3); self.q_tiles.append((t, sub))
        for c in range(3):
            g.setColumnStretch(c, 1)
        v.addStretch(1)
        return w

    def quick_tiles(self):
        """바로 가기의 '지금 상태' 글 (요약 카드를 다 만든 뒤, 그리고 이 칸으로 돌아올 때마다)"""
        for t, sub in getattr(self, "q_tiles", []):
            try:
                t.set_sub(sub(self))
            except Exception:                            # 상태 글은 꾸밈일 뿐
                t.set_sub("")

    def settings_goto(self, tab, card=None):
        """그 칸으로 데려가서 카드를 펼치고 반짝"""
        tabs = self.tabs
        i = next((k for k in range(tabs.count()) if tabs.tabText(k) == tab), -1)
        if i < 0:
            return
        tabs.setCurrentIndex(i)
        c = next((x for x in getattr(self, "cards", []) if card and x.title.text().startswith(card)), None)
        if c is not None:
            self.cards_open(c)
            self.settings_flash(c.title, tabs.widget(i), c)


def _same(text):
    """원래 칸이 따로 있는 줄의 이름 — 설정 찾기에는 원래 칸만 나오게"""
    la = QLabel(text); la.setProperty("nosearch", True)
    return la
