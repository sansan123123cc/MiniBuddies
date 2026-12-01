import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from minibuddies import app as application
from minibuddies.catalog import F, TICK

from test_plugin_interactions import sprite


class SmoothMotionTest(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix="minibuddies-motion-")))
        for frame in (0, 1, 2, 3, 8, 9):
            (root / "chars" / "reimu").mkdir(parents=True, exist_ok=True)
            sprite(root / "chars" / "reimu" / f"{frame}.png")
        (root / "roster.txt").write_text("reimu!", encoding="utf-8")
        (root / "settings.json").write_text(json.dumps({"active": ["reimu"], "mcp": False, "weather": False, "climb": False,
                                                       "cursor_avoid": False, "on_top": False}), encoding="utf-8")
        with patch.object(application, "BASE", str(root)), patch.object(application, "CHARS_DIR", str(root / "chars")), \
                patch.object(sys, "argv", [str(root / "buddies.py")]):
            self.app = application.App()
        self.addCleanup(self.app.lock.close)
        self.app.t.stop()
        self.app.add(entrance="drop", char="reimu")
        self.pet = self.app.buddies[-1]
        self.addCleanup(self.pet.close)
        self.pet.near_cursor = lambda: None
        self.pet.check_pat = lambda: None
        self.pet.fx = 200.0
        self.pet.stand_on(self.pet.surfaces()[-1])

    def test_walk_eases_in_and_frames_follow_distance(self):
        pet = self.pet
        pet.vx = 1.2
        pet.set("walk", 10000)
        start = pet.fx
        pet.step()
        self.assertLess(pet.fx - start, 0.5)             # 처음 한 걸음은 천천히
        for _ in range(60):
            pet.step()
        self.assertAlmostEqual(pet.mv, 1.2)              # 곧 원래 속도
        seen, last, moved = [], None, pet.fx
        for _ in range(200):
            pet.step()
            if pet.frame() != last:
                seen.append(pet.fx)
                last = pet.frame()
        gaps = [b - a for a, b in zip(seen[1:], seen[2:])]   # 첫 장은 걸음 중간부터라 빼고
        expected = pet.S ** 0.5 * 10 * 0.088
        self.assertTrue(all(abs(gap - expected) <= 1.3 for gap in gaps), gaps)   # 걸음 그림이 이동 거리에 맞춰 넘어감
        self.assertGreater(pet.fx, moved)

    def test_turning_around_does_not_slide_backwards(self):
        pet = self.pet
        self.enterContext(patch("minibuddies.pets.movement.random.random", return_value=0.5))   # 꽈당 넘어지기 빼고
        pet.vx = 3.6
        pet.set("run", 10000)
        for _ in range(40):
            pet.step()
        pet.vx = -3.6
        before = pet.fx
        pet.step()
        self.assertLessEqual(pet.fx, before)
        self.assertIn(pet.frame(), F["run"])

    def test_landing_squash_settles(self):
        pet = self.pet
        pet.choose = lambda: pet.set("idle", 10000)     # 착지 뒤 다른 놀이(또 점프 등)로 넘어가지 않게
        pet.hop(12)
        self.assertGreater(pet.sq, 0)
        for _ in range(200):
            pet.step()
            if pet.surface:
                break
        self.assertLess(pet.sq, -0.05)                    # 착지 순간 납작
        for _ in range(60):
            pet.step()
        self.assertEqual(pet.sq, 0.0)                     # 금방 제자리
        pet.grab()                                        # 찌부 상태 그리기도 문제없음

    def test_frame_tick_runs_by_elapsed_time(self):
        calls = []
        self.app.tick = lambda steps=None: calls.append(steps)
        with patch.object(application.time, "perf_counter", side_effect=[1.0, 1.0 + TICK * 3 / 1000, 1.0 + TICK * 3.4 / 1000]):
            self.app._clock = 1.0 - 0.0
            self.app._lag = 0.0
            self.app.frame_tick()                          # 0초 흐름 → 계산 없음
            self.app.frame_tick()                          # 세 칸 흐름 → 세 번
            self.app.frame_tick()
        self.assertEqual(calls, [3])


class ReadyHopAndBreathTest(SmoothMotionTest):
    def test_ready_hop_crouches_first_and_idle_breathes(self):
        pet = self.pet
        pet.choose = lambda: pet.set("idle", 10000)
        pet.hop(12, ready=True)
        self.assertEqual(pet.state, "crouch")
        self.assertEqual(pet.frame(), F["land"])
        self.assertLess(pet.sq, 0)
        for _ in range(8):
            pet.step()
        self.assertEqual(pet.state, "air")             # 웅크렸다가 뜀
        self.assertLess(pet.vy, 0)
        pet.hop(11)                                      # 클릭 반응(공중)은 바로
        self.assertEqual(pet.state, "air")
        for _ in range(300):
            pet.step()
        pet.set("idle", 10000)
        values = set()
        for _ in range(200):
            pet.step()
            values.add(pet.breath())
        self.assertGreater(max(values), 0.008)           # 숨쉬기
        self.assertLessEqual(max(values), 0.0121)
        pet.set("walk", 100)
        self.assertEqual(pet.breath(), 0.0)              # 걸을 땐 숨쉬기 없음
        pet.set("idle", 100)
        pet.grab()

    test_walk_eases_in_and_frames_follow_distance = None
    test_turning_around_does_not_slide_backwards = None
    test_landing_squash_settles = None
    test_frame_tick_runs_by_elapsed_time = None
