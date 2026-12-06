"""Sprite resolution and two levels of rendering cache."""

import os
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from minibuddies.catalog import FALLBACK


PIX_BUDGET = 64 * 1024 * 1024         # 원본 그림 보관 한도 — 줄인 그림만 있으면 되니 작게
SPIX_BUDGET = 640 * 1024 * 1024       # 화면 크기 그림 보관 한도 — 대기·동작 한 바퀴가 다 들어가야 안 버벅임


def _bytes(cache):
    """보관 중인 그림들이 차지하는 대략의 메모리 (가로×세로×4)"""
    t = 0
    for pm in cache.values():
        try:
            t += pm.width() * pm.height() * 4
        except Exception:
            pass
    return t


class SpriteCache:
    def resolve(self, char, f):
        """그림이 없는 프레임은 FALLBACK 을 따라가며 있는 그림으로 (아직 덜 그린 모습도 안 깨지게)"""
        if f in self.plugins.sprites:
            return f
        d = self.chars[char]["dir"]
        cache = self.chars[char].setdefault("_res", {})
        if f not in cache:
            g, seen = f, set()
            while not os.path.exists(os.path.join(d, f"{g}.png")) and g not in seen:
                seen.add(g)
                g = FALLBACK.get(g, 0)
            cache[f] = g
        return cache[f]

    def frame_bounds(self, char, frame):
        frame = self.resolve(char, frame)
        sprite = self.plugins.sprites.get(frame)
        return sprite.bounds if sprite else self.chars[char]["meta"].get(frame, {})

    # ── 미리 준비: 곧 쓸 그림을 뒤에서 읽고 줄여 둠 (처음 나오는 동작이 그림 읽느라 버벅이지 않게) ──
    def _frame_path(self, char, f):
        frame = self.resolve(char, f)
        sprite = self.plugins.sprites.get(frame)
        return str(sprite.path) if sprite else os.path.join(self.chars[char]["dir"], f"{frame}.png")

    def prefetch(self, char, frames, S, face, dpr=1.0):
        """frames 를 화면 크기로 미리 줄여 둠 — 그리는 줄(화면)은 안 막고 뒤 일꾼이 함"""
        import threading, queue
        if not hasattr(self, "_pre"):
            self._pre, self._pre_q, self._pre_set = {}, queue.Queue(), set()
            threading.Thread(target=self._pre_worker, daemon=True).start()
        for f in dict.fromkeys(frames):
            key = (char, f, S, face, dpr)
            if key in self._spix or key in self._pre or key in self._pre_set:
                continue
            if len(self._pre_set) + len(self._pre) > 600:
                break
            try:
                path = self._frame_path(char, f)
            except Exception:
                continue
            self._pre_set.add(key)
            self._pre_q.put((key, path))

    def _pre_worker(self):
        from PyQt5.QtGui import QImage
        while True:
            key, path = self._pre_q.get()
            try:
                char, f, S, face, dpr = key
                img = QImage(path)
                if not img.isNull():
                    px = max(1, int(round(S * dpr)))
                    img = img.scaled(px, px, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                    if face < 0:
                        img = img.mirrored(True, False)
                    self._pre[key] = img
            except Exception:
                pass
            finally:
                self._pre_set.discard(key)

    def spix(self, f, char, S, face, dpr=1.0):
        """크기·방향에 맞춰 미리 부드럽게 줄여 둔 그림 (그릴 때마다 줄이지 않게)"""
        key = (char, f, S, face, dpr)
        pm = self._spix.get(key)
        pre = getattr(self, "_pre", None)
        if pm is not None:
            self._spix.move_to_end(key)
        elif pre is not None and key in pre:              # 뒤에서 미리 줄여 둔 것 → 바로 씀
            while len(self._spix) > 900 or (len(self._spix) > 8 and _bytes(self._spix) > SPIX_BUDGET):
                self._spix.popitem(last=False)
            pm = QPixmap.fromImage(pre.pop(key))
            pm.setDevicePixelRatio(dpr)
            self._spix[key] = pm
        else:
            while len(self._spix) > 900 or (len(self._spix) > 8 and _bytes(self._spix) > SPIX_BUDGET):   # 큰 그림(제미니판 등)은 장수 대신 용량으로
                self._spix.popitem(last=False)
            from PyQt5.QtGui import QTransform
            src = self.pix(f, char)
            px = max(1, int(round(S * dpr)))
            pm = src.scaled(px, px, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            if face < 0:
                pm = pm.transformed(QTransform().scale(-1, 1))
            pm.setDevicePixelRatio(dpr)
            self._spix[key] = pm
        return pm

    def pix(self, f, char):
        key = (char, f)
        pm = self._pix.get(key)
        if pm is None:
            while len(self._pix) > 400 or (len(self._pix) > 8 and _bytes(self._pix) > PIX_BUDGET):
                self._pix.popitem(last=False)
            frame = self.resolve(char, f)
            sprite = self.plugins.sprites.get(frame)
            path = str(sprite.path) if sprite else os.path.join(self.chars[char]["dir"], f"{frame}.png")
            pm = self._pix[key] = QPixmap(path)
        else:
            self._pix.move_to_end(key)
        return pm
