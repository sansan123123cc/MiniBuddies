"""환경설정 › 단축키 (기획안 3탄 ③): 전역 단축키 한눈에 · 바꾸기(눌러서 기록) · 지우기 · 기본값 · 겹침/등록 실패 표시.

바꾼 건 [확인]/[적용] 때 cfg["hotkeys"] 에 저장하고 다시 등록. 기록하는 동안엔 전역 단축키를 잠깐 모두 풀어 둠
(안 그러면 Ctrl+Alt+G 같은 키를 누르는 순간 게임 모드가 켜짐).
"""

from PyQt5.QtCore import QEvent, QObject, Qt
from PyQt5.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies.controllers.hotkeys import HOTKEYS, NEW_KEYS, parse_key, qt_key_name


def _keycaps(s):
    if not s:
        return "<span style='color:#b89aa9'>없음</span>"
    return " + ".join(f"<span style='border:1px solid #e3a3bf;border-radius:5px;background:white;'>&nbsp;{p}&nbsp;</span>" for p in s.split("+"))


class _Capture(QObject):
    def __init__(self, tab):
        super().__init__(); self.tab = tab

    def eventFilter(self, obj, e):
        if self.tab.hk_rec and e.type() in (QEvent.KeyPress, QEvent.ShortcutOverride):
            if e.type() == QEvent.ShortcutOverride:
                e.accept(); return True
            if e.key() == Qt.Key_Escape and not e.modifiers():
                self.tab.hk_stop(); return True
            name = qt_key_name(e)
            if name is None:
                return True
            if not parse_key(name):
                self.tab.hk_msg.setText("Ctrl·Alt·Shift·Win 중 하나와 같이 눌러 주세요 (Esc = 취소)")
                return True
            self.tab.hk_draft[self.tab.hk_rec] = name
            self.tab.hk_stop()
            return True
        return False


class HotkeysTab:
    def tab_hotkeys(self):
        app = self.app
        self.hk_draft = dict(app.hotkeys_cfg())
        self.hk_rec = None
        w = QWidget(); v = QVBoxLayout(w)
        self.hk_grid = QGridLayout(); self.hk_grid.setHorizontalSpacing(10); self.hk_grid.setVerticalSpacing(6)
        v.addLayout(self.hk_grid)
        self.hk_msg = QLabel(""); self.hk_msg.setStyleSheet("color:#c23f72;")
        v.addWidget(self.hk_msg)
        tip = QLabel("어디서든 눌러도 돼요(다른 프로그램을 보고 있어도). Ctrl·Alt·Shift·Win 중 하나 이상 + 글자·숫자·F키·Space.\n"
                     "바꾼 단축키는 [확인]이나 [적용]을 누르면 바로 써요.")
        tip.setStyleSheet("color:#7d6573;"); tip.setWordWrap(True); v.addWidget(tip)
        v.addStretch(1)
        self._hk_cap = _Capture(self)
        self.hk_fill()
        return w

    def hk_fill(self):
        g = self.hk_grid
        while g.count():
            it = g.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        for col, t in enumerate(("기능", "단축키", "")):
            h = QLabel(f"<b style='color:#9a4d6e'>{t}</b>"); g.addWidget(h, 0, col)
        failed = getattr(self.app, "hotkey_failed", set())
        saved = self.app.hotkeys_cfg()
        for r, (k, name, dflt) in enumerate(HOTKEYS, start=1):
            g.addWidget(QLabel(name + (" <span style='color:white;background:#c23f72;'>&nbsp;새로&nbsp;</span>" if k in NEW_KEYS else "")), r, 0)
            cur = self.hk_draft.get(k, "")
            warn = ""
            if cur:
                dup = [n for kk, n, _d in HOTKEYS if kk != k and self.hk_draft.get(kk) == cur]
                if dup:
                    warn = f"'{dup[0]}'와 겹쳐요 — 둘 중 하나만 돼요"
                elif k in failed and saved.get(k) == cur:
                    warn = "다른 프로그램이 이미 써서 등록 못 했어요 — 다른 키로 바꿔 주세요"
            txt = "<span style='color:#e86a9b'>새 단축키를 눌러 주세요… (Esc 취소)</span>" if self.hk_rec == k else _keycaps(cur)
            lb = QLabel(txt + (f"<br><span style='color:#e5484d;font-size:8.5pt'>{warn}</span>" if warn else ""))
            g.addWidget(lb, r, 1)
            box = QWidget(); h = QHBoxLayout(box); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(4)
            b1 = QPushButton("취소" if self.hk_rec == k else "바꾸기"); b1.clicked.connect(lambda _c, k=k: self.hk_start(k)); h.addWidget(b1)
            b2 = QPushButton("지우기"); b2.setEnabled(bool(cur)); b2.clicked.connect(lambda _c, k=k: self.hk_set(k, "")); h.addWidget(b2)
            b3 = QPushButton("기본값"); b3.setEnabled(cur != dflt); b3.clicked.connect(lambda _c, k=k, d=dflt: self.hk_set(k, d)); h.addWidget(b3)
            g.addWidget(box, r, 2)

    def hk_set(self, k, val):
        self.hk_draft[k] = val; self.hk_fill()

    def hk_start(self, k):
        if self.hk_rec == k:
            return self.hk_stop()
        self.hk_rec = k
        self.app.hotkeys_unregister(); self.app.hotkeys_paused = True       # 기록하는 동안 전역 단축키 잠깐 끔
        from PyQt5.QtWidgets import QApplication
        QApplication.instance().installEventFilter(self._hk_cap)
        self.hk_msg.setText("")
        self.hk_fill()

    def hk_stop(self):
        from PyQt5.QtWidgets import QApplication
        QApplication.instance().removeEventFilter(self._hk_cap)
        self.hk_rec = None
        self.app.hotkeys_paused = False
        self.app.hotkeys_register()                                           # 저장된 것으로 다시 (바꾼 건 확인/적용 때)
        self.hk_fill()

    def hk_apply(self):
        if getattr(self, "hk_draft", None) is None:
            return
        if self.hk_rec:
            self.hk_stop()
        hk = self.app.cfg.setdefault("hotkeys", {})
        hk.update(self.hk_draft)
        self.app.hotkeys_register()
        self.hk_fill()
