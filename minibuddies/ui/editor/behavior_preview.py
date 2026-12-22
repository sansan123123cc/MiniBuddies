"""Animated, seekable preview of the same samplers used on the desktop."""

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QPen
from PyQt5.QtWidgets import QWidget

from minibuddies.authoring.rig_gait import limb_tip
from minibuddies.behaviors.catalog import LIMBS, definition
from minibuddies.behaviors.formation import preview_pair
from minibuddies.behaviors.paint import Visual, draw_pose
from minibuddies.behaviors.player import Player
from minibuddies.behaviors.pose import Inputs, ease
from minibuddies.catalog import F
from minibuddies.plugins.packs import sprite_bounds


TRANSITIONS = {
    "pace": ("걷기 → 달리기 → 멈춤", (("idle", 30), ("walk", 60), ("run", 76), ("walk", 60), ("idle", 34))),
    "hop": ("점프와 착지", (("idle", 26), ("crouch", 6), ("jump", 46), ("land", 22), ("idle", 42))),
    "turn": ("걷다가 돌아보고 인사", (("walk", 72), ("idle", 32), ("wave", 68), ("walk", 70))),
    "rest": ("기지개와 잠들기", (("idle", 30), ("yawn", 90), ("nap", 80), ("sleep", 130))),
    "edge": ("매달리기 → 올라가기", (("hang", 92), ("climb", 40), ("idle", 70))),
}


def preview_frame(key, phase, frames):
    if key.startswith("frame:"):
        number = int(key[6:])
    else:
        name = {"idle": "walk", "crouch": "land", "roll": "ball", "drag": "fall", "thrown": "ball",
                "pat": "happy", "poke": "surprise", "rope_pause": "rope"}.get(key, key)
        values = F.get(name, 0)
        if key == "idle":
            number = 0
        elif isinstance(values, list):
            number = values[int(phase * len(values)) % len(values)]
        else:
            number = values
    data = frames.get(number) or frames.get(0)
    if data:
        image = QImage.fromData(data)
        return Visual(image, sprite_bounds(image))
    return None


class BehaviorStage(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(210, 220)
        self.current = None
        self.message = ""
        self.floor = 239
        self.distance = 0
        self.lift = 0
        self.clearance = 0
        self.flipped = self.bones = False
        self.second = None
        self.gap = 0
        self.support = None

    def display(self, visual, *, floor=239, distance=0, lift=0, message="", second=None, clearance=0,
                gap=0, support=None):
        self.current, self.second = visual, second
        self.message, self.floor, self.distance, self.lift = message, floor, distance, lift
        self.clearance, self.gap, self.support = clearance, gap, support
        self.update()

    def _actor(self, painter, visual, cx, y, size, face):
        painter.save()
        painter.translate(cx, y)
        painter.scale(size * face / 256, size / 256)
        painter.translate(-128., 0.)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, not visual.pixel)
        vector = visual.pose and size > 256
        if not vector:
            painter.drawImage(QRectF(0, -visual.overhead, 256, 256 + visual.overhead), visual.image)
        painter.translate(*visual.offset)
        if vector:
            draw_pose(painter, visual.pose)
        if self.bones and visual.pose:
            pose = visual.pose
            world = pose.world()
            painter.setPen(QPen(QColor("#55f1d5"), 1.))
            for name, m in world.items():
                at = m.map(QPointF())
                parent = pose.sk.bones[name].get("parent")
                if parent:
                    painter.drawLine(at, world[parent].map(QPointF()))
                painter.drawEllipse(at, 1.8, 1.8)
            # A sleeve or boot can be one bent PNG with no explicit wrist/ankle bone.
            # Draw the solved endpoint too, so the overlay reaches the actual grip.
            for role, control in pose.sk.controls.items():
                if LIMBS[role][1] in pose.sk.roles:
                    continue
                joint = world[control["joint"]]
                target = joint.map(QPointF(*limb_tip(pose.sk.bones, control)[:2]))
                painter.drawLine(joint.map(QPointF()), target)
                painter.drawEllipse(target, 1.8, 1.8)
            painter.setPen(QPen(QColor("#ffcd74"), 2.))
            for part in pose.parts.values():
                if part.get("contact") and part["contact"][0] != "swing":
                    _, x, yy, _ = part["contact"]
                    painter.drawLine(QPointF(x - 6, yy), QPointF(x + 6, yy))
        painter.restore()

    def guides(self, p, cx, y, size):
        """Show a surface at the character's actual attachment point."""
        if not self.support:
            return
        axis, level, start = self.support
        p.save()
        p.translate(cx, y)
        p.scale((-1 if self.flipped else 1) * size / 256, size / 256)
        p.translate(-128., 0.)
        p.setPen(QPen(QColor("#cbab88"), 2.5))
        if axis == "rope":
            p.drawLine(QPointF(start, -256), QPointF(start, level + 3))
        elif axis == "wall":
            p.drawLine(QPointF(start, -256), QPointF(start, 512))
            p.setPen(QPen(QColor("#968575"), 1))
            for i in range(-5, 16):
                mark = i * 25 + self.distance % 25
                p.drawLine(QPointF(start, mark), QPointF(start + 6, mark))
        elif axis == "seat":
            p.drawLine(QPointF(-256, level), QPointF(start, level))
        else:
            p.drawLine(QPointF(start, level), QPointF(512, level))
        p.restore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#30293e"))
        if self.message:
            p.setPen(QColor("#f7eef7"))
            p.drawText(self.rect().adjusted(18, 14, -18, -14), Qt.AlignCenter | Qt.TextWordWrap, self.message)
        elif self.current:
            scale = 1 + self.gap / 256 if self.second else 1
            size = min((self.width() - 8) / scale, (self.height() - 28) / (1 + self.clearance / 256))
            cx = self.width() / 2
            floor = (self.height() + size * (1 + self.clearance / 256)) / 2 - 10
            y = floor - size * (self.floor + self.lift) / 256
            if self.support:
                self.guides(p, cx, y, size)
            else:
                p.setPen(QPen(QColor("#827398"), 1))
                p.drawLine(QPointF(0, floor), QPointF(self.width(), floor))
                step = size / 8
                start = ((1 if self.flipped else -1) * self.distance * size / 256) % step
                while start <= self.width():
                    p.drawLine(QPointF(start, floor), QPointF(start, floor + 5))
                    start += step
            if self.second:
                self._actor(p, self.current, cx - self.gap * size / 512, y, size, 1)
                self._actor(p, self.second, cx + self.gap * size / 512, y, size, 1)
            else:
                self._actor(p, self.current, cx, y, size, -1 if self.flipped else 1)
        p.end()


class Simulation:
    def __init__(self, program, key, demo, frames):
        self.program = program
        self.key, self.demo, self.frames = key, demo, frames
        self.steps = TRANSITIONS[demo][1] if demo in TRANSITIONS else (
            (key, program.config.get(key, {}).get("ticks", definition(key).ticks)),)
        self.duration = sum(length for _, length in self.steps)
        self.player = Player(program)
        self.last = -1

    def _timing(self, key, length, tick):
        cfg = self.program.config.get(key, {})
        clock = cfg.get("clock", definition(key).clock)
        stride = cfg.get("stride", definition(key).stride) if clock in ("distance", "vertical") else 0
        cycles = 2 if self.demo == "pace" and key == "run" else 1
        if clock in ("once", "air"):
            progress = tick / max(1, length - 1)
            return progress, 0
        progress = tick * cycles / length
        return progress % 1, stride * progress

    def _restore(self, index):
        """Seeking into a transition must produce the same pose as continuous playback."""
        self.player = Player(self.program)
        since = 0
        for key, length in self.steps[:index]:
            self.player.advance(key, since, phase=0.)
            phase, _ = self._timing(key, length, length - 1)
            self.player.advance(key, since + length - 1, phase=phase)
            since += length
        if index:
            self.player.advance(self.steps[index][0], since, phase=0.)

    def _support(self, key, phase):
        model = self.program
        sk = model.skeleton_for(key)
        cfg = model.config.get(key)
        if not cfg:
            return None
        if key in ("rope", "rope_pause"):
            return ("rope", sk.pelvis.y() - 73 * sk.unit, sk.pelvis.x() + 42 * cfg["reach"] / 100 * sk.unit)
        if key in ("wallclimb", "wallslide"):
            return ("wall", 0, sk.pelvis.x() + 49 * sk.unit)
        if key == "sit_edge":
            return ("seat", sk.pelvis.y() + 25 * sk.unit, 128)
        if key in ("hang", "climb"):
            t = phase if key == "climb" else 0.
            h = sk.pelvis.y() - (89 - 80 * ease(t)) * sk.unit
            return ("ledge", h + (sk.floor - h) * ease((t - .65) / .35),
                    128 + 256 * (.12 - .57 * ease((t - .42) / .58)))

    def display(self, stage, tick, fallback, percent=None):
        i, distance = tick, 0.
        for index, (key, length) in enumerate(self.steps):
            if i < length:
                break
            i -= length
            distance += self._timing(key, length, length)[1]
        phase, travel = self._timing(key, length, i)
        if percent is not None:
            phase = percent / 100
            travel = phase * self._timing(key, length, length)[1]
        distance += travel
        lift = 4 * phase * (1 - phase) * 45 if key == "jump" else 0
        if self.last < 0 or self.last + 1 != tick:
            self._restore(index)
        self.last = tick
        partner, gap = None, 0
        if key not in self.program.config:
            self.player.advance(None, tick)
            v = preview_frame(key, phase, self.frames) or fallback
        elif self.demo == "pair":
            gap, left, right = preview_pair(self.program.skeleton_for(key))
            v = self.program.sample(key, phase, Inputs(far=left))
            partner = self.program.sample(key, phase, Inputs(near=right))
        elif percent is not None and "clip" not in self.program.config[key]:
            v = self.program.preview(key, phase)
        else:
            v = self.player.advance(key, tick, phase=phase)
        if key in ("roll", "thrown", "knocked") and v and v.bounds and key in self.program.config:
            from minibuddies.pets.rig import rotated
            image = rotated(v.image, phase * (360 if key != "knocked" else -360),
                            key == "roll", self.program.skeleton.floor)
            v = Visual(image, sprite_bounds(image.scaled(256, 256)))
        if v is None or not v.bounds:
            stage.display(None, message="이 시점에 보이는 그림이 없어요. 뼈와 파츠 위치를 확인하세요.")
        else:
            stage.display(v, floor=self.program.skeleton.floor, distance=distance, lift=lift, second=partner,
                          clearance=max(v.overhead, 45 if key == "jump" or self.demo == "hop" else 0),
                          gap=gap, support=self._support(key, phase))
        return definition(key).title
