"""환경설정: 왼쪽 목록 묶음, 설정 찾기 결과, '자주 쓰는 것'의 이어진 칸·바로 가기 + 이름표 카드는 누르면 뜨는지"""
import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QEventLoop, Qt, QTimer
from PyQt5.QtGui import QColor, QImage
from PyQt5.QtWidgets import QApplication

qa = QApplication.instance() or QApplication([])

from minibuddies import app as application
from minibuddies.controllers import namecard
from minibuddies.pets.input import PetInput
from minibuddies.ui.dialogs.settings.find import PATH, clean
from minibuddies.ui.dialogs.settings.nav import GAP, HEAD, PAD, PLACE, ROW, Nav


def wait(ms):
    lo = QEventLoop(); QTimer.singleShot(ms, lo.quit); lo.exec_()


class NavTest(unittest.TestCase):
    def test_groups_are_apart_and_rows_are_close(self):
        n = Nav()
        for i, t in enumerate(PLACE):
            n.insertItem(i, t)
        n.resize(190, 900); n.show(); wait(30)
        rects = [n.visualItemRect(n.item(i)) for i in range(n.count())]
        cells = [n.cell(i, r) for i, r in enumerate(rects)]
        names = list(PLACE)
        for i in range(1, len(names)):
            gap = cells[i].top() - cells[i - 1].bottom() - 1
            same = PLACE[names[i]][0] == PLACE[names[i - 1]][0]
            self.assertEqual(gap, 0 if same else PAD + GAP + HEAD, names[i])     # 묶음 안은 붙고, 묶음끼리는 떨어짐
        self.assertTrue(all(c.height() == ROW for c in cells))
        self.assertLessEqual(rects[-1].bottom(), 626)                            # 창 높이 900 에서 목록이 안 잘림
        n.hide()

    def test_unknown_tab_stands_alone(self):
        n = Nav()
        for i, t in enumerate(("캐릭터", "새 칸", "의상")):
            n.insertItem(i, t)
        self.assertEqual([n.edge(i)[:2] for i in range(3)], [(True, True)] * 3)


class SettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory(prefix="minibuddies-set-")
        root = Path(cls.tmp.name)
        for c in ("reimu", "marisa"):
            (root / "chars" / c).mkdir(parents=True)
            for f in (0, 1, 2, 3):
                im = QImage(64, 64, QImage.Format_ARGB32); im.fill(QColor("#cc4466")); im.save(str(root / "chars" / c / f"{f}.png"))
        (root / "roster.txt").write_text("reimu,marisa", encoding="utf-8")
        (root / "settings.json").write_text(json.dumps({"active": ["reimu"], "mcp": False, "weather": False, "size": 340, "chat": 1}), encoding="utf-8")
        cls.ps = [patch.object(application, "BASE", str(root)), patch.object(application, "CHARS_DIR", str(root / "chars")),
                  patch.object(sys, "argv", [str(root / "buddies.py")])]
        [p.start() for p in cls.ps]
        cls.app = application.App(); cls.app.whatsnew_tick = lambda: None
        cls.app.open_settings(); wait(50)
        cls.d = cls.app.settings_dlg

    @classmethod
    def tearDownClass(cls):
        cls.d.close()
        for t in cls.app.findChildren(QTimer) if hasattr(cls.app, "findChildren") else []:
            t.stop()
        for v in vars(cls.app).values():
            if isinstance(v, QTimer):
                v.stop()
        for b in list(cls.app.buddies):
            b.hide()
        cls.app.buddies = []
        [p.stop() for p in cls.ps]
        cls.tmp.cleanup()

    def found(self, q):
        self.d.set_q.setText(q)
        r = self.d.set_res
        return [(r.item(i).text(), r.item(i).data(PATH)) for i in range(r.count())]

    def test_every_tab_has_a_place(self):
        t = self.d.tabs
        self.assertEqual([t.tabText(i) for i in range(t.count()) if t.tabText(i) not in PLACE], [])
        groups = [PLACE[t.tabText(i)][0] for i in range(t.count())]
        self.assertEqual(len([g for i, g in enumerate(groups) if i == 0 or groups[i - 1] != g]), len(set(groups)))   # 같은 묶음이 흩어져 있지 않음

    def test_find_names_settings_once(self):
        got = self.found("조용히")
        self.assertEqual(got[0], ("수다스러운 정도 · 방해 금지", "움직임·놀이"))
        self.assertIn(("밤에는 조용히", "움직임·놀이 › 수다스러운 정도 · 방해 금지"), got)
        self.assertFalse([x for x, _p in got if "/" in x or len(x) > 60], got)   # 고르기 칸의 보기나 도움말 문장이 그대로 나오지 않음
        names = [(x, p) for x, p in got]
        self.assertEqual(len(names), len(set(names)))

    def test_find_by_tab_name_shows_cards_only(self):
        got = self.found("알림·노래")
        self.assertTrue(got and all("›" not in p for _x, p in got), got)
        self.assertLess(len(got), 8)

    def test_find_shows_value_and_twin_rows_are_hidden(self):
        self.assertIn(("게임할 때 숨길 곳: 게임하는 모니터만 비우기", "화면"), self.found("숨길 곳"))
        self.assertEqual(len([1 for x, _p in self.found("말풍선 보이기") if x == "말풍선 보이기"]), 1)
        self.assertEqual(self.found("없는말입니다")[0][0][:6], "찾는 설정이")

    def test_quick_page_is_linked(self):
        d = self.d
        self.assertEqual(d.q_chat.checkedId(), 1)
        d.q_chat.button(3).click(); self.assertEqual(d.chat_grp.checkedId(), 3)
        d.chat_grp.button(0).click(); self.assertEqual(d.q_chat.checkedId(), 0)
        d.chat_grp.button(1).click()

    def test_tiles_jump_and_open_the_card(self):
        d = self.d
        d.set_q.setText("")
        d.settings_goto("자주 쓰는 것")
        t = next(t for t, _s in d.q_tiles if t.toolTip() or t.full)
        self.assertTrue(t.full)
        d.settings_goto("알림·노래", "매일 하는 게임")
        self.assertEqual(d.tabs.tabText(d.tabs.currentIndex()), "알림·노래")
        c = next(c for c in d.cards if c.title.text() == "매일 하는 게임")
        self.assertFalse(c.box.isHidden()); self.assertEqual(d.set_q.text(), "")      # 찾기 칸은 그대로
        d.settings_goto("자주 쓰는 것")

    def test_opening_again_moves_to_the_tab(self):
        self.app.open_settings("위젯"); self.assertEqual(self.d.tabs.tabText(self.d.tabs.currentIndex()), "위젯")
        self.app.open_settings(False); self.assertEqual(self.d.tabs.tabText(self.d.tabs.currentIndex()), "위젯")

    def test_name_card_choice_is_saved(self):
        d, a = self.d, self.app
        cb = d.gest_cb; self.assertEqual([cb[k].currentData() for k in ("tap", "dbl", "pat", "wheel")], ["card", "ask", "pat", "none"])
        for tap, pat, how in (("none", "card", "hover"), ("none", "pat", "off"), ("card", "pat", "click")):
            cb["tap"].setCurrentIndex(cb["tap"].findData(tap)); cb["pat"].setCurrentIndex(cb["pat"].findData(pat)); d.touch_apply()
            self.assertEqual(a.name_card_how(), how)
        a.name_card_set("hover"); self.assertEqual((a.gest("tap"), a.gest("pat")), ("none", "card")); a.name_card_set("click"); a.cfg.pop("gest")      # 말로 바꿔도 같은 것


class CleanTest(unittest.TestCase):
    def test_clean(self):
        self.assertEqual(clean("명령 팔레트 <span style='x'>&nbsp;새로&nbsp;</span>"), "명령 팔레트")
        self.assertEqual(clean("대답해 줄 AI:"), "대답해 줄 AI")
        self.assertEqual(clean("저장 && 닫기(&S)"), "저장 & 닫기(S)")


class Card(SimpleNamespace):
    b = None
    on = False
    isVisible = lambda self: self.on
    hide = lambda self: setattr(self, "on", False)

    def show_for(self, b):
        self.b, self.on = b, True


class ClickApp(namecard.NameCardController):
    def __init__(self, **cfg):
        self.cfg, self.name_card, self.scene = dict(cfg), Card(), None
        self.b = SimpleNamespace(surface=True, drag=None)
        self.buddies = [self.b]


class NameCardTest(unittest.TestCase):
    def test_click_opens_and_closes(self):
        a = ClickApp()
        a.name_card_click(a.b); self.assertTrue(a.name_card.on)
        a.name_card_click(a.b); self.assertFalse(a.name_card.on)
        a.name_card_maybe(a.b); self.assertFalse(a.name_card.on)          # 가만히 올려 두는 건 쓰다듬기만

    def test_hover_choice_and_old_off_setting(self):
        a = ClickApp(name_card_how="hover")
        a.name_card_click(a.b); self.assertFalse(a.name_card.on)
        a.name_card_maybe(a.b); self.assertTrue(a.name_card.on)
        a = ClickApp(name_card=False)                                     # 예전에 꺼 둔 사람은 계속 꺼짐
        a.name_card_click(a.b); a.name_card_maybe(a.b)
        self.assertFalse(a.name_card.on)

    def test_not_while_gaming_or_in_the_air(self):
        a = ClickApp(); a.game_on = True
        a.name_card_click(a.b); self.assertFalse(a.name_card.on)
        a = ClickApp(); a.b.surface = None
        a.name_card_click(a.b); self.assertFalse(a.name_card.on)

    def test_double_click_does_not_open(self):
        opened = []
        pet = SimpleNamespace(app=SimpleNamespace(name_card_click=opened.append, name_card_hide=lambda: None, cfg={"ask_dbl": False}),
                              drag=object(), moved=False, trail=[1], vx=0, goal=None, surface=True, user_t=0, _click=None, _single_click=lambda: None,
                              set=lambda *a: None)
        ev = SimpleNamespace(button=lambda: Qt.LeftButton)
        PetInput.mouseReleaseEvent(pet, ev); wait(60)
        PetInput.mouseDoubleClickEvent(pet, ev); wait(300)
        self.assertEqual(opened, [])
        pet.drag = object(); PetInput.mouseReleaseEvent(pet, ev); wait(300)
        self.assertEqual(opened, [pet])


if __name__ == "__main__":
    unittest.main()
