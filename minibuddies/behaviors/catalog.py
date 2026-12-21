"""Animation contracts independent of UI, filenames and author-chosen bone IDs."""

from dataclasses import dataclass
import re

from minibuddies.catalog import F


@dataclass(frozen=True)
class Behavior:
    title: str
    category: str
    ticks: int
    clock: str = "loop"
    stride: int = 0
    prop: str = ""


# The distance is the complete two-step cycle in the editor's 256 px cell.
# No PNG numbers are allocated for these actions.
GROUND = "이동·점프"
EDGE = "모서리·등장"
LIFE = "생활"
REACTION = "감정·반응"
FRIENDS = "같이 놀기"
PLAY = "특수 동작"

ACTIONS = {
    "idle": Behavior("기본 자세·숨쉬기", GROUND, 180),
    "walk": Behavior("걷기", GROUND, 60, "distance", 94),
    "run": Behavior("달리기", GROUND, 44, "distance", 164),
    "crawl": Behavior("기어가기", GROUND, 76, "distance", 57),
    "crouch": Behavior("점프 준비", GROUND, 6, "once"),
    "jump": Behavior("점프·공중 자세", GROUND, 46, "air"),
    "fall": Behavior("떨어지기", GROUND, 44),
    "land": Behavior("착지", GROUND, 22, "once"),
    "roll": Behavior("구르기", GROUND, 60, "distance", 300),
    "drag": Behavior("들어 올리기", GROUND, 68),
    "thrown": Behavior("던져지기", GROUND, 48),
    "hang": Behavior("매달리기", EDGE, 92),
    "climb": Behavior("올라가기", EDGE, 40, "once"),
    "sit_edge": Behavior("걸터앉기", EDGE, 100),
    "rope": Behavior("줄 타기", EDGE, 66),
    "rope_pause": Behavior("줄에서 멈추기", EDGE, 108),
    "wallclimb": Behavior("벽 오르기", EDGE, 64, "vertical", 68),
    "wallslide": Behavior("벽 미끄러지기", EDGE, 38),
    "peek": Behavior("살짝 보기", EDGE, 92),
    "umbrella": Behavior("우산 타기", EDGE, 98, prop="umbrella"),
    "balloon": Behavior("풍선 타기", EDGE, 116, prop="balloon"),
    "dig": Behavior("땅굴 파기", EDGE, 48, prop="spade"),
    "sleep": Behavior("잠자기", LIFE, 180),
    "nap": Behavior("낮잠", LIFE, 150),
    "yawn": Behavior("하품", LIFE, 90, "once"),
    "eat": Behavior("먹기", LIFE, 90, prop="snack"),
    "milk": Behavior("음료 마시기", LIFE, 106, prop="drink"),
    "read": Behavior("책 읽기", LIFE, 138, prop="book"),
    "wiggle": Behavior("뒹굴기", LIFE, 98),
    "dance": Behavior("춤추기", LIFE, 64),
    "sing": Behavior("노래하기", LIFE, 78, prop="mic"),
    "wave": Behavior("손 흔들기", REACTION, 49),
    "cheer": Behavior("환호", REACTION, 47),
    "happy": Behavior("기뻐하기", REACTION, 72),
    "cry": Behavior("울기", REACTION, 66),
    "pout": Behavior("삐치기", REACTION, 95),
    "surprise": Behavior("놀라기", REACTION, 52, "once"),
    "kiss": Behavior("뽀뽀", REACTION, 64, "once"),
    "pat": Behavior("쓰다듬기", REACTION, 72),
    "poke": Behavior("톡 찌르기", REACTION, 36, "once"),
    "trip": Behavior("넘어지기", REACTION, 45, "once"),
    "hit": Behavior("맞기", REACTION, 10, "once"),
    "knocked": Behavior("튕겨 나가기", REACTION, 41),
    "bump": Behavior("부딪히기", REACTION, 70, "once"),
    "dizzy": Behavior("어지러워하기", REACTION, 53),
    "faint": Behavior("기절", REACTION, 145),
    "angry": Behavior("화내기", REACTION, 38),
    "rub": Behavior("문지르기", REACTION, 51),
    "catch": Behavior("받기", REACTION, 46, "once"),
    "push": Behavior("밀기", FRIENDS, 70, "distance", 42),
    "pushed": Behavior("밀리기", FRIENDS, 70, "distance", 42),
    "train": Behavior("기차놀이", FRIENDS, 54, "distance", 78),
    "prop": Behavior("탑 받치기", FRIENDS, 80),
    "ontop": Behavior("어깨 위 만세", FRIENDS, 67),
    "hands": Behavior("손잡기", FRIENDS, 60),
    "photo": Behavior("단체사진", FRIENDS, 92),
    "chat": Behavior("수다", FRIENDS, 49),
    "lol": Behavior("웃음", FRIENDS, 36),
    "shoot_ready": Behavior("사격 준비", PLAY, 30, prop="toy"),
    "shoot_aim": Behavior("조준", PLAY, 26, "once", prop="toy"),
    "shoot_fire": Behavior("사격", PLAY, 12, prop="toy"),
    "shoot_reload": Behavior("장전", PLAY, 45, "once", prop="toy"),
    "shoot_cover": Behavior("엄폐", PLAY, 54, prop="toy"),
    "burst": Behavior("버스트", PLAY, 70, "once", prop="toy"),
    "shoot_end": Behavior("사격 마무리", PLAY, 70, "once"),
    "persona": Behavior("혼잣말·개성 동작", PLAY, 90),
}

FRAMES = {}
for _name, _numbers in F.items():
    _key = {"walk8": "walk", "run4": "run", "ball": "roll"}.get(_name, _name)
    if _key in ACTIONS:
        for _frame in _numbers if isinstance(_numbers, list) else [_numbers]:
            FRAMES.setdefault(_frame, _key)
FRAMES[0] = "idle"
FRAME_KEY = re.compile(r"frame:(0|[1-9][0-9]{0,3})")

# A character may be facing left in the desktop scene. 'Near' always means
# the layer closest to the viewer in the original right-facing artwork.
ROLES = {
    "root": "골반·중심", "body": "몸통", "head": "머리",
    "arm": "가까운 어깨", "elbow": "가까운 팔꿈치", "hand": "가까운 손목",
    "far_arm": "먼 어깨", "far_elbow": "먼 팔꿈치", "far_hand": "먼 손목",
    "leg": "가까운 고관절", "knee": "가까운 무릎", "foot": "가까운 발목",
    "far_leg": "먼 고관절", "far_knee": "먼 무릎", "far_foot": "먼 발목",
    "tail": "꼬리", "tip": "꼬리 끝", "hair": "머리카락", "bag": "가방·옷자락",
}
LIMBS = {"arm": ("elbow", "hand"), "far_arm": ("far_elbow", "far_hand"),
         "leg": ("knee", "foot"), "far_leg": ("far_knee", "far_foot")}
EXPRESSIONS = {"blink": "눈 감기", "smile": "활짝 웃기", "talk": "말하기", "gasp": "놀라기",
               "sad": "울기", "pout": "삐치기", "yawn": "하품", "kiss": "뽀뽀", "dizzy": "어지러움",
               "focus": "집중", "down": "내려다보기"}
PROPS = {"snack": "간식", "drink": "음료", "book": "책", "mic": "마이크", "umbrella": "우산",
         "balloon": "풍선", "spade": "삽", "toy": "사격 소품", "letter": "편지"}
HANDS = {"grip": "가까운 손 · 쥐기", "far_grip": "먼 손 · 쥐기",
         "palm": "가까운 손 · 짚기", "far_palm": "먼 손 · 짚기", "wave": "먼 손 · 펴기"}
CLOCKS = {"loop": "시간 반복", "once": "한 번 재생", "distance": "가로 이동 거리",
          "vertical": "세로 이동 거리", "air": "점프 속도"}


def definition(key):
    if key in ACTIONS:
        return ACTIONS[key]
    if FRAME_KEY.fullmatch(key):
        return Behavior(f"{key[6:]}번 그림", PLAY, 60)
    raise ValueError("지원하지 않는 기본 동작이에요.")


def state_key(state, frame, air_kind="", dragging=False):
    """Resolve the actual state first. Many states deliberately share an old sprite."""
    if dragging:
        return "drag"
    if state == "air":
        if air_kind == "knocked":
            return "hit" if frame == F["hit"] else "knocked"
        return {"hop": "jump", "thrown": "thrown"}.get(air_kind, "fall")
    if state in ("group", "tower", "seq"):
        return FRAMES.get(frame)
    if state == "gather":
        return "walk"
    return state if state in ACTIONS else None
