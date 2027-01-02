"""단축키: 꺼지는 중인 예전 펫이 쥐고 있어서 못 잡은 걸 조금 뒤 다시 잡는지"""
import ctypes
import os
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QEventLoop, QTimer
from PyQt5.QtWidgets import QApplication

from minibuddies.controllers import hotkeys as hk

qa = QApplication.instance() or QApplication([])


class App(hk.HotkeyController):
    def __init__(self):
        self.cfg, self.log = {}, []

    wgcfg = lambda self: {}
    ask_log = lambda self, s: self.log.append(s)


def wait(ms):
    lo = QEventLoop(); QTimer.singleShot(ms, lo.quit); lo.exec_()


def fake(busy):
    held = set()

    def reg(_h, i, mods, vk):
        if (mods & ~0x4000, vk) in busy or i in held:
            return 0
        held.add(i); return 1
    return SimpleNamespace(user32=SimpleNamespace(RegisterHotKey=reg, UnregisterHotKey=lambda _h, i: held.discard(i))), held


def test_retry_after_old_pet_quits():
    names = [k for k, _n, d in hk.HOTKEYS if d]
    busy = {hk.parse_key(d) for _k, _n, d in hk.HOTKEYS if d}
    lib, held = fake(busy); a = App()
    with patch.object(ctypes, "windll", lib, create=True), patch.object(hk, "RETRY", (0.05, 0.05, 0.05)):
        a.hotkeys_register()
        assert a.hotkey_failed == set(names)
        busy.clear(); busy.add(hk.parse_key("Ctrl+Alt+W"))       # 예전 펫은 꺼졌고, 이건 다른 프로그램이 씀
        wait(1200)
        assert a.hotkey_failed == {"lock"} and set(a._hk_ids.values()) == set(names) - {"lock"}
        assert [s for s in a.log if "등록 실패" in s] == ["hotkeys: 등록 실패 ['lock']"]
        a.hotkeys_unregister(); assert not held


def test_register_again_cancels_old_retry():
    busy = {hk.parse_key("Ctrl+Alt+G")}
    lib, _held = fake(busy); a = App()
    with patch.object(ctypes, "windll", lib, create=True), patch.object(hk, "RETRY", (0.05,)):
        a.hotkeys_register(); a.hotkeys_paused = True; a.hotkeys_unregister()
        busy.clear(); wait(150)
        assert a._hk_ids == {}                                  # 키 기록 중엔 다시 안 잡음
        a.hotkeys_paused = False; a.hotkeys_register()
        assert not a.hotkey_failed and "game" in a._hk_ids.values()
