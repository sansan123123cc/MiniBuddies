"""Installed application updates and built-in character selection."""

import os
import random
import threading
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QMessageBox
from minibuddies.ui.picker import CharPicker
from minibuddies.updates import (
    upd_all_chars,
    upd_apply,
    upd_check,
    upd_fetch_manifest,
    upd_installed,
    upd_load,
    upd_path,
    upd_save_cfg,
    upd_selected,
)


class DistributionController:
    # ── 자동 업데이트 ─────────────────────────────
    def update_tick(self):
        if not os.path.exists(upd_path("update.json")):   # 설치 프로그램으로 깐 펫만 (원본·개발용 폴더는 조용히)
            return
        if upd_load("update.json").get("auto", True):
            self.check_update(quiet=True)

    def open_char_picker(self):
        """메뉴 '캐릭터 고르기': 쓰는 캐릭터만 남기고 나머지는 지우기 / 새로 받기"""
        if not os.path.exists(upd_path("update.json")):
            QMessageBox.information(None, "캐릭터 고르기", "설치 프로그램으로 깐 펫에서만 쓸 수 있어요.")
            return
        man = upd_load("manifest.json")
        sel = upd_selected(man.get("files", {}))
        cur = upd_installed() if sel is None else sel
        dlg = CharPicker(man.get("files", {}), cur, content_root=self.content_root)
        if not dlg.exec_():
            return
        new = dlg.chosen()
        from minibuddies.ui.dialogs.settings.market import apply_picker_choice, install_pending
        madd, mrem = dlg.market_changes()
        if madd or mrem:                             # 창작마당 캐릭터: 뺀 건 바로 지우고, 고른 건 받기
            apply_picker_choice(self, madd, mrem)
        if new == cur and sel is not None:
            if madd:
                install_pending(self)
            return
        uc = upd_load("update.json"); uc["chars"] = sorted(new); uc["chars_known"] = upd_all_chars(man.get("files", {})); upd_save_cfg(uc)
        if self.upd_busy:
            return
        self.upd_busy = True
        who = self.buddies[0] if self.buddies else None
        if who:
            self.force_say(who, "고른 캐릭터로 바꾸는 중이야~ 잠깐만!", 6)

        def work():
            try:
                remote = upd_fetch_manifest()
                n = upd_apply(remote)
                self.upd_msg = "캐릭터 고르기 완료 (받은 파일 %d개)" % n
                self.ask_log("chars: " + self.upd_msg)
                self.uiq.put(lambda: QTimer.singleShot(1500, self.restart_self))
            except Exception as e:
                self.upd_msg = "캐릭터 받기 실패: %s" % e
                self.uiq.put(lambda: self.buddies and self.force_say(random.choice(self.buddies), self.upd_msg, 8))
            finally:
                self.upd_busy = False
        threading.Thread(target=work, daemon=True).start()

    def upd_retry_later(self, msg):
        """GitHub 요청 한도에 걸리면 풀리는 시각(+1분)에 알아서 이어 받기"""
        import re
        m = re.search(r"약 (\d+)분", msg or "")
        if not m or getattr(self, "upd_retry_on", False):
            return
        self.upd_retry_on = True
        ms = (int(m.group(1)) + 1) * 60 * 1000

        def go():
            self.upd_retry_on = False
            self.check_update(quiet=True)
        self.uiq.put(lambda: QTimer.singleShot(ms, go))

    def check_update(self, quiet=False, done_cb=None):
        """백그라운드에서 확인 → 새 버전이면 받아서 교체 → 펫 다시 켜기"""
        if self.upd_busy:
            return
        self.upd_busy = True

        def say(text, sticky=False):
            def f():
                if self.buddies:
                    self.force_say(random.choice(self.buddies), text, None if sticky else 6)
            self.uiq.put(f)

        box = {}                                       # 진행 창 (UI 스레드에서만 만들고 고침)

        def ui(fn):
            self.uiq.put(fn)

        def win():
            if "w" not in box:
                from minibuddies.ui.update_progress import UpdateProgress
                box["w"] = UpdateProgress()
                self.upd_win = box["w"]
            return box["w"]

        if not quiet:
            ui(lambda: win().set_stage("check"))

        def progress(done, total, unit=None):
            ui(lambda: win().set_progress(done, total, unit))

        def work():
            ok = False
            try:
                remote, msg = upd_check()
                if remote:
                    ver = remote.get("version", remote.get("build"))
                    say("새 버전이 나왔어! 받는 중이야~ (v%s)" % ver)
                    ui(lambda: (win().set_version(ver), win().set_stage("download", "받는 동안에도 펫은 놀아요 · 다 받으면 잠깐 껐다 켜져요")))
                    n = upd_apply(remote, progress=progress)
                    msg = "업데이트 완료! v%s (파일 %d개)" % (ver, n)
                    ui(lambda: win().set_stage("restart", "파일 %d개를 바꿨어요" % n))
                    ok = True
                elif not quiet:
                    ui(lambda m=msg: (win().set_stage("done", m), QTimer.singleShot(4000, win().close)))
                if not remote and "한도" in msg:
                    self.upd_retry_later(msg)
                self.upd_msg = msg
                self.ask_log("update: " + msg)
                if ok:
                    say(msg + " 잠깐 다시 켜질게~")
                    self.uiq.put(lambda: QTimer.singleShot(2500, self.restart_self))
                elif not quiet:
                    say(msg)
                elif "토큰" in msg and not getattr(self, "upd_warned", False):   # 토큰 문제는 한 번만 알려 줌
                    self.upd_warned = True
                    say(msg)
            except Exception as e:
                self.upd_msg = f"업데이트 실패: {e}"
                self.upd_retry_later(str(e))
                ui(lambda m=str(e): win().set_stage("fail", m + " — 다음에 하면 받던 데서 이어 받아요"))
                self.ask_log("update error: %s" % e)
                if not quiet:
                    say(self.upd_msg)
            finally:
                self.upd_busy = False
                if done_cb:
                    self.uiq.put(lambda: done_cb(self.upd_msg))
        threading.Thread(target=work, daemon=True).start()
