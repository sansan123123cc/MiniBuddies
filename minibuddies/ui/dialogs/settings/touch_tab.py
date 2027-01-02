"""환경설정 › 화면 › 펫을 만지면 (기획안 10탄 ② · 24탄 ②)"""

from PyQt5.QtCore import QPoint
from PyQt5.QtWidgets import QCheckBox, QComboBox, QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies.ui.flow import FlowLayout
from minibuddies.controllers.gestures import GEST, WHAT
from minibuddies.ui import theme as th
from minibuddies.ui.dialogs.settings.cards import small
from minibuddies.ui.ringmenu import DEFAULT, ITEMS, slots


class TouchTab:
    def tab_touch(self):
        a = self.app; w = QWidget(); f = QFormLayout(w); self.gest_cb = {}
        words = {"tap": "이름표 카드 띄우기 한 번 누르면 클릭", "dbl": "따닥 더블클릭 물어보기", "pat": "이름표 카드 마우스 올려 두면 쓰다듬기", "wheel": "휠 크기 투명도"}
        for k, ic, name, whats in GEST:
            cb = QComboBox(); cb.setProperty("find", words[k])
            for x in whats:
                cb.addItem(WHAT[x], x)
            cb.setCurrentIndex(max(0, cb.findData(a.gest(k)))); self.gest_cb[k] = cb
            r = QHBoxLayout(); r.addWidget(cb, 1)
            if k in ("tap", "dbl"):
                t = QPushButton("해 보기"); t.setAutoDefault(False); t.setProperty("nosearch", True); t.clicked.connect(lambda _c=False, cb=cb: self.gest_try(cb.currentData())); r.addWidget(t)
            f.addRow(f"{ic} {name}", r)
        self.menu_style = QComboBox(); self.menu_style.addItem("펫을 둘러싼 동그란 단추", "ring"); self.menu_style.addItem("예전처럼 긴 줄 메뉴", "list")
        self.menu_style.setCurrentIndex(max(0, self.menu_style.findData(a.cfg.get("menu_style", "ring")))); self.menu_style.setProperty("find", "우클릭 메뉴 동그란 메뉴")
        self.ring_draft = slots(a.cfg)
        r = QHBoxLayout(); r.addWidget(self.menu_style, 1); b = QPushButton("자리 바꾸기…"); b.setAutoDefault(False); b.clicked.connect(self.ring_edit); r.addWidget(b)
        b.setEnabled(self.menu_style.currentData() == "ring"); self.menu_style.currentIndexChanged.connect(lambda *_: b.setEnabled(self.menu_style.currentData() == "ring"))
        f.addRow("🖱️ 오른쪽 클릭", r)
        self.alt_cb = QCheckBox("Alt를 누르는 동안 펫 뒤의 것 누르기"); self.alt_cb.setChecked(a.cfg.get("alt_pass", True)); self.alt_cb.setProperty("find", "클릭 통과 알트 가린 것"); f.addRow("", self.alt_cb)
        f.addRow("", small("마우스를 펫 위에 두고 Alt를 누르면 펫이 비치고, 떼면 돌아와요"))
        self.bar_cb = QCheckBox("떠 있는 단추 보이기 (클릭 통과 · 투명도)"); self.bar_cb.setChecked(bool(a.cfg.get("pass_btn", True))); self.bar_cb.setProperty("find", "터치 버튼 플로팅"); f.addRow("", self.bar_cb)
        self.hint_cb = QCheckBox("처음 일주일은 머리 위에 만지는 법 보여 주기"); self.hint_cb.setChecked(a.cfg.get("gest_hint") is not False)
        again = QPushButton("힌트 처음부터 다시"); again.setAutoDefault(False)
        again.clicked.connect(lambda: (a.gest_again(), self.hint_cb.setChecked(True), again.setText("마우스를 펫 가까이 가져가 보세요")))
        r = FlowLayout(8); r.addWidget(self.hint_cb); r.addWidget(again); f.addRow("", r)
        f.addRow("", small("두 번씩 써 본 것은 사라져요. 배우는 동안에는 펫이 마우스를 피해 달아나지 않아요"))
        return w

    def gest_try(self, what):
        b = next((x for x in self.app.buddies if x.surface is not None and x.isVisible()), None)
        if b is not None and what != "none":
            self.app.gest_run(what, b)

    def ring_edit(self):
        """왼쪽에서 자리, 오른쪽에서 넣을 것. 다른 자리에 있던 것을 고르면 서로 바뀜"""
        d = QDialog(self); d.setWindowTitle("오른쪽 클릭 자리 바꾸기"); h = QHBoxLayout(d); h.setSpacing(18)
        st = {"at": 0, "s": list(self.ring_draft)}
        ring = QWidget(); D, R = th.px(74), th.px(112); side = R * 2 + D + 12; ring.setFixedSize(side, side); h.addWidget(ring)
        import math
        bs = []
        for i in range(6):
            b = QPushButton(ring); b.setAutoDefault(False); b.setFixedSize(D, D); t = -math.pi / 2 + i * math.pi / 3
            b.move(QPoint(int(side / 2 + math.cos(t) * R - D / 2), int(side / 2 + math.sin(t) * R - D / 2))); b.clicked.connect(lambda _c=False, i=i: pick(i)); bs.append(b)
        right = QVBoxLayout(); h.addLayout(right); head = QLabel(); head.setStyleSheet("font-weight:bold;"); right.addWidget(head)
        grid = QGridLayout(); right.addLayout(grid); ps = {}
        for n, k in enumerate(x for x in ITEMS if x != "more"):
            b = QPushButton(f"{ITEMS[k][0]}  {ITEMS[k][1]}"); b.setAutoDefault(False); b.clicked.connect(lambda _c=False, k=k: put(k)); grid.addWidget(b, n // 3, n % 3); ps[k] = b
        right.addWidget(small("위쪽이 1번이고 시계 방향이에요. ‘더 보기’는 늘 마지막 자리에 있어요.")); right.addStretch(1)
        bot = QHBoxLayout(); x = QPushButton("처음대로"); x.setAutoDefault(False); x.clicked.connect(lambda: (st.update(s=list(DEFAULT)), draw())); bot.addWidget(x); bot.addStretch(1)
        ok = QPushButton("확인"); ok.setDefault(True); ok.clicked.connect(d.accept); bot.addWidget(ok); right.addLayout(bot)

        def draw():
            for i, b in enumerate(bs):
                ic, name = ITEMS[st["s"][i]]; on = i == st["at"]; b.setText(f"{ic}\n{name}"); b.setEnabled(i < 5)
                b.setStyleSheet(f"border-radius:{D // 2}px;padding:0;font-size:9pt;" + ("background:#cf3f76;color:white;border:2px solid #cf3f76;" if on else ""))
            head.setText(f"{st['at'] + 1}번 자리에 넣을 것")
            for k, b in ps.items():
                b.setStyleSheet("background:#cf3f76;color:white;" if st["s"][st["at"]] == k else ""); b.setToolTip(f"지금 {st['s'].index(k) + 1}번 자리" if k in st["s"] else "지금은 ‘더 보기’ 안에 있어요")

        def pick(i):
            st["at"] = i; draw()

        def put(k):
            s, i = st["s"], st["at"]
            if k in s:
                s[s.index(k)] = s[i]
            s[i] = k; draw()
        draw()
        if d.exec_() == QDialog.Accepted:
            self.ring_draft = st["s"]

    def touch_apply(self):
        if getattr(self, "gest_cb", None) is None:
            return
        c = self.app.cfg
        c["gest"] = {k: cb.currentData() for k, cb in self.gest_cb.items()}
        c["menu_style"] = self.menu_style.currentData(); c["ring"] = self.ring_draft[:5]; c["alt_pass"] = self.alt_cb.isChecked(); c["gest_hint"] = self.hint_cb.isChecked()
        if self.bar_cb.isChecked() != bool(c.get("pass_btn", True)):
            self.app.set_pass_btn(self.bar_cb.isChecked())
