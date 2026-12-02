"""Play movement, speech, and effects over one pet's frame sequence."""

from collections import defaultdict
from minibuddies.effects import PluginEffectOverlay
from minibuddies.plugins.motion import apply_motion, compile_motion, grounded_actor
from minibuddies.plugins.scenes import speech_at


def close_action_bubble(pet, bubble):
    if bubble is not None and pet.bubble is bubble:
        bubble.close()
        pet.bubble = None


class SpeechPlayback:
    def __init__(self, pet, cues):
        self.pet = pet
        self.cues = cues
        self.current = self.bubble = None

    def advance(self, tick):
        cue = speech_at(self.cues, tick)
        if cue == self.current:
            return
        self.close()
        self.current = cue
        if cue and cue.text:
            previous = self.pet.bubble
            # The timeline closes its own bubble, including when group and pet ticks run in the same cycle.
            self.pet.say(cue.text, cue.at + cue.ticks - tick + 1)
            if self.pet.bubble is not previous:
                self.bubble = self.pet.bubble

    def close(self):
        close_action_bubble(self.pet, self.bubble)
        self.bubble = None


class ActionPlayback:
    def __init__(self, pet, pack_id, timeline):
        self.pet = pet
        self.pack_id = pack_id
        self.effects = defaultdict(list)
        for at, effect in timeline.effects:
            self.effects[at].append(effect)
        self.speech = SpeechPlayback(pet, timeline.speech)
        self.motion = (compile_motion({pet.char: grounded_actor(pet)}, {pet.char: timeline.beats})[pet.char]
                       if any(beat.move or beat.turn for beat in timeline.beats) else None)
        self.tracks_position = self.motion is not None and self.motion.displaces()
        self.tick = 0
        self.overlay = None
    def advance(self, tick):
        pet = self.pet
        self.tick = tick
        if self.motion is not None:
            apply_motion(pet, self.motion, tick)
        self.speech.advance(tick)
        for effect in self.effects.pop(tick, ()):
            if self.overlay is None:
                self.overlay = PluginEffectOverlay([pet], pet.app.on_top, track_positions=self.tracks_position)
            self.overlay.show_effect(pet, None, effect, tick)
        if self.overlay is not None:
            self.overlay.advance(tick)
            if not self.overlay.bursts:
                self.overlay.close()
                self.overlay = None

    def close(self):
        if self.motion and self.motion.pose(self.tick).lift and self.pet.surface is not None and self.pet.drag is None:
            self.pet.stand_on(self.pet.surface)
        if self.overlay is not None:
            self.overlay.close()
        self.speech.close()
