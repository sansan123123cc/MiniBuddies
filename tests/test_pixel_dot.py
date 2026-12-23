"""제작 에디터 '도트 만들기': 캔버스 → (Gemini 대신 만든 그림) → 칸 읽기 → 캐릭터 프레임."""

import importlib.util
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication, QMessageBox

from minibuddies import app as application
from minibuddies.authoring import pixel_dot as pd
from minibuddies.authoring.project import Project
from minibuddies.ui.editor.dialog import PackEditor
from test_pack_editor import make_png

HAVE_DEPS = all(importlib.util.find_spec(m) for m in ("numpy", "PIL", "scipy"))
EXEMPLAR = pd.PB / "templates" / "gemini" / "exemplars" / "proven" / "shield_32.png"


def fake_gemini(work, name, out, sprite=EXEMPLAR, flip_odd=False):
    """캔버스 설명(.json)대로 그림을 칸에 맞춰 그려 넣은 2048px 그림 (Gemini 대신)"""
    from PIL import Image, ImageFilter
    spec = json.loads((work / "templates" / "gemini" / f"{name}.json").read_text(encoding="utf-8"))
    cells, px = spec["cells"][0], spec["px"]
    spr = Image.open(sprite).convert("RGBA")
    spr = spr.crop(spr.getbbox())
    canvas = Image.new("RGBA", (cells, cells), (255, 0, 255, 255))
    for i, (x0, y0, x1, y1) in enumerate(spec["placed"]):
        s = spr.transpose(Image.FLIP_LEFT_RIGHT) if flip_odd and i % 2 else spr
        canvas.alpha_composite(s, (x0 + ((x1 - x0) - s.width) // 2, y1 - s.height))
    big = canvas.resize((cells * px, cells * px), Image.NEAREST).convert("RGB").filter(ImageFilter.GaussianBlur(0.7))
    out.parent.mkdir(parents=True, exist_ok=True)
    big.save(out)
    return out


def wait(dot, limit=240):
    end = time.time() + limit
    while (dot.proc is not None or dot.queue) and time.time() < end:
        QApplication.processEvents()
        time.sleep(0.02)
    QApplication.processEvents()
    if dot.proc is not None:
        raise AssertionError("도구가 끝나지 않았어요:\n" + dot.log.toPlainText())


class PixelDotCommandsTest(unittest.TestCase):
    def test_commands_validate_input(self):
        with self.assertRaises(ValueError):
            pd.prep_single("dot_x", 4, "knight")
        with self.assertRaises(ValueError):
            pd.prep_single("dot_x", 32, "   ")
        with self.assertRaises(ValueError):
            pd.prep_single("Dot X", 32, "knight")
        with self.assertRaises(ValueError):
            pd.prep_anim("w", "ref.png", "dance", "knight")
        self.assertEqual(pd.anim_mapping("walk", 8)[:8], [(i, 300 + i) for i in range(8)])
        self.assertEqual(pd.anim_mapping("jump", 4), [(1, 10), (2, 5), (3, 6)])
        self.assertIn("다시 보내", pd.verdict("REJECTED: Gemini split the cells in half", False))

    def test_vendor_license_is_kept(self):
        self.assertTrue((pd.VENDOR / "LICENSE").read_text(encoding="utf-8").startswith("MIT License"))
        for tool in (pd.GEMINI_PIXEL, pd.GEMINI_IMPORT, pd.ANIM):
            self.assertTrue(tool.exists(), tool)


@unittest.skipUnless(HAVE_DEPS, "numpy · pillow · scipy 필요")
class PixelDotEditorTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="mb-dot-")))
        self.work = root / "work"
        self.downloads = root / "Downloads"
        self.enterContext(patch.object(pd, "WORK", self.work))
        sprites = root / "chars"
        make_png(sprites / "reimu" / "0.png", "#de527e")
        (root / "roster.txt").write_text("reimu!", encoding="utf-8")
        (root / "settings.json").write_text(json.dumps({"active": ["reimu"], "mcp": False, "weather": False, "climb": False,
                                                         "cursor_avoid": False, "on_top": False}), encoding="utf-8")
        with patch.object(application, "BASE", str(root)), patch.object(application, "CHARS_DIR", str(sprites)), \
                patch.object(sys, "argv", [str(root / "buddies.py")]):
            app = application.App()
        self.addCleanup(app.lock.close)
        self.editor = PackEditor(app)
        self.addCleanup(self.editor.deleteLater)
        self.editor.load(Project(kind="character", id="dot-test", name="도트"))
        self.dot = self.editor.dot
        self.enterContext(patch("minibuddies.ui.editor.pixel_dot.show_error", lambda parent, error: self.fail(str(error))))

    def test_single_then_walk_into_frames(self):
        dot = self.dot
        self.assertTrue(self.editor.tabs.isTabVisible(self.editor.tabs.indexOf(dot)))
        dot.subject.setText("a small knight with a blue cape")
        dot.size.setValue(32)
        dot.make_single()
        wait(dot)
        name = dot.job["name"]
        self.assertTrue(pd.canvas(name).exists())
        self.assertIn("pixel art canvas", dot.prompt.toPlainText())

        dl = fake_gemini(self.work, name, self.downloads / "Gemini_Generated_Image_t1.png")
        self.assertEqual(pd.newest_gemini_download(self.downloads), dl)
        dot.read_image(dl)
        wait(dot)
        self.assertEqual(dot.result["kind"], "single", dot.log.toPlainText())
        self.assertEqual(dot.ref, pd.single_result(name))
        dot.target.setValue(0)
        dot.put_frames()
        frame = QImage.fromData(self.editor.project.frames[0])
        self.assertEqual((frame.width(), frame.height()), (256, 256))
        self.assertEqual(frame.pixelColor(2, 2).alpha(), 0)

        dot.action.setCurrentIndex(dot.action.findData("walk"))
        dot.make_anim()
        wait(dot)
        anim = dot.job["name"]
        self.assertEqual(dot.job["kind"], "anim")
        dl = fake_gemini(self.work, anim, self.downloads / "Gemini_Generated_Image_t2.png", sprite=pd.single_result(name), flip_odd=True)
        dot.read_image(dl)
        wait(dot)
        self.assertEqual(len(dot.result["files"]), 8, dot.log.toPlainText())
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            dot.put_frames()
        frames = self.editor.project.frames
        for n in (*range(300, 308), 1, 2, 3):
            self.assertIn(n, frames)
        bottoms = set()
        for n in range(300, 308):
            img = QImage.fromData(frames[n])
            ys = [y for y in range(256) if any(img.pixelColor(x, y).alpha() for x in range(0, 256, 2))]
            bottoms.add(max(ys))
        self.assertEqual(len(bottoms), 1)          # 모든 걸음이 같은 바닥선

    def test_off_grid_image_is_refused(self):
        from PIL import Image
        dot = self.dot
        dot.subject.setText("a red apple")
        dot.size.setValue(32)
        dot.kind.setCurrentIndex(dot.kind.findData("object"))
        dot.make_single()
        wait(dot)
        good = fake_gemini(self.work, dot.job["name"], self.downloads / "good.png")
        bad = self.downloads / "Gemini_Generated_Image_bad.png"
        small = Image.open(good).resize((128, 128), Image.NEAREST).resize((128 * 11, 128 * 11), Image.NEAREST)   # 16px 대신 11px 칸
        page = Image.new("RGB", (2048, 2048), (255, 0, 255))
        page.paste(small, (37, 41))
        page.save(bad)
        errors = []
        with patch("minibuddies.ui.editor.pixel_dot.show_error", lambda parent, error: errors.append(str(error))):
            dot.read_image(bad)
            wait(dot)
        self.assertIsNone(dot.result)
        self.assertFalse(dot.put_button.isEnabled())
        self.assertTrue(errors and "다시 보내" in errors[-1], errors)


if __name__ == "__main__":
    unittest.main()
