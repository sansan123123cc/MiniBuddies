import json
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QFileDialog

from minibuddies import app as application
from minibuddies.authoring.archive import export_archive
from minibuddies.authoring.project import Project
from minibuddies.ui.dialogs.settings import market

from test_pack_editor import make_png


def close_quietly(widget):
    try:
        widget.close()
    except RuntimeError:                         # 이미 지워진 창
        pass


class FakeMarket:
    """창작마당 서버 흉내 — 목록·받기·올리기·신고·내리기."""

    def __init__(self):
        self.packs, self.files, self.calls = {}, {}, []

    def __call__(self, path, data=None, headers=None, **_):
        self.calls.append((path, headers or {}))
        if path == "/list":
            return json.dumps({"ok": True, "packs": list(self.packs.values())}).encode()
        if path.startswith("/preview/"):
            raise market.MarketError("미리보기가 없어요.")
        if path.startswith("/pack/"):
            return self.files[path[6:]]
        if path == "/upload":
            info = json.loads(__import__("zipfile").ZipFile(__import__("io").BytesIO(data)).read("pack.json"))
            old = info["id"] in self.packs
            self.packs[info["id"]] = {"id": info["id"], "kind": info["kind"], "name": info["name"],
                                      "author": info.get("author", ""), "downloads": 0, "size": len(data),
                                      "updated": 1, "by": market.owner_tag(headers["x-owner-key"])}
            self.files[info["id"]] = data
            return json.dumps({"ok": True, "updated": old}).encode()
        if path.startswith("/remove/"):
            self.packs.pop(path[8:])
            return b'{"ok":true}'
        if path.startswith("/report/"):
            return b'{"ok":true}'
        raise market.MarketError("없는 주소예요.")


class MarketPanelTest(unittest.TestCase):
    def wait(self, panel):
        end = time.time() + 10
        while panel.busy and time.time() < end:
            QTest.qWait(20)
        QTest.qWait(50)
        self.assertFalse(panel.busy)

    def test_upload_install_report_and_remove(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="mb-market-")))
        chars = root / "chars"
        make_png(chars / "reimu" / "0.png", "#de527e")
        cat = make_png(root / "cat.png", "#33aa55")
        (root / "roster.txt").write_text("reimu!", encoding="utf-8")
        (root / "settings.json").write_text(json.dumps({"active": ["reimu"], "mcp": False, "weather": False,
                                                       "climb": False, "on_top": False}), encoding="utf-8")
        server = FakeMarket()
        self.enterContext(patch.object(market, "market_request", server))
        with (
            patch.object(application, "BASE", str(root)),
            patch.object(application, "CHARS_DIR", str(chars)),
            patch.object(sys, "argv", [str(root / "buddies.py")]),
        ):
            app = application.App()
        self.addCleanup(app.lock.close)
        app.open_settings("에디터")
        settings = app.settings_dlg
        self.addCleanup(close_quietly, settings)
        panel = settings.market
        panel.ensure_loaded()
        self.wait(panel)
        self.assertEqual(panel.list.count(), 0)

        archive = root / "cat.mbpack"
        export_archive(Project(kind="character", id="green-cat", name="초록 고양이", author="나", frames={0: cat}), archive)
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(archive), "")), \
                patch.object(market, "archive_preview", return_value=True), \
                patch.object(panel, "ask", return_value=True):
            panel.upload_button.click()
            self.wait(panel)
            self.wait(panel)
        self.assertIn("올렸어요", panel.status.text())
        self.assertEqual(panel.list.count(), 1)
        self.assertIn("내 팩", panel.list.item(0).text())
        self.assertTrue(panel.remove_button.isVisibleTo(panel))
        self.assertFalse(panel.report_button.isEnabled())
        key = (root / "market-key.txt").read_text(encoding="utf-8")
        self.assertEqual(server.calls[-2][1]["x-owner-key"], key)

        with patch.object(market, "archive_preview", return_value=True) as preview:
            panel.install_button.click()
            self.wait(panel)
        self.assertEqual(preview.call_args.kwargs["accept_text"], "이 PC에 설치")
        self.assertIn("green-cat", app.chars)
        self.assertEqual(settings.installed_packs.list.topLevelItemCount(), 1)
        self.assertIn("설치됨", panel.list.item(0).text())
        self.assertIsNotNone(preview.call_args.kwargs["chooser"])            # 캐릭터 팩은 넣을 그룹을 고름
        self.assertEqual(app.cfg["pack_groups"]["green-cat"], "new:창작마당")
        self.assertEqual(settings.installed_packs.list.topLevelItem(0).text(3), "창작마당")
        self.assertIn("창작마당", panel.status.text())
        settings.hide()                          # 다시 열면 부를 친구 목록에 새 그룹
        app.open_settings("부를 친구")
        settings = app.settings_dlg
        self.addCleanup(close_quietly, settings)
        names = [sec[0] for sec in settings.fr_sections]
        self.assertIn("창작마당", names)
        self.assertNotIn("그 밖의 친구들", names)
        panel = settings.market
        panel.ensure_loaded()
        self.wait(panel)

        panel._key = "z" * 40                    # 다른 사람 PC 흉내
        panel.fill()
        self.assertFalse(panel.remove_button.isVisibleTo(panel))
        with patch.object(panel, "ask", return_value=True):
            panel.report_button.click()
            self.wait(panel)
        self.assertIn("신고했어요", panel.status.text())

        panel._key = key
        panel.fill()
        with patch.object(panel, "ask", return_value=True):
            panel.remove_button.click()
            self.wait(panel)
            self.wait(panel)
        self.assertEqual(panel.list.count(), 0)
        self.assertIn("내렸어요", panel.status.text())


if __name__ == "__main__":
    QApplication.instance() or QApplication([])
    unittest.main()
