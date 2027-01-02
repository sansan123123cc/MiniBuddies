"""Monitor, size and display settings tabs."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QWidget,
)
from minibuddies.catalog import SHAKE, SHAKE_LEVELS, SIZES
from minibuddies.desktop import target_screen
from minibuddies.ui.dialogs.settings.cards import small
from minibuddies.ui.theme import SIZE_NAMES, level_of


class AppearanceTabs:
    # 화면: 모니터 · 크기 · 창 위 올라가기
    def tab_screen(self):
        w = QWidget(); f = QFormLayout(w)
        self.scs = list(QApplication.screens())
        self.mon = QComboBox()
        cur = target_screen()
        for i, sc in enumerate(self.scs):
            g = sc.geometry()
            self.mon.addItem(f"모니터 {i + 1}" + (" (주 모니터)" if sc is QApplication.primaryScreen() else "")
                             + f"   {g.width()}x{g.height()}")
        self.mon_start = next((i for i, sc in enumerate(self.scs) if sc is cur), 0)
        self.mon.setCurrentIndex(self.mon_start)
        self.mon.setEnabled(len(self.scs) > 1)
        f.addRow("띄울 모니터", self.mon)
        if len(self.scs) <= 1:
            f.addRow("", QLabel("(모니터가 하나라서 고를 게 없어요)"))
        if not getattr(self, "_sizes_done", False):      # 캐릭터 탭이 없으면(단독 버전) 크기는 여기
            self.size_form(f)
        # 흔들림·화면 그리기 (움직임 탭에서 옮겨 옴)
        self.sh = QComboBox()
        for lab, kv in SHAKE_LEVELS:
            self.sh.addItem(lab, kv)
        self.sh.setCurrentIndex(min(range(len(SHAKE_LEVELS)), key=lambda i: abs(SHAKE_LEVELS[i][1] - SHAKE["k"])))
        f.addRow("장면이 나올 때 화면 흔들림", self.sh)
        self.fps = QComboBox()
        for lab, v in [("부드럽게 (초당 60번, 기본)", 1), ("보통 (초당 30번, 컴퓨터가 버거울 때)", 2), ("가볍게 (초당 20번, 많이 버거울 때)", 3)]:
            self.fps.addItem(lab, v)
        self.fps.setCurrentIndex(max(0, self.fps.findData(self.app.substeps)))
        f.addRow("펫 움직임의 부드러움", self.fps)
        self.txt_size = QComboBox()
        for i, lab in enumerate(SIZE_NAMES):
            self.txt_size.addItem(lab, i)
        self.txt_size.setCurrentIndex(level_of(self.app.cfg)); self.txt_size.setProperty("find", "말풍선 글자 크기 폰트 글씨")
        f.addRow("글자 크기", self.txt_size)
        f.addRow("", small("말풍선과 모든 창의 글자가 같이 커져요. 위젯은 위젯 칸에서 따로 정해요"))
        self.theme_cb = QComboBox(); self.theme_cb.setProperty("find", "밤 색 어두운 화면 다크 모드 테마")
        for lab, k in (("밤에만 어둡게 (밤 10시~아침 7시)", "night"), ("늘 밝게", "light"), ("늘 어둡게", "dark")):
            self.theme_cb.addItem(lab, k)
        self.theme_cb.setCurrentIndex(max(0, self.theme_cb.findData(self.app.cfg.get("theme", "night"))))
        f.addRow("창 색", self.theme_cb)
        self.climb = QCheckBox("창 위에 올라가서 놀기"); self.climb.setChecked(self.app.climb_windows)
        f.addRow("", self.climb)
        self.game_auto = QCheckBox("전체화면이면 알아서 숨기")
        self.game_auto.setChecked(bool(self.app.cfg.get("game_auto", True)))
        f.addRow("", self.game_auto)
        f.addRow("", small("게임이나 동영상이 화면을 꽉 채우면 펫과 떠 있는 단추를 숨기고 배경을 멈춰요"))
        self.game_scope = QComboBox()                       # 6탄 ③
        self.game_scope.addItem("게임하는 모니터만 비우기 (다른 모니터의 펫은 옆에서 조용히)", "one")
        self.game_scope.addItem("전부 숨기기", "all")
        self.game_scope.setCurrentIndex(max(0, self.game_scope.findData(self.app.cfg.get("game_scope", "one"))))
        self.game_scope.setToolTip("모니터가 하나거나 펫이 게임하는 모니터에 있으면 언제나 숨어요. 게임 모드 단축키로 직접 켜면 늘 전부 숨겨요.")
        self.game_scope.setEnabled(self.game_auto.isChecked()); self.game_auto.toggled.connect(self.game_scope.setEnabled)
        f.addRow("게임할 때 숨길 곳", self.game_scope)
        self.remember_pos = QCheckBox("다시 켜면 지난번 그 자리에서 시작")
        self.remember_pos.setChecked(bool(self.app.cfg.get("remember_pos", True)))
        f.addRow("", self.remember_pos)
        self.name_card = QComboBox()
        for lab, k in (("친구를 한 번 누르면", "click"), ("마우스를 1.5초 올려 두면", "hover"), ("안 띄우기", "off")):
            self.name_card.addItem(lab, k)
        self.name_card.setCurrentIndex(max(0, self.name_card.findData(self.app.name_card_how())))
        self.name_card.setToolTip("호감도 · 지금 하는 일 · 물어보기 같은 빠른 버튼이 있는 작은 카드예요")
        f.addRow("이름표 카드 띄우기", self.name_card)
        self.ontop = QCheckBox("항상 위에 두기")
        self.ontop.setChecked(self.app.on_top)
        f.addRow("", self.ontop)
        note = QLabel("다른 창·전체화면 위에도 보여요. 끄면 창 뒤로 숨어요.")
        note.setWordWrap(True); note.setStyleSheet("color:#887;")
        f.addRow("", note)
        return w

    def size_form(self, f):
        """캐릭터 크기 · 말풍선 글자 크기 (합본은 캐릭터 탭 맨 위, 단독은 화면 탭)"""
        self._sizes_done = True
        # 크기: 미리 정한 크기 + 슬라이더로 세밀하게
        self.sz = QComboBox()
        for lab, v in SIZES:
            self.sz.addItem(f"{lab} ({v})", v)
        self.sz.addItem("직접 지정", 0)
        self.sl = QSlider(Qt.Horizontal); self.sl.setRange(48, 800); self.sl.setSingleStep(4); self.sl.setPageStep(20)
        from PyQt5.QtWidgets import QSpinBox
        self.sl_lab = QSpinBox(); self.sl_lab.setRange(48, 800); self.sl_lab.setSuffix(" px")   # 숫자로 바로 넣기
        self.sl_lab.setKeyboardTracking(False)
        self.sl_lab.valueChanged.connect(lambda v: self.sl.value() != v and self.sl.setValue(v))
        self.sz.activated.connect(lambda i: self.sz.itemData(i) and self.sl.setValue(self.sz.itemData(i)))
        self.sl.valueChanged.connect(self.size_moved)
        self.sl.setValue(self.app.size); self.size_moved(self.app.size)
        row = QHBoxLayout(); row.addWidget(self.sl, 1); row.addWidget(self.sl_lab)
        f.addRow("친구 크기", self.sz)
        f.addRow("", row)
        self.varied = QCheckBox("아이마다 크기 살짝 다르게"); self.varied.setChecked(bool(self.app.cfg.get("varied", False)))
        f.addRow("", self.varied)
        # 캐릭터별 크기: 고른 캐릭터만 기본 크기의 50~200%로
        from PyQt5.QtWidgets import QSpinBox
        self.cs_vals = {k: int(v) for k, v in dict(self.app.cfg.get("char_scale") or {}).items()}
        self.cs_pick = QComboBox()
        self.refresh_character_sizes()
        self.cs_spin = QSpinBox(); self.cs_spin.setRange(50, 300); self.cs_spin.setSingleStep(5); self.cs_spin.setSuffix(" %")

        def _cs_load(_i=None):
            self.cs_spin.blockSignals(True)
            self.cs_spin.setValue(int(self.cs_vals.get(self.cs_pick.currentData(), 100)))
            self.cs_spin.blockSignals(False)

        def _cs_set(v):
            k = self.cs_pick.currentData()
            if k is None:
                return
            if int(v) == 100:
                self.cs_vals.pop(k, None)
            else:
                self.cs_vals[k] = int(v)
        self.cs_pick.currentIndexChanged.connect(_cs_load)
        self.cs_spin.valueChanged.connect(_cs_set)
        _cs_load()
        _cs_reset = QPushButton("모두 100%")
        _cs_reset.clicked.connect(lambda: (self.cs_vals.clear(), _cs_load()))
        _row2 = QHBoxLayout(); _row2.addWidget(self.cs_pick, 1); _row2.addWidget(self.cs_spin); _row2.addWidget(_cs_reset)
        f.addRow("친구별 크기", _row2)

    def refresh_character_sizes(self):
        current = self.cs_pick.currentData()
        chars = [(data.get("label", char), char) for char, data in self.app.chars.items() if "@" not in char]
        self.cs_pick.clear()
        for label, char in sorted(chars):
            self.cs_pick.addItem(label, char)
        self.cs_pick.setCurrentIndex(max(0, self.cs_pick.findData(current)))

    def size_moved(self, v):
        if self.sl_lab.value() != v:
            self.sl_lab.blockSignals(True); self.sl_lab.setValue(v); self.sl_lab.blockSignals(False)
        i = self.sz.findData(v)
        self.sz.setCurrentIndex(i if i >= 0 else self.sz.count() - 1)
