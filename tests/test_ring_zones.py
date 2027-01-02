"""동그란 메뉴(24탄) · 펫 만지는 법(10탄) · 여기까지만 다녀(25탄)"""
import math
import time
import unittest
from unittest.mock import patch

from appkit import Kit, wait
from PyQt5.QtCore import QPoint, QRect, Qt
from PyQt5.QtTest import QTest

from minibuddies import app as application, desktop
from minibuddies.controllers import gestures, zones
from minibuddies.controllers.zones import free_spans
from minibuddies.ui import ringmenu as rm


class PlaceTest(unittest.TestCase):
    AREA = (0, 0, 1000, 700)

    def check(self, n, x, y, r=132):
        pts = rm.place(n, x, y, r, 38, self.AREA)
        self.assertEqual(len(pts), n)
        for a, b in pts:
            self.assertTrue(37 <= a <= 963 and 37 <= b <= 663, (n, x, y, a, b))
        for i, p in enumerate(pts):
            for q in pts[i + 1:]:
                self.assertGreaterEqual(math.dist(p, q), 75.5, (n, x, y))
        return pts

    def test_everywhere_on_screen(self):
        for n in (1, 3, 4, 6, 8, 11):
            for x in range(0, 1001, 100):
                for y in range(0, 701, 100):
                    self.check(n, x, y, max(132, 42 / math.sin(math.pi / max(3, n))))

    def test_middle_is_a_circle_from_the_top(self):
        p = self.check(6, 500, 350); self.assertAlmostEqual(p[0][0], 500); self.assertAlmostEqual(p[0][1], 218); self.assertGreater(p[1][0], 500)

    def test_slots(self):
        self.assertEqual(rm.slots({}), rm.DEFAULT)
        self.assertEqual(rm.slots({"ring": ["wall", "ask", "more", "x", "wall"]}), ["wall", "ask", "outfit", "music", "focus", "more"])

    def test_spans(self):
        self.assertEqual(free_spans(0, 100, [(30, 50)], 20), [(0, 30), (50, 100)])
        self.assertEqual(free_spans(0, 100, [(0, 90)], 20), [])
        self.assertEqual(free_spans(0, 100, [(10, 30), (20, 60)], 20), [(60, 100)])


class AppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa", "fern"], max_on=2, size=120); cls.app = cls.kit.app

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def setUp(self):
        a = self.app
        a.cfg.update(zones={}, home=None, zone_home=False, gest={}, gest_n={}, menu_style="ring"); a.zones_off(); a.type_rect = None
        for b in a.buddies:
            b.zone_ok = 0; b.goal = None; b.drop_rope(); b.drag = None
            b.fx = 300.0; b.stand_on(b.surfaces()[-1]); b.set("idle", 9999)
        self.b = next(b for b in a.buddies if b.char == "arisa")
        f = next(b for b in a.buddies if b.char == "fern"); f.fx = float(f.scr().left() + 2)        # 서로 밀지 않게 멀리

    def until(self, b, ok, n=4000):
        for _ in range(n):
            b.step()
            if ok():
                return
        self.fail(f"{n} 걸음 안에 안 됨: {b.state} fx={b.fx} vx={b.vx}")

    def run_steps(self, b, n):
        xs = []
        for _ in range(n):
            b.step(); xs.append(b.fx)
        return xs

    # ── 메뉴 ──
    def test_ring_opens_goes_one_deeper_and_back(self):
        a, b = self.app, self.b
        a.menu_open(QPoint(300, 300), b); r = a.ring
        self.assertEqual([n for _i, n, _f in r.items], ["물어보기", "옷", "노래", "집중", "숨기", "더 보기"])
        r.go(3); self.assertEqual([i for i, _n, _f in r.items], ["25", "50", "90"]); self.assertTrue(r.back)
        r.go(99); self.assertEqual(len(r.items), 6)
        QTest.keyClick(r, Qt.Key_2); self.assertGreaterEqual(len(r.items), 2); self.assertIn("✓", " ".join(n for _i, n, _f in r.items))
        QTest.keyClick(r, Qt.Key_Escape); self.assertIsNone(a.ring)

    def test_picking_clothes_changes_them(self):
        a, b = self.app, self.b; now = a.outfit["arisa"]
        a.menu_open(QPoint(300, 300), b); a.ring.go(1)
        k = next(i for i, o in enumerate(a.outfits["arisa"]) if o != now)
        a.ring.go(k); wait(50); self.assertNotEqual(a.outfit["arisa"], now); self.assertIsNone(a.ring)

    def test_one_outfit_pet_says_hello(self):
        a = self.app; f = next(b for b in a.buddies if b.char == "fern")
        a.menu_open(QPoint(300, 300), f); self.assertEqual(a.ring.items[1][1], "안녕 하기"); a.ring.go(1); self.assertIsNone(a.ring)

    def test_closes_by_itself(self):
        a = self.app; a.menu_open(QPoint(300, 300), self.b); a.ring.t0 -= 4; wait(60); self.assertIsNone(a.ring)

    def test_more_has_everything(self):
        a = self.app; a.menu_open(QPoint(300, 300), self.b); a.ring.go(5); wait(50)
        m = a._more; names = [c[0] for _t, g in m.groups(self.b) for c in g if c[1] is not None]
        for w in ("🏷️ 이름표", "🧸 둘이 놀기", "🎉 모여 놀기", "👋 친구 부르기", "🌄 배경", "🧩 위젯", "◐ 투명도", "⏰ 예약 알림", "⚙️ 설정", "⏻ 종료"):
            self.assertIn(w, names)
        m.close()

    def test_old_menu_can_stay(self):
        a = self.app; a.cfg["menu_style"] = "list"; got = []
        with patch.object(application.App, "menu", lambda s, p, b, **k: got.append(b)):
            a.menu_open(QPoint(1, 1), self.b)
        self.assertEqual(got, [self.b]); self.assertIsNone(a.ring)

    # ── 손짓 ──
    def test_gesture_defaults_and_old_settings(self):
        a = self.app
        self.assertEqual([a.gest(k) for k in ("tap", "dbl", "pat", "wheel")], ["card", "ask", "pat", "none"])
        a.cfg.update(name_card_how="hover", ask_dbl=False); self.assertEqual([a.gest(k) for k in ("tap", "dbl", "pat")], ["none", "none", "card"])
        a.cfg.update(name_card_how="click", ask_dbl=True)

    def test_hints_go_away_after_two(self):
        a = self.app; self.assertEqual(len(a.gest_left()), 5)
        for _ in range(2):
            a.gest_count("tap"); a.gest_count("drag")
        self.assertEqual([w for _i, w, _r in a.gest_left()], ["따닥하면", "오른쪽 클릭", "올려 두면"])
        a.cfg["gest_t0"] = time.time() - 8 * 86400; self.assertEqual(a.gest_left(), [])
        a.gest_again(); self.assertEqual(len(a.gest_left()), 5)

    def test_alt_only_over_a_pet(self):
        a, b = self.app, self.b
        with patch.object(gestures, "alt_down", lambda: True):
            a._alt_tick(QPoint(-500, -500)); self.assertFalse(a.alt_through)
            a._alt_tick(b.geometry().center()); self.assertTrue(a.alt_through); a.passthru_apply(); self.assertAlmostEqual(b.windowOpacity(), .3, 1)
            a._alt_tick(QPoint(-500, -500)); self.assertTrue(a.alt_through)
        a._alt_tick(b.geometry().center()); self.assertFalse(a.alt_through); self.assertAlmostEqual(b.windowOpacity(), 1.0, 1)

    # ── 다니는 곳 ──
    def zone(self, x, w):
        self.app.cfg["zones"] = {desktop.target_screen().name(): [[x, .6, w, .4]]}; self.app.zones_off()

    def test_turns_around_before_a_zone(self):
        a, b = self.app, self.b; g = b.scr(); self.zone(.5, .2)
        b.fx = g.left() + g.width() * .5 - b.S - 10; b.set("walk", 9999); b.vx = 2.5; edge = g.left() + g.width() * .5
        xs = self.run_steps(b, 60); self.assertLessEqual(max(xs) + b.S * .8, edge + 1); self.assertLess(b.vx, 0)

    def test_walks_out_when_painted_over(self):
        a, b = self.app, self.b; g = b.scr(); b.fx = g.left() + g.width() * .5; self.zone(.4, .3); a.zones_apply()
        self.until(b, lambda: b.fx + b.S * .8 <= g.left() + g.width() * .4 + 2 or b.fx + b.S * .2 >= g.left() + g.width() * .7 - 2)

    def test_put_by_hand_stays_ten_minutes(self):
        a, b = self.app, self.b; g = b.scr(); b.fx = g.left() + g.width() * .5; self.zone(.4, .3); b.zone_ok = time.monotonic() + 600; b.set("idle", 9999)
        x = b.fx; self.run_steps(b, 60); self.assertEqual(b.fx, x)

    def test_stays_home(self):
        a, b = self.app, self.b; g = b.scr(); a.cfg.update(home={"mon": desktop.target_screen().name(), "x": .8}, zone_home=True); a.zones_off()
        self.until(b, lambda: abs(b.cx - a.home_x(b)) < b.S * .2); x = b.cx
        b.set("walk", 300); b.vx = 2; self.run_steps(b, 200); self.assertLess(abs(b.cx - x), b.S * .5)

    def test_everything_painted(self):
        a = self.app; self.zone(0, 1); self.assertTrue(a.zone_nowhere and a.zone_only_home()); self.assertEqual(desktop.OFF, set())

    def test_moves_aside_while_typing_then_comes_back(self):
        a, b = self.app, self.b; g = b.scr(); win = QRect(int(g.left() + g.width() * .3), g.top(), int(g.width() * .4), g.height())
        b.fx = g.center().x() - b.S / 2; c = [(7, (10, 10), win)]
        with patch.object(zones, "caret", lambda: c[0]):
            a._type_tick(); a._type_tick(); self.assertIsNone(a.type_rect)               # 커서가 그대로면 글을 쓰는 게 아님
            c[0] = (7, (18, 10), win); a._type_tick(); self.assertEqual(a.type_rect, win)
            self.until(b, lambda: b.fx + b.S * .8 <= win.left() + 4 or b.fx + b.S * .2 >= win.right() - 4)
            a.type_t -= 61; a._type_tick(); self.assertIsNone(a.type_rect)
            self.until(b, lambda: abs(b.cx - g.center().x()) < b.S)                 # 있던 자리로
            a.cfg["type_way"] = "fade"; c[0] = (7, (30, 10), win); a._type_tick(); b.fx = g.center().x(); b.move(int(b.fx), int(b.fy)); self.assertTrue(a.zone_fade(b))
        a.cfg["type_way"] = "side"; a.type_rect = None


if __name__ == "__main__":
    unittest.main()
