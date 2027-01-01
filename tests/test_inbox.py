"""안 본 알림: 눌러 닫기 전에 펫이 다시 켜지면 다시 말하는지"""
import datetime
import json
import os
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtWidgets import QApplication

from minibuddies.controllers import inbox as ib
from minibuddies.controllers.bridge import CommandBridge
from minibuddies.controllers.gamemode import GameModeController
from minibuddies.pets.animation import PetAnimation

qa = QApplication.instance() or QApplication([])


class Pet(PetAnimation):
    surface, bubble, bubble_t, state = True, None, 0, "idle"

    def __init__(self, app, char):
        self.app, self.char = app, char
        self.place_bubble = lambda: None

    hide = show = lambda self: None


class App(ib.InboxController, CommandBridge, GameModeController):
    """펫 프로그램 대신: 같은 폴더로 새로 만들면 '다시 켠 것'"""
    def __init__(self):
        self.cfg, self.chars, self.outfit, self.log = {}, {"a": {"label": "아리사"}, "b": {"label": "마리안"}}, {}, []
        self.buddies = [Pet(self, "b"), Pet(self, "a")]

    ask_log = lambda self, s: self.log.append(s)
    hotkey_label = lambda self, k: ""
    wall_pause_all = lambda self, on: None


def click(p):
    p.bubble.mousePressEvent(None)


def with_home(tmp_path):
    return patch.object(ib, "MCP_HOME", str(tmp_path))


def test_unread_brief_survives_restart_until_clicked(tmp_path):
    with with_home(tmp_path):
        a = App(); a.force_say(a.buddies[1], "[브리핑] 새 소식", log="brief")
        assert a.buddies[1].bubble.sticky
        for _ in range(2):                                # 안 누르고 두 번 다시 켜짐 → 두 번 다 다시 말함
            a = App(); a.inbox_unread_tick()
            p = a.buddies[1]                              # 처음 말한 친구가 말함
            assert a.buddies[0].bubble is None and "[브리핑] 새 소식" in p.bubble.text and "에 온 거야!" in p.bubble.text
        click(p); assert p.bubble is None
        a = App(); a.inbox_unread_tick(); assert all(b.bubble is None for b in a.buddies)
        assert len(a.inbox_load()) == 1                   # 알림함엔 한 번만


def test_clicked_or_timed_or_old_are_not_repeated(tmp_path):
    with with_home(tmp_path):
        a = App()
        a.force_say(a.buddies[0], "[알림] 약", log="remind"); click(a.buddies[0])
        a.force_say(a.buddies[0], "잠깐 보이는 말", 5, log="claude")
        a.force_say(a.buddies[0], "바뀐 것", 25, log="update")
        a.inbox_add("brief", a.buddies[0], "그저께 것", seen=False)
        a.inbox_load()[0]["at"] -= 2 * 86400
        a.inbox_load().append({"id": 1, "kind": "brief", "text": "예전 버전이 남긴 것", "at": datetime.datetime.now().timestamp()})
        a.inbox_save()
        b = App(); assert b.inbox_unread() == []


def test_several_unread_in_one_bubble(tmp_path):
    with with_home(tmp_path):
        a = App()
        for t in ("하나", "둘", "셋", "넷"):
            a.force_say(a.buddies[0], t, log="remind")
        for i, n in enumerate(a.inbox_load()):
            n["id"] = i + 100
        a.inbox_save()
        b = App(); b.inbox_unread_tick()
        t = b.buddies[0].bubble.text
        assert t.startswith("못 본 알림이 4개") and t.index("둘") < t.index("셋") < t.index("넷")
        click(b.buddies[0]); assert b.inbox_unread() == []


def test_kept_in_game_then_restarted(tmp_path):
    with with_home(tmp_path):
        a = App(); a.game_mode(True)
        a.force_say(a.buddies[0], "[브리핑] 게임 중 도착", log="brief")
        assert a.buddies[0].bubble is None and a.game_missed[0][0] == "[브리핑] 게임 중 도착"
        b = App(); b.game_mode(True); b.inbox_unread_tick()          # 게임 중에 다시 켜짐 → 계속 모아 둠
        assert b.buddies[0].bubble is None and len(b.game_missed) == 1
        assert len(b.inbox_unread()) == 1 and json.load(open(ib.inbox_path(), encoding="utf-8"))[0]["game"]


def test_opening_inbox_marks_all_seen(tmp_path):
    with with_home(tmp_path):
        a = App(); a.force_say(a.buddies[0], "답", log="claude")
        a.inbox_seen(kind="brief"); assert len(a.inbox_unread()) == 1
        a.inbox_seen(); assert a.inbox_unread() == []
