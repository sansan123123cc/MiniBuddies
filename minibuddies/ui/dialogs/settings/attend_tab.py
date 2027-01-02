"""환경설정 › 알림·노래 › 출석 한 바퀴 (기획안 7탄)"""

import copy

from PyQt5.QtCore import Qt, QTime
from PyQt5.QtWidgets import QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTimeEdit, QVBoxLayout, QWidget
from minibuddies.ui import theme as th

from minibuddies.controllers.attend import parse_sites, streak, today
from minibuddies.ui.dialogs.settings.cards import small

MINI = "padding:3px 0;"


class AttendTab:
    def tab_attend(self):
        a = self.app; c = a.attend_cfg(); self.att = copy.deepcopy(c["sites"])
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(7)
        self.att_on = QCheckBox("출석할 시간이 되면 물어보기"); self.att_on.setChecked(c["on"]); v.addWidget(self.att_on)
        v.addWidget(small("그날 처음 컴퓨터 앞에 있을 때 물어보고, [가자]를 누르면 출석 화면을 열어 줘요. 출석 버튼은 직접 눌러 주세요 — 사이트 약관이 대신 누르는 걸 막아 뒀어요."))
        grid = QGridLayout(); grid.setHorizontalSpacing(6); grid.setVerticalSpacing(5); v.addLayout(grid)

        def move(i, d):
            if 0 <= i + d < len(self.att):
                self.att[i], self.att[i + d] = self.att[i + d], self.att[i]; fill()

        def fill():
            while grid.count():
                x = grid.takeAt(0).widget()
                if x:
                    x.hide(); x.setParent(None); x.deleteLater()
            for i, s in enumerate(self.att):
                on = QCheckBox(); on.setProperty("nosearch", True); on.setToolTip("끄면 건너뛰어요"); on.setChecked(s.get("on", True)); on.toggled.connect(lambda v, s=s: s.update(on=v)); grid.addWidget(on, i, 0)
                nm = QLineEdit(s["name"]); nm.setProperty("nosearch", True); nm.setFixedWidth(th.px(130)); nm.textEdited.connect(lambda t, s=s: s.update(name=t.strip()[:20] or "출석")); grid.addWidget(nm, i, 1)
                url = QLineEdit(s["url"]); url.setProperty("nosearch", True); url.setCursorPosition(0); url.textEdited.connect(lambda t, s=s: s.update(url=t.strip())); grid.addWidget(url, i, 2)
                n = streak(s.get("log")); ok = today() in (s.get("log") or [])
                st = QLabel((f"{n}일째 ✓" if ok else f"{n}일째 · 아직" if n else "아직")); st.setProperty("nosearch", True); st.setToolTip("펫이 센 날짜라 사이트와 다를 수 있어요"); st.setStyleSheet("color:#2a7f4b;" if ok else "color:#7d6573;"); grid.addWidget(st, i, 3)
                for k, (t, tip, fn) in enumerate((("↑", "위로", lambda _c=False, i=i: move(i, -1)), ("↓", "아래로", lambda _c=False, i=i: move(i, 1)),
                                                 ("✕", "목록에서 지우기", lambda _c=False, i=i: (self.att.pop(i), fill())))):
                    b = QPushButton(t); b.setProperty("nosearch", True); b.setAutoDefault(False); b.setToolTip(tip); b.setFixedWidth(th.px(28)); b.setStyleSheet(MINI); b.clicked.connect(fn); grid.addWidget(b, i, 4 + k)
            grid.setColumnStretch(2, 1)
            self.att_go.setEnabled(bool(self.att))
        r = QHBoxLayout(); self.att_new = QLineEdit(); self.att_new.setPlaceholderText("출석 화면 주소를 붙여 넣으세요. 크랙, 바베챗, 챗플은 이름만 써도 돼요")
        add = QPushButton("사이트 더하기"); add.setAutoDefault(False); r.addWidget(self.att_new, 1); r.addWidget(add); v.addLayout(r)
        self.att_msg = small(""); self.att_msg.hide(); v.addWidget(self.att_msg)

        def more():
            got = [s for s in parse_sites(self.att_new.text()) if s["url"] not in [x["url"] for x in self.att]]
            self.att_msg.setText("" if got else "주소를 못 알아봤거나 이미 있어요. 예: https://example.com/attendance"); self.att_msg.setVisible(not got)
            if got:
                self.att += got; self.att_new.clear(); fill()
        add.clicked.connect(more); self.att_new.returnPressed.connect(more)
        r = QHBoxLayout(); r.addWidget(QLabel("여는 방법")); self.att_mode = QComboBox(); self.att_mode.addItem("한 곳씩 차례로", "one"); self.att_mode.addItem("탭으로 한꺼번에", "all")
        self.att_mode.setCurrentIndex(max(0, self.att_mode.findData(c["mode"]))); r.addWidget(self.att_mode); r.addSpacing(16)
        r.addWidget(QLabel("물어보기 시작하는 시각")); h, m = [int(x) for x in str(c["at"]).split(":")[:2]]; self.att_at = QTimeEdit(QTime(h, m)); self.att_at.setDisplayFormat("HH:mm"); r.addWidget(self.att_at); r.addStretch(1)
        self.att_go = QPushButton("지금 한 바퀴"); self.att_go.setAutoDefault(False); self.att_go.clicked.connect(lambda: (self.attend_apply(), a.save_cfg(), a.attend_start())); r.addWidget(self.att_go, 0, Qt.AlignRight); v.addLayout(r)
        fill()
        return w

    def tab_night(self):
        a = self.app; c = a.night_cfg(); w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(7)
        self.night_ask = QCheckBox("새벽 2시가 넘으면 먼저 물어보기"); self.night_ask.setChecked(c["ask"]); v.addWidget(self.night_ask)
        v.addWidget(small("하루에 한 번, 게임이 끝났을 때 물어봐요. 사흘 내리 [10분만 더]를 누르면 일주일은 안 물어봐요."))
        r = QHBoxLayout(); r.addWidget(QLabel("다 끝나면 컴퓨터는")); self.night_how = QComboBox()
        for k, n in (("sleep", "절전"), ("off", "끄기"), ("keep", "그냥 두기")):
            self.night_how.addItem(n, k)
        self.night_how.setCurrentIndex(max(0, self.night_how.findData(c["how"]))); r.addWidget(self.night_how); r.addStretch(1)
        b = QPushButton("지금 열어 보기"); b.setAutoDefault(False); b.clicked.connect(lambda: a.night_open()); r.addWidget(b); v.addLayout(r)
        v.addWidget(small("‘자러 갈게’라고 말해도 열려요. 받는 것이 끝나면 60초를 세고 꺼요. 그때 마우스를 만지면 그만둬요."))
        return w

    def attend_apply(self):
        if getattr(self, "night_ask", None) is not None:
            self.app.night_cfg().update(ask=self.night_ask.isChecked(), how=self.night_how.currentData())
        if getattr(self, "att", None) is None:
            return
        c = self.app.attend_cfg(); logs = {s["id"]: s.get("log") or [] for s in c["sites"]}
        for s in self.att:
            s["log"] = list(logs.get(s["id"], s.get("log") or []))             # 창이 열린 동안 출석한 것 지키기
            if s["url"] and not s["url"].lower().startswith(("http://", "https://")):
                s["url"] = "https://" + s["url"]
        c.update(sites=copy.deepcopy([s for s in self.att if s["url"]]), on=self.att_on.isChecked(), mode=self.att_mode.currentData(), at=self.att_at.time().toString("HH:mm"))
