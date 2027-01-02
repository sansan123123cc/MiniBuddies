"""화면 글자 검사기 (기획안 21탄 말 다듬기): 새 글자를 붙일 때 걸러 줌.

- 숫자·영어 뒤 조사는 붙여 씀 ("PC에만")
- 같은 것은 한 낱말로: 친구 · 지우기 · 더하기 · 고르기 · 다시 시작
- 괄호로 설명을 길게 잇지 않음 (아래 작은 글 small() 로)
사람이 볼 세 가지(소리 내어 읽기 · 무엇을 바꾸는지 · 처음 보는 사람)는 CLAUDE.md 에.
제작 에디터·캐릭터 대사·Claude 에게 보내는 글은 안 봄.
"""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOSA = re.compile(r"(?<![/\w.])[A-Za-z0-9)\]]*[A-Za-z0-9] (?=(?:가|이|는|은|를|을|에|에만|에서|에서만|에서는|에게|로|로만|와|과|의|도|만|랑|이랑|라고)(?![가-힣]))")
WORDS = {"캐릭터": "친구", "삭제": "지우기", "딸깍": "빼기", "터치 ON": "클릭 통과 끄기", "터치 OFF": "클릭 통과 켜기", "껐다 켜": "다시 시작", "말 많기": "수다스러운 정도"}
BTN = {"선택": "고르기", "추가": "더하기"}
SKIP_FN = {"ask_log", "_crash_write", "has", "compile", "search", "match", "fullmatch", "sub", "findall", "act"}   # 기록·정규식
# 파일: 괜찮은 글의 일부 (남이 만든 이름, 예전 이름으로 찾기)
OK = {"menus.py": ["캐릭터"], "market.py": ["그림이나 캐릭터를"], "find.py": ["*"], "cards.py": ["작업 권한"], "settings_talk.py": ["딸깍", "껐다 켜"],
      "conversation.py": ["*"], "briefing.py": ["캐릭터", "JSON", "{", "최근 며칠 동안"], "quickdo.py": ["껐다 켜"],
      "bridge.py": ["*"]}
PLACES = [*(ROOT / "minibuddies/ui").rglob("*.py"), *(ROOT / "minibuddies/controllers").rglob("*.py"), *(ROOT / "minibuddies/widgets").rglob("*.py"),
          *(ROOT / "minibuddies/features").rglob("*.py")]


def texts(path):
    """(줄, 글, 단추·설정 이름인지)"""
    tree = ast.parse(path.read_text(encoding="utf-8")); skip, label = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body and isinstance(n.body[0], ast.Expr):
            skip.add(id(n.body[0].value))                                            # 설명 글
        if isinstance(n, ast.Call):
            fn = getattr(n.func, "attr", getattr(n.func, "id", ""))
            if fn in SKIP_FN:
                skip |= {id(x) for a in n.args for x in ast.walk(a)}
            if fn in ("QPushButton", "QCheckBox", "addRow", "addAction", "QGroupBox", "addTab") and n.args:
                label |= {id(x) for x in ast.walk(n.args[0])}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip and re.search("[가-힣]", n.value):
            yield n.lineno, n.value, id(n) in label


def problems(text, label=False):
    out = [f"‘{m[0]}’ 뒤 조사를 붙여 쓰기" for m in JOSA.finditer(re.sub(r"https?://\S+ ", "", text))]
    out += [f"‘{w}’ → {v}" for w, v in WORDS.items() if w in text]
    if label:
        out += [f"‘{w}’ → {v}" for w, v in BTN.items() if re.search(rf"(?<![가-힣]){w}(?:\s|$|…)", text)]
        out += [f"이름 뒤 긴 설명: ({m[1]})" for m in re.finditer(r"\(([^()]{19,})\)", text)]
    return out


def test_checker():
    assert problems("이 PC 에만 남아요") and not problems("이 PC에만 남아요") and not problems("https://a.b/c 에서")
    assert problems("딸깍! 연결") and problems("캐릭터 크기") and problems("추가", True) and not problems("추가 구매")
    assert problems("하늘로 안 올라가기 (풍선 타고 날아가지 않고 땅굴로만 나가기)", True)
    assert not problems("V5 이미지 2장") and not problems("3 이상")[1:]


def test_screen_words():
    bad = []
    for p in PLACES:
        if "editor" in p.parts or "dialogue" in p.name:
            continue
        ok = OK.get(p.name, [])
        for line, text, label in texts(p):
            if "*" in ok or any(o in text for o in ok):
                continue
            bad += [f"{p.name}:{line} {b} — {text[:60]!r}" for b in problems(text, label)]
    assert not bad, "\n" + "\n".join(bad)
