"""Position and facing timelines shared by runtime playback and the editor."""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass


DISTANCE_LIMIT = 300
HEIGHT_LIMIT = 150
EASINGS = ("linear", "ease-in", "ease-out", "ease-in-out")
TURN_DIRECTIONS = ("left", "right", "flip", "target")
INTERACTION_GAP = 1.6
FOLLOW_SPEED_LIMIT = 10


def eased_progress(progress, easing):
    if easing == "ease-in":
        return progress ** 2
    if easing == "ease-out":
        return 1 - (1 - progress) ** 2
    if easing == "ease-in-out":
        return progress ** 2 * (3 - 2 * progress)
    return progress


@dataclass(frozen=True)
class Travel:
    distance: int
    height: int
    easing: str


@dataclass(frozen=True)
class Turn:
    direction: str
    target: str | None = None


@dataclass(frozen=True)
class Follow:
    target: str
    distance: int
    speed: int


@dataclass(frozen=True)
class MotionActor:
    x: float
    face: int
    size: float
    limits: tuple | None = None


@dataclass(frozen=True)
class MotionPose:
    x: float
    lift: float
    face: int


@dataclass(frozen=True)
class MotionSegment:
    at: int
    start: float
    end: float
    ticks: int
    lift: float
    easing: str
    face: int
    follow: Follow | None


class MotionTrack:
    def __init__(self, clock, actor, sequence):
        self.clock = clock
        self.actor = actor
        self.sequence = sequence
        self.reset()

    def reset(self):
        self.segment = None
        self.x = self.actor.x

    def add(self, beat, target_x):
        current = self.sample(beat.at)
        face = current.face
        if beat.turn:
            direction = beat.turn.direction
            if direction == "target":
                if target_x != current.x:
                    face = 1 if target_x > current.x else -1
            else:
                face = {"left": -1, "right": 1, "flip": -face}[direction]
        move = beat.move
        scale = self.actor.size / 100
        end = current.x
        if move and move.distance:
            end = self.clamp(end + face * move.distance * scale)
        self.x = current.x
        self.segment = MotionSegment(beat.at, current.x, end, beat.ticks, move.height * scale if move else 0,
                                     move.easing if move else "linear", face, beat.follow)

    def clamp(self, x):
        if self.actor.limits is None:
            return x
        left, right = self.actor.limits
        return min(max(x, left), right)

    def follower(self, tick):
        segment = self.segment
        return segment.follow if segment and tick <= segment.at + segment.ticks else None

    def follow(self, target, follow, steps=1):
        scale = self.actor.size / 100
        delta = target - self.x
        distance = min(max(abs(delta) - follow.distance * scale, 0), follow.speed * scale * steps)
        return self.clamp(self.x + (distance if delta > 0 else -distance))

    def sample(self, tick):
        segment = self.segment
        if segment is None:
            return MotionPose(self.actor.x, 0, self.actor.face)
        if segment.follow:
            return MotionPose(self.x, 0, segment.face)
        progress = min((tick - segment.at) / segment.ticks, 1)
        eased = eased_progress(progress, segment.easing)
        lift = 4 * segment.lift * progress * (1 - progress)
        if segment.ticks == 1 and tick == segment.at:
            lift = segment.lift
        return MotionPose(segment.start + (segment.end - segment.start) * eased, lift, segment.face)

    def pose(self, tick):
        self.clock.seek(tick)
        return self.sample(tick)

    def extents(self):
        return self.clock.extents(self)

    def displaces(self):
        return any(beat.move or beat.follow for beat in self.sequence)


class MotionClock:
    def __init__(self, actors, sequences):
        self.tracks = {key: MotionTrack(self, actor, sequences.get(key, ())) for key, actor in actors.items()}
        self.events = defaultdict(list)
        boundaries = set()
        self.has_follow = False
        for key, sequence in sequences.items():
            for beat in sequence:
                if beat.move or beat.turn or beat.follow:
                    self.events[beat.at].append((key, beat))
                    boundaries.update((beat.at, beat.at + beat.ticks))
                self.has_follow = self.has_follow or beat.follow is not None
        self.boundaries = sorted(boundaries)
        self.tick = -1

    def seek(self, tick):
        if tick < self.tick:
            for track in self.tracks.values():
                track.reset()
            self.tick = -1
        stationary = {}
        while self.tick < tick:
            start = self.tick + 1
            index = bisect_right(self.boundaries, self.tick)
            boundary = self.boundaries[index] if index < len(self.boundaries) else tick + 1
            end = min(tick, boundary - 1)
            if end > start and self.skip(start, end):
                self.tick = end
            else:
                # A loop of followers with fixed surroundings can repeat its positions.
                if end > start and not any(self.travel_rate(track, start) for track in self.tracks.values()):
                    state = (boundary, *(track.sample(self.tick).x for track in self.tracks.values()))
                    previous = stationary.get(state)
                    if previous is not None:
                        period = self.tick - previous
                        self.tick += (end - self.tick) // period * period
                        stationary.clear()
                        continue
                    if len(stationary) < 24:
                        stationary[state] = self.tick
                self.step(start)

    def step(self, tick):
        positions = {key: track.sample(tick).x for key, track in self.tracks.items()}
        for track in self.tracks.values():
            follow = track.follower(tick)
            if follow:
                track.x = track.follow(positions[follow.target], follow)
        if tick in self.events:
            positions = {key: track.sample(tick).x for key, track in self.tracks.items()}
            for key, beat in self.events[tick]:
                target = positions[beat.turn.target] if beat.turn and beat.turn.target else None
                self.tracks[key].add(beat, target)
        self.tick = tick

    @staticmethod
    def travel_rate(track, start):
        segment = track.segment
        return (2 * abs(segment.end - segment.start) / segment.ticks
                if segment and start <= segment.at + segment.ticks else 0)

    def skip(self, start, end):
        """Advance a quiet or monotonic span without storing a position for each tick."""
        followers = {key: follow for key, track in self.tracks.items() if (follow := track.follower(start))}
        if not followers:
            return True
        profiles = {}

        def profile(key):
            if key in profiles:
                return profiles[key]
            profiles[key] = None  # Visiting this actor again means the graph contains a cycle.
            track = self.tracks[key]
            if key not in followers:
                profiles[key] = (lambda tick: track.sample(tick).x, self.travel_rate(track, start))
                return profiles[key]
            follow = followers[key]
            target = profile(follow.target)
            if target is None:
                return None
            position, rate = target
            delay = int(follow.target in followers)
            scale = track.actor.size / 100
            speed = follow.speed * scale
            distance = follow.distance * scale
            x = track.x
            first_target = position(start - delay)
            if rate and (rate > speed or abs(first_target - x) > distance + speed):
                return None
            first = track.follow(first_target, follow)

            def destination(tick):
                if tick < start:
                    return x
                if not rate:
                    return track.follow(first_target, follow, tick - start + 1)
                # Once inside the band, a monotonic target only pushes from one side.
                target_x = position(tick - delay)
                return track.clamp(min(max(first, target_x - distance), target_x + distance))

            maximum_rate = max(rate, abs(first - x)) if rate else min(speed, abs(destination(end) - x))
            profiles[key] = (destination, maximum_rate)
            return profiles[key]

        destinations = {}
        for key in followers:
            resolved = profile(key)
            if resolved is None:
                return False
            destinations[key] = resolved[0](end)
        for key, x in destinations.items():
            self.tracks[key].x = x
        return True

    def extents(self, track):
        lift = max((beat.move.height * track.actor.size / 100 for beat in track.sequence if beat.move), default=0)
        if self.has_follow:
            # Following stays within the cast's horizontal span plus authored travel.
            left = min(actor.actor.x for actor in self.tracks.values())
            right = max(actor.actor.x for actor in self.tracks.values())
            travel = sum(abs(beat.move.distance) * actor.actor.size / 100 for actor in self.tracks.values()
                         for beat in actor.sequence if beat.move)
            return left - travel, right + travel, lift
        positions = [track.actor.x]
        for tick in self.boundaries:
            positions.append(track.pose(tick).x)
        return min(positions), max(positions), lift


def compile_motion(actors, sequences):
    return MotionClock(actors, sequences).tracks


def grounded_actor(pet):
    screen = pet.scr()
    left, _, right = pet.surface
    low = max(left + 1, screen.left() + pet.S / 2)
    high = min(right - 1, screen.right() + 1 - pet.S / 2)
    limits = (low, high) if low <= high else (pet.cx, pet.cx)
    return MotionActor(pet.cx, pet.face, pet.S, limits)


def apply_motion(pet, track, tick):
    pose = track.pose(tick)
    pet.fx = pose.x - pet.S / 2
    pet.face = pose.face
    ground_y = pet.surface[1] - pet.S * pet.fbottom(pet.frame())
    lift = min(pose.lift, max(0, ground_y - pet.scr().top())) if pose.lift else 0
    pet.fy = ground_y - lift
