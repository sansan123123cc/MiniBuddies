"""설정 창이 좁거나 글자가 커도 오른쪽이 안 잘리나 · 옷장에 다 나오나 · 진짜 화면에 칠하기"""
import unittest

from appkit import Kit, qa, wait
from PyQt5.QtCore import QEvent, QPointF, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QAbstractScrollArea, QPushButton

from minibuddies.ui import zonepaint as zp
from minibuddies.ui.flow import Cards


class PureTest(unittest.TestCase):
    def test_tidy(self):
        self.assertEqual(zp.tidy([], (.5, .5, .3, .45)), [[.5, .5, .3, .5]])                         # 바닥 가까이면 바닥까지
        self.assertEqual(zp.tidy([[.1, .1, .1, .1], [.8, .1, .1, .1]], (0, 0, .5, .5)), [[.8, .1, .1, .1], [0, 0, .5, .5]])

    def test_cards_fold(self):
        c = Cards(3, 200, 8); [c.add(QPushButton(str(i))) for i in range(4)]
        for w, n in ((700, 3), (500, 2), (250, 1), (700, 3)):
            c.resize(w, 300); c.show(); wait(10); self.assertEqual(c.cols, n)
        c.hide()


class FitTest(unittest.TestCase):
    def pages(self, size, widths):
        k = Kit(500, text_size=size, active=["arisa"], max_on=1)
        try:
            k.app.open_settings(); wait(200); d = k.app.settings_dlg; bad = []
            for w in widths:
                d.setMinimumWidth(0); d.resize(w, 860); wait(80)
                for i in range(d.tabs.count()):
                    d.tabs.setCurrentIndex(i); wait(40); s = d.tabs.widget(i)
                    if isinstance(s, QAbstractScrollArea) and s.horizontalScrollBar().maximum() > 4:
                        bad.append((w, d.tabs.tabText(i), s.horizontalScrollBar().maximum()))
            d.close(); return bad
        finally:
            k.stop()

    def test_normal_text(self):
        self.assertEqual(self.pages(1, (940, 1240)), [])

    def test_biggest_text(self):
        self.assertEqual(self.pages(3, (1060,)), [])


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa", "fern"], max_on=2, size=120); cls.app = cls.kit.app

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def test_wardrobe_shows_everyone(self):
        a = self.app; a.open_settings("의상"); wait(300); d = a.settings_dlg; w = next(x for x in d.findChildren(object) if type(x).__name__ == "Wardrobe")
        who = [w.lst.item(i).data(Qt.UserRole) for i in range(w.lst.count())]; self.assertEqual(sorted(x for x in who if x), sorted(c for c in a.chars if a.chars[c]))
        one = next(c for c in who if c and len(a.outfits.get(c, [])) < 2); w.pick(one); self.assertFalse(w.fq.isEnabled() and w.fq.isVisible())      # 옷이 한 벌이면 갈아입기가 없음
        w.pick("arisa"); self.assertEqual(w.c, "arisa"); d.close()

    def drag(self, s, p, q):
        W, H = s.width(), s.height(); p, q = QPointF(p[0] * W, p[1] * H), QPointF(q[0] * W, q[1] * H)
        for t, x, b in ((QEvent.MouseButtonPress, p, Qt.LeftButton), (QEvent.MouseButtonRelease, q, Qt.LeftButton)):
            qa.sendEvent(s, QMouseEvent(t, x, b, Qt.LeftButton, Qt.NoModifier))

    def test_paint_on_the_real_screen(self):
        a = self.app; a.cfg.pop("zones", None); a.cfg.pop("home", None); a.open_settings("움직임·놀이"); wait(200); d = a.settings_dlg
        d.zone_paint(); wait(400); self.assertFalse(d.isVisible()); s = a.zone_job.sheets[0]; n = s.sc.name()
        self.drag(s, (.5, .5), (.8, .95)); self.drag(s, (.1, .1), (.102, .102))                      # 살짝 누른 건 안 칠함
        a.zone_job.end(True); wait(300); z = a.cfg["zones"][n]; self.assertEqual(len(z), 1); self.assertAlmostEqual(z[0][1] + z[0][3], 1, 2)
        self.assertTrue(d.isVisible() and a.zone_job is None); self.assertEqual(d.zmap.zones, a.cfg["zones"])
        d.zone_paint(); wait(400); a.zone_job.wipe(); QTest.keyClick(a.zone_job.sheets[0], Qt.Key_Escape); wait(300)
        self.assertEqual(a.cfg["zones"][n], z); self.assertTrue(d.isVisible()); d.close(); a.cfg.pop("zones", None)


if __name__ == "__main__":
    unittest.main()
