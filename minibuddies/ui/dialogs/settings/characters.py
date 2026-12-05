"""Character and outfit settings tabs."""

import os
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from minibuddies.authoring.pack_groups import layout
from minibuddies.catalog import DORO_MOTION_DIR
from minibuddies.desktop import CHAR_SCREEN
from minibuddies.runtime import CHARS_DIR


from minibuddies.ui.dialogs.settings.chargrid import CharGrid


class CharacterTabs(CharGrid):
    def character_pick_label(self, char):
        label = self.app.chars[char]["label"]
        count = len(self.app.outfits.get(char, {}))
        return f"{label} ({count}가지 모습)" if count > 1 else label

    # 캐릭터: 그림 카드 격자 + 크기 (chargrid.py)
    def tab_chars(self):
        w = QWidget(); lay = QVBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.build_char_page(), 1)
        szbox = QGroupBox("크기"); sf = QFormLayout(szbox)
        self.size_form(sf)
        lay.addWidget(szbox)
        return w

    @staticmethod
    def _cho(s):
        """한글 → 초성 (검색에서 'ㅎㄹ' 로 '홀로라이브' 찾기)"""
        t = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
        return "".join(t[(ord(ch) - 0xAC00) // 588] if "가" <= ch <= "힣" else ch for ch in s)

    # 의상: 캐릭터별 옷 고르기 + 알아서 갈아입기
    def tab_outfit(self):
        w = QWidget(); f = QFormLayout(w)
        # 캐릭터별 옷 고르기는 우클릭 메뉴 '옷 갈아입기'로 (여기엔 켜고 끄는 것만)
        on = QLabel("옷은 캐릭터를 우클릭 → '옷 갈아입기'에서 골라요. 한 캐릭터만 그대로 두려면 거기서 '이 모습 고정'을 켜요."); on.setWordWrap(True); on.setStyleSheet("color:#9a8592;")
        f.addRow("", on)
        self.oauto = QCheckBox("가끔(12~25분마다) 알아서 옷 갈아입기")
        self.oauto.setChecked(self.app.cfg.get("outfit_auto", True))
        f.addRow("", self.oauto)
        self.doro_mo = None
        if "dorothy" in self.app.outfits and os.path.exists(os.path.join(CHARS_DIR, DORO_MOTION_DIR, "0.png")):
            self.doro_mo = QCheckBox("도로롱 모션 버전 쓰기")
            self.doro_mo.setChecked(bool(self.app.cfg.get("doro_motion", False)))
            self.doro_mo.toggled.connect(self.doro_motion_warn)
            f.addRow("", self.doro_mo)
            dn = QLabel("동작이 훨씬 많지만 생김새가 원본과 달라요."); dn.setWordWrap(True); dn.setStyleSheet("color:#887;")
            f.addRow("", dn)
        return w

    def doro_motion_warn(self, on):
        if not on:
            return
        from PyQt5.QtWidgets import QMessageBox
        r = QMessageBox.question(self, "도로롱 모션 버전",
                                 "모션 버전 도로롱은 원래 도로롱과 모습이 많이 달라요!\n"
                                 "(머리가 훨씬 크고, 강아지처럼 네 발로 걸어 다니는 모습이에요)\n\n"
                                 "대신 걷기·매달리기·개성 동작·사격 같은 움직임이 훨씬 많아요.\n그래도 바꿀까요?",
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if r != QMessageBox.Yes:
            self.doro_mo.blockSignals(True); self.doro_mo.setChecked(False); self.doro_mo.blockSignals(False)

    def pick_set(self, which):
        for c, cb in self.picks.items():
            cb.setChecked(c in which)

    def group_toggle(self, mem):
        """그룹 버튼: 다 켜져 있으면 그 그룹만 모두 끄고, 아니면 그 그룹만 모두 켬 (다른 그룹은 그대로)"""
        on = not all(self.picks[c].isChecked() for c in mem if c in self.picks)
        for c in mem:
            if c in self.picks:
                self.picks[c].setChecked(on)
        self.group_labels()
