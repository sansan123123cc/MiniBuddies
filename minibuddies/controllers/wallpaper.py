"""배경화면: 펫이 wallpaper_host.py 를 띄워 모니터마다 배경을 틂 (월페이퍼 엔진 없어도 됨).

설정 cfg["wallpaper"] = {
  "on": bool, "mode": "each" | "span" | "dup",
  "mon": {모니터 이름: 항목 id}, "span": 항목 id,
  "fit": {id: "cover"}, "vol": {id: 0~100}, "speed": {id: 1.0}, "props": {id: {키: 값}},
  "mute": {모니터 이름: bool}, "scene": "we" | "preview",
  "pause_fullscreen": True, "pause_battery": True, "mouse": True,
  "rotate": False, "rotate_min": 60, "match": True, "folders": [...], "steam_dir": "" }
"""

import json
import os
import random
import subprocess
import sys
import threading

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication

from minibuddies.runtime import BASE
from minibuddies.wallpaper import desktop_win as dw
from minibuddies.wallpaper import library as lib


class WallpaperController:
    def wcfg(self):
        w = self.cfg.setdefault("wallpaper", {})
        for k, v in (("on", False), ("mode", "each"), ("mon", {}), ("fit", {}), ("vol", {}), ("speed", {}), ("props", {}),
                     ("mute", {}), ("scene", "we"), ("pause_fullscreen", True), ("pause_battery", True), ("mouse", True),
                     ("rotate", False), ("rotate_min", 60), ("match", True), ("folders", [])):
            w.setdefault(k, v)
        return w

    # ── 목록 ──
    def wall_scan(self, force=False):
        if force or not hasattr(self, "wall_items"):
            try:
                self.wall_items, self.wall_engine = lib.scan_all(BASE, self.cfg)
            except Exception as e:
                self.ask_log("wallpaper scan: %s" % e)
                self.wall_items, self.wall_engine = [], None
        return self.wall_items

    def wall_item(self, iid):
        return next((it for it in self.wall_scan() if it["id"] == iid), None)

    def wall_monitors(self):
        """[(이름, 보이는 글자, 해상도)] — 이름은 QScreen.name() (윈도우: \\\\.\\DISPLAY1)"""
        out = []
        for i, sc in enumerate(QApplication.screens()):
            g = sc.geometry(); r = sc.devicePixelRatio() or 1
            out.append((sc.name(), f"모니터 {i + 1}" + (" (주)" if sc is QApplication.primaryScreen() else ""),
                        f"{int(g.width() * r)}x{int(g.height() * r)}"))
        return out

    # ── 재생기 프로세스 ──
    def wall_boot(self):
        w = self.wcfg()
        if w.get("on") and (w.get("mon") or w.get("span")):
            self.wall_apply_all()
        self.wall_poll_t = QTimer(timeout=self.wall_poll); self.wall_poll_t.start(2000)
        self.wall_rot_t = QTimer(timeout=self.wall_rotate_tick); self.wall_rot_t.start(60 * 1000)
        self.wall_rot_left = int(w.get("rotate_min", 60))

    def wall_host(self):
        p = getattr(self, "wall_proc", None)
        if p is not None and p.poll() is None:
            return p
        if not dw.WIN:
            return None
        if not self.usage_ready():                   # pywebview 부품이 없으면 사용량 창과 같은 방법으로 설치
            if not getattr(self, "wall_asked", False):
                self.wall_asked = True
                self.usage_note("배경화면을 틀려면 작은 브라우저 부품이 필요해 — 환경설정 › 배경화면에서 설치할 수 있어")
            return None
        script = os.path.join(BASE, "wallpaper_host.py")
        if not os.path.exists(script):
            return None
        exe = sys.executable
        if exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
            exe = exe[:-10] + "pythonw.exe"
        try:
            self.wall_proc = subprocess.Popen([exe, script], cwd=BASE, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1,
                                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            self.ask_log("wallpaper host: %s" % e)
            return None
        threading.Thread(target=self._wall_read, args=(self.wall_proc,), daemon=True).start()
        return self.wall_proc

    def _wall_read(self, p):
        for line in p.stdout:
            try:
                m = json.loads(line)
            except Exception:
                continue
            if m.get("ok") is False:
                self.ask_log("wallpaper: %s" % m)
            if m.get("bad"):
                self.uiq.put(lambda m=m: self.wall_bad(m["mon"], m["bad"], m.get("code")))

    def wall_send(self, **cmd):
        """명령은 줄에 넣고 따로 도는 일꾼이 보냄 — 재생기가 바빠도 펫·환경설정 창이 멈추지 않게"""
        p = self.wall_host()
        if p is None:
            return False
        q = getattr(self, "wall_q", None)
        if q is None or getattr(self, "wall_q_proc", None) is not p:
            import queue
            q = self.wall_q = queue.Queue(); self.wall_q_proc = p
            threading.Thread(target=self._wall_writer, args=(p, q), daemon=True).start()
        q.put(json.dumps(cmd, ensure_ascii=False) + "\n")
        return True

    def _wall_writer(self, p, q):
        while True:
            line = q.get()
            try:
                p.stdin.write(line); p.stdin.flush()
            except Exception:
                return

    def wall_stop(self):
        p = getattr(self, "wall_proc", None)
        if p is not None and p.poll() is None:
            try:
                p.stdin.write('{"cmd":"quit"}\n'); p.stdin.flush()
                p.wait(3)
            except Exception:
                try:
                    p.terminate()
                except Exception:
                    pass
        self.wall_proc = None

    # ── 틀기 ──
    def _wall_cmd(self, mon, item):
        w = self.wcfg()
        iid = item["id"]
        props = dict(lib.default_props(item)); props.update((w["props"].get(iid) or {}))
        vol = 0 if w["mute"].get(mon) else int(w["vol"].get(iid, 0))
        return dict(cmd="set", mon=mon, item=item, fit=w["fit"].get(iid, "cover"), volume=vol,
                    speed=float(w["speed"].get(iid, 1.0)), props=props)

    def _we_index(self, mon):
        """월페이퍼 엔진 -monitor 번호는 윈도우 디스플레이 번호 순 (DISPLAY1 → 0). 화면 배치 순서가 아님"""
        import re

        def num(n):
            m = re.search(r"(\d+)$", n or "")
            return int(m.group(1)) if m else 999
        names = sorted((m["name"] for m in dw.monitors()), key=num)
        return names.index(mon) if mon in names else 0

    def wall_play(self, mon, item):
        """한 모니터에 틀기 (장면은 엔진이 있으면 엔진에게)"""
        w = self.wcfg()
        exe = lib.engine_exe(getattr(self, "wall_engine", None))
        bad = item["type"] == "video" and str(item["id"]) in (w.get("nogo") or {})
        if (item["type"] in ("scene", "application") or bad) and exe and w.get("scene") == "we":
            self.wall_send(cmd="off", mon=mon)
            dw.we_control(exe, "openWallpaper", "-file", item["project"], "-monitor", str(self._we_index(mon)))
            self.wall_we = getattr(self, "wall_we", set()) | {mon}
            return
        if mon in getattr(self, "wall_we", set()) and exe:          # 엔진이 틀던 모니터를 펫이 가져옴
            dw.we_control(exe, "closeWallpaper", "-monitor", str(self._we_index(mon)))
            self.wall_we.discard(mon)
        self.wall_send(**self._wall_cmd(mon, item))

    def wall_apply_all(self):
        w = self.wcfg()
        if not w.get("on"):
            return
        mons = [m[0] for m in self.wall_monitors()]
        if w.get("mode") == "span" and w.get("span"):
            it = self.wall_item(w["span"])
            if it:
                self.wall_send(**self._wall_cmd("*span*", it))
            return
        for mon in mons:
            iid = w["mon"].get(mon) if w.get("mode") == "each" else (w["mon"].get(mons[0]) if mons else None)
            it = self.wall_item(iid) if iid else None
            if it:
                self.wall_play(mon, it)
            else:
                self.wall_send(cmd="off", mon=mon)

    def wall_set(self, mon, iid):
        """설정 창·메뉴에서: 모니터(또는 모두)에 배경 틀기"""
        w = self.wcfg()
        w["on"] = True
        (w.get("nogo") or {}).pop(str(iid), None)        # 직접 고르면 펫 재생기로 한 번 더 시도
        mons = [m[0] for m in self.wall_monitors()]
        if w.get("mode") == "span":
            w["span"] = iid
        elif w.get("mode") == "dup" or mon == "*all*":
            for m in mons:
                w["mon"][m] = iid
        else:
            w["mon"][mon] = iid
        self.save_cfg()
        if w.get("mode") == "span":
            return self.wall_apply_all()
        it = self.wall_item(iid)
        if not it:
            return
        for m in (mons if (w.get("mode") == "dup" or mon == "*all*") else [mon]):
            self.wall_play(m, it)                       # 바꾼 모니터만 다시 틂 (다른 모니터는 그대로)

    def wall_bad(self, mon, iid, code=None):
        """재생기가 이 동영상을 못 틂 → 월페이퍼 엔진이 있으면 엔진에게, 없으면 미리보기 그림으로 (재생기가 이미 바꿔 둠)"""
        w = self.wcfg()
        bad = w.setdefault("nogo", {})
        bad[str(iid)] = int(code or 4); self.save_cfg()
        it = self.wall_item(iid)
        exe = lib.engine_exe(getattr(self, "wall_engine", None))
        if it and exe and w.get("scene") == "we" and mon != "*span*" and it.get("project"):
            self.wall_send(cmd="off", mon=mon)
            dw.we_control(exe, "openWallpaper", "-file", it["project"], "-monitor", str(self._we_index(mon)))
            self.wall_we = getattr(self, "wall_we", set()) | {mon}
            self.usage_note("이 영상은 펫이 직접 못 틀어서 월페이퍼 엔진한테 맡겼어")
        else:
            self.usage_note("이 영상은 이 PC에서 직접 못 틀어서 그림으로 대신했어")

    def wall_off(self, mon=None):
        w = self.wcfg()
        mons = [m[0] for m in self.wall_monitors()]
        for m in ([mon] if mon else mons + ["*span*"]):
            if mon:
                w["mon"].pop(m, None)                 # 한 모니터만 끄면 그 모니터 고른 것도 지움
            self.wall_send(cmd="off", mon=m)
        if not mon:
            w["on"] = False                          # 전체 끄기는 고른 배경을 남겨 둠 (다시 켜면 그대로)
            exe = lib.engine_exe(getattr(self, "wall_engine", None))
            for m in list(getattr(self, "wall_we", set())):
                dw.we_control(exe, "closeWallpaper", "-monitor", str(self._we_index(m)))
            self.wall_we = set()
        self.save_cfg()

    def wall_random(self, mon=None):
        items = [it for it in self.wall_scan() if it["type"] != "application"]
        if not items:
            return None
        w = self.wcfg()
        pool = items
        if w.get("match"):
            names = [self.chars[c]["label"].replace(" MMD", "").replace(" LD", "") for c in self.team if c in self.chars]
            names += [c.split("_")[0].split("@")[0] for c in self.team]
            fav = [it for it in items if lib.mentions(it, names)]
            if fav and random.random() < 0.7:
                pool = fav
        mons = [m[0] for m in self.wall_monitors()]
        targets = [mon] if mon else (mons if w.get("mode") == "each" else [mons[0] if mons else ""])
        for m in targets:
            cur = w["mon"].get(m)
            choice = random.choice([it for it in pool if it["id"] != cur] or pool)
            self.wall_set(m, choice["id"])
        return True

    def wall_pause_all(self, on):
        self.wall_paused = on
        self.wall_send(cmd="pause", mon=None, on=on)
        exe = lib.engine_exe(getattr(self, "wall_engine", None))
        if getattr(self, "wall_we", None) and exe:
            dw.we_control(exe, "pause" if on else "play")

    def wall_mute(self, mon, on):
        w = self.wcfg()
        w["mute"][mon] = bool(on); self.save_cfg()
        iid = w["mon"].get(mon)
        self.wall_send(cmd="volume", mon=mon, value=0 if on else int(w["vol"].get(iid, 0)))

    # ── 2초마다: 게임·전체화면이면 그 모니터만 멈춤, 배터리면 멈춤 ──
    def wall_poll(self):
        w = self.wcfg()
        p = getattr(self, "wall_proc", None)
        if not w.get("on") or p is None or p.poll() is not None or getattr(self, "wall_paused", False):
            return
        full = dw.fullscreen_monitors() if w.get("pause_fullscreen") else set()
        batt = w.get("pause_battery") and dw.on_battery()
        state = (frozenset(full), bool(batt))
        if state == getattr(self, "wall_state", None):
            return
        self.wall_state = state
        for m, _lab, _r in self.wall_monitors():
            self.wall_send(cmd="pause", mon=m, on=bool(batt or m in full))
        self.wall_send(cmd="mouse", on=bool(w.get("mouse")))

    def wall_rotate_tick(self):
        w = self.wcfg()
        if not w.get("on") or not w.get("rotate"):
            return
        self.wall_rot_left = getattr(self, "wall_rot_left", int(w.get("rotate_min", 60))) - 1
        if self.wall_rot_left <= 0:
            self.wall_rot_left = int(w.get("rotate_min", 60))
            self.wall_random()
