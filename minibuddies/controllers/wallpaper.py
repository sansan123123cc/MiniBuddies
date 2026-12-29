"""배경화면: 펫이 wallpaper_host.py 를 띄워 모니터마다 배경을 틂 (다른 배경 프로그램과 연결 없음).

설정 cfg["wallpaper"] = {
  "on": bool, "mode": "each" | "span" | "dup",
  "mon": {모니터 이름: 항목 id}, "span": 항목 id,
  "fit": {id: "cover"}, "vol": {id: 0~100}, "speed": {id: 1.0}, "props": {id: {키: 값}},
  "mute": {모니터 이름: bool},  (장면 배경은 미리보기 그림 — 월페이퍼 엔진은 안 씀)
  "pause_fullscreen": True, "pause_covered": True, "pause_battery": True, "mouse": True, "fps": 30,
  "rotate": False, "rotate_min": 60, "match": True, "folders": [...] }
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


# 검수에서 지우기로 한 19개 — 펫엔 안 넣고, 휴지통에 있으면 월페이퍼 엔진 폴더로만 복원
REMOVED_19 = ("1101449497", "1222540043", "1280413230", "1280759921", "1333523875", "1338091826", "1364019990",
              "1479684361", "1504464175", "1509243786", "1555259465", "2072289806", "2158006310", "2244384575",
              "2292206230", "2880935376", "878788784", "884307090", "893418273")


class WallpaperController:
    def wcfg(self):
        w = self.cfg.setdefault("wallpaper", {})
        for k, v in (("on", False), ("mode", "each"), ("mon", {}), ("fit", {}), ("vol", {}), ("speed", {}), ("props", {}),
                     ("mute", {}), ("mvol", {}), ("pause_fullscreen", True), ("pause_covered", True), ("pause_battery", True), ("mouse", True), ("fps", 30),
                     ("rotate", False), ("rotate_min", 60), ("match", True), ("folders", [])):
            w.setdefault(k, v)
        if not w.get("folders_v2"):                  # 예전엔 받은 배경 폴더를 알아서 찾았음 → 그 폴더를 '더한 폴더'로 한 번만 옮겨 둠
            w["folders_v2"] = True
            old = [w.pop("steam_dir", "") or ""] + [r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"]
            for root in old:
                d = os.path.join(root, "steamapps", "workshop", "content", "431960") if root else ""
                if d and os.path.isdir(d) and d not in w["folders"]:
                    w["folders"].append(d)
            for k in ("scene", "bad"):
                w.pop(k, None)
            try:
                self.save_cfg()
            except Exception:
                pass
        return w

    # ── 목록 ──
    def wall_scan(self, force=False):
        if force or not hasattr(self, "wall_items"):
            try:
                self.wall_items = lib.scan_all(BASE, self.cfg)
            except Exception as e:
                self.ask_log("wallpaper scan: %s" % e)
                self.wall_items = []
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
    def wall_move_workshop(self, then=None):
        """창작마당 받은 배경 → 펫 배경 폴더로 옮기기 (배경을 틀기 전에, 파일이 안 잡혀 있을 때)"""
        w = self.wcfg()
        if getattr(self, "wall_moving", False):
            return
        if not any(lib.is_workshop(f) for f in w.get("folders") or []):
            if then:
                then()
            return
        self.wall_moving = True

        def work():
            try:
                n, sk, bad = lib.move_workshop(BASE, w.get("folders"))
                self.ask_log("workshop move: %d moved %d skipped %d failed %s" % (n, sk, len(bad), bad[:5]))
                msg = "창작마당 배경 %d개를 펫 폴더로 옮겼어" % n if n else ""
                if bad:
                    msg += (" — " if msg else "") + "%d개는 못 옮겼어(쓰는 중일 수 있음, 다음에 다시 해 봐)" % len(bad)
                w["ws_moved"] = not bad
                self.uiq.put(lambda: (self.save_cfg(), msg and self.usage_note(msg, 8), then and then()))
            except Exception as e:
                self.ask_log("workshop move: %s" % e)
                if then:
                    self.uiq.put(then)
            finally:
                self.wall_moving = False
        threading.Thread(target=work, daemon=True).start()

    def wall_boot(self):
        w = self.wcfg()
        if w.get("ws_moved") and not w.get("ws_back") and not getattr(self, "wall_copying", False):
            self.wall_copying = True                     # 옮겼던 창작마당 배경을 월페이퍼 엔진 폴더에 다시 복사 (펫 것은 따로 그대로) — 뒤에서

            def work():
                try:
                    n, bad = lib.copy_to_workshop(BASE, w.get("folders"))
                    self.ask_log("workshop copy back: %d copied %d failed %s" % (n, len(bad), bad[:5]))
                    if not bad:
                        w["ws_back"] = True
                    msg = ("월페이퍼 엔진에 배경 %d개 다시 넣어놨어" % n if n else "") + (" (%d개는 실패, 다음에 다시)" % len(bad) if bad else "")
                    self.uiq.put(lambda: (self.save_cfg(), msg and self.usage_note(msg, 8)))
                except Exception as e:
                    self.ask_log("workshop copy back: %s" % e)
                finally:
                    self.wall_copying = False
            threading.Thread(target=work, daemon=True).start()
            self._wall_boot2()
            return
        if not w.get("ws_moved") and (not w.get("ws_move_tried") or w.get("ws_move_v", 0) < 2):     # 한 번: 창작마당 배경을 펫 안으로 (사용자 요청) · v2: 못 옮긴 건 복사로 다시
            w["ws_move_v"] = 2
            w["ws_move_tried"] = True; self.save_cfg()
            self.wall_move_workshop(then=self._wall_boot2)
            return
        self._wall_boot2()

    def _wall_boot2(self):
        w = self.wcfg()
        def sweep():                               # 예전 펫이 남긴 배경 재생기(지금 것 말고)는 끔
            from minibuddies.controllers.usage import sweep_script
            n = sweep_script("wallpaper_host.py", keep=lambda: [getattr(getattr(self, "wall_proc", None), "pid", 0)])
            if n:
                self.ask_log("wallpaper: 남아 있던 재생기 %d개 끔" % n)
        threading.Thread(target=sweep, daemon=True).start()
        if not w.get("ws_pet_copy") and w.get("ws_back"):   # 월페이퍼 엔진으로 돌려놨던 배경을 펫 폴더에도 복사 (펫은 따로) + 지웠던 19개는 휴지통 → 엔진 폴더
            def work():
                try:
                    rb = lib.restore_from_recycle(lib.my_folder(BASE), w.get("folders"), REMOVED_19)
                    n, bad = lib.copy_from_workshop(BASE, w.get("folders"), skip=REMOVED_19)
                    self.ask_log("workshop → pet copy: %d copied %d failed %s · recycle restore %s" % (n, len(bad), bad[:5], rb))
                    if not bad:
                        w["ws_pet_copy"] = True
                        w["folders"] = [f for f in w.get("folders") or [] if not lib.is_workshop(f)]   # 펫은 자기 폴더만 (엔진과 따로)
                    self.uiq.put(lambda: (self.save_cfg(), self.wall_scan(force=True),
                                          self.usage_note("월페이퍼 엔진 배경 정리 끝 — 펫 폴더에도 %d개 복사했어" % n, 8)))
                except Exception as e:
                    self.ask_log("workshop → pet copy: %s" % e)
            threading.Thread(target=work, daemon=True).start()
        try:                                       # 지우기로 한 배경 → 휴지통 (배경 틀기 전에)
            lib.trash_removed(lib.my_folder(BASE))
        except Exception:
            pass
        self.wall_cloud_sync()
        if w.get("on") and (w.get("mon") or w.get("span")):
            self.wall_apply_all()
        self.wall_engine_import()
        self.wall_poll_t = QTimer(timeout=self.wall_poll); self.wall_poll_t.start(2000)
        self.wall_rot_t = QTimer(timeout=self.wall_rotate_tick); self.wall_rot_t.start(60 * 1000)
        self.wall_rot_left = int(w.get("rotate_min", 60))

    def wall_cloud_sync(self):
        """배경 저장소(클플 R2): 기본 세트 받기 + (키 있는 PC면) 올릴 목록 올리고 없는 것 받기 — 뒤에서 조용히"""
        from minibuddies.wallpaper import cloud
        base = lib.my_folder(BASE)
        if getattr(self, "wall_clouding", False):
            return
        self.wall_clouding = True

        def work():
            try:
                up, got, pub = cloud.sync(base, lib.local_removed(base), log=self.ask_log, dirs=tuple(self.wcfg().get("folders") or ()))
                msg = " · ".join(x for x in (up and "배경 %d개 내 저장소에 올렸어" % up, got and "내 저장소에서 배경 %d개 받았어" % got,
                                                    pub and "기본 배경 %d개 받았어" % pub) if x)
                if msg:
                    self.uiq.put(lambda: (self.usage_note(msg, 8), self.wall_scan(force=True)))
            except Exception as e:
                self.ask_log("cloud sync: %s" % e)
            finally:
                self.wall_clouding = False
        threading.Thread(target=work, daemon=True).start()

    def wall_engine_import(self, force=False):
        """장면 배경 부품(셰이더·효과·파티클·기본 그림)을 펫 폴더로 한 번 복사 — 그 뒤엔 월페이퍼 엔진을 지워도 됨"""
        if getattr(self, "wall_importing", False) or (lib.engine_assets_ready(BASE) and not force):
            return
        src = lib.find_engine_assets(self.wcfg().get("folders"))
        if not src:
            return
        self.wall_importing = True

        def work():
            try:
                n = lib.import_engine_assets(BASE, src)
                self.ask_log("engine assets copied: %d" % n)
                self.uiq.put(lambda: self.usage_note("장면 배경 부품을 펫 안으로 가져왔어 — 이제 월페이퍼 엔진을 지워도 장면 배경이 돌아가", 6))
            except Exception as e:
                self.ask_log("engine assets: %s" % e)
            finally:
                self.wall_importing = False
        threading.Thread(target=work, daemon=True).start()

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
                                              env=dict(os.environ, MB_PET_PID=str(os.getpid())),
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
        q.put(json.dumps(cmd, ensure_ascii=True) + "\n")       # 글자는 전부 \\u 로 (인코딩 꼬임 없게)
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
                from minibuddies.controllers.usage import kill_tree
                kill_tree(p)
        self.wall_proc = None

    # ── 틀기 ──
    def _wall_cmd(self, mon, item):
        w = self.wcfg()
        iid = item["id"]
        props = dict(lib.default_props(item)); props.update((w["props"].get(iid) or {}))
        vol = 0 if w["mute"].get(mon) else self.wall_vol(mon, iid)
        return dict(cmd="set", mon=mon, item=item, fit="contain", volume=vol,          # 원본 비율 그대로 (자르거나 늘이지 않음)
                    speed=float(w["speed"].get(iid, 1.0)), props=props, fps=int(w.get("fps", 30) or 0))

    def wall_set_fps(self, fps):
        """웹·장면 배경 초당 그리기 횟수 바꾸기 — 틀어 둔 배경에 바로 적용"""
        self.wcfg()["fps"] = int(fps); self.save_cfg()
        self.wall_send(cmd="fps", value=int(fps))

    def wall_play(self, mon, item):
        """한 모니터에 틀기 — 전부 펫이 직접 (월페이퍼 엔진은 안 씀. 장면은 미리보기 그림으로)"""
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
        """재생기가 이 동영상을 두 방법 다 못 틂 → 재생기가 이미 미리보기 그림으로 바꿔 둠. 이유는 wallpaper_host.log"""
        w = self.wcfg()
        w.setdefault("nogo", {})[str(iid)] = int(code or 4); self.save_cfg()
        self.usage_note("이 영상은 아직 못 틀어서 그림으로 대신했어")

    def wall_off(self, mon=None):
        w = self.wcfg()
        mons = [m[0] for m in self.wall_monitors()]
        for m in ([mon] if mon else mons + ["*span*"]):
            if mon:
                w["mon"].pop(m, None)                 # 한 모니터만 끄면 그 모니터 고른 것도 지움
            self.wall_send(cmd="off", mon=m)
        if not mon:
            w["on"] = False                          # 전체 끄기는 고른 배경을 남겨 둠 (다시 켜면 그대로)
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

    def wall_vol(self, mon, iid=None):
        """모니터(화면)마다 소리 크기. 아직 안 정했으면 예전 '배경마다' 값을 씀"""
        w = self.wcfg()
        if mon in w["mvol"]:
            return int(w["mvol"][mon])
        if iid is None:
            iid = w.get("span") if mon == "*span*" else w["mon"].get(mon)
        return int(w["vol"].get(iid, 0))

    def wall_set_vol(self, mon, val):
        w = self.wcfg()
        w["mvol"][mon] = int(val)
        if int(val) > 0:
            w["mute"].pop(mon, None)
        self.save_cfg()
        self.wall_send(cmd="volume", mon=mon, value=0 if w["mute"].get(mon) else int(val))

    def wall_mute(self, mon, on):
        w = self.wcfg()
        w["mute"][mon] = bool(on); self.save_cfg()
        self.wall_send(cmd="volume", mon=mon, value=0 if on else self.wall_vol(mon))

    # ── 2초마다: 게임·전체화면·최대화한 창에 가려졌으면 그 모니터만 멈춤, 배터리면 멈춤 ──
    def wall_poll(self):
        w = self.wcfg()
        p = getattr(self, "wall_proc", None)
        if not w.get("on") or p is None or p.poll() is not None or getattr(self, "wall_paused", False):
            return
        full = dw.fullscreen_monitors() if w.get("pause_fullscreen") else set()
        if w.get("pause_covered", True):
            full = full | dw.covered_monitors()      # 최대화한 창 뒤에 가려진 모니터도 멈춤 (안 보이는데 계속 그리면 다른 프로그램까지 느려짐)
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
