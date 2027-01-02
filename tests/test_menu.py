"""우클릭 메뉴: 네 명이 다 나와 있어도 맨 위 메뉴가 그대로인지 · 명령 팔레트가 하위 메뉴까지 찾는지 · 안내 글의 길(환경설정 › 칸)이 진짜 있는지"""
import ast
import gc
import json
import os
import re
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QEventLoop, QPoint, QTimer
from PyQt5.QtWidgets import QApplication, QMenu

qa = QApplication.instance() or QApplication([])

from minibuddies import app as application
from minibuddies.catalog import SQUADS
from minibuddies.controllers import diary, inbox
from minibuddies.controllers.onebox import OneBox
from minibuddies.ui.dialogs.settings.nav import PLACE

ROOT = Path(__file__).resolve().parents[1]
SQ = "universe"


def wait(ms):
    lo = QEventLoop(); QTimer.singleShot(ms, lo.quit); lo.exec_()


def texts(m):
    return [x.text() for x in m.actions() if x.text()]


@unittest.skipUnless(all((ROOT / "chars" / c).is_dir() for c in SQUADS[SQ]), "그룹 캐릭터 그림이 없음")
class SquadMenuTest(unittest.TestCase):
    """합동 장면을 할 수 있는 그룹이 다 나와 있을 때 (예전엔 합동 장면 메뉴가 맨 위 메뉴를 덮어썼음)"""

    @classmethod
    def setUpClass(cls):
        cls.td = TemporaryDirectory(); root = Path(cls.td.name); cls.home = TemporaryDirectory()
        (root / "settings.json").write_text(json.dumps({"active": list(SQUADS[SQ]), "mcp": False, "weather": False, "auto_group": False, "size": 160}))
        cls.ps = [patch.object(m, "MCP_HOME", cls.home.name) for m in (inbox, diary)] + [patch.object(sys, "argv", [str(root / "buddies.py")]),
                  patch.object(application, "CHARS_DIR", str(ROOT / "chars"))]
        for p in cls.ps:
            p.start()
        cls.app = application.App(); cls.app.whatsnew_tick = lambda: None
        for _ in range(40):
            wait(250)
            if {b.char for b in cls.app.buddies} >= set(SQUADS[SQ]) and cls.app.scenes_ok(SQ):
                break

    @classmethod
    def tearDownClass(cls):
        for b in list(cls.app.buddies):
            b.hide()
        for p in cls.ps:
            p.stop()

    def menu(self):
        m = self.app.menu(QPoint(400, 400), self.app.buddies[0], build_only=True)
        gc.collect()
        return m

    def test_scene_menu_does_not_replace_the_top_menu(self):
        self.assertTrue(self.app.scenes_ok(SQ), "합동 장면을 할 수 있는 상태여야 시험이 됨")
        m = self.menu(); top = texts(m)
        for want in ("환경설정…", "종료", "다 같이 · 부르기 · 놀이", "배경화면", "도구"):
            self.assertIn(want, top)
        self.assertNotIn("합동 장면", top)
        play = next(x.menu() for x in m.actions() if x.text().startswith("다 같이"))
        self.assertTrue(any("합동 장면" in t for t in texts(play)), texts(play))

        def walk(mn, seen):
            self.assertNotIn(id(mn), seen, "메뉴 안에 자기 자신이 들어 있음")
            for x in mn.actions():
                if x.menu():
                    walk(x.menu(), seen | {id(mn)})
        walk(m, frozenset())

    def test_right_click_really_opens(self):
        """12-30 부터 그룹이 다 나와 있으면 '최근 쓴 것' 을 찾다가 끝없이 돌아서 메뉴가 아예 안 떴음"""
        lab = self.app.chars[self.app.buddies[0].char]["label"]; seen = []
        self.app.cfg["menu_recent"] = [["배경화면", "배경 고르기…"], [f"{lab}이랑 놀기", "잠깐 외출 보내기"]]      # 뒤의 것은 예전 글자
        with patch.object(QMenu, "exec_", lambda m, *_: seen.append(texts(m))):
            self.app.menu(QPoint(400, 400), self.app.buddies[0])
        self.assertEqual(len(seen), 1)
        self.assertIn("환경설정…", seen[0])
        star = [t for t in seen[0] if t.startswith("★")]
        self.assertEqual(star[0], "★ 배경화면 › 배경 고르기…")
        if (ord(lab[-1]) - 0xAC00) % 28 == 0:
            self.assertEqual(star[1:], [f"★ {lab}랑 놀기 › 잠깐 외출 보내기"])

    def test_palette_finds_what_is_inside_submenus(self):
        p = OneBox(self.app, self.app.buddies[0], center=True); p.items = p.items or p.collect()
        try:
            lab = [x["label"] for x in p.items]
            self.assertIn("숨바꼭질 (바닥에 숨은 애들 찾기)", lab)
            self.assertIn("환경설정…", lab)
            self.assertTrue(any("랑 놀기" in x["path"] for x in p.items), "○○이랑 놀기 안의 것도 찾아야 함")
            first = [r["name"] for r in p.rows]
            self.assertNotIn("숨바꼭질 (바닥에 숨은 애들 찾기)", first, "빈 칸일 땐 놀이가 자리를 차지하지 않게")
            p.ed.setPlainText("숨바")
            self.assertEqual([r["name"] for r in p.rows][:1], ["숨바꼭질 (바닥에 숨은 애들 찾기)"])
            for c in SQUADS[SQ]:                       # 나와 있는 친구에게 '부르기' 를 보여 주면 눌렀을 때 오히려 떠남
                self.assertNotIn(f"{self.app.chars[c]['label']} 부르기", lab)
            self.assertEqual(len(lab), len({(x["group"], x["label"], x["path"]) for x in p.items}))
            self.assertFalse([x for x in p.items if x["group"] == "할 일" and x["label"].endswith("에게 물어보기…")], "물어보기는 친구 쪽 하나만")
        finally:
            p.close()

    def test_name_gets_the_right_particle(self):
        for b in self.app.buddies:
            lab = self.app.chars[b.char]["label"]; top = texts(self.app.menu(QPoint(400, 400), b, build_only=True))
            want = [t for t in top if t.endswith(" 놀기")]
            self.assertEqual(len(want), 1, top)
            batchim = (ord(lab[-1]) - 0xAC00) % 28 if 0 <= ord(lab[-1]) - 0xAC00 < 11172 else 0
            self.assertEqual(want[0], lab + ("이랑" if batchim else "랑") + " 놀기")


class DirectionsTest(unittest.TestCase):
    """'환경설정 › 화면' 처럼 길을 알려 주는 글은 지금 있는 칸 이름이어야 함 (칸 이름을 바꾸면 여기서 걸림)"""
    PAT = re.compile(r"(?<!캘린더 )환경설정\s*[›→>]\s*'?([^›→>'\"\n]{1,24})")

    def bad(self, text):
        return [m[1] for m in self.PAT.finditer(text) if not any(m[1].strip().startswith(t) for t in PLACE) and not m[1].startswith("캘린더 관리")]

    def test_in_the_code(self):
        out = []
        for f in [*ROOT.glob("*.py"), *(ROOT / "minibuddies").rglob("*.py")]:
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    out += [f"{f.name}:{n.lineno} {b}" for b in self.bad(n.value)]
        self.assertEqual(out, [])

    def test_in_whats_new(self):
        notes = json.loads((ROOT / "whatsnew.json").read_text(encoding="utf-8-sig"))["notes"]
        self.assertEqual([b for n in notes for l in n["lines"] for b in self.bad(l)], [])


if __name__ == "__main__":
    unittest.main()
