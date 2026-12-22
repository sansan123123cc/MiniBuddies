"""Bridge the desktop state machine to optional live animation. Physics stays authoritative."""

from math import hypot
from weakref import ref

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QImage, QPainter

from minibuddies.behaviors.catalog import state_key
from minibuddies.behaviors.engine import load_program
from minibuddies.behaviors.player import Player
from minibuddies.behaviors.pose import Inputs, clamp
from minibuddies.behaviors.skeleton import ink
from minibuddies.catalog import F
from minibuddies.runtime import _crash_write


def _disable(record, error):
    record.pop("_live_program", None)
    record["live_rig"] = False
    _crash_write(f"[기본 동작] {record.get('label', '')} · {error} (기존 그림으로 재생)\n")


def player_for(pet):
    record = pet.app.chars.get(pet.char) or {}
    current = getattr(pet, "_rig_player", None)
    if current and current.record is record and record.get("live_rig"):
        return current
    if current:
        pet._rig_player = None
    if not record.get("live_rig") or record.get("stay"):
        return None
    cached = record.get("_live_program")
    program = cached() if cached else None
    if program is None:
        try:
            program = load_program(record)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, ArithmeticError, RuntimeError) as error:
            _disable(record, error)
            return None
        record["_live_program"] = ref(program)
    pet._rig_player = DesktopPlayer(program, record)
    return pet._rig_player


def handles(pet, key):
    player = player_for(pet)
    return bool(player and key in player.program.config)


def on_state(pet, state):
    """Called on explicit set(), including restarting a one-shot of the same kind."""
    if (pet.app.chars.get(pet.char) or {}).get("live_rig"):
        pet._rig_start = pet.anim
        pet._rig_input = None
        pet._rig_serial = getattr(pet, "_rig_serial", 0) + 1
        if state == "air":
            pet._rig_takeoff = max(1., abs(pet.vy))


def touch(pet, kind, point):
    if handles(pet, kind):
        focus = clamp((point.x() - pet.cx) * pet.face * 3 / pet.S, -1., 1.)
        pet._rig_input = kind, round(focus * 8) / 8


def _key(pet, frame, config):
    # Manually bound drawing numbers can cover custom sequences. Negative IDs
    # are private plugin files and must never be interpreted as built-in poses.
    if pet.drag is not None:
        return "drag"
    state = pet.state
    if state in ("seq", "group", "tower", "persona"):
        if frame < 0:
            return None
        numbered = f"frame:{frame}"
        if numbered in config:
            return numbered
        if state == "seq" and (getattr(pet, "plugin_action", None) is not None or frame not in range(68, 76)):
            return None
        if state == "group":
            group = getattr(pet.app, "group", None) or {}
            if group.get("hooks") is not None:
                return None
    event = getattr(pet, "_rig_input", None)
    if event and event[0] in config and state in ("happy", "surprise", "wave"):
        if event[0] == "pat" or pet.anim - pet._rig_start < config[event[0]]["ticks"]:
            return event[0]
    return state_key(state, frame, getattr(pet, "air_kind", ""))


class DesktopPlayer(Player):
    def __init__(self, program, record):
        super().__init__(program)
        self.record = record
        self.last = None
        self.position = None
        self.serial = None
        self.roll_start = None
        self.rotation = None

    def tick(self, pet, frame):
        from minibuddies.pets.rig_contacts import targets
        key = _key(pet, frame, self.program.config)
        serial = getattr(pet, "_rig_serial", 0)
        now = pet.anim
        group = getattr(pet.app, "group", None)
        if group and pet.state in ("group", "tower") and group.get("phase") == "go":
            now = group["t"] - group["t0"]
        stamp = now, serial, key, pet.S, pet.face
        if self.last == stamp:
            return self.current
        self.last = stamp
        cfg = self.program.config.get(key)
        x, y = pet.fx, pet.fy
        dx, dy = (0., 0.) if self.position is None else (x - self.position[0], y - self.position[1])
        self.position = x, y
        if not cfg:
            self.serial = serial
            return self.advance(None, now)
        restart = serial != self.serial and cfg["clock"] == "once"
        self.serial = serial
        moved = (dy if cfg["clock"] == "vertical" else dx) * 256 / pet.S
        if self.key != key:
            self.roll_start = self.rotation = None
            if self.key not in ("walk", "run", "train") or key not in ("walk", "run", "train"):
                moved = 0.
        phase = None
        if key in ("crouch", "climb") and cfg["clock"] == "once":
            # Preserve the exact release point of the physical action.
            span = 6 if key == "crouch" else 40
            phase = clamp((span - pet.t) / (span - 1))
        near, far = targets(pet, key)
        inp = Inputs(
            speed=round(clamp(abs(pet.vy) / 13) * 8) / 8 if key == "fall" else 1.,
            impact=getattr(pet, "_rig_impact", .65) if key == "land" else .65,
            focus=(getattr(pet, "_rig_input", None) or (None, 0.))[1] if key in ("pat", "poke") else 0.,
            travel=round(min(1., hypot(dx, dy) * 64 / pet.S)*32)/32 if "speed" in self.program.sources else None,
            velocity_x=clamp(dx * pet.face * 256 / pet.S, -24., 24.) if self.physics else 0.,
            velocity_y=clamp(dy * 256 / pet.S, -24., 24.) if self.physics else 0.,
            near=near, far=far)
        air = .5 + pet.vy / (2 * getattr(pet, "_rig_takeoff", 12.))
        result = self.advance(key, now, moved, inp, air_phase=air, phase=phase, restart=restart)
        if key == "roll" and cfg["clock"] == "distance":
            self.rotation = self._roll_angle(pet, cfg)
        return result

    def _roll_angle(self, pet, cfg):
        """Tuck before rolling and finish upright instead of cutting a turn in half."""
        if self.start is not None:
            return 0.
        speed = abs(pet.vx) * 256 / pet.S
        if not speed:
            return self.u * 360
        remaining = speed * max(0, pet.t - 1)
        if self.roll_start is None:
            self.roll_start = self.distance
            self.turns = max(1, round(remaining / cfg["stride"]))
        distance = self.distance - self.roll_start
        return self.turns * 360 * distance / max(.01, distance + remaining)


def visual(pet, frame):
    player = player_for(pet)
    if player is None:
        return None
    try:
        result = player.tick(pet, frame)
        if result is not None and result.bounds:
            return result
    except (ArithmeticError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as error:
        # A damaged optional animation must not escape a Qt paint callback.
        _disable(player.record, error)
        pet._rig_player = None
    return None


def rotated(image, angle, grounded, floor):
    # Rasterize in an oversized cell so the pose can roll around its own center.
    box = ink(image)
    scale = image.width() // 256
    canvas = QImage(384*scale, 384*scale, QImage.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.translate(192*scale, 192*scale)
    p.rotate(angle)
    p.drawImage(-box.center(), image)
    p.end()
    top = round(ink(canvas).bottom() - floor*scale) if grounded else 64*scale
    left = round(192*scale - box.center().x()) if grounded else 64*scale
    return canvas.copy(left, top, 256*scale, 256*scale)


def paint(painter, pet, frame, result):
    image = result.image
    if pet.angle and (frame == F["ball"] or (frame == F["knocked"] and pet.state == "air")):
        angle = pet.angle * pet.face
        if pet.state == "roll" and pet._rig_player.rotation is not None:
            angle = pet._rig_player.rotation
        if angle % 360:
            image = rotated(image, angle, pet.state == "roll", pet.fbottom(0) * 256)
    painter.save()
    painter.setRenderHint(QPainter.SmoothPixmapTransform, not result.pixel)
    painter.translate(pet.S / 2., 0.)
    painter.scale(pet.face * pet.S / 256, pet.S / 256)
    if image.width() == 256:
        painter.drawImage(QPointF(-128, 0), image)
    else:
        painter.drawImage(QRectF(-128, 0, 256, 256 + result.overhead), image)
    painter.restore()
