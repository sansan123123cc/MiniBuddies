"""위젯 묶음 · 상황에 맞춰 바꾸기 (기획안 15탄). 꾸미기 화면은 widgets/deco.py

묶음 = 가까운 가장자리에서 잰 거리로 적음(해상도가 바뀌어도 맞음). cfg.widget_sets [{name, items}], 기본 묶음은 BUILTIN
묶음에서 빠진 위젯은 cfg.widget_keep 에 남겨 둠 → 메모 글·할 일이 안 사라지고 다음에 같은 위젯이 나올 때 돌아옴
cfg.widget_auto {on, game, focus}: 게임·집중할 때 그 묶음으로, 끝나면 그 전 배치로(cfg.widget_back). 기본 끔
"""

import copy
import uuid

from PyQt5.QtCore import QEasingCurve, QPropertyAnimation, QRect
from PyQt5.QtWidgets import QApplication

from minibuddies.widgets import desk

SIZE = {"s": .8, "m": 1.0, "l": 1.3}
SIZE_NAME = (("s", "작게"), ("m", "보통"), ("l", "크게"))
MANY = ("memo", "dday", "launcher", "friend", "todo")          # 여러 개 둘 수 있는 것
BUILTIN = {"한눈에": {"left": [("today", "m"), ("attend", "m"), ("usage", "m")], "right": [("clock", "l"), ("alarm", "s"), ("music", "m")]},
           "게임하는 날": {"left": [("clock", "l"), ("sys", "l")], "right": [("music", "m"), ("usage", "m")]},
           "일하는 날": {"left": [("clock", "s")], "right": [("alarm", "m"), ("focus", "m"), ("todo", "m"), ("memo", "m")]},
           "깔끔하게": {"left": [], "right": [("clock", "m")]}}
GEO = ("mon", "x", "y", "w", "h", "scale", "size")


def size_of(kind, s):
    w, h = desk.TYPES[kind][2]
    return int(w * SIZE[s]), int(h * SIZE[s])


def screen_named(n):
    return next((s for s in QApplication.screens() if s.name() == n), None) or QApplication.primaryScreen()


def pack(it):
    """위젯 한 줄 → 묶음용 (가까운 가장자리까지 거리)"""
    g = screen_named(it.get("mon")).availableGeometry(); w, h = int(it.get("w") or 240), int(it.get("h") or 160); r = it["x"] + w / 2 > g.width() / 2; b = it["y"] + h / 2 > g.height() / 2
    return {"id": it["id"], "type": it["type"], "mon": it.get("mon"), "w": w, "h": h, "scale": it.get("scale", 100), "size": it.get("size"), "theme": it.get("theme", "pink"), "ax": "r" if r else "l", "ay": "b" if b else "t", "dx": g.width() - it["x"] - w if r else it["x"], "dy": g.height() - it["y"] - h if b else it["y"]}


def unpack(p, g):
    """묶음 한 줄 → 그 모니터 크기에 맞춘 자리"""
    x = g.width() - p["dx"] - p["w"] if p["ax"] == "r" else p["dx"]; y = g.height() - p["dy"] - p["h"] if p["ay"] == "b" else p["dy"]
    return {"x": max(0, min(int(x), g.width() - 60)), "y": max(0, min(int(y), g.height() - 40)), "w": p["w"], "h": p["h"], "scale": p.get("scale", 100), "size": p.get("size")}


def builtin(name, mon):
    """기본 묶음을 그 모니터에 위에서부터 쌓음"""
    out = []; g = screen_named(mon).availableGeometry()
    for side, ax in (("left", "l"), ("right", "r")):
        y, dx, col = desk.EDGE, desk.EDGE, 0
        for kind, s in BUILTIN[name][side]:
            w, h = size_of(kind, s)
            if y + h > g.height() - desk.EDGE and col:
                dx += col + desk.GAP; y, col = desk.EDGE, 0
            out.append({"id": None, "type": kind, "mon": mon, "w": w, "h": h, "scale": int(SIZE[s] * 100), "size": s, "ax": ax, "ay": "t", "dx": dx, "dy": y}); y += h + desk.GAP; col = max(col, w)
    return out


class WidgetSets:
    def widget_sets(self):
        return list(BUILTIN) + [s["name"] for s in self.cfg.get("widget_sets") or []]

    def widget_set_save(self, name):
        name = " ".join(str(name or "").split())[:14]
        if not name or name in BUILTIN:
            return False
        ss = [s for s in self.cfg.get("widget_sets") or [] if s["name"] != name]; self.cfg["widget_sets"] = (ss + [{"name": name, "items": [pack(i) for i in self.wgcfg()["items"]]}])[-8:]; self.save_cfg(); return True

    def widget_set_drop(self, name):
        self.cfg["widget_sets"] = [s for s in self.cfg.get("widget_sets") or [] if s["name"] != name]; self.save_cfg()

    def widget_set_rows(self, name, mon=None):
        if name in BUILTIN:
            return builtin(name, mon or QApplication.primaryScreen().name())
        return next((s["items"] for s in self.cfg.get("widget_sets") or [] if s["name"] == name), None)

    def widget_plan(self, rows):
        """묶음 줄들 → 새 위젯 목록. 글·설정(opts)은 지금 것이나 남겨 둔 것에서 이어받음"""
        cur = list(self.wgcfg()["items"]); keep = list(self.cfg.get("widget_keep") or []); pool = cur + keep[::-1]; used, out = set(), []
        for p in rows:
            old = next((i for i in pool if i["id"] == p.get("id") and i["id"] not in used), None) or next((i for i in pool if i["type"] == p["type"] and i["id"] not in used), None)
            if p["type"] not in desk.TYPES:
                continue
            it = copy.deepcopy(old) if old else {"id": uuid.uuid4().hex[:8], "type": p["type"], "theme": p.get("theme", "pink"), "opacity": 100, "layer": "desk", "through": False, "lock": True, "opts": {}}
            used.add(it["id"]); sc = screen_named(p.get("mon")); it.update(unpack(p, sc.availableGeometry()), mon=sc.name()); out.append(it)
        ids = {i["id"] for i in out}; self.cfg["widget_keep"] = ([i for i in keep if i["id"] not in ids and i["id"] not in {c["id"] for c in cur}] + [i for i in cur if i["id"] not in ids])[-30:]
        return out

    def widgets_put(self, items, slide=True):
        """위젯 목록을 통째로 바꿈 (있던 것은 미끄러져 옮김)"""
        w = self.wgcfg(); was = {i: q.geometry() for i, q in getattr(self, "widget_wins", {}).items()}; w["items"] = items; w["on"] = True; self.save_cfg(); self.widgets_show(True); self._slides = []
        for it in items if slide else []:
            q = self.widget_wins.get(it["id"]); a = was.get(it["id"])
            if q is not None and a is not None and QRect(a) != q.geometry():
                an = QPropertyAnimation(q, b"geometry", q); an.setDuration(350); an.setStartValue(a); an.setEndValue(q.geometry()); an.setEasingCurve(QEasingCurve.OutCubic); an.start(); self._slides.append(an)

    def widget_set_use(self, name, tell=True, mon=None):
        rows = self.widget_set_rows(name, mon)
        if rows is None:
            return False
        old = copy.deepcopy(self.wgcfg()["items"]); self.widgets_put(self.widget_plan(rows))
        if tell:
            self.undo_toast(f"위젯을 ‘{name}’ 묶음으로 바꿨어요", lambda: self.widgets_put(old))
        return True

    # ── 상황에 맞춰 ──
    def widget_auto_tick(self):
        c = self.cfg.get("widget_auto") or {}; now = "game" if self.game_busy() else "focus" if getattr(self, "focus_phase", None) == "work" else None; was = getattr(self, "_wg_situ", None)
        if now == was or getattr(self, "deco", None) is not None:
            return
        self._wg_situ = now
        if not c.get("on"):
            if was == "game" and len(self.wgcfg()["items"]) > 1 and not c.get("asked"):
                self.cfg["widget_auto"] = {**c, "asked": True}; self.save_cfg(); self.widget_auto_ask()
            return
        name = c.get(now) if now else None
        if name:
            if not self.cfg.get("widget_back"):
                self.cfg["widget_back"] = copy.deepcopy(self.wgcfg()["items"])
            self.widget_set_use(name, tell=False)
        elif self.cfg.get("widget_back"):
            back = self.cfg.pop("widget_back"); now_ = {i["id"]: i for i in self.wgcfg()["items"] + (self.cfg.get("widget_keep") or [])}
            for it in back:                                     # 그사이 적은 메모는 살림
                if it["id"] in now_:
                    it["opts"] = now_[it["id"]].get("opts", it.get("opts"))
            self.widgets_put(back)

    def widget_auto_ask(self):
        b = self.brief_pet()
        if b is None:
            return
        from minibuddies.controllers.gameside import tone
        self.force_say(b, tone(b.char, "게임할 때는 위젯도 다르게 놓을까?", "게임할 때는 위젯도 다르게 놓을까요?"), None, raw=True)

        def go():
            self.cfg["widget_auto"] = {"on": True, "game": "게임하는 날", "focus": "", "asked": True}; self.save_cfg(); self.open_settings("위젯")
        self.say_buttons(b, [("그럴래", go), ("괜찮아", lambda: None)])

    # ── 꾸미기 ──
    def widgets_deco(self):
        """바탕화면에서 꾸미기 켜고 끄기 (Ctrl+Alt+W)"""
        d = getattr(self, "deco", None)
        if d is not None:
            d.finish(); return
        from minibuddies.widgets.deco import Deco
        self.deco = Deco(self); self.ask_log("widgets: deco")
