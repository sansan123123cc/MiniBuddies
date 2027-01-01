"""환경설정 › 움직임·놀이 › 수다스러운 정도 · 방해 금지 (기획안 4탄 ①). 저장은 [확인]/[적용] 때 quiet_apply."""

from PyQt5.QtWidgets import QButtonGroup, QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies.controllers.quiet import CHAT_NAMES

CHAT_SUB = ["부르면 대답만", "어쩌다 한마디", "심심하면 말 걸기", "쉴 새 없이"]


class QuietTab:
    def tab_quiet(self):
        c = self.app.cfg
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout(); row.addWidget(QLabel("평소에는"))
        self.chat_grp = QButtonGroup(w); self.chat_grp.setExclusive(True)
        lv = self.app.chat_level()
        for i, (n, s) in enumerate(zip(CHAT_NAMES, CHAT_SUB)):
            b = QPushButton(f"{n}\n{s}"); b.setCheckable(True); b.setChecked(i == lv); b.setMinimumHeight(42)
            b.setStyleSheet("QPushButton{border:1px solid #f3c6d8;background:white;color:#9a4d6e;border-radius:9px;padding:3px 6px;}"
                            "QPushButton:checked{background:#e86a9b;color:white;font-weight:bold;border-color:#e86a9b;}")
            b.setProperty("nosearch", True)                    # 찾기엔 카드 이름('수다스러운 정도') 하나로 나옴
            self.chat_grp.addButton(b, i); row.addWidget(b, 1)
        v.addLayout(row)
        tip = QLabel("예약 알림 · 집중 끝 · 물어보기 대답은 '조용히'여도 그대로 와요. 펫을 누르거나 쓰다듬으면 언제나 대답해요.")
        tip.setStyleSheet("color:#8a7080;"); tip.setWordWrap(True); v.addWidget(tip)
        nr = QHBoxLayout()
        self.q_night = QCheckBox("밤에는 조용히"); self.q_night.setChecked(bool(c.get("quiet_night", True))); nr.addWidget(self.q_night)
        self.q_from = QComboBox(); self.q_to = QComboBox()
        for h in range(24):
            self.q_from.addItem(f"{h:02d}:00", h); self.q_to.addItem(f"{h:02d}:00", h)
        self.q_from.setCurrentIndex(int(c.get("quiet_from", 23)) % 24); self.q_to.setCurrentIndex(int(c.get("quiet_to", 7)) % 24)
        nr.addWidget(self.q_from); nr.addWidget(QLabel("~")); nr.addWidget(self.q_to); nr.addStretch(1)
        v.addLayout(nr)
        self.q_meet = QCheckBox("회의 중이면 (마이크·카메라를 쓰는 앱이 있으면)"); self.q_meet.setChecked(bool(c.get("quiet_meet", True)))
        v.addWidget(self.q_meet)
        mr = QHBoxLayout(); mr.addSpacing(24)
        self.q_how = QComboBox(); self.q_how.addItem("조용히만", "quiet"); self.q_how.addItem("펫도 숨기기", "hide")
        self.q_how.setCurrentIndex(1 if c.get("quiet_meet_how", "quiet") == "hide" else 0)
        mr.addWidget(self.q_how)
        apps = getattr(self.app, "quiet_apps", [])
        now = QLabel("지금 쓰는 앱: " + (", ".join(apps) if apps else "없음")); now.setStyleSheet("color:#8a7080;")
        mr.addWidget(now); mr.addStretch(1); v.addLayout(mr)
        tip2 = QLabel("회의 중에 온 예약 알림·브리핑은 모아 뒀다가 끝나면 한 번에 알려 줘요. 녹음이나 화면을 보는 게 아니라, Windows 가 기록하는 '마이크 사용 중' 표시만 봐요.")
        tip2.setStyleSheet("color:#8a7080;"); tip2.setWordWrap(True); v.addWidget(tip2)
        return w

    def quiet_apply(self):
        if getattr(self, "chat_grp", None) is None:
            return
        c = self.app.cfg
        c["chat"] = max(0, self.chat_grp.checkedId())
        c["quiet_night"] = self.q_night.isChecked()
        c["quiet_from"] = self.q_from.currentData(); c["quiet_to"] = self.q_to.currentData()
        c["quiet_meet"] = self.q_meet.isChecked()
        c["quiet_meet_how"] = self.q_how.currentData()
        try:
            self.app.quiet_tick()
        except Exception:
            pass
