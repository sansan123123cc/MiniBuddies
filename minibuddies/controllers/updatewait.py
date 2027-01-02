"""업데이트는 받아만 두고, 펫이 꺼졌다 켜지는 건 자리를 비웠을 때만 (기획안 6탄 ⑤).

- 3시간마다 하는 확인은 새 버전을 _update_tmp 에 받아 두기만 함(말도 안 함). 지금 도는 펫의 파일은 안 건드림
- 바꾸고 다시 켜는 때: 입력이 10분 넘게 없고 회의·집중·대답 중·노래·열어 둔 창이 없을 때. 게임이나 영상이 떠 있으면 한 시간 넘게 없을 때
- 그 전에 컴퓨터를 끄면: 다음에 켤 때 펫이 나오기 전에 바꿈 (upd_boot_install)
- 사흘째 못 바꿨으면 한 번 물어봄
- '다시 시작'·설정의 [지금 업데이트 확인]·[지금 켜기] 는 예전처럼 바로. 설정 upd_when = "now" 면 전부 예전처럼 바로
"""

import os
import subprocess
import sys
import threading
import time

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from minibuddies.controllers.gameside import tone
from minibuddies.runtime import ENTRY_SCRIPT, _crash_write
from minibuddies.updates import (
    upd_drops_code, upd_fetch, upd_path, upd_ready_clear, upd_ready_load, upd_ready_save, upd_swap, UPD_READY,
)

AWAY, AWAY_GAME, ASK_AFTER = 600, 3600, 3 * 86400      # 초: 자리 비움 · 게임/영상이 떠 있을 때 · 물어보기까지
BOOT_MAX = 400                                        # 켤 때 바꾸는 건 이만큼까지 (그림이 잔뜩이면 켜지는 게 늦어져서 자리 비웠을 때)
BOOT_ENV = "MB_UPD_BOOT"


def slim(d):
    """들고 있을 것만 (목록 전체는 2만 줄이 넘어서 쓸 때만 파일에서 읽음)"""
    r = d and d["remote"]
    return d and {"ver": str(r.get("version") or r.get("build") or ""), "build": r.get("build"), "n": len(d["need"]), "since": d["since"], "asked": bool(d.get("asked"))}


class UpdateWaitController:
    upd_ready = None                                  # {"ver", "build", "n", "since", "asked"}

    def upd_hold_on(self):
        return self.cfg.get("upd_when", "away") != "now"

    def upd_ready_start(self):
        """켤 때: 저번에 받아 둔 게 남아 있으면 이어서 기다림"""
        if os.path.exists(upd_path("update.json")):
            self.upd_ready = slim(upd_ready_load(check=False))

    def upd_ready_ver(self):
        return self.upd_ready["ver"] if self.upd_ready else ""

    def upd_hold(self, remote):
        """(뒤에서 도는 스레드) 새 버전을 받아만 둠 → 안내 글"""
        ver = remote.get("version", remote.get("build"))
        r = self.upd_ready
        if r and r["build"] == remote.get("build"):
            return "받아 둔 새 버전 있음 (v%s) — 자리 비우면 켬" % ver
        need = upd_fetch(remote)
        if not need and not upd_drops_code(remote):       # 이 컴퓨터엔 바꿀 파일이 없음 → 목록만 새로 (다시 켤 필요 없음)
            upd_swap(remote, [])
            return "최신 버전이에요 (v%s)" % ver
        self.upd_ready = slim(upd_ready_save(remote, need, since=r["since"] if r else None, asked=bool(r and r["asked"])))
        return "새 버전 받아 둠 (v%s, 파일 %d개) — 자리 비우면 켬" % (ver, len(need))

    def upd_blocker(self):
        """지금 꺼졌다 켜지면 안 되는 까닭 (없으면 빈 글자)"""
        if self.quiet_now == "meet":
            return "회의 중"
        if getattr(self, "focus_phase", None):
            return "집중 모드"
        if any(getattr(self, "_ask_busy", {}).values()) or getattr(self, "_brief_busy", False) or getattr(self, "market_busy", False) \
                or getattr(self, "usage_installing", False):
            return "하던 일"
        if getattr(self, "mail_out", None) or getattr(self, "_er_runs", None) or getattr(self, "jobs", None) or getattr(self, "night", None) or getattr(self, "attend_run", None) or getattr(self, "deco", None):      # 다시 켜면 잊어버리는 것들
            return "지켜보던 일"
        if getattr(self, "music_on", None):
            return "노래"
        for w in QApplication.topLevelWidgets():
            try:
                if w is getattr(self, "home_win", None):                                  # 꼬마 집은 세워 두고 쓰는 창 → 다시 켠 뒤 그 쪽으로 다시 엶
                    continue
                if w.isVisible() and w.windowType() in (Qt.Window, Qt.Dialog):      # 환경설정·에디터·알림함 같은 창 (펫·말풍선·위젯은 Tool)
                    return "열어 둔 창"
            except RuntimeError:
                pass
        if self.idle_seconds() < (AWAY_GAME if self.game_busy() and not self.game_lock else AWAY):
            return "쓰는 중"
        return ""

    def upd_ready_tick(self):
        """30초마다 (minute_tick): 바꿔도 되는 때면 바꾸고 다시 켜기, 사흘째면 한 번 물어보기"""
        r = self.upd_ready
        if not r or self.upd_busy:
            return
        if not self.upd_blocker():
            self.upd_install("자리 비움 %d분" % (self.idle_seconds() // 60))
        elif time.time() - r["since"] > ASK_AFTER and not r["asked"] and self.idle_seconds() < 60 and not self.game_busy() \
                and self.quiet_now != "meet" and not getattr(self, "focus_phase", None):
            self.upd_ask()

    def upd_ask(self):
        b = next((x for x in self.buddies if x.surface and x.isVisible() and not (x.bubble and x.bubble.sticky)), None)
        if b is None:
            return
        d = upd_ready_load(check=False)
        if d is None:
            self.upd_ready = None
            return
        self.upd_ready = slim(upd_ready_save(d["remote"], d["need"], since=self.upd_ready["since"], asked=True))
        self.force_say(b, tone(b.char, "새 버전 받아 둔 지 사흘째야! 지금 잠깐 껐다 켤까? 금방 와~",
                               "새 버전 받아 둔 지 사흘째예요! 지금 잠깐 껐다 켤까요? 금방 올게요~"), None, raw=True)
        self.say_buttons(b, [("지금 켜기", lambda: self.upd_install("물어보고")), ("나중에", lambda: None)])

    def upd_install(self, why=""):
        """받아 둔 새 버전으로 바꾸고 다시 켜기. 받아 둔 게 없으면 False"""
        if not self.upd_ready or self.upd_busy:
            return False
        self.upd_busy = self.upd_restarting = True
        ver = self.upd_ready_ver()

        def work():
            try:
                r = upd_ready_load()                                # 파일이 온전한지 다시 봄
                self.upd_ready = None
                if not r:
                    self.upd_restarting = False
                    self.ask_log("update: 받아 둔 파일이 온전하지 않아요 — 다음 확인 때 다시 받음")
                    return
                n = upd_swap(r["remote"], r["need"])
                self.upd_msg = "업데이트 완료! v%s (파일 %d개)" % (ver, n)
                self.ask_log("update: %s%s" % (self.upd_msg, f" · {why}" if why else ""))
                self.uiq.put(lambda: self.restart_self("업데이트"))
            except Exception as e:
                self.upd_restarting = False
                self.upd_msg = "업데이트 실패: %s" % e
                self.ask_log("update error: %s" % e)
            finally:
                self.upd_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def upd_boot_install(self):
        """켜자마자(펫이 나오기 전): 저번에 받아만 둔 새 버전으로 바꾸고 새 프로그램을 띄움. True 면 이 프로그램은 바로 끝낼 것"""
        if os.environ.pop(BOOT_ENV, None) or not os.path.exists(upd_path("update.json")) or not os.path.exists(upd_path(UPD_READY)):
            return False
        r = upd_ready_load(check=False)
        if not r or len(r["need"]) > BOOT_MAX:
            return False
        r = upd_ready_load()
        if not r:
            return False
        try:
            n = upd_swap(r["remote"], r["need"])
            self.ask_log("update: 업데이트 완료! v%s (파일 %d개) · 켤 때" % (r["remote"].get("version", ""), n))
        except Exception as e:                                       # 반쯤 바뀌었어도 디스크에 있는 것으로 새로 켜는 게 맞음 (나머지는 다음 확인 때 다시 받음)
            upd_ready_clear()
            _crash_write(f"[켤 때 업데이트] {e}\n")
        try:
            self.lock.close()
            script = os.path.abspath(sys.argv[0]) if sys.argv[0].endswith(".py") else ENTRY_SCRIPT
            subprocess.Popen([sys.executable, script] + sys.argv[1:], cwd=os.path.dirname(script), env=dict(os.environ, **{BOOT_ENV: "1"}),
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0), close_fds=True)
            return True
        except Exception as e:
            _crash_write(f"[켤 때 업데이트 뒤 다시 켜기] {e}\n")
            self.relisten()
            return False
