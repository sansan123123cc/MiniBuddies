"""가벼움 (기획안 4탄 ④): 펫이 지금 얼마나 쓰는지 보여 주고, 버튼 하나로 가볍게.

- 빠른 패널 한 줄: '가벼움 ● 412MB · CPU 3%' — 펫 + 배경 재생기 + 사용량 창을 합친 값. 패널이 열려 있는 동안만 5초마다 잼
- [가볍게]: 펫 그리기 30번·배경 15번(초당)으로 낮추고 그림 보관을 비움. 다시 누르면 원래대로
  (cfg.light_prev 에 원래 값을 적어 둬서 껐다 켜도 되돌릴 수 있음. 그사이 사용자가 직접 바꾼 값은 안 건드림)
- 켜는 데 걸린 시간은 ask.log 에 'boot: …' 로 남김
"""

import os
import time

from minibuddies import procinfo
from minibuddies.catalog import TICK

LIGHT_STEPS, LIGHT_WALL = 2, 15
OK, MID = "ok", "mid"
LIMITS = ((900, 12, OK), (1500, 30, MID))           # MB, CPU%(코어 하나가 100) → 이 안이면


def grade(mb, cpu):
    for m, c, g in LIMITS:
        if mb < m and (cpu is None or cpu < c):
            return g
    return "bad"


class LightController:
    def boot_mark(self):
        """첫 친구가 나온 때 — 켜는 데 걸린 시간"""
        m = procinfo.measure(os.getpid())
        age = time.time() - m[2] if m else None
        inner = time.perf_counter() - self.boot_t0
        self.boot_secs = round(age if age is not None and inner - 1 <= age < inner + 120 else inner, 1)
        self.ask_log(f"boot: 첫 친구까지 {self.boot_secs}초 (캐릭터 {len(self.chars)}명, 새로 읽은 폴더 {self.boot_fresh}개)")

    def light_usage(self):
        """{'mb','cpu','parts':[(이름, MB, CPU%)],'grade'} — CPU 는 지난번 잰 뒤로의 평균(처음이면 None)"""
        roots = [("펫", os.getpid())]
        for name, attr in (("배경화면", "wall_proc"), ("사용량 창", "usage_proc")):
            p = getattr(self, attr, None)
            if p is not None and p.poll() is None:
                roots.append((name, p.pid))
        table = procinfo.parents()
        mine = {pid for _, pid in roots}
        last, now = getattr(self, "_light_last", {}), {}
        parts, t = [], time.perf_counter()
        for name, pid in roots:
            mb = used = 0.0
            known = False
            for q in procinfo.tree(pid, table):
                if q != pid and q in mine:                 # 배경·사용량 창은 펫의 자식이라 따로 셈
                    table.pop(q, None)
                    continue
                if pid == os.getpid() and q != pid:        # 펫이 잠깐 부른 다른 프로그램(물어보기 등)은 뺌
                    continue
                m = procinfo.measure(q)
                if not m:
                    continue
                mb += m[0] / 1048576
                now[q] = (m[2], m[1], t)
                if q in last and last[q][0] == m[2] and t - last[q][2] > 0.5:
                    used += max(0.0, m[1] - last[q][1]) / (t - last[q][2]) * 100
                    known = True
            parts.append((name, round(mb), round(used, 1) if known else None))
        self._light_last = now
        mb = sum(p[1] for p in parts)
        cpus = [p[2] for p in parts if p[2] is not None]
        cpu = round(sum(cpus), 1) if cpus else None
        return {"mb": mb, "cpu": cpu, "parts": parts, "grade": grade(mb, cpu)}

    def light_why(self, u):
        """왜 무거운지 한 줄 (가벼우면 '')"""
        if u["grade"] == OK:
            return ""
        big = max(u["parts"], key=lambda p: p[1] / 900 + (p[2] or 0) / 12)[0]
        n = len(getattr(self, "buddies", []))
        return {"펫": f"친구 {n}명이 나와 있어서" if n > 3 else "펫 그림을 많이 기억하고 있어서",
                "배경화면": "움직이는 배경화면 때문에", "사용량 창": "사용량 창이 켜져 있어서"}[big] + " 조금 무거워요"

    def light_on(self):
        return isinstance(self.cfg.get("light_prev"), dict)

    def light_set(self, on):
        if on == self.light_on():
            return
        w = self.wcfg()
        if on:
            fps = int(w.get("fps", 30) or 0)
            self.cfg["light_prev"] = {"fps": self.substeps, "wall": fps}
            self._light_steps(max(self.substeps, LIGHT_STEPS))
            if fps == 0 or fps > LIGHT_WALL:
                self._light_wall(LIGHT_WALL)
            for name in ("_spix", "_pre", "_pix"):
                c = getattr(self, name, None)
                if hasattr(c, "clear"):
                    c.clear()
        else:
            prev = self.cfg.pop("light_prev")
            if self.substeps == max(prev.get("fps", 1), LIGHT_STEPS):      # 그사이 직접 바꿨으면 그대로 둠
                self._light_steps(prev.get("fps", 1))
            if int(w.get("fps", 30) or 0) == LIGHT_WALL:
                self._light_wall(prev.get("wall", 30))
        self.save_cfg()
        self.ask_log(f"light: {'on' if on else 'off'}")

    def _light_steps(self, n):
        self.substeps = self.cfg["fps"] = max(1, min(3, int(n)))
        self.t.setInterval(TICK * self.substeps)

    def _light_wall(self, fps):
        self.wcfg()["fps"] = int(fps)
        p = getattr(self, "wall_proc", None)
        if p is not None and p.poll() is None:            # 배경을 안 쓰는데 재생기를 깨우지 않게
            self.wall_set_fps(fps)
