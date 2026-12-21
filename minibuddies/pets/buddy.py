"""Qt pet window and shared state."""

import random
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QWidget
from minibuddies.catalog import CRY_LINES, F, art_scale, char_scale
from minibuddies.pets.animation import PetAnimation
from minibuddies.pets.input import PetInput
from minibuddies.pets.movement import PetMovement
from minibuddies.pets.rig import on_state
from minibuddies.ui.widgets import Rope


class Buddy(PetMovement, PetAnimation, PetInput, QWidget):
    def __init__(self, app, size, x=None, entrance=None, char=None):
        super().__init__()
        self.app = app
        self.char = char or app.pick_char()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)    # 파일 던지기: 파일을 캐릭터 위에 놓으면 요약·정리·변환
        # 기본은 모두 같은 크기. 메뉴에서 '크기 제각각'을 켜면 살짝씩 달라짐
        self.scale = random.uniform(0.8, 1.15) if app.cfg.get("varied", False) else 1.0
        self.S = int(size * self.scale * char_scale(app.cfg, self.char) * art_scale(app, self.char))
        try:                                  # 크게 키운 LD(배율 1.7~2배)가 화면보다 커지지 않게 — 화면 높이에 맞춰 줄임
            g = self.scr()
            self.S = max(16, min(self.S, int(g.height() * 0.95), g.width() - 8))
        except Exception:
            pass
        self.setFixedSize(self.S, self.S)
        size = self.S
        self.rope = None
        self.pat = 0
        self.react_next = None       # 부딪힌 뒤 착지해서 할 리액션
        self.grudge = None           # 나를 맞힌 친구
        self.knock_t = 0
        self.goal = None             # 친구에게 다가가기/쫓기/도망
        self.bubble = None; self.bubble_t = 0
        self.pframes, self.pspeed, self.pvx = [0], 10, 0.0
        self.gx = None               # 단체 동작: 모일 위치
        self.gframe = [0]            # 단체 동작: 보여줄 프레임
        self.target_y = 0
        self.face = random.choice([-1, 1])
        self.angle = 0.0
        self.anim = 0
        self.vx = self.vy = 0.0
        self.mv = 0.0                # 실제 걷는 속도 (vx 를 향해 부드럽게 따라감)
        self.phase = 0.0             # 걸음 그림 넘김용 이동 거리
        self.sq = self.sqv = 0.0     # 착지 찌부·점프 늘어남 (용수철)
        self.surface = None          # (left, top, right) 지금 서 있는 곳
        self.edge = 0                # 매달리기/걸터앉기 중인 모서리 방향 (-1 왼쪽, 1 오른쪽)
        self.state, self.t = "air", 0
        self.air_kind = "fall"
        self.fall_from = 0.0
        self.cool = 0                # 마우스·친구 반응 쿨타임
        self.edge_cool = 0
        self.drag = None
        self.plugin_action = None
        self.after = None            # 상태 끝나고 할 일
        scr = self.scr()
        lo, hi = scr.left() + size, scr.right() - size   # 화면 폭의 절반보다 큰 아이도 등장할 자리가 있게 (예전엔 여기서 오류 → 안 나타남)
        cx = x if x is not None else (random.randint(lo, hi) if hi > lo else (scr.left() + scr.right()) // 2)
        self.fx = float(cx - size / 2)
        ent = entrance or random.choice(["drop", "drop", "peek", "umbrella", "umbrella", "rope"])
        if (app.chars.get(self.char) or {}).get("stay"):          # LD: 하늘·밧줄·빼꼼 없이 바닥에 바로 서서 등장
            ent = "stand"
        if app.quiet() and ent in ("drop", "umbrella", "rope"):   # 한 자리에 있기: 하늘에서 안 떨어지고 바닥에서 빼꼼
            ent = "peek"
        if ent == "stand":
            self.fx = float(max(scr.left(), min(scr.right() - size, self.fx)))
            self.stand_on(self.surfaces()[-1])
            self.set("idle", random.randint(120, 300))
        elif ent == "peek":
            self.fy = float(scr.bottom() - self.S * self.fbottom(F["peek"]))
            self.set("peek", random.randint(90, 160))
        elif ent == "umbrella":
            self.fy = float(scr.top() - size)
            self.set("umbrella")
        elif ent == "rope":
            self.fy = float(scr.top() - size)
            self.rope = Rope(tuple(app.chars[self.char]["rope"].get("rgb", (154, 106, 76))))
            self.set("rope", random.randint(0, 2))   # t = 중간에 멈칫할 횟수
        else:
            self.fy = float(scr.top() - size)
            self.fall_from = self.fy
            self.vx = random.uniform(-1, 1)
        self.move(int(self.fx), int(self.fy))
        self.show()

    @property
    def cx(self):
        return self.fx + self.S / 2

    def feet(self, f=0):
        return self.fy + self.S * self.fbottom(f)

    def set(self, st, t=0, after=None):
        if st not in ("idle", "walk") and self.stay_art():   # LD: 대기·걷기만 (점프·벽 타기·단체 동작 등은 대기로)
            if self.surface is None:
                self.ld_settle()
                return
            st, t, after = "idle", max(t, 120), None
        prev = self.state
        self.stop_plugin_action()
        self.align_sequence = False
        self.state, self.t, self.after = st, t, after
        on_state(self, st)
        if st not in ("walk", "run", "roll", "crawl"):
            self.mv = 0.0
        if st not in ("roll",):
            self.angle = 0
        if st == "cry" and prev != "cry" and self.char in CRY_LINES:   # 울 때 캐릭터별 대사
            self.say(random.choice(CRY_LINES[self.char]), 160)

    def squash(self, amount):
        """음수면 납작하게(착지), 양수면 길쭉하게(도약) — 용수철처럼 몇 번 출렁이다 제자리로"""
        if self.stay_art():                  # LD: 원화 그대로 (찌부·출렁임 없음)
            return
        self.sq, self.sqv = amount, 0.0

    def stand_on(self, surf):
        self.surface = surf
        self.fy = surf[1] - self.S * self.fbottom(0)

    def closeEvent(self, e):
        """펫이 화면에서 빠질 때(환경설정에서 빼기·퇴장 등) 말풍선도 같이 정리 — 안 하면 말풍선만 허공에 남음"""
        try:
            self._rig_player = None
            self.stop_plugin_action()
            if self.bubble:
                bb, self.bubble = self.bubble, None
                bb.close()
            self.drop_rope()
        except Exception:
            pass
        super().closeEvent(e)
