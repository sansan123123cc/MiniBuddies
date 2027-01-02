"""전역 단축키 (기획안 3탄 ③): cfg["hotkeys"] = {기능: "Win+Alt+Space"} (빈 글자 = 끔).

Windows RegisterHotKey 로 등록 → 다른 프로그램을 보고 있어도 됨. 등록 못 한 것(다른 프로그램이 이미 씀)은
hotkey_failed 에 남겨 환경설정 › 단축키에 빨간 글로. 바꾸기(키 기록) 중엔 잠깐 모두 풀어 둠.
"""

from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import QApplication

HOTKEYS = (   # 기능, 이름, 기본 키
    ("palette", "무엇이든 쓰기 (시키기 · 찾기 · 묻기)", "Win+Alt+Space"),
    ("game", "게임 모드", "Ctrl+Alt+G"),
    ("lock", "바탕화면에서 위젯 꾸미기", "Ctrl+Alt+W"),
    ("panel", "빠른 패널 열기", "Ctrl+Alt+P"),
    ("home", "꼬마 집 열기 (오늘 · 브리핑 · 알림 · 일기)", "Ctrl+Alt+H"),
    ("ask", "앞에 있는 친구에게 물어보기", "Ctrl+Alt+A"),
    ("focus", "집중 모드 시작 · 잠깐 멈춤", "Ctrl+Alt+F"),
    ("bubble", "말풍선 켜고 끄기", ""),
)
NEW_KEYS = {"home", "palette", "panel", "ask", "focus", "bubble"}
MODS = {"Ctrl": 0x2, "Alt": 0x1, "Shift": 0x4, "Win": 0x8}
NAMED = {"Space": 0x20, "Enter": 0x0D, "Tab": 0x09, "Esc": 0x1B, "Backspace": 0x08, "Delete": 0x2E, "Insert": 0x2D,
         "Home": 0x24, "End": 0x23, "PageUp": 0x21, "PageDown": 0x22, "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28,
         "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, "\\": 0xDC, ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF}
BASE_ID = 0x5720
RETRY = (3, 7, 20, 60)        # 초 — 다시 켜질 때 꺼지는 중인 예전 펫이 단축키를 몇 초 더 쥐고 있어서


def parse_key(s):
    """'Ctrl+Alt+G' → (mods, vk) / 못 읽으면 None"""
    if not s:
        return None
    parts = [p.strip() for p in s.split("+") if p.strip()]
    if len(parts) < 2:
        return None
    mods = 0
    for p in parts[:-1]:
        if p not in MODS:
            return None
        mods |= MODS[p]
    k = parts[-1]
    if len(k) == 1 and k.isalnum():
        vk = ord(k.upper())
    elif k in NAMED:
        vk = NAMED[k]
    elif k.startswith("F") and k[1:].isdigit() and 1 <= int(k[1:]) <= 24:
        vk = 0x6F + int(k[1:])
    else:
        return None
    return mods, vk


def qt_key_name(e):
    """QKeyEvent → 'Ctrl+Alt+G' (수정 키만이면 None)"""
    from PyQt5.QtCore import Qt
    k = e.key()
    if k in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta, Qt.Key_AltGr, 0, Qt.Key_unknown):
        return None
    m = e.modifiers()
    mods = [n for n, f in (("Ctrl", Qt.ControlModifier), ("Alt", Qt.AltModifier), ("Shift", Qt.ShiftModifier), ("Win", Qt.MetaModifier)) if m & f]
    if Qt.Key_F1 <= k <= Qt.Key_F24:
        name = f"F{k - Qt.Key_F1 + 1}"
    elif k == Qt.Key_Space:
        name = "Space"
    elif Qt.Key_A <= k <= Qt.Key_Z or Qt.Key_0 <= k <= Qt.Key_9:
        name = chr(k)
    else:
        name = {Qt.Key_Return: "Enter", Qt.Key_Enter: "Enter", Qt.Key_Tab: "Tab", Qt.Key_Escape: "Esc", Qt.Key_Backspace: "Backspace",
                Qt.Key_Delete: "Delete", Qt.Key_Insert: "Insert", Qt.Key_Home: "Home", Qt.Key_End: "End", Qt.Key_PageUp: "PageUp",
                Qt.Key_PageDown: "PageDown", Qt.Key_Left: "Left", Qt.Key_Right: "Right", Qt.Key_Up: "Up", Qt.Key_Down: "Down"}.get(k)
        if name is None:
            t = e.text()
            name = t if t and t in NAMED else None
    if not name:
        return None
    return "+".join(mods + [name])


class HotkeyController:
    def hotkeys_cfg(self):
        hk = self.cfg.setdefault("hotkeys", {})
        if "lock" not in hk and self.wgcfg().get("hotkey", True) is False:   # 예전 '위젯 단축키 끔' 설정
            hk["lock"] = ""
        return {k: hk.get(k, d) for k, _n, d in HOTKEYS}

    def hotkey_action(self, k):
        return {
            "palette": lambda: self.open_palette(), "home": lambda: self.open_home(),
            "game": lambda: self.game_toggle(),
            "lock": lambda: self.widgets_deco(),
            "panel": lambda: self.open_quick_panel(QCursor.pos()),
            "ask": self._hotkey_ask,
            "focus": lambda: self.focus_pause() if self.focus_phase else self.focus_start(),
            "bubble": self._hotkey_bubble,
        }[k]

    def _hotkey_ask(self):
        cur = QCursor.pos()
        bs = [b for b in self.buddies if b.state not in ("balloon", "dig")]
        if not bs:
            return
        b = min(bs, key=lambda x: (x.geometry().center() - cur).manhattanLength())   # 마우스와 가장 가까운 친구
        self.ask_claude(b)

    def _hotkey_bubble(self):
        self.cfg["bubbles"] = not self.cfg.get("bubbles", True); self.save_cfg()
        if self.buddies:
            b = self.buddies[0]
            self.usage_note("말풍선 켰어" if self.cfg["bubbles"] else "수다 말풍선을 껐어 (Claude 대답·알림은 그대로)", 3) if hasattr(self, "usage_note") else None

    def hotkeys_unregister(self):
        try:
            import ctypes
            for i in getattr(self, "_hk_ids", {}):
                ctypes.windll.user32.UnregisterHotKey(None, i)
        except Exception:
            pass
        self._hk_ids = {}

    def hotkeys_register(self):
        """설정대로 다시 등록. 실패한 기능은 self.hotkey_failed"""
        self.hotkeys_unregister()
        self.hotkey_failed = set()
        try:
            import ctypes
            from ctypes import wintypes
            from PyQt5.QtCore import QAbstractNativeEventFilter
        except Exception:
            return
        if not hasattr(ctypes, "windll"):
            return
        self._hk_gen = gen = getattr(self, "_hk_gen", 0) + 1        # 그 사이 설정에서 다시 등록하면 예전 되풀이는 그만
        self._hotkeys_try([k for k, _name, _d in HOTKEYS])
        if self.hotkey_failed:
            QTimer.singleShot(int(RETRY[0] * 1000), lambda: self._hotkeys_retry(gen, 0))
        if getattr(self, "_hk_filter", None) is None:
            app = self

            class F(QAbstractNativeEventFilter):
                def nativeEventFilter(self, etype, msg):
                    try:
                        m = wintypes.MSG.from_address(int(msg))
                        if m.message == 0x0312 and m.wParam in app._hk_ids:
                            k = app._hk_ids[m.wParam]
                            QTimer.singleShot(0, lambda: app._hotkey_fire(k))
                            return True, 0
                    except Exception:
                        pass
                    return False, 0
            self._hk_filter = F()
            QApplication.instance().installNativeEventFilter(self._hk_filter)

    def _hotkeys_try(self, keys):
        """keys 를 등록해 보고 hotkey_failed 를 맞춤"""
        import ctypes
        cfg, order = self.hotkeys_cfg(), [k for k, _n, _d in HOTKEYS]
        for k in keys:
            pk = parse_key(cfg.get(k))
            if not pk:
                continue
            i = BASE_ID + order.index(k)
            if ctypes.windll.user32.RegisterHotKey(None, i, pk[0] | 0x4000, pk[1]):     # 0x4000 = 꾹 눌러도 한 번
                self._hk_ids[i] = k; self.hotkey_failed.discard(k)
            else:
                self.hotkey_failed.add(k)

    def _hotkeys_retry(self, gen, n):
        if gen != self._hk_gen or getattr(self, "hotkeys_paused", False) or not self.hotkey_failed:
            return
        was = set(self.hotkey_failed)
        self._hotkeys_try(sorted(was))
        got = was - self.hotkey_failed
        if got:
            self.ask_log(f"hotkeys: 조금 뒤 다시 잡음 {sorted(got)}")
        if not self.hotkey_failed:
            return
        if n + 1 < len(RETRY):
            QTimer.singleShot(int(RETRY[n + 1] * 1000), lambda: self._hotkeys_retry(gen, n + 1))
        else:
            self.ask_log(f"hotkeys: 등록 실패 {sorted(self.hotkey_failed)}")     # 끝까지 못 잡음 = 다른 프로그램이 쓰는 키

    def _hotkey_fire(self, k):
        if getattr(self, "hotkeys_paused", False):
            return
        try:
            self.hotkey_action(k)()
        except Exception as e:
            self.ask_log(f"hotkey {k} error: {e}")

    def hotkey_label(self, k):
        return self.hotkeys_cfg().get(k) or ""
