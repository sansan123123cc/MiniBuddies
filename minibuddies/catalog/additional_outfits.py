"""Built-in additional outfits character data."""

from minibuddies.catalog.base import (
    ALT_TF,
    CASUAL_CHARS,
    ASK_HELLO,
    CHAR_BIO,
    CRY_LINES,
    CHAR_CALL,
    DEFAULT_CALL,
    FRANCHISE,
    SQUADS,
    SQUAD_NAME,
    TOUCH_LINES,
    OUTFIT_LINES,
    OUTFIT_NAME,
    PERSONA,
    SHOOT_LINES,
    THINK_LINES,
)


# ── 독케익 MK-1·2·3 의상 (맨 폴더 chars/dokcake = MK-4 기본) ──
OUTFIT_NAME.update({"mk1": "MK-1 (22.10~)", "mk2": "MK-2 (23.04~)", "mk3": "MK-3 (23.10~)"})
for _o, _d in (("mk1", "MK-1 모습: 구릿빛 피부, 붉은 눈, 강아지 귀와 머리 위 세 번째 눈, 흰 털 칼라 검은 재킷에 빨간 비대칭 치마와 금방울 꼬리."),
               ("mk2", "MK-2 모습: 구릿빛 피부, 붉은 눈, 큰 강아지 귀와 세 번째 눈, 빨간 방울 초커에 헐렁한 흰 오프숄더 티."),
               ("mk3", "MK-3 모습: 구릿빛 피부, 붉은 눈, 가운데 흰 브릿지, 강아지 귀와 세 번째 눈, 개목걸이 초커에 흰 티와 검은 후드 집업.")):
    _k = "dokcake@" + _o
    PERSONA[_k] = PERSONA["dokcake"]
    CHAR_BIO[_k] = ("개인 버츄얼 스트리머 독케익(치지직)의 예전 " + _d + " 삼목구 RP 시절이라 강아지 귀를 쫑긋거림. "
                    "선생님 같은 부드러운 말투('~다죠'), 시청자를 '개떡이'라 부르고 별명은 독쌤.")
    THINK_LINES[_k] = THINK_LINES["dokcake"]
    ASK_HELLO[_k] = ASK_HELLO["dokcake"]
OUTFIT_LINES.update({
    "dokcake@mk1": ["MK-1 독쌤이다죠~ 방울 소리 들려요?", "첫 모습 꺼내 입었다죠, 추억이죠?"],
    "dokcake@mk2": ["MK-2 독쌤 등장~ 귀 쫑긋!", "흰 티 편하다죠~"],
    "dokcake@mk3": ["MK-3 독쌤이다죠~ 후드 힙하죠?", "개목걸이는 패션이에요, 진짜로"],
})


# ── 니케 도로시 : 세렌디피티 (여름 수영복 이격) ──
OUTFIT_NAME.update({"serendipity": "세렌디피티"})
PERSONA["dorothy@serendipity"] = [
    ([52], 14, (150, 280), 4, 0.6, ["바닷바람이 기분 좋네요.", "양산 그늘, 같이 쓰실래요?"]),
    ([53], 14, (100, 180), 3, 0, ["저기… 귀하가 보이네요. 후후.", "오페라 글라스로는 다 보인답니다."]),
    ([54], 16, (150, 260), 3, 0, ["둥실둥실… 나쁘지 않네요.", "튜브는 체면 때문에 안 타려고 했는데…"]),
    ([55], 12, (90, 160), 3, 0, ["진주예요, 귀하. 예쁘죠?", "이건 제가 찾은 보물이에요."]),
    ([56], 10, (80, 140), 3, 0, ["차가워요! 후후.", "물장구 정도는 봐 드리죠."]),
    ([57], 18, (150, 260), 2, 0, ["햇볕이 따뜻하네요…", "방해하지 마세요. 일광욕 중이니까."]),
    ([58], 12, (80, 140), 3, 0, ["어때요, 이 옷?", "빙글~ 후후."]),
    ([59], 16, (150, 260), 3, 0, ["레모네이드, 한 모금 드릴까요?", "여름은 역시 이 맛이죠."]),
]
SHOOT_LINES["dorothy@serendipity"] = ("물총 준비 완료예요.", "…조준.", "흠뻑 젖으세요!", "후후, 시원하죠?")
CHAR_BIO["dorothy@serendipity"] = ("도로시 : 세렌디피티. 여름 휴가 중인 도로시. 분홍 긴 머리에 흰 리본 번, 보라 눈, 흰 프릴 수영복 위에 비치는 흰 레이스 커버업, "
                                   "레이스 양산과 금색 오페라 글라스. 우아한 존댓말(~군요/~죠)과 '귀하' 호칭은 그대로지만 휴가라 한결 들뜨고 장난스러움. "
                                   "체면을 차리면서도 바다·물총·빙수를 은근히 즐김.")
THINK_LINES["dorothy@serendipity"] = ["음… 파도 소리를 들으며 생각해 볼게요.", "잠시만요, 레모네이드 한 모금만."]
ASK_HELLO["dorothy@serendipity"] = ["휴가 중에도 질문인가요, 귀하?", "후후, 바닷가에서 답해 드리죠."]
OUTFIT_LINES["dorothy@serendipity"] = ["…이 수영복, 어떤가요?", "휴가 기분, 조금은 내도 되겠죠."]
ALT_TF["dorothy@serendipity"] = ("후후… 잠깐 갈아입고 올게요.", "세렌디피티, 여름 휴가 시작이에요.", "…휴가 끝. 아쉽네요.")

# ── 도로시 : 노스텔지어 스킨 (분홍 드레스·흰 천사 날개 / 가끔 소름 끼치게 깜빡이며 검은 모습으로) ──
OUTFIT_NAME.update({"nosskin": "노스텔지어 스킨"})
PERSONA["dorothy@nosskin"] = [
    ([52], 16, (150, 260), 3, 0, ["티타임 준비가 끝났어요, 귀하.", "오늘의 홍차는 향이 좋네요."]),
    ([53], 16, (150, 260), 3, 0, ["…이 새장, 그리운 냄새가 나요.", "작은 새는 어디로 갔을까요."]),
    ([54], 14, (100, 180), 3, 0, ["후후, 달콤하네요.", "귀하도 한 입 드실래요?"]),
    ([55], 8, (100, 180), 3, 0.6, ["오늘은 기분이 좋아요.", "낙원의 오후 같네요."]),
    ([56], 18, (150, 280), 2, 0, ["…옛날 생각이 나네요.", "그리운 날들이었죠."]),
    ([57], 14, (100, 180), 3, 0, ["장미 향이 좋아요.", "이 꽃, 귀하를 닮았네요."]),
    ([58], 10, (100, 180), 3, 0, ["어때요, 이 드레스?", "후후, 오늘은 특별히."]),
    ([59], 12, (80, 140), 2, 0, ["귀하께만 보여 드리는 거예요.", "…비밀이에요."]),
]
CHAR_BIO["dorothy@nosskin"] = ("도로시 : 노스텔지어(스킨). 분홍 웨이브 장발에 흰 장미·리본 머리장식, 보라 눈, 분홍 홀터넥 드레스와 "
                               "흰 시스루 프릴 자락, 등에 작은 흰 천사 날개. 새장과 찻잔이 놓인 작은 티테이블에서 옛 낙원을 그리워함. "
                               "우아한 존댓말(~군요/~죠)로 상대를 '귀하'라 부르며 다정하지만, 가끔 섬뜩하게 검게 물든 모습이 스쳐 지나감.")
THINK_LINES["dorothy@nosskin"] = ["잠시만요, 차 한 모금만.", "음… 그리운 기억을 더듬어 볼게요."]
ASK_HELLO["dorothy@nosskin"] = ["티타임에 오셨군요, 귀하.", "후후, 무엇이 궁금하신가요?"]
OUTFIT_LINES["dorothy@nosskin"] = ["…이 드레스, 그리운 느낌이 들죠?", "오늘은 티파티 차림이에요."]



# ── AESTHER 신의상 (chars/<이름>@shin) ──
OUTFIT_NAME.setdefault("shin", "신의상")
OUTFIT_NAME.setdefault("anniv2", "2주년 신의상")
_SHIN_LOOK = {
    "arisa": "지금은 신의상: 하늘색 리본 하이 포니테일(보라 브릿지), 검은 니트 크롭 스웨터에 흰 셔츠·보라 넥타이, 보라 체크 플리츠 스커트와 체인 벨트.",
    "karin": "지금은 신의상: 빨간 땋은 양갈래(로우 브레이드), 검은 리본 머리띠, 검정·흰 야구점퍼, 검은 숏팬츠, 빨강·검정 줄무늬 레그워머, 흰 운동화.",
    "eris": "지금은 신의상: 민트→분홍 그라데이션 단발, 토끼 배지 달린 검은 캡모자, 하트 검은 상의에 분홍·흰 오프숄더 점퍼, 체크 스커트, 한쪽은 검은 니삭스·한쪽은 망사, 분홍 운동화.",
    "ellie": "지금은 신의상: 분홍 낮은 양갈래(빨간 리본), 분홍 고양이 귀·꼬리, 흰 크롭 세일러 상의에 빨간 스카프, 남색 플리츠 미니스커트, 어깨에 걸친 남색 오버사이즈 후드 점퍼, 허벅지 프릴 가터, 갈색 로퍼.",
}
for _b, _look in _SHIN_LOOK.items():
    _k = _b + "@shin"
    for _d in (PERSONA, THINK_LINES, ASK_HELLO):
        if _b in _d and _k not in _d:
            _d[_k] = _d[_b]
    CHAR_BIO[_k] = (CHAR_BIO.get(_b, "") + " " + _look).strip()
OUTFIT_LINES.update({
    "arisa@shin": ["신의상 아리사 등장! 어때, 어울려?", "포니테일 휙~ 오늘은 이 옷이다!"],
    "karin@shin": ["신의상 카린이야! 야구점퍼 멋있지?", "오늘은 땋은 머리로 왔어~ 칭찬해 줘!"],
    "eris@shin": ["에리스 신의상! 모자 속 토끼 봤어?", "오늘 코디 완전 귀엽지? 헤헤."],
    "ellie@shin": ["신의상 엘리 등장이다냥~", "세일러복에 고양이 귀! 어때, 잘 어울려?"],
})

# ── AESTHER 2주년 신의상 (chars/<이름>@anniv2) ──
_ANNIV2_LOOK = {
    "arisa": "지금은 2주년 신의상: 뿔 달린 보라색 드래곤 후드를 쓴 오버사이즈 드래곤 후드 집업(주황 주머니, 작은 날개와 꼬리), 흰 양말에 보라 슬리퍼.",
    "karin": "지금은 2주년 신의상: 풀어 내린 긴 빨간 웨이브 머리, 연분홍 슬립 원피스 잠옷(프릴·리본), 흰 양말에 분홍 털 슬리퍼.",
    "eris": "지금은 2주년 신의상: 민트색 올림머리 번(끝은 분홍), 하늘색 크롭 볼레로 가디건, 흰 크롭 캐미솔, 연보라·분홍 티어드 미니스커트, 흰 레그워머, 갈색 로퍼.",
    "ellie": "지금은 2주년 신의상: 풀어 내린 아주 긴 분홍 생머리에 분홍 고양이 귀·꼬리, 빨간 안감 검은 오버사이즈 봄버 점퍼, 흰 캐미솔과 하트 벨트, 체인 달린 검은 플리츠 스커트, 찢어진 검은 니삭스와 망사 양말, 검은 레이스업 부츠.",
}
for _b, _look in _ANNIV2_LOOK.items():
    _k = _b + "@anniv2"
    for _d in (PERSONA, THINK_LINES, ASK_HELLO):
        if _b in _d and _k not in _d:
            _d[_k] = _d[_b]
    CHAR_BIO[_k] = (CHAR_BIO.get(_b, "") + " " + _look).strip()
OUTFIT_LINES.update({
    "arisa@anniv2": ["2주년 드래곤 아리사 등장! 크앙~", "후드 뿔 귀엽지? 꼬리도 있다구!"],
    "karin@anniv2": ["2주년 잠옷 카린이야~ 같이 뒹굴래?", "잠옷 바람으로 나와 버렸다! 헤헤."],
    "eris@anniv2": ["2주년 에리스! 머리 올려 봤어~", "볼레로에 리본 레이스, 완전 공주님이지?"],
    "ellie@anniv2": ["2주년 엘리 등장이다냥! 점퍼 멋있지?", "오늘은 시크한 고양이 모드야~"],
})

# ── 내 앱 같이 쓰기: 트레이 메뉴·파일 던지기로 켬. 안 깔려 있으면 펫이 받아서 설치 ──
MY_APPS = {
    "player": {"name": "코덱무관플레이어", "repo": "sansan123123cc/codec-free-player", "asset": "CodecFreePlayer-setup",
               "exe": ["CodecFreePlayer.exe"], "dirs": ["CodecFreePlayer"], "match": ("코덱무관", "codecfree"),
               "silent": ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
               "hi": ["영화 보자~ 팝콘 준비!", "코덱무관플레이어 켰어!", "같이 보는 거지? 헤헤"]},
    "nametag": {"name": "이름표", "repo": "sansan123123cc/nametag-releases", "asset": "nametag-setup",
                "exe": ["이름표.exe", "nametag.exe"], "dirs": ["이름표", "nametag"], "match": ("이름표", "nametag"),
                "silent": ["/S"],
                "hi": ["이름표 켰어! 이름 붙이러 가자~", "사진 정리 시간이야!", "파일 이름 예쁘게 바꿔 주자~"]},
}
VIDEO_EXT = {".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".ts", ".m2ts", ".mts", ".mpg", ".mpeg",
             ".3gp", ".ogv", ".rmvb", ".rm", ".vob", ".mp3", ".flac", ".wav", ".m4a", ".aac", ".ogg", ".opus"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".avif", ".heic"}

# ── 니케: 모더니아 스킨 '퍼스트 어펙션' (chars/marian@firstaffection) — 지휘관 셔츠 + 지휘관 인형 ──
OUTFIT_NAME.update({"firstaffection": "퍼스트 어펙션"})
PERSONA["marian@firstaffection"] = [
    ([52], 16, (150, 260), 4, 0, ["지히간 인형… 꼭 안고 있으면 따뜻해요.", "이거 지휘관이에요. 제 거예요!"]),
    ([53], 12, (80, 140), 3, 0, ["으응… 지휘관 냄새 나는 셔츠라서 잠이 와요…", "조금만 더 잘래요…"]),
    ([54], 12, (70, 120), 3, 0, ["소매가 길어서 펄럭펄럭~", "손이 안 나와요! 후후~"]),
    ([55], 14, (100, 180), 3, 0, ["킁킁… 지휘관 냄새가 나요!", "이 옷… 돌려드려야 해요? 조금만 더…"]),
    ([56], 16, (150, 260), 4, 0, ["지휘관 인형이랑 같이 쉬는 중이에요.", "여기 있으면… 안 무서워요."]),
    ([57], 12, (80, 140), 3, 0, ["인형 지휘관, 오늘 잘했어요? …잘했대요!", "지히간, 디스카운트! …아, 아닌가?"]),
    ([58], 10, (70, 120), 2, 0, ["빙글빙글~ 예뻐요?", "지휘관 셔츠, 잘 어울려요?"]),
    ([59], 12, (80, 140), 2, 0, ["보, 보지 마세요…!", "이건… 지휘관이 빌려준 거예요. 진짜예요."]),
]
SHOOT_LINES["marian@firstaffection"] = ("디스카운트!", "리… 로… 드!", "지휘관 인형은 제가 지켜요!", "…뜨거워. 후후~")
CHAR_BIO["marian@firstaffection"] = ("모더니아의 스킨 '퍼스트 어펙션'. 은회색 긴 머리에 검은 머리띠·노란 리본, 붉은 눈. 지휘관의 커다란 흰 셔츠 한 벌만 걸치고 "
                                     "지휘관 인형을 꼭 안고 다님. 아이 같은 서툰 존댓말, 천진난만하고 지휘관을 너무 좋아함. 지휘관 냄새를 좋아하고, "
                                     "단어를 가끔 헷갈림('인카운터'를 '디스카운트'라고, '지휘관'을 '지히간'이라고). 싸울 땐 모더니아의 커다란 개틀링을 듦.")
THINK_LINES["marian@firstaffection"] = ["음… 인형 지휘관한테 물어볼게요.", "생각 중이에요… 으음…"]
ASK_HELLO["marian@firstaffection"] = ["지히간! 뭐든 물어보세요!", "인형 지휘관이랑 같이 대답해 줄게요."]
OUTFIT_LINES["marian@firstaffection"] = ["지휘관 셔츠, 빌렸어요! 헤헤.", "이거 입으면 지휘관이 안아 주는 것 같아요.", "지히간 인형도 같이 왔어요!"]

# ── 마리안 웨딩(라스트 어펙션) 게임 로비 대사 추가 ──
OUTFIT_LINES["marian@lastaffection"] = OUTFIT_LINES.get("marian@lastaffection", []) + ["이제 우리, 행복할 일만 남았네요.", "이리 와서 제 옆에 서요. 같이 걸어요."]
SHOOT_LINES["marian@lastaffection"] = ("드레스 차림이라도 지켜 드릴게요.", "기도하는 동안… 잠깐만 기다려 주세요.", "이 행복, 아무도 못 빼앗아요!", "다친 데 없죠, 지휘관?")

# ── LD 모음(테스트): 원화 비율 그대로 만든 큰 캐릭터 (SD 꼬마와 별개 캐릭터, chars/<이름>_ld) ──
SQUADS["ldtest"] = ["marian_ld", "dorothy_ld", "dorothy_gem"]
SQUAD_NAME["ldtest"] = "LD 모음(테스트)"
FRANCHISE.insert(0, ("LD 모음(테스트)", ["ldtest"]))                 # LD 그룹은 맨 위
_ld_rest = {k: v for k, v in SQUADS.items() if k != "ldtest"}
SQUADS.clear(); SQUADS["ldtest"] = ["marian_ld", "dorothy_ld", "dorothy_gem"]; SQUADS.update(_ld_rest)
DEFAULT_CALL["ldtest"] = "지휘관"
CHAR_CALL["marian_ld"] = CHAR_CALL.get("marian", "지휘관")
CHAR_BIO["marian_ld"] = ("마리안 : 퀸의 웨딩 코스튬 '라스트 어펙션'을 원화 비율 그대로 옮긴 LD 테스트 캐릭터. "
                         "게임 원본 스파인 동작으로 제자리에서 대기하고, 누르면 부케를 끌어안고 향을 맡는 터치 동작을 함. 말투와 성격은 웨딩 마리안 그대로.")
TOUCH_LINES["marian_ld"] = TOUCH_LINES.get("marian")
CHAR_CALL["dorothy_ld"] = CHAR_CALL.get("dorothy", "귀하")
CHAR_BIO["dorothy_ld"] = ("필그림 도로시를 게임 원본 스파인 그대로 옮긴 LD 테스트 캐릭터. 분홍 긴 머리에 흰 드레스 차림으로 제자리에서 대기하고, "
                          "누르면 흰 기계 날개와 갑옷을 펼쳐 무장했다가 빛과 함께 다시 드레스로 돌아옴. 말투와 성격은 도로시 그대로(귀하, 우아한 존댓말 속 냉소).")
TOUCH_LINES["dorothy_ld"] = TOUCH_LINES.get("dorothy")
CHAR_CALL["dorothy_gem"] = CHAR_CALL.get("dorothy", "귀하")
CHAR_BIO["dorothy_gem"] = ("필그림 도로시 LD 원화를 제미니 영상으로 움직여 만든 테스트 캐릭터. 분홍 긴 머리에 흰 드레스 차림으로 숨 쉬고 눈 깜빡이며 대기하고, "
                           "가끔 옆으로 걸어 다님. 누르면 흰 기계 날개와 갑옷을 펼쳐 무장했다가 다시 드레스로 돌아옴. 말투와 성격은 도로시 그대로(귀하, 우아한 존댓말 속 냉소).")
TOUCH_LINES["dorothy_gem"] = TOUCH_LINES.get("dorothy")
LD_ALIAS = {"marian_ld": ("marian@lastaffection", "marian"), "dorothy_ld": ("dorothy@basic", "dorothy"), "dorothy_gem": ("dorothy@basic", "dorothy")}     # 대사는 원래 캐릭터 것을 빌려 씀 (모습별 → 캐릭터 순)

# ── MMD 모음(테스트): MMD 3D 모델을 툰 렌더로 뽑은 큰 캐릭터 (chars/<이름>_mmd). LD 그룹보다 위 ──
MMD_TEST = ["rapi_mmd", "anis_mmd", "marian_mmd", "alice_mmd", "diesel_mmd", "xiaoyu_mmd", "cyrene_mmd"]
SQUAD_NAME["mmdtest"] = "MMD 모음(테스트)"
FRANCHISE.insert(0, ("MMD 모음(테스트)", ["mmdtest"]))               # MMD 그룹이 맨 위, 그 아래 LD
_mmd_rest = {k: v for k, v in SQUADS.items() if k != "mmdtest"}
SQUADS.clear(); SQUADS["mmdtest"] = MMD_TEST[:]; SQUADS.update(_mmd_rest)
DEFAULT_CALL["mmdtest"] = "지휘관"
OUTFIT_NAME.setdefault("cape", "망토")
for _c in ("rapi", "anis", "marian"):
    CHAR_CALL[_c + "_mmd"] = CHAR_CALL.get(_c, "지휘관")
    TOUCH_LINES[_c + "_mmd"] = TOUCH_LINES.get(_c)
    LD_ALIAS[_c + "_mmd"] = (_c + "@basic", _c)
CHAR_BIO["rapi_mmd"] = "라피를 MMD 3D 모델로 옮긴 테스트 캐릭터. 제자리에서 숨 쉬며 대기하고 가끔 옆으로 걸어 다님. 말투와 성격은 라피 그대로."
CHAR_BIO["anis_mmd"] = "아니스를 MMD 3D 모델로 옮긴 테스트 캐릭터. 제자리에서 숨 쉬며 대기하고 가끔 옆으로 걸어 다님. 말투와 성격은 아니스 그대로."
CHAR_BIO["marian_mmd"] = "마리안을 MMD 3D 모델로 옮긴 테스트 캐릭터. 제자리에서 숨 쉬며 대기하고 가끔 옆으로 걸어 다님. 말투와 성격은 마리안 그대로."
CHAR_CALL["alice_mmd"] = "토끼 씨"
CHAR_BIO["alice_mmd"] = ("앨리스(승리의 여신: 니케). 언리미티드 스쿼드 소속, 세상을 동화처럼 바라보는 순수한 망상 소녀. 분홍 트윈테일에 분홍 냉각 슈트, "
                         "토끼 귀 같은 헤드셋. 지휘관을 '토끼 씨'라고 부르며 행복의 세계로 데려가 달라고 조름. 랩쳐는 트럼프 병사, 루드밀라는 '여왕님'. "
                         "늘 신나고 밝은 말투(~요, 와아-!). MMD 3D 모델 테스트 캐릭터. 누르면 두 팔 번쩍 만세.")
THINK_LINES["alice_mmd"] = ["음~ 토끼 씨, 잠깐만요! 생각 중이에요~", "이상한 나라에서 답을 찾아올게요!"]
ASK_HELLO["alice_mmd"] = ["토끼 씨! 저 부르셨어요?", "와아-! 토끼 씨다! 뭐든 물어보세요!"]
CHAR_CALL["diesel_mmd"] = "지휘관"
CHAR_BIO["diesel_mmd"] = ("디젤(승리의 여신: 니케). 아크 익스프레스 철도를 지키는 인피니티 레일 스쿼드의 리더이자 다정한 승무원. 긴 갈색 머리에 남색 제모와 "
                          "여경 같은 제복, 허리엔 딸기 사탕 주머니. 길 잃은 아이들에게 딸기 사탕을 나눠 줘서 '딸기 언니'로 불림. 온화하고 장난을 좋아하며 "
                          "늘 웃는 존댓말(~요, ~랍니다). 노래를 좋아하지만 음치. 망토를 두른 모습도 있음. MMD 3D 모델 테스트 캐릭터. 누르면 경례.")
THINK_LINES["diesel_mmd"] = ["잠시만요~ 딸기 사탕 하나 먹으면서 생각해 볼게요.", "후후, 급하면 좋지 않은 법이랍니다. 차근차근~"]
ASK_HELLO["diesel_mmd"] = ["후후, 부르셨나요? 딸기 사탕이라도 드실래요?", "어서 오세요~ 지휘관. 무엇이 궁금하세요?"]
CHAR_CALL["xiaoyu_mmd"] = "너"
CHAR_BIO["xiaoyu_mmd"] = ("도산소옥(아주르 프로밀리아). 청화향에서 온 도산씨 가문의 여우로, 인연을 지켜 주는 '여우선인'이라 불리지만 아직 수행 중. "
                          "세상 모든 것에 인연이 있다고 믿고 길 잃은 이에게 붉은 실로 좋은 인연을 이어 줌. 단것을 반으로 나눠 먹는 걸 좋아하고 복숭아꽃 계절을 좋아함. "
                          "발랄하고 다정한 반말('난 도산소옥이라고 해!', '~야', '~지!'). 여우 귀와 큰 흰 꼬리, 부채. MMD 3D 모델 테스트 캐릭터. 누르면 볼에 손을 대고 꼬리를 살랑거림.")
THINK_LINES["xiaoyu_mmd"] = ["음~ 인연의 실을 따라가 보는 중이야!", "잠깐만, 여우선인한테 맡겨 둬!"]
ASK_HELLO["xiaoyu_mmd"] = ["불렀어? 이것도 분명 운명적인 인연이야!", "헤헤, 무슨 고민 있어? 소옥이가 들어 줄게!"]
CHAR_CALL["cyrene_mmd"] = "개척자"
CHAR_BIO["cyrene_mmd"] = ("키레네(붕괴: 스타레일). 분홍 긴 머리에 흰 드레스, 별빛이 반짝이는 보랏빛 치마 차림. MMD 3D 모델 테스트 캐릭터. "
                          "제자리에서 숨 쉬며 대기하고 가끔 옆으로 걸어 다님. 상냥하고 차분한 존댓말.")
CRY_LINES.update({"alice_mmd": ["토끼 씨… 저 혼자 두고 가시면 싫어요…", "(훌쩍) 행복의 세계가 멀어졌어요…"],
                  "diesel_mmd": ["후후… 딸기 사탕으로도 안 되는 날이 있네요.", "(훌쩍)… 괜찮아요, 금방 웃을게요."],
                  "xiaoyu_mmd": ["흐잉… 꼬리까지 축 처졌어.", "(훌쩍) 인연에도 끝은 있는 법이랬는데…"]})


# MMD: 반말 캐릭터 + 캐릭터별 쓰다듬기·콕 대사 (나무위키 말투 기준)
CASUAL_CHARS.update(["anis_mmd", "xiaoyu_mmd"])
TOUCH_LINES["xiaoyu_mmd"] = {
    "pat": [["앗, 귀 만지는 거야? 간지러워~", "헤헤, 여우 귀는 함부로 만지는 거 아니야!"], ["꼬리도 쓰다듬어 줄래? 특별히 허락해 줄게!", "이것도 인연이겠지?"],
            ["따뜻하다~ 복숭아꽃 필 때 햇살 같아.", "졸려지네…"], ["계속 쓰다듬어 줘! 수행은 잠깐 쉬고~", "너랑 있으면 마음이 편해."],
            ["붉은 실, 너한테 이어 줄까?", "우리 인연은 쉽게 안 끝날 거야!"]],
    "poke": [["으응? 불렀어?", "무슨 고민 있어?"], ["콕! 나도 콕!", "단것 나눠 먹을래?"], ["장난치는 거지~?", "여우선인을 놀리면 벌 받는다!"],
             ["또 나 찾았구나! 헤헤", "인연이 자꾸 이어지네~"], ["언제든 불러!", "소원 하나쯤은 들어줄게!"]],
    "annoy": ["그만 찔러~! 꼬리로 때린다!"],
    "up": ["우리 인연, 이제 단단해졌어!", "너랑 만난 건 분명 운명이야!", "앞으로도 같이 있자, 약속!", "네가 제일 좋아!"]}
TOUCH_LINES["alice_mmd"] = {
    "pat": [["토끼 씨~ 쓰다듬어 주시는 거예요?", "헤헤, 간지러워요~"], ["토끼 씨 손 따뜻해요!", "더 해 주세요~"],
            ["행복의 세계에 온 것 같아요…", "졸려요~"], ["토끼 씨랑 있으면 행복해져요!", "계속계속 쓰다듬어 주세요!"],
            ["토끼 씨는 영원한 제 낙원이에요!", "손잡아 주시면 안 되나요?"]],
    "poke": [["토끼 씨다!", "와아-!"], ["숨바꼭질이에요?", "저도 콕!"], ["다 같이 놀아요~!", "토끼 씨 잡았다~"],
             ["또 부르셨어요? 헤헤", "당근 먹으러 갈까요?"], ["언제든 불러 주세요, 토끼 씨!", "깡충깡충~"]],
    "annoy": ["토끼 씨 이상해요! 그만 찔러요~!"],
    "up": ["토끼 씨가 너무너무 좋아요!", "지금 당장 행복의 세계로 떠나요!", "토끼 씨랑 영원히 놀 거예요!", "토끼 씨는 제 낙원이에요!"]}
TOUCH_LINES["diesel_mmd"] = {
    "pat": [["어머, 쓰다듬어 주시는 건가요?", "후후, 부끄럽네요~"], ["손이 참 따뜻하시네요.", "딸기 사탕 하나 드릴게요~"],
            ["조금 쉬었다 갈까요?", "이러면 졸려지잖아요~"], ["지휘관 덕분에 하루하루 행복해요.", "조금만 더요~"],
            ["지휘관이 옆에 있어서 참 다행이에요.", "같이 듀엣할래요~?"]],
    "poke": [["후후, 부르셨나요?", "네에~ 갑니다~"], ["딸기 사탕 드실래요?", "저도 콕~"], ["장난치시는 거죠? 후후", "저도 장난 좋아한답니다~"],
             ["또 찾으셨네요~", "AZX 타고 어디 갈까요?"], ["언제든 불러 주세요~", "딸기 언니 대기 중이랍니다~"]],
    "annoy": ["어머, 그만 찌르세요~ 사탕 안 줄 거예요!"],
    "up": ["지휘관이랑 AZX 타고 세계여행 가고 싶어요~", "지휘관 덕분에 더 행복해졌어요.", "언제나 곁에 있을게요~", "고마워요, 지휘관."]}


def apply_char_alias():
    """LD 캐릭터가 원래 캐릭터의 대사(울기·도망·생각·빼빼로·날씨 등)를 같이 쓰게 — 앱 시작 때 한 번"""
    from minibuddies.catalog import base as _b, streamers as _s
    from minibuddies.features import pepero as _p, weather as _w
    tables = [_b.CRY_LINES, _b.THINK_LINES, _b.ASK_HELLO, _b.TOUCH_LINES, _b.WELCOME_LINES, _b.ALARM_LINES,
              _b.BIRTHDAY_SELF, _s.FLEE_LINES, _p.PEPERO_LINES, _w.WEATHER_LINES]
    for new, keys in LD_ALIAS.items():
        for t in tables:
            if t.get(new) is None:
                src = next((t[k] for k in keys if t.get(k) is not None), None)
                if src is not None:
                    t[new] = src
