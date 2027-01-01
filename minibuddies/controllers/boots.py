"""펫이 언제 왜 꺼졌다 켜졌는지 기록 — '왜 꺼졌어?' 에 짐작 말고 기록으로 대답하려고 (기획안 6탄 ④).

cfg["boots"] = [{"at": 켜진 시각, "off": 그 전에 꺼진 시각, "why": 까닭}] 최근 30개
cfg["alive"] = {"t": 마지막으로 살아 있던 시각(1분마다), "why": 꺼질 때 적는 까닭 — 비어 있으면 제대로 못 끄고 꺼진 것}
"""

import datetime
import os
import re
import time

from minibuddies.controllers.assistant.briefdata import josa
from minibuddies.runtime import BASE, CRASH_LOG

OFF, CRASH, SUDDEN = "끔", "튕김", "갑자기"        # 직접 끔·컴퓨터 끔 / 프로그램 오류 / 전원·강제 종료(기록 없이 사라짐)


def seed_from_log(text, now=None, days=14):
    """이 기록이 생기기 전 것: ask.log 의 '업데이트 완료! v27.01.01.1733' 줄에서 날짜와 시각을 알아냄"""
    now = now or datetime.datetime.now(); out = []
    for m in re.finditer(r"^(\d\d):(\d\d):(\d\d) update: 업데이트 완료! v(\d\d)\.(\d\d)\.(\d\d)\.(\d\d)(\d\d)", text, re.M):
        try:
            g = [int(x) for x in m.groups()]
            t = datetime.datetime(2000 + g[3], g[4], g[5], g[0], g[1], g[2])
            if (g[0], g[1]) < (g[6], g[7]):                      # 올린 시각보다 이르면 다음 날 받은 것
                t += datetime.timedelta(days=1)
        except ValueError:
            continue
        if now - datetime.timedelta(days=days) <= t <= now:
            out.append({"at": t.timestamp(), "off": t.timestamp(), "why": "업데이트"})
    return out


def crashed_last(path=CRASH_LOG):
    """지난번 켜져 있는 동안 프로그램이 튕긴 흔적이 있는지 (crash.log 의 마지막 두 '켜짐' 줄 사이)"""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            parts = re.split(r"^\[\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\] 켜짐$", f.read()[-200000:], flags=re.M)
    except OSError:
        return False
    last = parts[-2] if len(parts) >= 2 else ""
    return bool(re.search(r"Fatal Python error|Windows fatal exception: (?!code 0x8001)|Segmentation fault", last))


class BootsController:
    _boot_why = ""

    def boots_start(self):
        """켤 때 한 번 (설정을 읽은 뒤)"""
        lst = self.cfg.get("boots")
        if not isinstance(lst, list):
            lst = []
            try:
                with open(os.path.join(BASE, "ask.log"), encoding="utf-8", errors="replace") as f:
                    lst = seed_from_log(f.read())
            except OSError:
                pass
        al = self.cfg.get("alive") or {}
        if al.get("t"):
            lst.append({"at": time.time(), "off": al["t"], "why": al.get("why") or (CRASH if crashed_last() else SUDDEN)})
        self.cfg["boots"] = lst[-30:]
        self.cfg["alive"] = {"t": time.time(), "why": ""}
        self.qapp.aboutToQuit.connect(self.boots_quit)

    def boots_alive(self):
        self.cfg["alive"] = {"t": time.time(), "why": ""}

    def boot_why(self, why=""):
        """다시 켜기 직전: 새 프로그램이 설정을 읽기 전에 까닭을 적어 둠 (새 것이 먼저 켜지고 이 프로그램이 나중에 꺼짐)"""
        self._boot_why = why or "직접"
        self.cfg["alive"] = {"t": time.time(), "why": self._boot_why}
        self.save_cfg()

    def boot_undo(self):
        """다시 켜기에 실패해서 이 프로그램이 계속 돎"""
        self._boot_why = ""
        self.boots_alive()

    def boots_quit(self):
        if self._boot_why:                                       # 새 프로그램이 이미 설정을 쓰고 있음 → 덮어쓰지 않게
            return
        self.cfg["alive"] = {"t": time.time(), "why": OFF}
        self.save_cfg()

    def boots_text(self, now=None, days=3):
        """'왜 꺼졌어?' 대답: (글, 튕긴 적 있는지)"""
        now = now or time.time()
        lst = [b for b in self.cfg.get("boots") or [] if now - b.get("at", 0) <= days * 86400]
        if not lst:
            return "지난 사흘 동안 꺼졌다 켜진 적이 없어요!", False
        n = {}
        for b in lst:
            n[b.get("why", "")] = n.get(b.get("why", ""), 0) + 1
        upd, off, crash, sud = n.pop("업데이트", 0), n.pop(OFF, 0), n.pop(CRASH, 0), n.pop(SUDDEN, 0)
        mine = sum(n.values())                                   # 다시 시작·설정 되돌리기·캐릭터 고르기
        parts = [s for k, s in ((upd, f"업데이트 {upd}번"), (mine, f"직접 다시 켠 것 {mine}번"), (off, f"컴퓨터나 펫을 끈 것 {off}번"),
                                (sud, f"갑자기 사라진 것 {sud}번(전원·강제 종료)"), (crash, f"튕긴 것 {crash}번")) if k]
        text = f"지난 사흘 동안 {len(lst)}번 다시 켜졌어요 — " + ", ".join(parts) + "."
        last = lst[-1]; t = datetime.datetime.fromtimestamp(last["at"])
        why = {"업데이트": "업데이트", OFF: "꺼 둔 것", CRASH: "튕긴 것", SUDDEN: "갑자기 사라진 것"}.get(last.get("why"), "직접 다시 켠 것")
        text += f" 마지막은 {t.month}월 {t.day}일 {t:%H:%M}, {josa(why, '이에요', '예요')}."
        if not crash:
            text += " 튕긴 건 0번!"
        elif crash:
            text += " 환경설정 › 업데이트 › 문제 해결에서 볼 수 있어요."
        return text, bool(crash)
