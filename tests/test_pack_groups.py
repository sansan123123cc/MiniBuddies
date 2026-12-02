import os
import unittest
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

QAPP = QApplication.instance() or QApplication([])

from minibuddies.authoring import pack_groups
from minibuddies.catalog import SQUADS


def fake_app(chars, cfg=None):
    return SimpleNamespace(chars={c: {"label": c} for c in chars}, cfg=cfg or {}, saved=[],
                           save_cfg=lambda: True)


class PackGroupTest(unittest.TestCase):
    def test_loose_by_default_and_new_group(self):
        app = fake_app(["chiikawa", "hachiware", "mycat", "mydog"])
        roster = list(app.chars)
        flat = {t: m for _f, boxes in pack_groups.layout(app, roster) for t, _k, m in boxes}
        self.assertEqual(flat[pack_groups.LOOSE], ["mycat", "mydog"])
        pack_groups.set_group(app, "mycat", "new:  창작   마당 ")
        pack_groups.set_group(app, "mydog", "sq:nagano")
        out = pack_groups.layout(app, roster)
        flat = {t: m for _f, boxes in out for t, _k, m in boxes}
        self.assertEqual(flat["창작 마당"], ["mycat"])
        self.assertEqual(flat["먼작귀"], ["chiikawa", "hachiware", "mydog"])
        self.assertNotIn(pack_groups.LOOSE, flat)
        self.assertNotIn("mydog", SQUADS["nagano"])          # 합동 장면·업데이트용 그룹은 그대로
        self.assertEqual([f for f, _ in out][-1], "창작 마당")

    def test_choices_and_forget(self):
        app = fake_app(["chiikawa", "mycat"], {"pack_groups": {"mycat": "new:친구들", "ghost": "sq:nope"}})
        values = [v for _t, v in pack_groups.choices(app)]
        self.assertEqual(values[0], "new:친구들")
        self.assertIn("sq:nagano", values)
        self.assertNotIn("sq:holo3", values)                  # 이 PC에 없는 그룹은 안 보임
        self.assertIsNone(pack_groups.group_of(app, "ghost"))
        pack_groups.forget(app.cfg, "mycat")
        self.assertEqual(pack_groups.custom_names(app), [])
        pack_groups.set_group(app, "mycat", None)
        self.assertNotIn("mycat", app.cfg["pack_groups"])

    def test_chooser_default_and_value(self):
        from minibuddies.ui.pack_group import GroupChooser
        app = fake_app(["chiikawa"])
        chooser = GroupChooser(app, "newcat")
        self.assertEqual(chooser.value(), "new:창작마당")
        chooser.name.setText("우리 집")
        self.assertEqual(chooser.value(), "new:우리 집")
        chooser.combo.setCurrentIndex(chooser.combo.findData("sq:nagano"))
        self.assertEqual(chooser.value(), "sq:nagano")
        chooser.combo.setCurrentIndex(chooser.combo.count() - 1)
        self.assertIsNone(chooser.value())
        app.chars["mycat"] = {"label": "mycat"}
        self.assertIsNone(GroupChooser(app, "mycat").value())   # 이미 깔린 캐릭터(그룹 없음)는 그대로 '그 밖의 친구들'


if __name__ == "__main__":
    unittest.main()
