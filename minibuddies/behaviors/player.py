"""Per-pet playback state. This is also used by the editor simulation."""

from dataclasses import replace

from minibuddies.authoring.rig_physics import Physics
from minibuddies.behaviors.pose import Inputs, clamp


class Player:
    def __init__(self, program):
        self.program = program
        springs = program.controls.get("physics")
        self.physics = Physics(springs) if springs else None
        self.key = None
        self.current = None
        self.start = None
        self.stamp = None
        self.distance = self.age = 0
        self.u = 0.

    def advance(self, key, now, moved=0., inputs=Inputs(), *, air_phase=0., restart=False, phase=None):
        if key not in self.program.config:
            self.key = self.current = self.start = self.stamp = None
            if self.physics:
                self.physics.reset()
            return None
        cfg = self.program.config[key]
        if key != self.key or restart:
            self.start = self.current.pose if self.current else None
            self.start = getattr(self.start, "natural", self.start)
            self.entered = now
            old = self.program.config.get(self.key)
            self.duration = cfg["blend"]
            if self.start and self.start.support not in ("upright", "air") and self.duration:
                if "blend" not in self.program.profile["actions"][key]:
                    self.duration = max(self.duration, old["blend"], 12)
            gait = ("walk", "run", "train")
            same_stride = (self.key in gait and key in gait and old["clock"] == cfg["clock"] == "distance")
            self.distance = self.u * cfg["stride"] if same_stride else 0.
            self.key = key
            self.stamp = None
        if self.stamp != now:
            self.distance += abs(moved)
            self.stamp = now
        self.age = max(0, now - self.entered)
        clock = cfg["clock"]
        if phase is not None:
            self.u = phase
        elif clock in ("distance", "vertical"):
            self.u = self.distance / cfg["stride"] % 1
        elif clock == "once":
            self.u = clamp(self.age / max(1, cfg["ticks"] - 1))
        elif clock == "air":
            self.u = clamp(air_phase)
        else:
            self.u = self.age / cfg["ticks"] % 1
        duration = self.duration
        if self.age >= duration:
            self.start = None
        mix = (self.age + 1) / (duration + 1) if self.start is not None else 1.
        if (self.physics or self.program.clocked) and inputs.tick < 0:
            inputs = replace(inputs, tick=now)
        self.current = self.program.sample(key, self.u, inputs, self.start, mix, physics=self.physics)
        return self.current
