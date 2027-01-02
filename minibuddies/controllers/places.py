"""펫 자리 기억: 1분마다·끌 때 캐릭터마다 화면 안 가로 위치(비율)를 저장 → 다시 켜면 그 자리 바닥에 서서 시작.

cfg["pet_pos"] = {캐릭터: 화면 왼쪽부터 비율(0~1)}. 켜고 처음 등장할 때 한 번만 씀(그 뒤 부르기·외출은 원래대로).
설정 remember_pos(기본 켬).
"""

import time

from PyQt5.QtCore import QTimer


class PlacesController:
    def places_start(self):
        self.pos_restore = dict(self.cfg.get("pet_pos") or {}) if self.cfg.get("remember_pos", True) else {}
        QTimer.singleShot(30000, lambda: setattr(self, "pos_restore", {}))   # 켜고 30초 지나면 안 씀
        self.post = QTimer(timeout=self.places_save); self.post.start(60000)
        self.qapp.aboutToQuit.connect(self.places_save)

    def places_save(self):
        if not self.cfg.get("remember_pos", True) or getattr(self, "game_on", False):
            return
        pos = dict(self.cfg.get("pet_pos") or {})
        for b in list(self.buddies):
            if b.surface is None or b.drag is not None or b.state in ("balloon", "dig"):
                continue
            try:
                scr = b.scr()
                pos[b.char] = round(max(0.0, min(1.0, (b.cx - scr.left()) / max(1, scr.width()))), 4)
            except Exception:
                pass
        if pos != self.cfg.get("pet_pos"):
            self.cfg["pet_pos"] = dict(list(pos.items())[-60:]); self.save_cfg()

    def places_take(self, char):
        """켜고 처음 등장하는 캐릭터면 (x, 'stand'), 아니면 None"""
        rel = (getattr(self, "pos_restore", None) or {}).pop(char, None)
        h = self.cfg.get("home") or {}
        if h and time.perf_counter() - self.boot_t0 < 30:                 # 집을 정해 뒀으면 켤 때 집에서 (25탄)
            from minibuddies.desktop import screen_for
            if screen_for(char).name() == h.get("mon"):
                rel = max(0.02, min(.98, float(h.get("x", .9)) + len(self.buddies) * (-.05 if float(h.get("x", .9)) > .5 else .05)))
        if rel is None:
            return None
        try:
            from minibuddies.desktop import screen_for
            g = screen_for(char).availableGeometry()
            return int(g.left() + float(rel) * g.width()), "stand"
        except Exception:
            return None
