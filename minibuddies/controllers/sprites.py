"""Sprite resolution and two levels of rendering cache."""

import os
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from minibuddies.catalog import FALLBACK


PIX_BUDGET = 24 * 1024 * 1024         # 원본 그림 보관 한도 — 굴러갈 때(회전)만 씀. 줄인 그림은 원본을 안 남기고 만듦
PIX_COUNT = 48
SPIX_BASE = 192 * 1024 * 1024         # 화면 크기 그림 보관 한도 (작은 캐릭터들)
SPIX_PER_BIG = 160 * 1024 * 1024      # 큰 그림 캐릭터(LD·제미니판, 칸 512 이상) 한 명마다 더 — 대기·동작 한 바퀴가 다 들어가야 안 버벅임
SPIX_BUDGET = 640 * 1024 * 1024       # 최대 (예전엔 늘 이만큼까지 찼음 → 오래 켜 두면 메모리가 계속 늘어 보임)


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
    def spix_budget(self):
        """지금 화면에 있는 캐릭터에 맞춘 보관 한도"""
        big = set()
        for b in list(getattr(self, "buddies", []) or []):
            c = getattr(b, "char", None)
            try:
                if int((self.chars.get(c) or {}).get("cell") or 0) >= 512:
                    big.add(c)
            except Exception:
                pass
        return min(SPIX_BUDGET, SPIX_BASE + SPIX_PER_BIG * len(big))

    def _trim_spix(self, room=0):
        """보관(_spix)과 미리 읽어 둔 것(_pre)을 합쳐 한도 안으로 — 오래된 미리 읽기부터 버림"""
        budget = self.spix_budget() - room
        pre = getattr(self, "_pre", None)
        total = _bytes(self._spix) + (sum(im.width() * im.height() * 4 for im in list(pre.values())) if pre else 0)
        while total > budget and pre:
            _, im = pre.popitem(last=False)
            total -= im.width() * im.height() * 4
        while self._spix and (len(self._spix) > 1500 or (len(self._spix) > 8 and total > budget)):
            old, pm = self._spix.popitem(last=False)
            getattr(self, "_soff", {}).pop(old, None)
            total -= pm.width() * pm.height() * 4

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

    # ── 큰 그림(제미니판 등): 그림 둘레 빈칸을 잘라 보관 → 메모리 40% 쯤, 더 많은 장이 보관에 남음 ──
    def _crop_rect(self, char, f, px, face):
        """화면 크기(px)로 줄인 그림에서 실제 그림이 있는 칸 (x, y, w, h) — 작은 캐릭터는 자르지 않음(None)"""
        try:
            if int((self.chars.get(char) or {}).get("cell") or 0) < 512:
                return None
            b = self.frame_bounds(char, f) or {}
            l, r, t, btm = b["left"], b["right"], b["top"], b["bottom"]
        except Exception:
            return None
        m = 0.012
        l, r = max(0.0, l - m), min(1.0, r + m)
        t, btm = max(0.0, t - m), min(1.0, btm + m)
        if face < 0:
            l, r = 1.0 - r, 1.0 - l
        x0, x1 = int(l * px), min(px, int(r * px + 0.999))
        y0, y1 = int(t * px), min(px, int(btm * px + 0.999))
        if x1 - x0 < 2 or y1 - y0 < 2:
            return None
        return x0, y0, x1 - x0, y1 - y0

    def spos(self, f, char, S, face, dpr=1.0):
        """spix 그림을 그릴 자리 (잘라 둔 만큼 옮김)"""
        return getattr(self, "_soff", {}).get((char, f, S, face, dpr), (0.0, 0.0))

    # ── 미리 준비: 곧 쓸 그림을 뒤에서 읽고 줄여 둠 (처음 나오는 동작이 그림 읽느라 버벅이지 않게) ──
    def _frame_path(self, char, f):
        frame = self.resolve(char, f)
        sprite = self.plugins.sprites.get(frame)
        return str(sprite.path) if sprite else os.path.join(self.chars[char]["dir"], f"{frame}.png")

    def prefetch(self, char, frames, S, face, dpr=1.0):
        """frames 를 화면 크기로 미리 줄여 둠 — 보관 한도 안에서만, 뒤 일꾼이 천천히"""
        import threading, queue
        if not hasattr(self, "_pre"):
            from collections import OrderedDict
            self._pre, self._pre_q, self._pre_set = OrderedDict(), queue.Queue(), set()
            threading.Thread(target=self._pre_worker, daemon=True).start()
        px = max(1, int(round(S * dpr)))
        budget = self.spix_budget()
        room = budget - _bytes(self._spix) - sum(im.width() * im.height() * 4 for im in list(self._pre.values()))
        for f in dict.fromkeys(frames):
            key = (char, f, S, face, dpr)
            if key in self._spix or key in self._pre or key in self._pre_set:
                continue
            rc = self._crop_rect(char, f, px, face)
            room -= (rc[2] * rc[3] if rc else px * px) * 4
            if room < budget * 0.1 or len(self._pre_set) + len(self._pre) > 240:   # 한도를 넘겨 가며 미리 읽지 않음
                break
            try:
                path = self._frame_path(char, f)
            except Exception:
                continue
            self._pre_set.add(key)
            self._pre_q.put((key, path, rc, self._sprite_filter(char, f)))

    def _sprite_filter(self, char, frame):
        pixels = (self.chars.get(char) or {}).get("pixel_frames", ())
        return Qt.FastTransformation if frame in pixels else Qt.SmoothTransformation

    def _pre_worker(self):
        import time
        from PyQt5.QtGui import QImage
        while True:
            key, path, rc, filtering = self._pre_q.get()
            try:
                char, f, S, face, dpr = key
                img = QImage(path)
                if not img.isNull():
                    px = max(1, int(round(S * dpr)))
                    img = img.scaled(px, px, Qt.IgnoreAspectRatio, filtering)
                    if face < 0:
                        img = img.mirrored(True, False)
                    if rc:
                        img = img.copy(*rc)
                    self._pre[key] = img
            except Exception:
                pass
            finally:
                self._pre_set.discard(key)
            time.sleep(0.004)                       # 그리는 줄(화면)이 끼어들 틈을 줌

    def spix(self, f, char, S, face, dpr=1.0):
        """크기·방향에 맞춰 미리 부드럽게 줄여 둔 그림 (그릴 때마다 줄이지 않게) · 큰 그림은 빈 둘레를 잘라 둠(spos)"""
        key = (char, f, S, face, dpr)
        pm = self._spix.get(key)
        if pm is not None:
            self._spix.move_to_end(key)
            return pm
        if not hasattr(self, "_soff"):
            self._soff = {}
        px = max(1, int(round(S * dpr)))
        self._trim_spix(px * px * 4)                # 큰 그림은 장수 대신 용량으로 (미리 읽어 둔 것까지 합쳐서)
        rc = self._crop_rect(char, f, px, face)
        pre = getattr(self, "_pre", None)
        img = pre.pop(key, None) if pre is not None else None
        if img is not None:                         # 뒤에서 미리 줄여 둔 것 → 바로 씀
            pm = QPixmap.fromImage(img)
        else:
            from PyQt5.QtGui import QTransform
            src = self._pix.get((char, f))
            if src is None:                         # 원본은 보관하지 않고 읽어서 줄이고 버림 (원본까지 들고 있으면 메모리 두 배)
                src = QPixmap(self._frame_path(char, f))
            pm = src.scaled(px, px, Qt.IgnoreAspectRatio, self._sprite_filter(char, f))
            if face < 0:
                pm = pm.transformed(QTransform().scale(-1, 1))
            if rc:
                pm = pm.copy(*rc)
        pm.setDevicePixelRatio(dpr)
        self._spix[key] = pm
        if rc:
            self._soff[key] = (rc[0] / dpr, rc[1] / dpr)
        else:
            self._soff.pop(key, None)
        return pm

    def pix(self, f, char):
        key = (char, f)
        pm = self._pix.get(key)
        if pm is None:
            while len(self._pix) > PIX_COUNT or (len(self._pix) > 8 and _bytes(self._pix) > PIX_BUDGET):
                self._pix.popitem(last=False)
            frame = self.resolve(char, f)
            sprite = self.plugins.sprites.get(frame)
            path = str(sprite.path) if sprite else os.path.join(self.chars[char]["dir"], f"{frame}.png")
            pm = self._pix[key] = QPixmap(path)
        else:
            self._pix.move_to_end(key)
        return pm
