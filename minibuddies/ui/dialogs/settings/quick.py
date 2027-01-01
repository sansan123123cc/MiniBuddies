"""환경설정 맨 위 '자주 쓰는 것' (기획안 ④): 여러 목록에 흩어진 7개를 한 장에.

따로 저장하지 않음 — 크기·말풍선·전체화면 게임 모드·지난번 자리·자동 실행은 원래 칸과 서로 이어서 같이 움직이고
([확인]/[적용] 때 원래 칸 값으로 저장), 배경 부드러움·집중 기본 시간은 바꾸면 바로 반영(원래 칸도 같음).
"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget


def _link(a, b):
    """체크박스 두 개를 서로 같게"""
    a.toggled.connect(lambda on: b.isChecked() != on and b.setChecked(on))
    b.toggled.connect(lambda on: a.isChecked() != on and a.setChecked(on))


class QuickTab:
    def tab_quick(self):
        app = self.app
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0)
        cr = QHBoxLayout(); cr.setSpacing(6)                      # 자주 찾는 것 (5탄 ③): 누르면 설정 찾기에 넣어 줌
        cl = QLabel("자주 찾는 것"); cl.setStyleSheet("color:#8a7080;"); cr.addWidget(cl)
        for word in ("조용히", "말풍선", "크기", "알림", "브리핑", "자동 실행"):
            b = QPushButton(word); b.setAutoDefault(False); b.setStyleSheet("padding:2px 12px;border-radius:12px;")
            b.clicked.connect(lambda _c, word=word: self.set_q.setText(word)); cr.addWidget(b)
        cr.addStretch(1); v.addLayout(cr)
        f = QFormLayout(); v.addLayout(f)
        if getattr(self, "sl", None) is not None:              # 캐릭터 크기 ↔ 캐릭터 탭 슬라이더
            sl = QSlider(Qt.Horizontal); sl.setRange(self.sl.minimum(), self.sl.maximum()); sl.setValue(self.sl.value())
            sp = QSpinBox(); sp.setRange(self.sl.minimum(), self.sl.maximum()); sp.setSuffix(" px"); sp.setKeyboardTracking(False)
            sp.setValue(self.sl.value())
            sl.valueChanged.connect(lambda x: (self.sl.value() != x and self.sl.setValue(x), sp.value() != x and sp.setValue(x)))
            sp.valueChanged.connect(lambda x: sl.value() != x and sl.setValue(x))
            self.sl.valueChanged.connect(lambda x: sl.value() != x and sl.setValue(x))
            row = QHBoxLayout(); row.addWidget(sl, 1); row.addWidget(sp)
            f.addRow("캐릭터 크기", row)
        if app.wcfg().get("on") or getattr(self, "wall_fps_cb", None) is not None:   # 배경 부드러움 (바로 반영)
            wf = QComboBox()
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
            f.addRow("배경화면 부드러움", wf)
        fl = QComboBox()                                         # 집중 모드 기본 시간 (바로 반영)
        for m, r in ((25, 5), (50, 10), (90, 15)):
            fl.addItem(f"{m}분 집중 · {r}분 쉬기", m)
        fl.setCurrentIndex(max(0, fl.findData(int(app.cfg.get("focus_len", 25) or 25))))
        fl.currentIndexChanged.connect(lambda i: (app.cfg.__setitem__("focus_len", fl.itemData(i)), app.save_cfg()))
        f.addRow("집중 모드 기본 시간", fl)
        for attr, lab in (("bb", "말풍선 보이기"),
                          ("game_auto", "전체화면 게임·동영상이 켜지면 알아서 게임 모드 (배경 멈추고 말풍선·터치 버튼 숨김)"),
                          ("remember_pos", "다시 켜면 지난번 그 자리에서 시작"),
                          ("au", "윈도우 켤 때 같이 켜기")):
            orig = getattr(self, attr, None)
            if orig is None:
                continue
            cb = QCheckBox(lab); cb.setChecked(orig.isChecked()); _link(cb, orig)
            f.addRow("", cb)
        note = QLabel("더 많은 설정은 왼쪽 목록에서 골라요. 위 칸은 각 목록의 같은 설정과 이어져 있어요.")
        note.setWordWrap(True); note.setStyleSheet("color:#8a7080;")
        v.addWidget(note); v.addStretch(1)
        return w
