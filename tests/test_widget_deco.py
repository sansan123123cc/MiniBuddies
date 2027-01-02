"""위젯 꾸미기 · 묶음 · 새 위젯 (기획안 15탄)"""
import json
import os
import time
import unittest

from PyQt5.QtCore import QPoint, QRect, Qt
from PyQt5.QtTest import QTest

from appkit import Kit, wait

from minibuddies.controllers import widgetsets as ws
from minibuddies.widgets import deco, desk, extra


class DecoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kit = Kit(active=["arisa"], max_on=1, size=120); cls.app = cls.kit.app
        if not hasattr(cls.app, "widget_wins"):
            cls.app.widgets_boot(); cls.app.widgets_boot = lambda: None

    @classmethod
    def tearDownClass(cls):
        cls.kit.stop()

    def setUp(self):
        a = self.app; a.cfg.update(widget_keep=[], widget_sets=[], widget_auto={}, widget_back=None); a.cfg["widgets"] = {"on": True, "items": []}; a.widgets_show(True); a.game_busy = lambda: False; a.focus_phase = None; a._wg_situ = None; self.toast = []; a.undo_toast = lambda m, u=None: self.toast.append((m, u))

    def tearDown(self):
        if getattr(self.app, "deco", None):
            self.app.deco.finish()
        wait(10)

    def open(self):
        self.app.widgets_deco(); d = self.app.deco; return d, d.layers[0]

    def test_put_size_undo_done(self):
        d, l = self.open(); a = d.add("clock", l); d.add("clock", l); self.assertEqual(len(d.items), 1, "시계는 하나면 됨"); d.add("memo", l); d.add("memo", l); self.assertEqual(len(d.items), 3)
        rs = [d.rect(i) for i in d.items]; self.assertFalse(any(x.intersects(y) for n, x in enumerate(rs) for y in rs[n + 1:]), "빈자리에 놓임")
        d.sel = a["id"]; d.size("l"); self.assertEqual(d.one()["w"], int(desk.TYPES["clock"][2][0] * 1.3)); d.remove(); self.assertEqual(len(d.items), 2); d.undo(); d.undo(); self.assertEqual(next(i for i in d.items if i["type"] == "clock")["size"], "m")
        l.grab(); d.finish(); self.assertIsNone(self.app.deco); self.assertEqual(len(self.app.widget_wins), 3); self.assertTrue(all(i["lock"] for i in self.app.wgcfg()["items"])); self.toast[-1][1](); self.assertEqual(self.app.wgcfg()["items"], [])

    def test_drag_in_from_tray_and_move(self):
        d, l = self.open(); b = l.kinds["clock"]; QTest.mousePress(b, Qt.LeftButton); c = b.mapToGlobal(QPoint(40, 20)); d.drag = ("new", "clock"); d.ghost = QPoint(300, 200); l.grab(); b.at = c
        from PyQt5.QtGui import QMouseEvent
        from PyQt5.QtCore import QEvent, QPointF
        b.mouseReleaseEvent(QMouseEvent(QEvent.MouseButtonRelease, QPointF(0, 0), QPointF(300, 200), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)); self.assertEqual(len(d.items), 1); self.assertTrue(d.rect(d.items[0]).contains(300, 200))
        it = d.items[0]; was = d.rect(it).topLeft(); p = d.rect(it).center(); QTest.mousePress(l, Qt.LeftButton, pos=l.mapFromGlobal(p)); QTest.mouseMove(l, l.mapFromGlobal(p + QPoint(60, 41))); wait(10)
        l.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, QPointF(0, 0), QPointF(p + QPoint(60, 41)), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)); l.mouseReleaseEvent(None); self.assertEqual(d.rect(it).topLeft() - was, QPoint(60, 40)); QTest.keyClick(l, Qt.Key_Left); self.assertEqual(d.rect(it).x(), was.x() + 40)
        QTest.keyClick(l, Qt.Key_Escape); wait(20); self.assertIsNone(self.app.deco)

    def test_snap(self):
        g = QRect(0, 0, 1000, 700); o = [QRect(300, 100, 200, 100)]; p, lines = deco.snap(QRect(306, 215, 120, 80), o, g); self.assertEqual((p.x(), p.y()), (300, 212)); self.assertEqual(len(lines), 2); p, lines = deco.snap(QRect(601, 333, 120, 80), o, g); self.assertEqual(((p.x() - desk.EDGE) % 20, (p.y() - desk.EDGE) % 20, lines), (0, 0, [])); self.assertEqual(deco.snap(QRect(603, 333, 9, 9), o, g, True)[0], QPoint(603, 333))

    def test_set_follows_the_edge(self):
        it = {"id": "a", "type": "clock", "mon": None, "x": 0, "y": 40, "w": 200, "h": 100}; g = ws.screen_named(None).availableGeometry(); it["x"] = g.width() - 200 - 30; p = ws.pack(it); self.assertEqual((p["ax"], p["dx"]), ("r", 30)); self.assertEqual(ws.unpack(p, QRect(0, 0, 1600, 900))["x"], 1600 - 230)

    def test_memo_text_survives_sets(self):
        a = self.app; m = a.widget_add("memo"); m["opts"]["text"] = "중요"; self.assertTrue(a.widget_set_save("내 것")); self.assertFalse(a.widget_set_save("한눈에")); a.widget_set_use("깔끔하게"); self.assertEqual([i["type"] for i in a.wgcfg()["items"]], ["clock"])
        a.widget_set_use("일하는 날"); self.assertEqual(next(i for i in a.wgcfg()["items"] if i["type"] == "memo")["opts"]["text"], "중요"); a.widget_set_use("깔끔하게"); a.widget_set_use("내 것"); self.assertEqual([i["opts"].get("text") for i in a.wgcfg()["items"]], ["중요"]); a.widget_set_drop("내 것"); self.assertEqual(len(a.widget_sets()), 4)

    def test_builtin_sets_fit(self):
        from unittest.mock import patch
        g = QRect(0, 0, 1920, 1040); sc = type("S", (), {"availableGeometry": lambda s: g})()
        for n in ws.BUILTIN:
            with patch.object(ws, "screen_named", lambda _n: sc):
                rows = ws.builtin(n, None)
            rs = [QRect(*(ws.unpack(r, g)[k] for k in "xywh")) for r in rows]
            self.assertFalse(any(x.intersects(y) for i, x in enumerate(rs) for y in rs[i + 1:]), n)

    def test_auto_switch_and_back(self):
        a = self.app; m = a.widget_add("memo"); a.cfg["widget_auto"] = {"on": True, "game": "게임하는 날"}; a.game_busy = lambda: True; a.widget_auto_tick(); self.assertIn("sys", [i["type"] for i in a.wgcfg()["items"]]); m2 = [i for i in a.cfg["widget_keep"] if i["type"] == "memo"][0]; m2["opts"]["text"] = "그사이"
        a.game_busy = lambda: False; a.widget_auto_tick(); self.assertEqual([i["type"] for i in a.wgcfg()["items"]], ["memo"]); self.assertEqual(a.wgcfg()["items"][0]["opts"]["text"], "그사이"); self.assertFalse(a.cfg.get("widget_back"))

    def test_asks_once_after_first_game(self):
        a = self.app; a.widget_add("memo"); a.widget_add("clock"); n = []; a.widget_auto_ask = lambda: n.append(1)
        for v in (True, False, True, False):
            a.game_busy = lambda v=v: v; a.widget_auto_tick()
        del a.__dict__["widget_auto_ask"]; self.assertEqual(n, [1]); self.assertEqual(len(a.wgcfg()["items"]), 2)

    def test_new_widgets(self):
        a = self.app; a.cfg["attend"] = {"sites": [{"name": "가", "url": "https://a"}, {"name": "나", "url": "https://b"}]}; p = os.path.join(self.kit.root if hasattr(self.kit, "root") else "/tmp", "u.json")
        with open(p, "w") as f:
            json.dump({"ts": time.time() - 9000, "rows": [{"label": x, "pct": n, "svc": s} for x, n, s in (("주간", 50, "Claude"), ("세션", 80, "Claude"), ("모델", 10, "Claude"), ("D1", 99, "Cloudflare"))]}, f)
        a.USAGE_JSON = p; ids = {k: a.widget_add(k)["id"] for k in ("attend", "today", "usage")}; w = a.widget_wins; self.assertIn("0 / 2", w[ids["attend"]].t.text()); self.assertIn("챙길 것", w[ids["today"]].t.text()); self.assertEqual([r[0] for r in w[ids["usage"]].b.rows], ["Claude 세션", "Claude 주간"]); self.assertIn("2시간 전", w[ids["usage"]].s.text()); self.assertEqual(extra.usage_rows({}), []); w[ids["usage"]].grab(); del a.USAGE_JSON


if __name__ == "__main__":
    unittest.main()
