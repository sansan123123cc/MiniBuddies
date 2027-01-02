"""여기까지만 다녀 (기획안 25탄): 못 가는 곳 · 집 · 글 쓸 때 비키기.

- cfg.zones = {모니터 이름: [[x, y, w, h] 비율 0~1]} — 모니터를 빼도 남겨 둠
- cfg.home = {"mon": 이름, "x": 비율}, cfg.zone_home = True 면 집에만 있음
- 바닥 길이 다 칠해진 모니터는 안 씀(다른 모니터로). 모든 모니터가 다 칠해졌으면 집(없으면 오른쪽 아래)에만
- 걷다가 만나면 돌아서고, 안에 있으면 가까운 빈 곳으로 걸어 나옴. 손으로 놓은 자리는 10분 봐줌(b.zone_ok)
- 글 쓸 때: 깜빡이는 커서의 '자리'가 움직이는지만 봄(무엇을 쓰는지는 안 읽음). cfg.type_way side(옆으로) · fade(비치게) · off. 1분 안 쓰면 돌아옴.
  커서 자리를 안 알려 주는 프로그램(크롬 등)은 모름 → Alt 로 지나가기(10탄)
"""

import os
import random
import sys
import time

from PyQt5.QtCore import QRect, QTimer
from PyQt5.QtWidgets import QApplication

from minibuddies import desktop
from minibuddies.controllers.gameside import tone

WALKS = ("walk", "run", "roll", "crawl")
FREE = (                                     # 이 동작 중엔 안 막음
    "air", "umbrella", "rope", "rope_pause", "balloon", "dig", "peek", "group", "gather", "tower", "train", "seq", "pushed", "hang", "climb", "wallclimb", "wallslide", "sit_edge", "sleep", "persona")
BACK = 60


def caret():
    """(글 쓰는 창, 커서 자리, 창 네모) — 커서가 없으면 None. 무엇을 쓰는지는 안 봄"""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class GUI(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD), ("hwndActive", wintypes.HWND), ("hwndFocus", wintypes.HWND), ("hwndCapture", wintypes.HWND),
                        ("hwndMenuOwner", wintypes.HWND), ("hwndMoveSize", wintypes.HWND), ("hwndCaret", wintypes.HWND), ("rcCaret", wintypes.RECT)]
        u = ctypes.windll.user32
        g = GUI(); g.cbSize = ctypes.sizeof(GUI)
        if not u.GetGUIThreadInfo(0, ctypes.byref(g)) or not g.hwndCaret:
            return None
        u.GetAncestor.restype = wintypes.HWND; u.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        root = u.GetAncestor(g.hwndCaret, 2) or g.hwndCaret; pid = wintypes.DWORD(); u.GetWindowThreadProcessId(wintypes.HWND(root), ctypes.byref(pid))
        if pid.value == os.getpid():                                       # 펫 자신의 칸(물어보기·답장)에 쓰는 중: 비키면 칸도 따라 움직이고, 펫 창을 건드려서 한글이 자모로 쪼개졌음
            return None
        r = wintypes.RECT(); u.GetWindowRect(root, ctypes.byref(r))
        return int(root), (g.rcCaret.left, g.rcCaret.top), QRect(r.left, r.top, r.right - r.left, r.bottom - r.top)
    except Exception:
        return None


def free_spans(lo, hi, blocks, need):
    """[lo, hi] 에서 막힌 곳을 뺀 길 중 몸이 들어가는 것들"""
    out, x = [], lo
    for a, b in sorted(blocks):
        if a - x >= need:
            out.append((x, a))
        x = max(x, b)
    if hi - x >= need:
        out.append((x, hi))
    return out


class ZoneController:
    type_rect = None                         # 글 쓰는 창 (쓰는 동안만)
    type_t = 0.0

    def zones_start(self):
        self._caret = None
        self.zones_off()
        self.zt_ = QTimer(timeout=self.zone_tick); self.zt_.start(700)

    def zones_cfg(self):
        z = self.cfg.get("zones")
        return z if isinstance(z, dict) else self.cfg.setdefault("zones", {}) if z is None else self.cfg.update(zones={}) or self.cfg["zones"]

    @staticmethod
    def zone_rects(sc, zones):
        g = sc.geometry()
        return [QRect(int(g.left() + x * g.width()), int(g.top() + y * g.height()), int(w * g.width()), int(h * g.height())) for x, y, w, h in zones.get(sc.name(), [])]

    def zones_off(self):
        """바닥 길이 다 막힌 모니터 → 그 모니터에 살던 친구는 다른 모니터로"""
        z, need = self.zones_cfg(), 90
        scs = QApplication.screens()
        full = []
        for sc in scs:
            a = sc.availableGeometry()
            bl = [(r.left(), r.right() + 1) for r in self.zone_rects(sc, z) if r.bottom() > a.bottom() - 60]
            if bl and not free_spans(a.left(), a.right(), bl, need):
                full.append(sc.name())
        self.zone_nowhere = len(full) == len(scs)
        desktop.OFF.clear()
        if not self.zone_nowhere:
            desktop.OFF.update(full)
        h = self.cfg.get("home") or {}
        desktop.HOME["name"] = h.get("mon") if (self.cfg.get("zone_home") or self.zone_nowhere) and any(s.name() == h.get("mon") for s in scs) else None

    def zone_only_home(self):
        """집에만 있어야 하나"""
        return bool(self.cfg.get("zone_home") and self.cfg.get("home")) or bool(getattr(self, "zone_nowhere", False))

    def home_x(self, b):
        """집에서 이 친구가 설 자리 (집이 없으면 오른쪽 아래)"""
        g = b.scr(); h = self.cfg.get("home") or {}
        mates = [o for o in self.buddies if o.scr() == g]; i = mates.index(b) if b in mates else 0
        gap, half = b.S * .6, b.S * .5
        x0 = g.left() + float(h.get("x", .9)) * g.width()
        side = -1 if x0 > g.center().x() else 1                       # 화면 안쪽으로 나란히
        return max(g.left() + half, min(g.right() - half, x0 + side * i * gap))

    def zone_blocks(self, b):
        """이 친구 몸 높이에서 막힌 가로 구간들"""
        z = self.cfg.get("zones")
        rects = []
        if z:
            sc = desktop.screen_for(b.char)
            rects = self.zone_rects(sc, z) if sc.name() in z else []
        if self.type_rect is not None and self.cfg.get("type_way", "side") == "side" and not self.type_wide(b):
            rects = rects + [self.type_rect]
        top, bot = b.fy + b.S * .35, b.fy + b.S - 3
        return [(r.left(), r.right() + 1) for r in rects if r.top() < bot and r.bottom() > top]

    def type_wide(self, b):
        """글 쓰는 창이 화면을 거의 다 덮어 비킬 데가 없음"""
        g = b.scr(); r = self.type_rect
        return not free_spans(g.left(), g.right(), [(r.left(), r.right())], b.S * .6 + 10)

    def zone_fade(self, b):
        """비치게 할 친구 (글 쓰는 창 위에 있고, 비치게로 골랐거나 비킬 데가 없을 때)"""
        r = self.type_rect; way = self.cfg.get("type_way", "side")
        if r is None or way == "off" or b.drag is not None:
            return False
        i = int(b.S * .2)
        return b.geometry().adjusted(i, i, -i, 0).intersects(r) and (way == "fade" or self.type_wide(b))

    def zone_step(self, b, was):
        """걸음 뒤: was = 걷기 전 fx. 못 가는 곳이면 돌아서거나 걸어 나옴"""
        if not (self.cfg.get("zones") or self.type_rect is not None) or b.state in FREE or b.drag is not None or b.surface is None or time.monotonic() < getattr(b, "zone_ok", 0):
            return
        bl = self.zone_blocks(b)
        if not bl:
            return
        pad = b.S * .2; body = b.S * .6
        hit = lambda fx: next(((l, r) for l, r in bl if fx + pad < r and fx + pad + body > l), None)
        if not hit(b.fx):
            return
        if was is not None and was != b.fx and not hit(was):              # 막 들어서려던 참 → 돌아서기
            b.fx = was; b.goal = None
            b.vx = -b.vx if b.state in WALKS else 0
            return
        l, t, r = b.surface; g = b.scr()
        spans = free_spans(max(l, g.left() - pad), min(r, g.right() + pad), bl, body + 4)
        if not spans:
            return
        cx = b.cx; to = min((max(a + body / 2, min(c - body / 2, cx)) for a, c in spans), key=lambda x: abs(x - cx))
        d = 1 if to > cx else -1
        if b.stay_art() and not b.cycle("walk"):
            b.fx += max(-6, min(6, to - cx)); return                      # 걷는 그림이 없는 친구는 미끄러져 나옴
        b.goal = None
        sp = max(1.6, abs(b.vx))
        if b.state not in ("walk", "run"):
            b.set("walk", 200)
        b.vx = d * sp; b.t = max(b.t, 30)

    # ── 0.7초마다 ──
    def zone_tick(self):
        try:
            self._type_tick()
            if self.cfg.get("home") and not self.zone_only_home():
                self._home_rest()
        except Exception as e:
            self.ask_log(f"zone: {type(e).__name__} {e}")

    def home_gate(self, b):
        """집에만 있기: 집으로 가는 걸음만. True 면 이번 걸음은 여기서 끝"""
        if time.monotonic() < getattr(b, "zone_ok", 0) or b.state in ("sleep", "nap"):
            if b.state in WALKS:
                b.vx = 0; b.set("idle", 120)
            return b.state in WALKS
        dx = self.home_x(b) - b.cx
        if abs(dx) <= b.S * .2:
            if b.state in WALKS or b.state == "push":
                b.vx = 0; b.set("idle", random.randint(60, 160)); return True
            return False
        if b.stay_art() and not b.cycle("walk"):
            b.fx += max(-6, min(6, dx)); return True
        if b.state not in ("walk", "run"):
            if b.state not in ("idle", "push", "roll", "crawl"):
                return False                                           # 하던 동작은 끝내고
            b.set("walk", 120)
        b.vx = (1 if dx > 0 else -1) * max(1.4, min(3.4, abs(dx) / 60)); b.t = max(b.t, 20)
        return False

    def _home_rest(self):
        """집이 있으면 한가할 때(4분쯤마다) 한 명이 집에 가서 쉼"""
        now = time.monotonic()
        if now < getattr(self, "_hr_t", 0) or self.quiet() or self.group or self.scene or self.game_busy():
            return
        self._hr_t = now + 240
        h = self.cfg["home"]
        c = [b for b in self.buddies if b.surface is not None and b.drag is None and b.goal is None and b.state in ("idle", "walk", "sit", "read") and desktop.screen_for(b.char).name() == h.get("mon")]
        if c:
            b = max(c, key=lambda x: abs(x.cx - self.home_x(x)))
            self.walk_to(b, self.home_x(b))

    def walk_to(self, b, x):
        """그 자리로 걸어가서 쉼"""
        spot = type("자리", (), {"S": 0, "surface": None})(); spot.cx = x
        desktop.SPOTS.append(spot); del desktop.SPOTS[:-8]
        b.go_to(spot, "approach", ticks=900, arrive=lambda me, o: me.set("idle", 500))

    def _type_tick(self):
        if self.cfg.get("type_way", "side") == "off" or self.game_busy():
            self.type_rect = None; return
        c = caret(); now = time.monotonic(); old = self._caret; self._caret = c
        if c is not None and old is not None and c[0] == old[0] and c[1] != old[1] and c[2] == old[2] and not QApplication.mouseButtons():
            first = self.type_rect is None
            self.type_t, self.type_rect = now, c[2]
            if first:
                for b in self.buddies:
                    b._back = b.cx if b.geometry().intersects(c[2]) else None
                self.passthru_apply()
        elif self.type_rect is not None and (now - self.type_t > BACK or (c is not None and c[0] == (old or c)[0] and c[2] != self.type_rect)):
            self.type_rect = None                                      # 1분 동안 안 썼거나 창을 옮겼음
            for b in self.buddies:                                     # 비켰던 친구는 있던 자리로
                x = getattr(b, "_back", None); b._back = None
                if x is not None and b.surface is not None and b.drag is None and b.goal is None and abs(b.cx - x) > b.S * .3:
                    self.walk_to(b, x)
            self.passthru_apply()

    def zones_apply(self):
        """설정을 바꾼 뒤"""
        self.zones_off()
        for b in self.buddies:
            b.zone_ok = 0; b.goal = None
            if desktop.OFF or desktop.HOME["name"]:                    # 모니터가 바뀐 친구는 새 모니터 바닥으로
                g = b.scr()
                if not g.contains(int(b.cx), g.center().y()) and b.surface is not None:
                    b.fx = float(max(g.left(), min(g.right() - b.S, self.home_x(b) - b.S / 2 if self.zone_only_home() else g.center().x()))); b.stand_on(b.surfaces()[-1]); b.move(int(b.fx), int(b.fy))
        if self.zone_nowhere and self.buddies:
            b = self.buddies[0]; b.say(tone(b.char, "갈 데가 없어! 집에만 있을게", "갈 데가 없어요! 집에만 있을게요"), 140, force=True)
