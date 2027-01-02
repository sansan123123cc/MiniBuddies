"""시험에서 진짜 App 을 임시 폴더로 켜고 끄기. 여러 시험이 같은 프로세스에서 앱을 켜도 서로 안 막게 폴더 이름(잠금 이름)을 따로 씀"""
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QEventLoop, QObject, QTimer
from PyQt5.QtWidgets import QApplication

from minibuddies import app as application, charindex as ci, desktop
from minibuddies.controllers import diary as dy, inbox as ib

qa = QApplication.instance() or QApplication([])
CHARS = str(Path(__file__).resolve().parents[1] / "chars")

NOP = lambda *a: None                 # 계속 살아 있어야 함: PyQt 타이머는 함수를 안 붙잡아서, 앱을 끈 뒤 치워지면 남은 타이머가 엉뚱한 함수를 부르다 통째로 꺼짐


def wait(ms):
    lo = QEventLoop(); QTimer.singleShot(ms, lo.quit); lo.exec_()


class Kit:
    def __init__(self, ms=900, files=None, **cfg):
        self.td = TemporaryDirectory(); self.home = TemporaryDirectory(); root = self.root = Path(self.td.name)
        (root / "settings.json").write_text(json.dumps({"mcp": False, "weather": False, "remember_pos": False, **cfg}))
        (root / "roster.txt").write_text((Path(CHARS).parent / "roster.txt").read_text(encoding="utf-8"), encoding="utf-8")
        for name, text in (files or {}).items():
            (root / name).write_text(text, encoding="utf-8")
        A = application.App
        self.ps = [patch.object(m, "MCP_HOME", self.home.name) for m in (ci, ib, dy)] + [
            patch.object(application, "CHARS_DIR", CHARS), patch.object(application, "BASE", str(root)), patch.object(sys, "argv", [str(root / "buddies.py")]),
            patch.object(A, "whatsnew_tick", NOP), patch.object(A, "update_tick", NOP), patch.object(A, "market_tick", NOP)]
        for p in self.ps:
            p.start()
        self.app = A(); wait(ms)

    def stop(self):
        a = self.app
        for o in [*a.__dict__.values(), *(x for w in qa.topLevelWidgets() for x in w.findChildren(QTimer))]:
            if isinstance(o, QTimer):
                o.stop()
        for w in qa.topLevelWidgets():
            w.hide()
        a.lock.close()
        for p in self.ps:
            p.stop()
        desktop.OFF.clear(); desktop.HOME["name"] = None
        from minibuddies.ui import theme
        theme.apply(1, False)
