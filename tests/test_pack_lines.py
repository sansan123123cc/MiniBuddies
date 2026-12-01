import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication

QAPP = QApplication.instance() or QApplication([])

from minibuddies import app as application
from minibuddies.authoring.archive import export_archive, load_archive
from minibuddies.authoring.installed import install_into, uninstall_from
from minibuddies.authoring.lines import ENTRANCE_LINES, validate_lines
from minibuddies.authoring.project import Project, Skin
from minibuddies.catalog import CASUAL_CHARS, CHAR_CALL, CRY_LINES, TOUCH_LINES
from minibuddies.ui.editor.lines import LinesPanel

from test_pack_editor import make_png


LINES = {"version": 1, "speech": "casual", "call": "함장", "birthday": "11-11",
         "entrance": ["짜잔, 나 왔어!", "안녕~"], "idle": ["심심해~", "뭐 하고 놀까?"], "idle_frames": [12],
         "pat": ["헤헤 좋아"], "cry": ["흐앙"], "alarm_morning": ["일어나 함장!"], "weather_rain": ["비다!"],
         "pepero_give": ["{n}, 빼빼로!"], "bio": "수다스러운 고양이"}


class PackLinesTest(unittest.TestCase):
    def test_lines_round_trip_install_and_uninstall(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="mb-lines-")))
        chars = root / "chars"
        base = make_png(chars / "reimu" / "0.png", "#de527e")
        (root / "roster.txt").write_text("reimu!", encoding="utf-8")
        (root / "settings.json").write_text(json.dumps({"active": ["reimu"], "mcp": False, "weather": False,
                                                       "climb": False, "on_top": False}), encoding="utf-8")
        with patch.object(application, "BASE", str(root)), patch.object(application, "CHARS_DIR", str(chars)), \
                patch.object(sys, "argv", [str(root / "buddies.py")]):
            app = application.App()
        self.addCleanup(app.lock.close)
        app.t.stop()

        cat = make_png(root / "cat.png", "#33aa55")
        project = Project(kind="character", id="lines-cat", name="수다 고양이", frames={0: cat, 12: cat}, lines=dict(LINES))
        project.skins["night"] = Skin("밤", {0: cat}, {"version": 1, "pat": ["밤이라 졸려…"]})
        archive = root / "cat.mbpack"
        export_archive(project, archive)
        with ZipFile(archive) as z:
            self.assertIn("character/lines.json", z.namelist())
            self.assertIn("skins/night/lines.json", z.namelist())
        loaded = load_archive(archive)
        self.assertEqual(loaded.lines, validate_lines(LINES))
        self.assertEqual(loaded.skins["night"].lines["pat"], ["밤이라 졸려…"])

        install_into(app, loaded)
        self.assertIn("lines-cat", CASUAL_CHARS)
        self.assertEqual(CHAR_CALL["lines-cat"], "함장")
        self.assertEqual(CRY_LINES["lines-cat"], ["흐앙"])
        self.assertEqual(TOUCH_LINES["lines-cat"]["pat"][0], ["헤헤 좋아"])
        self.assertEqual(TOUCH_LINES["lines-cat@night"]["pat"][3], ["밤이라 졸려…"])
        self.assertEqual(ENTRANCE_LINES["lines-cat"], ["짜잔, 나 왔어!", "안녕~"])
        persona = app.chars["lines-cat"]["persona"]
        self.assertEqual(persona[0][0], [12])
        self.assertEqual(persona[0][5], ["심심해~", "뭐 하고 놀까?"])

        said = []
        from minibuddies.pets import Buddy
        app.one_each = False
        with patch.object(QTimer, "singleShot", lambda ms, fn: fn()), \
                patch.object(Buddy, "say", lambda self, text, *a, **k: said.append(text)):
            app.add(entrance="drop", char="lines-cat")
        pet = next(b for b in app.buddies if b.char == "lines-cat")
        self.addCleanup(pet.close)
        self.assertIn(said.pop(), ["짜잔, 나 왔어!", "안녕~"])
        with patch.object(pet, "say", side_effect=lambda text, *a, **k: said.append(text)):
            app.touch(pet, "pat")
            self.assertTrue(pet.do_persona())
        self.assertEqual(said[0], "헤헤 좋아")
        self.assertIn(said[1], ["심심해~", "뭐 하고 놀까?"])

        with patch("minibuddies.authoring.installed.QFile") as trash:
            trash.return_value.moveToTrash.return_value = True
            uninstall_from(app, "lines-cat")
        self.assertNotIn("lines-cat", CASUAL_CHARS)
        self.assertNotIn("lines-cat", CHAR_CALL)
        self.assertNotIn("lines-cat", ENTRANCE_LINES)
        self.assertNotIn("lines-cat@night", TOUCH_LINES)

    def test_bad_lines_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_lines({"version": 1, "pat": ["가" * 200]})
        with self.assertRaises(ValueError):
            validate_lines({"version": 1, "birthday": "13-40"})
        with self.assertRaises(ValueError):
            validate_lines({"version": 1, "idle": "문자열"})
        self.assertEqual(validate_lines({"version": 1, "pat": ["  ", ""]}), {})

    def test_editor_panel_round_trip_and_defaults(self):
        panel = LinesPanel()
        panel.set_lines(validate_lines(LINES))
        self.assertEqual(panel.lines(), validate_lines(LINES))
        panel.tree.setCurrentItem(panel.items["flee"])
        panel.load_defaults()
        self.assertTrue(panel.lines()["flee"])
        panel.editor.setPlainText("하나\n\n둘")
        self.assertEqual(panel.lines()["flee"], ["하나", "둘"])
        self.assertIn("(2)", panel.items["flee"].text(0))
        skin = LinesPanel(skin=True)
        self.assertNotIn("cry", skin.items)
        self.assertIn("pat", skin.items)


if __name__ == "__main__":
    unittest.main()
