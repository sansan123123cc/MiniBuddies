"""캐릭터 팩 대사(character/lines.json, skins/<id>/lines.json).

검사하고, 펫이 실제로 말하도록 앱의 대사 표에 등록/해제한다. 칸마다 여러 줄을 넣으면 그중 하나가 무작위로 나온다.
"""

import json

from minibuddies.catalog import (
    ALARM_DEFAULT, ALARM_LINES, ASK_HELLO, BIRTHDAY_SELF, CASUAL_CHARS, CHAR_BIO, CHAR_BIRTHDAY, CHAR_CALL,
    CRY_LINES, OUTFIT_LINES, THINK_LINES, TOUCH_LINES, WELCOME_LINES,
)
from minibuddies.catalog.streamers import FLEE_DEFAULT, FLEE_LINES

LINE_LIMIT = 120          # 한 줄 글자 수
LIST_LIMIT = 30           # 칸마다 줄 수
ENTRANCE_LINES = {}       # 등장할 때 대사 {캐릭터 또는 캐릭터@스킨: [...]}

# 대사 칸: 키 → (묶음, 이름, 설명)
LINE_FIELDS = {
    "entrance": ("기본", "등장할 때", "화면에 처음 나타나거나 다시 돌아올 때 한마디"),
    "idle": ("기본", "평소 혼잣말", "가만히 있다가 가끔 멈춰 서서 하는 말 (아래 프레임 번호로 말하는 모습을 고를 수 있어요)"),
    "pat": ("반응", "쓰다듬어 줄 때", "머리를 쓰다듬을 때"),
    "poke": ("반응", "톡 찔렀을 때", "한 번 클릭했을 때"),
    "annoy": ("반응", "너무 찔러서 삐질 때", "10초 안에 여러 번 찌르면 '흥!' 하고 삐질 때"),
    "up": ("반응", "호감도가 올랐을 때", "위에서부터 차례로 친구·친한 친구·단짝·최애가 됐을 때 (4줄)"),
    "cry": ("반응", "울 때", "높은 곳에서 떨어지거나 던져졌을 때"),
    "flee": ("반응", "커서를 피해 도망칠 때", "'커서 피해 다니기'를 켜 두었을 때"),
    "welcome": ("반응", "돌아왔을 때 마중", "자리를 비웠다가 돌아오면 달려와서 하는 말"),
    "outfit": ("반응", "옷 갈아입었을 때", "의상·스킨을 바꿨을 때"),
    "ask": ("물어보기", "물어보기 첫마디", "더블클릭해서 물어보기 창을 열었을 때"),
    "think": ("물어보기", "생각하는 동안", "물어본 걸 AI가 답하는 동안 띄우는 말풍선"),
    "alarm_morning": ("알림", "아침 인사", "아침 알림 시각"),
    "alarm_lunch": ("알림", "점심시간", "점심 알림 시각"),
    "alarm_snack": ("알림", "간식 시간", "간식 알림 시각"),
    "alarm_off": ("알림", "퇴근 시간", "퇴근 알림 시각"),
    "alarm_night": ("알림", "잘 시간", "잘 시간 알림"),
    "weather_rain": ("날씨", "비 올 때", "날씨 반응을 켜 두었을 때"),
    "weather_snow": ("날씨", "눈 올 때", "날씨 반응을 켜 두었을 때"),
    "weather_hot": ("날씨", "더울 때", "날씨 반응을 켜 두었을 때"),
    "weather_cold": ("날씨", "추울 때", "날씨 반응을 켜 두었을 때"),
    "birthday_self": ("기념일", "내 생일", "위 '생일'에 적은 날짜에 하는 말"),
    "pepero_give": ("기념일", "빼빼로데이 — 친구에게 줄 때", "{n} 은 친구 이름으로 바뀌어요"),
    "pepero_thanks": ("기념일", "빼빼로데이 — 받았을 때", "친구에게 빼빼로를 받았을 때"),
    "pepero_game": ("기념일", "빼빼로데이 — 빼빼로 게임", "빼빼로 게임을 시작할 때"),
    "pepero_user": ("기념일", "빼빼로데이 — 나에게 줄 때", "{call} 은 나를 부르는 호칭으로 바뀌어요"),
}
ALARMS = ("morning", "lunch", "snack", "off", "night")
WEATHERS = ("rain", "snow", "hot", "cold")
PEPEROS = ("give", "thanks", "game", "user")
_saved = {}               # 등록 전에 원래 있던 값 (해제할 때 되돌림)
_MISSING = object()


def default_lines(field, casual=False):
    """앱이 기본으로 쓰는 대사 (에디터의 '기본 대사 불러오기'용)"""
    style = "_casual" if casual else "_polite"
    touch = TOUCH_LINES[style]
    if field in ("pat", "poke"):
        return list(dict.fromkeys(line for level in touch[field] for line in level))
    if field in ("annoy", "up"):
        return list(touch[field])
    if field == "welcome":
        d = WELCOME_LINES[style]
        return list(dict.fromkeys(d["short"] + d["long"]))
    if field == "flee":
        return list(FLEE_DEFAULT)
    if field.startswith("alarm_"):
        return list(ALARM_DEFAULT[field[6:]])
    if field.startswith("weather_"):
        from minibuddies.features.weather import WEATHER_GENERIC
        return list(WEATHER_GENERIC[field[8:]])
    if field.startswith("pepero_"):
        from minibuddies.features.pepero import PEPERO_GENERIC
        return list(PEPERO_GENERIC[field[7:]])
    return {
        "birthday_self": list(BIRTHDAY_SELF["_"]),
        "ask": ["응? 뭐든 물어봐!"] if casual else ["네, 뭐든 물어보세요!"],
        "think": ["음… 생각 중…"],
        "outfit": ["짜잔~"],
        "entrance": ["짜잔~ 나 왔어!", "안녕~ 오늘도 잘 부탁해!"] if casual else ["안녕하세요~ 저 왔어요!", "오늘도 잘 부탁드려요!"],
        "idle": ["오늘 날씨 좋다~", "뭐 재밌는 거 없나?"] if casual else ["오늘 날씨 좋네요~", "뭐 재밌는 거 없을까요?"],
        "cry": ["흐잉… 아파…"] if casual else ["흐잉… 아파요…"],
    }.get(field, [])


def validate_lines(data):
    """lines.json 내용 검사 → 깨끗한 dict (빈 칸은 뺌, 아무것도 없으면 빈 dict)"""
    if data in (None, {}):
        return {}
    if not isinstance(data, dict) or data.get("version", 1) != 1:
        raise ValueError("대사 파일 형식을 확인해 주세요.")
    clean = {}
    for key, (_, name, _) in LINE_FIELDS.items():
        items = data.get(key, [])
        if not isinstance(items, list) or len(items) > LIST_LIMIT:
            raise ValueError(f"대사 ‘{name}’은(는) {LIST_LIMIT}줄까지 넣을 수 있어요.")
        lines = []
        for line in items:
            if not isinstance(line, str) or len(line) > LINE_LIMIT:
                raise ValueError(f"대사 ‘{name}’의 한 줄은 {LINE_LIMIT}자 이하여야 해요.")
            if line.strip():
                lines.append(line.strip())
        if lines:
            clean[key] = lines
    speech = data.get("speech", "polite")
    if speech not in ("polite", "casual"):
        raise ValueError("말투는 존댓말(polite) 또는 반말(casual)이어야 해요.")
    if speech == "casual":
        clean["speech"] = speech
    for key, limit, name in (("call", 20, "부르는 호칭"), ("bio", 1000, "캐릭터 소개"), ("birthday", 5, "생일")):
        value = data.get(key, "")
        if not isinstance(value, str) or len(value) > limit:
            raise ValueError(f"{name}은(는) {limit}자 이하여야 해요.")
        if value.strip():
            clean[key] = value.strip()
    if "birthday" in clean:
        month, _, day = clean["birthday"].partition("-")
        if not (month.isdigit() and day.isdigit() and len(month) == 2 and len(day) == 2
                and 1 <= int(month) <= 12 and 1 <= int(day) <= 31):
            raise ValueError("생일은 MM-DD 형식(예: 03-14)으로 적어 주세요.")
    frames = data.get("idle_frames", [])
    if not isinstance(frames, list) or len(frames) > 8 or any(type(f) is not int or not 0 <= f <= 9999 for f in frames):
        raise ValueError("혼잣말할 때 쓸 프레임 번호는 0~9999 사이로 8개까지예요.")
    if frames:
        clean["idle_frames"] = frames
    return {"version": 1, **clean} if clean else {}


def read_lines(path):
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return {}
    if len(raw) > 64 * 1024:
        raise ValueError("대사 파일이 너무 커요.")
    return validate_lines(json.loads(raw.decode("utf-8")))


def _put(owner, table, name, value):
    _saved.setdefault(owner, []).append((table, name, table.get(name, _MISSING)))
    table[name] = value


def register_lines(key, lines, frames=()):
    """key = '캐릭터' 또는 '캐릭터@스킨'. 펫 기록에 넣을 개성 동작(혼잣말) 목록을 돌려줌"""
    from minibuddies.features.pepero import PEPERO_GENERIC, PEPERO_LINES, PEPERO_LINES_OUTFIT
    from minibuddies.features.weather import WEATHER_LINES

    unregister_lines(key)
    if not lines:
        return []
    base, skin = key.split("@")[0], "@" in key
    casual = lines.get("speech") == "casual"
    if not skin:                             # 말투(존댓말·반말)·호칭·생일 등은 캐릭터 단위
        _saved.setdefault(key, []).append((CASUAL_CHARS, base, base in CASUAL_CHARS))
        (CASUAL_CHARS.add if casual else CASUAL_CHARS.discard)(base)
        if "call" in lines:
            _put(key, CHAR_CALL, key, lines["call"])
        if "birthday" in lines:
            _put(key, CHAR_BIRTHDAY, key, lines["birthday"])
        if "birthday_self" in lines:
            _put(key, BIRTHDAY_SELF, key, list(lines["birthday_self"]))
        if "flee" in lines:
            _put(key, FLEE_LINES, key, list(lines["flee"]))
        if "cry" in lines:
            _put(key, CRY_LINES, key, list(lines["cry"]))
        if any(f"alarm_{kind}" in lines for kind in ALARMS):
            _put(key, ALARM_LINES, key, {kind: list(lines.get(f"alarm_{kind}") or ALARM_DEFAULT[kind]) for kind in ALARMS})
    if "bio" in lines:
        _put(key, CHAR_BIO, key, lines["bio"])
    for field, table in (("think", THINK_LINES), ("ask", ASK_HELLO), ("outfit", OUTFIT_LINES), ("entrance", ENTRANCE_LINES)):
        if field in lines:
            _put(key, table, key, list(lines[field]))
    if "welcome" in lines:
        _put(key, WELCOME_LINES, key, {"short": list(lines["welcome"]), "long": list(lines["welcome"])})
    if any(f"weather_{kind}" in lines for kind in WEATHERS):
        _put(key, WEATHER_LINES, key, {kind: list(lines[f"weather_{kind}"]) for kind in WEATHERS if f"weather_{kind}" in lines})
    if any(f"pepero_{kind}" in lines for kind in PEPEROS):
        table = PEPERO_LINES_OUTFIT if skin else PEPERO_LINES
        _put(key, table, key, {kind: list(lines.get(f"pepero_{kind}") or PEPERO_GENERIC[kind]) for kind in PEPEROS})
    if any(field in lines for field in ("pat", "poke", "annoy", "up")):
        generic = TOUCH_LINES["_casual" if casual else "_polite"]
        up = list(lines.get("up", []))[:4]
        _put(key, TOUCH_LINES, key, {
            "pat": [lines["pat"]] * 5 if "pat" in lines else generic["pat"],
            "poke": [lines["poke"]] * 5 if "poke" in lines else generic["poke"],
            "annoy": lines.get("annoy") or generic["annoy"],
            "up": up + generic["up"][len(up):],
        })
    if "idle" not in lines:
        return []
    shown = [f for f in lines.get("idle_frames", []) if f in frames] or [0]
    return [(shown, 14, (110, 200), 6, 0.0, list(lines["idle"]))]


def unregister_lines(key):
    """등록했던 대사를 빼고 원래 값으로 되돌림"""
    for table, name, old in reversed(_saved.pop(key, [])):
        if table is CASUAL_CHARS:
            (CASUAL_CHARS.add if old else CASUAL_CHARS.discard)(name)
        elif old is _MISSING:
            table.pop(name, None)
        else:
            table[name] = old
