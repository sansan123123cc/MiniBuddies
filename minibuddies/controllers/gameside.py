"""게임할 때 옆에서 놀기 (기획안 6탄 ③): 전체화면 게임이 모니터 하나만 덮었으면 그 모니터만 비움.

- 다른 모니터에 사는 친구는 숨지 않고 그 자리에서 게임기를 꺼내 앉음. 돌아다니지 않고 말도 안 검(쓰다듬으면 반응은 함)
- 배경은 두 모니터 다 멈춤, 펫은 초당 30번만 그림 — 게임이 느려지지 않는 게 먼저
- 게임 모니터의 위젯·펫, 떠 있는 '터치' 버튼은 숨김
- 브리핑·업데이트 소식은 모아 뒀다가 끝나면 한 번에, 예약 알림과 물어본 대답은 바로
- 모니터가 하나거나 친구가 다 게임 모니터에 있으면, 또는 설정(cfg.game_scope)이 'all' 이면 예전처럼 전부 숨는 게임 모드
"""

import time

from PyQt5.QtWidgets import QApplication

from minibuddies.catalog import CASUAL_CHARS, TICK
from minibuddies.desktop import screen_for

SIDE_KEEP = ("brief", "update")          # 옆에서 놀 때도 모아 두는 것 (나머지는 다른 모니터에 바로)


def fmt_mins(m):
    m = int(m)
    return f"{m // 60}시간 {m % 60}분" if m >= 60 and m % 60 else f"{m // 60}시간" if m >= 60 else f"{m}분"


def tone(char, casual, polite):
    """캐릭터 말투에 맞게 (반말 쓰는 친구 / 나머지)"""
    return casual if char in CASUAL_CHARS else polite


class GameSideController:
    game_side = None                     # {"hwnd", "mons", "t0", "wins", "wall"}

    def game_busy(self):
        """게임 모드거나 옆에서 노는 중"""
        return bool(getattr(self, "game_on", False) or self.game_side)

    @staticmethod
    def pet_mon(b):
        try:
            return screen_for(b.char).name()
        except Exception:
            return ""

    def side_pets(self, mons):
        """게임이 안 덮은 모니터에 있는 친구들"""
        return [b for b in self.buddies if self.pet_mon(b) not in mons]

    def side_wanted(self, mons):
        return self.cfg.get("game_scope", "one") != "all" and bool(self.side_pets(mons))

    def game_side_on(self, hwnd, mons):
        if self.game_side:
            self.game_side_off(quiet=True)
        try:                                                                # 합동 장면·단체 놀이는 끝내고
            if getattr(self, "scene", None):
                self.scene_end()
            if getattr(self, "group", None):
                self.group_break()
        except Exception:
            pass
        wall = not getattr(self, "wall_paused", False)
        self.game_side = {"hwnd": hwnd, "mons": set(mons), "t0": time.time(), "wins": [], "wall": wall}
        self.game_missed = []
        if wall:
            self.wall_pause_all(True)
        self.game_side_sweep()
        self.game_clear(mons)
        t = getattr(self, "t", None)
        if t is not None:
            t.setInterval(TICK * max(2, getattr(self, "substeps", 1)))      # 초당 30번 (실제 흐른 시간만큼 움직여서 속도는 그대로)
        for b in self.side_pets(mons):
            if b.bubble and not b.bubble.sticky:                            # 하던 혼잣말도 접고
                b.bubble.close(); b.bubble = None
            if b.surface and b.drag is None and b.state not in self.BUSY:
                b.goal = None
                b.choose()                                                  # 바로 게임기 꺼내기 (rest._rest_play)
        self._side_ui()

    def game_side_sweep(self):
        """게임 모니터에 있는 펫·위젯 숨기기 — 그 사이 새로 나온 것도 (2초마다)"""
        hg = getattr(self, "hangul", None)
        if hg is not None:
            hg.mark("게임 모니터 쓸기")
        gs = self.game_side
        if not gs:
            return
        for b in list(self.buddies):
            if self.pet_mon(b) in gs["mons"] and b.isVisible():
                b.hide()
                if b.bubble:
                    b.bubble.hide()
        for w in list(getattr(self, "widget_wins", {}).values()):
            try:
                sc = QApplication.screenAt(w.frameGeometry().center())
                if w.isVisible() and sc is not None and sc.name() in gs["mons"]:
                    w.hide(); gs["wins"].append(w)
            except RuntimeError:
                pass
        self.game_usage_hide(gs["mons"])

    def side_screen(self):
        """옆에서 노는 중이면 게임이 안 덮은 화면 (되돌리기 알림을 띄울 곳). 아니면 None"""
        if not self.game_side:
            return None
        return next((s for s in QApplication.screens() if s.name() not in self.game_side["mons"]), None)

    def game_clear(self, mons=None):
        """떠 있는 작은 창 치우기: 물어보기 칸(쓰던 글은 남음)·팔레트·빠른 패널·이름표·메모리 표·되돌리기 알림. mons 가 있으면 그 모니터의 것만"""
        if getattr(self, "deco", None) is not None:                  # 위젯 꾸미던 중이면 저장하고 끝냄
            self.deco.finish()
        for name in ("ask_box", "palette", "quick_panel", "mem_card", "name_card"):
            w = getattr(self, name, None)
            try:
                if w is None or not w.isVisible():
                    continue
                sc = QApplication.screenAt(w.frameGeometry().center())
                if mons is None or (sc is not None and sc.name() in mons):
                    w.hide() if name in ("name_card", "quick_panel") else w.close()
            except RuntimeError:
                pass
        dk = getattr(self, "er_dock", None)                          # 맡긴 일 카드 (일은 계속함)
        if dk is not None and dk.isVisible():
            dk.hide()
        st = getattr(self, "toast_stack", None)
        if st is not None:
            for t in list(st.items) if mons is None else []:
                t.dismiss()
            if st.items:
                st.place()

    def game_usage_hide(self, mons=None):
        """따로 떠 있는 사용량 창도 숨김 (mons 가 있으면 그 모니터에 있을 때만)"""
        try:
            from minibuddies.wallpaper import desktop_win as dw
            h, mon = dw.usage_window()
            if h and (mons is None or mon in mons):
                dw.show_window(h, False); self.game_usage_win = h
        except Exception:
            pass

    def game_usage_show(self):
        h, self.game_usage_win = getattr(self, "game_usage_win", 0), 0
        if h:
            from minibuddies.wallpaper import desktop_win as dw
            dw.show_window(h, True)

    def game_side_off(self, quiet=False):
        gs, self.game_side = self.game_side, None
        if not gs:
            return 0
        self.game_usage_show()
        if gs["wall"]:
            self.wall_pause_all(False)
            self.wall_state = None                                          # 가려진 모니터 멈춤을 다시 계산하게
        for w in gs["wins"]:
            try:
                w.show()
            except RuntimeError:
                pass
        for b in list(self.buddies):
            if not b.isVisible() and self.pet_mon(b) in gs["mons"]:
                b.show()
                if b.bubble:
                    b.bubble.show()
        t = getattr(self, "t", None)
        if t is not None:
            t.setInterval(TICK * getattr(self, "substeps", 1))
        for b in list(self.buddies):
            if b.state == "seq" and b.surface and b.drag is None and not self.cfg.get("rest_mode"):
                b._rest_game = False
                b.choose()                                                  # 게임기 집어넣고 평소대로
        if not quiet:
            self._side_ui()
        return (time.time() - gs["t0"]) / 60

    def _side_ui(self):
        """떠 있는 터치 버튼·트레이 글자 맞추기"""
        if hasattr(self, "passbar_update"):
            self.passbar_update()
        self._game_tray(self.game_side_text() if self.game_side else None, toast=False)

    def game_side_text(self):
        name = self.game_name()
        return (f"{name} 하는 중 · " if name else "") + "옆에서 조용히 놀아요"
