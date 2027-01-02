"""한 칸 (기획안 8탄)"""
import datetime as dt
import time
import unittest

from appkit import Kit, wait
from PyQt5.QtCore import QEvent, QObject

from minibuddies.controllers import onebox as ob



class Spy(QObject):
    """뜨는 창 적기. 부모가 없는 글자·단추에 setVisible(True) 를 먼저 하면 아주 작은 창이 떴다가 사라지며 앞 창을 뺏음"""
    def __init__(self):
        super().__init__(); self.got = []

    def eventFilter(self, o, e):
        if e.type() == QEvent.Show and o.isWidgetType() and o.isWindow() and type(o).__module__.startswith("PyQt5"):
            self.got.append(type(o).__name__)
        return False


class OneBoxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa", "fern"], max_on=2, size=120, team=["arisa", "fern", "dorothy"]); cls.app = cls.kit.app
        cls.app.topt.stop()                                       # 윈도우가 아니면 1초마다 창을 숨겼다 다시 띄워서(keep_on_top) 시험 중 칸이 닫힘

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def setUp(self):
        a = self.app; a.cfg.update(one_recent=[], ask_drafts={}); a.cfg.pop("limit", None); self.sent = []; a.ask_send = lambda b, q, force_window=False: self.sent.append(q)
        self.w = ob.OneBox(a, a.buddies[0], center=True)

    def tearDown(self):
        try:
            self.w.close()
        except RuntimeError:
            pass
        wait(10)

    def rows(self, t):
        self.w.ed.setPlainText(t); return self.w.rows

    def test_top_row(self):
        kind = lambda t: self.rows(t)[0]["kind"]
        self.assertEqual(kind("노래 꺼 줘"), "act"); self.assertEqual(self.w.rows[-1]["kind"], "ask")
        self.assertEqual(kind("램 뭐가 먹어?"), "act"); self.assertEqual(kind("포즈 시트 팔이 왜 어긋나?"), "ask"); self.assertEqual(kind("아무말대잔치"), "ask"); self.assertEqual(kind("글자 크기"), "설정")
        self.assertEqual(self.rows("ㄷㄹㅅ")[0]["name"], "도로시 부르기"); self.assertEqual(kind("날씨 이야기 해 주면서 오늘 저녁 메뉴를 골라 봐"), "ask")

    def test_long_paste_is_only_a_question(self):
        self.assertEqual([r["kind"] for r in self.rows("배경 바꿔 줘 " * 12) if r["kind"] != "job"], ["ask"]); self.assertEqual([r["kind"] for r in self.rows("배경\n바꿔 줘")][0], "ask")

    def test_switch_is_flipped_right_here(self):
        a = self.app; a.cfg["weather"] = True; r = next(r for r in self.rows("날씨 따라") if r["kind"] == "설정"); self.assertIn("끄기", r["name"]); self.assertIn("지금 켬", r["sub"]); r["run"](); self.assertFalse(a.cfg["weather"]); self.assertTrue(r["open"])

    def test_every_setting_says_its_value(self):
        from minibuddies.controllers.settings_talk import SETTINGS, value_of
        from minibuddies.ui.dialogs.settings.nav import PLACE
        for s in SETTINGS:
            self.assertTrue(value_of(self.app, s), s[0]); self.assertTrue(not s[6] or s[6] in PLACE, s[6])

    def test_dangerous_needs_a_second_press(self):
        done = []; self.w.items = [{"group": "할 일", "label": "위젯 모두 지우기", "path": "우클릭", "run": lambda: done.append(1)}]; self.rows("위젯 모두"); self.w.enter(); wait(20); self.assertEqual(done, []); self.assertIn("한 번 더", self.w.ws[0].nm.text()); self.w.enter(); wait(30); self.assertEqual(done, [1])

    def test_arrows_and_ask(self):
        self.rows("글자 크기"); n = len(self.w.rows); self.w.move_sel(-1); self.assertEqual(self.w.sel, n - 1); self.assertEqual(self.w.rows[self.w.sel]["kind"], "ask"); self.w.enter(); self.assertEqual(self.sent, ["글자 크기"])

    def test_limit_is_told(self):
        a = self.app; a.ask_engine = lambda: "claude"; a.cfg["limit"] = {"until": time.time() + 3600, "sure": True}
        try:
            self.assertIn("한도", self.w.ask_row("x")["sub"])
        finally:
            del a.__dict__["ask_engine"]

    def test_empty_box_suggests_by_time(self):
        a = self.app; a.cfg["attend"] = {"sites": []}; night = ob.suggest(a, self.w, dt.datetime(2027, 1, 2, 23, 30)); day = ob.suggest(a, self.w, dt.datetime(2027, 1, 2, 14)); self.assertIn("늦었어요", night[0]["sub"]); self.assertIn("집중", day[0]["name"]); self.assertGreaterEqual(len(day), 3)
        self.rows(""); self.assertEqual(len(self.w.rows), 3); self.w.enter(); self.assertEqual(self.sent, [])          # 빈 칸에서 Enter 는 아무 일도 안 함
        a.cfg["one_recent"] = [["말", "비 오는 배경"]]; self.w._key = None; self.w.look(); self.assertEqual(self.w.rows[-1]["name"], "비 오는 배경")

    def test_same_box_from_both_ways(self):
        a = self.app; a.open_palette(); p = a.palette; self.assertIsInstance(p, ob.OneBox); self.assertTrue(p.center); a.open_palette(); self.assertIsNone(a.palette); a.ask_open_box(a.buddies[0]); self.assertFalse(a.ask_box.center); a.ask_box.close()

    def test_korean_typing_never_moves_the_window(self):
        """조합 중인 한글: 창 크기·자리·줄을 안 건드리고, 멈추면 조합 중인 글자까지 봄"""
        from PyQt5.QtGui import QInputMethodEvent
        from PyQt5.QtWidgets import QApplication
        a = self.app; b = a.buddies[0]
        for center in (True, False):
            a.cfg["ask_drafts"] = {}; w = ob.OneBox(a, b, center=center); w.show(); wait(80); spy = Spy(); QApplication.instance().installEventFilter(spy); g = w.geometry(); calls = []; w.follow.stop(); w._was_active = False; w.isActiveWindow = lambda: True; real = w.make; w.make = lambda q: calls.append(q) or real(q)

            def key(pre, commit=""):
                n = len(calls); e = QInputMethodEvent(pre, []); e.setCommitString(commit); QApplication.sendEvent(w.ed, e); self.assertEqual(len(calls), n); self.assertEqual(w.size(), g.size()); b.fx += 40; w.place(); self.assertTrue(not pre or w.pos() == g.topLeft())
            for x in (("ㄲ",), ("꺼",), ("ㄷ", "꺼"), ("다",), ("ㅋ", "다"), ("켜",)):
                key(*x)
            wait(120); self.assertEqual(calls, []); wait(280); self.assertEqual(calls, ["꺼다켜"]); self.assertEqual(w.q(), "꺼다켜"); key("", "켜"); wait(150); self.assertEqual(w.ed.toPlainText(), "꺼다켜"); self.assertEqual(w.q(), "꺼다켜")
            for t in ("", "글자", "노래 꺼 줘", "아무말대잔치", "ㄷㄹㅅ", "배경 " * 40):
                w.ed.setPlainText(t); wait(10); self.assertEqual(w.height(), g.height(), t); self.assertLessEqual(len(w.rows), w.most); self.assertTrue(all(r.geometry().bottom() <= w.area.height() for r in w.ws), t)
            self.assertIn("ask", [r["kind"] for r in w.rows]); QApplication.instance().removeEventFilter(spy); self.assertEqual(spy.got, []); w.close(); wait(10)          # 글을 쓰는 동안 다른 창이 하나도 안 떠야 함 (뜨면 한글 조합이 끊김)

    def test_broken_hangul_is_joined_again(self):
        """윈도우 입력기가 글쇠마다 끊겨서 ㅇㅛㅈㅡㅁ 으로 들어와도 요즘 으로 (app.hangul)"""
        from PyQt5.QtGui import QInputMethodEvent
        from PyQt5.QtWidgets import QApplication
        w = self.w; w.show(); w._was_active = False; w.isActiveWindow = lambda: True; self.app.hangul.moved(None, w.ed)
        for c in "ㅇㅛㅈㅡㅁ":
            for pre, done in ((c, ""), ("", c)):
                e = QInputMethodEvent(pre, []); e.setCommitString(done); QApplication.sendEvent(w.ed, e); wait(90)
        self.assertEqual(w.ed.toPlainText(), "요즘"); self.assertEqual(w.q(), "요즘")

    def test_works_with_nobody_on_screen(self):
        w = ob.OneBox(self.app, None, center=True); w.ed.setPlainText("이게 뭐야?"); w.enter(); self.assertEqual(self.sent, []); w.close()


if __name__ == "__main__":
    unittest.main()
