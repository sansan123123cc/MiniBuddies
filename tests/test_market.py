import json
from io import BytesIO
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog, QFileDialog, QListWidget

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
            return self.files[path[6:].split("?")[0]]
        if path.startswith("/view/"):
            self.views = getattr(self, "views", 0) + 1
            return b'{"ok":true}'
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

    def test_batch_upload_keeps_successes_when_one_file_fails(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="mb-market-batch-")))
        qapp = QApplication.instance() or QApplication([])
        self.assertIsNotNone(qapp)
        app = SimpleNamespace(content_root=root / "user-packs", cfg={}, save_cfg=lambda: True)
        panel = market.MarketPanel(app)
        self.addCleanup(panel.close)
        sprite = make_png(root / "sprite.png", "#33aa55")
        files = []
        for pack_id, name in (("cat", "고양이"), ("failed", "실패"), ("fox", "여우"), ("skip", "건너뛸 팩")):
            path = root / (pack_id + ".mbpack")
            export_archive(Project(kind="character", id=pack_id, name=name, frames={0: sprite}), path)
            files.append(str(path))
        broken = root / "broken.mbpack"
        broken.write_bytes(b"broken ZIP")
        files.append(str(broken))
        server = FakeMarket()
        server.packs["fox"] = {}
        sent = []

        def request(path, data=None, headers=None, **kwargs):
            if path == "/upload":
                with ZipFile(BytesIO(data)) as archive:
                    pack_id = json.loads(archive.read("pack.json"))["id"]
                sent.append(pack_id)
                if pack_id == "failed":
                    raise market.MarketError("서버가 이 팩을 받지 못했어요.")
            return server(path, data, headers, **kwargs)

        def review(dialog):
            listing = dialog.findChild(QListWidget)
            listing.item(3).setCheckState(Qt.Unchecked)
            dialog.accept()
            return dialog.result()

        with patch.object(QFileDialog, "getOpenFileNames", return_value=(files, "")), \
                patch.object(QDialog, "exec_", review), patch.object(panel, "ask", return_value=True) as confirm, \
                patch.object(market, "market_request", request):
            panel.upload_button.click()
            self.wait(panel)
        confirm.assert_called_once()
        self.assertEqual(sent, ["cat", "failed", "fox"])
        self.assertEqual(set(server.packs), {"cat", "fox"})
        self.assertIn("1개 팩을 창작마당에 올렸어요", panel.status.text())
        self.assertIn("1개 팩을 새 버전으로 올렸어요", panel.status.text())
        self.assertIn("failed.mbpack", panel.status.text())
        self.assertIn("broken.mbpack", panel.status.text())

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
        with patch.object(QFileDialog, "getOpenFileNames", return_value=([str(archive)], "")), \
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
        self.assertIn("green-cat", settings.picks)
        char_tab = next(i for i in range(settings.tabs.count()) if settings.tabs.tabText(i) == "캐릭터")
        settings.tabs.setCurrentIndex(char_tab)
        settings.refresh_chars_btn.click()
        self.assertIs(app.settings_dlg, settings)
        self.assertIn("green-cat", settings.picks)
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

    def test_updates_and_period_stats(self):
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

        def publish(name, stamp):
            archive = root / f"cat{stamp}.mbpack"
            export_archive(Project(kind="character", id="green-cat", name=name, author="남", frames={0: cat}), archive)
            server.files["green-cat"] = archive.read_bytes()
            server.packs["green-cat"] = {"id": "green-cat", "kind": "character", "name": name, "author": "남",
                                         "size": 10, "updated": stamp, "by": "someone-else",
                                         "stats": {"1": [1, 0], "7": [5, 2], "30": [9, 4], "all": [12, 6]}}

        publish("초록 고양이", 1000)
        app.open_settings("에디터")
        settings = app.settings_dlg
        self.addCleanup(close_quietly, settings)
        panel = settings.market
        panel.ensure_loaded()
        self.wait(panel)
        self.assertIn("조회 5 · 받기 2", panel.list.item(0).text())          # 기본 기간은 최근 7일
        panel.period.setCurrentIndex(panel.period.findData("all"))
        self.assertIn("조회 12 · 받기 6", panel.list.item(0).text())
        panel.count_view(panel.list.item(0)); panel.count_view(panel.list.item(0))
        QTest.qWait(100)
        self.assertEqual(getattr(server, "views", 0), 1)                     # 같은 팩은 한 번만

        with patch.object(market, "archive_preview", return_value=True):
            panel.install_button.click()
            self.wait(panel)
        self.assertEqual(app.cfg["market_versions"]["green-cat"], 1000)
        app.set_team([*app.team, "green-cat"])
        from minibuddies.authoring.pack_groups import set_group
        set_group(app, "green-cat", "sq:nagano")
        self.assertEqual(panel.updates(), [])

        publish("초록 고양이 2판", 2000)                                      # 만든 사람이 새 판을 올림
        panel.load(); self.wait(panel)
        self.assertIn("업데이트 있음", panel.list.item(0).text())
        self.assertEqual(panel.install_button.text(), "업데이트")
        self.assertTrue(panel.update_all_button.isVisibleTo(panel))
        panel.update_all_button.click()
        self.wait(panel)
        self.assertIn("새 판으로 바꿨어요", panel.status.text())
        self.assertEqual(app.chars["green-cat"]["label"], "초록 고양이 2판")
        self.assertIn("green-cat", app.team)                                 # 부르던 친구는 그대로
        self.assertEqual(app.cfg["pack_groups"]["green-cat"], "sq:nagano")
        self.assertEqual(app.cfg["market_versions"]["green-cat"], 2000)
        self.assertEqual(panel.updates(), [])
        self.assertTrue(any("?update=1" in call[0] for call in server.calls))

        publish("초록 고양이 3판", 3000)                                      # 켜 둔 채로 자동 업데이트
        app.market_busy = False
        market.auto_update(app)
        for _ in range(100):
            QTest.qWait(20)
            while not app.uiq.empty():
                app.uiq.get()()
            if not app.market_busy:
                break
        self.assertEqual(app.chars["green-cat"]["label"], "초록 고양이 3판")
        app.cfg["market_auto_update"] = False
        publish("초록 고양이 4판", 4000)
        market.auto_update(app)
        QTest.qWait(100)
        self.assertEqual(app.chars["green-cat"]["label"], "초록 고양이 3판")  # 끄면 안 바꿈

    def test_char_picker_market_section(self):
        from minibuddies import updates
        from minibuddies.ui.picker import CharPicker
        root = Path(self.enterContext(TemporaryDirectory(prefix="mb-market-")))
        chars = root / "chars"
        make_png(chars / "reimu" / "0.png", "#de527e")
        cat = make_png(root / "cat.png", "#33aa55")
        (root / "roster.txt").write_text("reimu!", encoding="utf-8")
        (root / "settings.json").write_text(json.dumps({"active": ["reimu"], "mcp": False, "weather": False,
                                                       "climb": False, "on_top": False}), encoding="utf-8")
        (root / "update.json").write_text(json.dumps({"repo": "x/y"}), encoding="utf-8")
        server = FakeMarket()
        archive = root / "green-cat.mbpack"
        export_archive(Project(kind="character", id="green-cat", name="초록 고양이", author="남", frames={0: cat}), archive)
        server.files["green-cat"] = archive.read_bytes()
        for pid, kind in (("green-cat", "character"), ("sparkle", "plugin")):
            server.packs[pid] = {"id": pid, "kind": kind, "name": pid, "author": "남", "updated": 5, "by": "other"}
        self.enterContext(patch.object(market, "market_request", server))
        self.enterContext(patch.object(updates, "BASE", str(root)))
        with (
            patch.object(application, "BASE", str(root)),
            patch.object(application, "CHARS_DIR", str(chars)),
            patch.object(sys, "argv", [str(root / "buddies.py")]),
        ):
            app = application.App()
        self.addCleanup(app.lock.close)

        def picker():
            dlg = CharPicker({}, set(), content_root=app.content_root)
            self.addCleanup(dlg.deleteLater)
            return dlg

        def run_queue():
            for _ in range(100):
                QTest.qWait(20)
                while not app.uiq.empty():
                    app.uiq.get()()
                if not app.market_busy:
                    break

        dlg = picker()
        self.assertEqual(dlg.mbtn, {})                                       # 안 받은 창작마당 팩은 안 보임
        self.assertEqual(server.calls, [])                                   # 고르기 창은 창작마당 목록을 안 받아 옴
        market.apply_picker_choice(app, [server.packs["green-cat"]], [])     # 예전 첫 실행에서 적어 둔 받을 목록도 처리
        market.install_pending(app)
        run_queue()
        self.assertIn("green-cat", app.chars)
        self.assertEqual(app.cfg["pack_groups"]["green-cat"], "new:창작마당")
        self.assertNotIn("market_add", json.loads((root / "update.json").read_text(encoding="utf-8")))

        dlg = picker()
        self.assertEqual(set(dlg.mbtn), {"green-cat"})                       # 받은 것만 라이브러리로
        self.assertTrue(dlg.mbtn["green-cat"].isChecked())
        self.assertIn("초록 고양이", dlg.mbtn["green-cat"].text())
        dlg.mbtn["green-cat"].setChecked(False)
        add, remove = dlg.market_changes()
        self.assertEqual((add, remove), ([], ["green-cat"]))
        self.assertIn("지우기 1명", dlg.sum.text())
        with patch("minibuddies.authoring.installed.QFile") as trash:
            trash.return_value.moveToTrash.return_value = True
            market.apply_picker_choice(app, add, remove)
        self.assertNotIn("green-cat", app.chars)


if __name__ == "__main__":
    QApplication.instance() or QApplication([])
    unittest.main()
