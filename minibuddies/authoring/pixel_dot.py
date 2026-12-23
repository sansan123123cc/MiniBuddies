"""도트 만들기: pixelbanana(vendor/pixelbanana, MIT) 도구를 따로 된 파이썬으로 돌리는 얇은 연결부.

흐름 (Gemini 는 사용자가 직접):
  1. prep  → 체커보드 캔버스 PNG + 한 줄 프롬프트
  2. 사용자가 캔버스와 프롬프트를 Gemini 에 붙여 넣고 받은 그림을 내려받음
  3. read  → 칸마다 읽은 1배 도트 PNG (한 장) 또는 동작 프레임들
  4. to_cells → 펫 프레임(256×256 투명 PNG)으로 정수배 확대

도구는 numpy·pillow·scipy 가 필요해서 펫 본체와 섞지 않고 자식 프로세스로 실행함.
"""

import datetime
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENDOR = ROOT / "vendor" / "pixelbanana"
PB = VENDOR / "pixelbanana" / "lab"
GEMINI_PIXEL = PB / "tools" / "gemini_pixel.py"
GEMINI_IMPORT = PB / "tools" / "gemini_import.py"
ANIM = VENDOR / "pixelbanana-anim" / "lab" / "tools" / "anim.py"
WORK = Path(os.environ.get("APPDATA") or Path.home()) / "DesktopPet" / "pixelbanana"
DEPS = ("numpy", "PIL", "scipy")
PIP_DEPS = ("numpy", "pillow", "scipy")
GEMINI_URL = "https://gemini.google.com/image"
CELL = 256

KINDS = {"character": "옆모습 (오른쪽 보기)", "front": "정면", "object": "물건"}
# 동작 → (anim.py action, 프레임 수, 펫 프레임 번호 [(시트 순번, 펫 번호), ...], 설명)
ACTIONS = {
    "walk": ("walk", 8, [(i, 300 + i) for i in range(8)] + [(0, 1), (2, 2), (4, 3)], "걷기 8장 → 부드러운 걷기 300–307 · 걷기 1–3"),
    "run": ("run", 4, [(i, 308 + i) for i in range(4)] + [(0, 8), (2, 9)], "달리기 4장 → 부드러운 달리기 308–311 · 달리기 8–9"),
    "jump": ("jump", 4, [(1, 10), (2, 5), (3, 6)], "점프 4장 → 점프 10 · 떨어지기 5 · 착지 6"),
    "idle": ("idle", 2, [(0, 0)], "대기 2장 → 기본 자세 0"),
    "attack": ("attack", 4, [(i, 400 + i) for i in range(4)], "공격 4장 → 400–403 (트리거에서 직접 쓰기)"),
}
NAME = re.compile(r"[a-z0-9_]{1,40}")


def python_exe():
    """창 없는 pythonw 대신 출력을 받을 수 있는 python.exe"""
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        alt = exe[:-11] + "python.exe"
        if os.path.exists(alt):
            return alt
    return exe


def missing_deps():
    import importlib.util
    return [name for name in DEPS if importlib.util.find_spec(name) is None]


def install_command():
    return [python_exe(), "-m", "pip", "install", "--user", *PIP_DEPS]


def new_name(prefix):
    return f"{prefix}_{datetime.datetime.now():%Y%m%d_%H%M%S}"


def env():
    return dict(os.environ, PIXELBANANA_WORK=str(WORK), PIXELBANANA_ANIM_WORK=str(WORK), PYTHONIOENCODING="utf-8")


def _check_name(name):
    if not NAME.fullmatch(name):
        raise ValueError("작업 이름은 영어 소문자·숫자·밑줄만 써요.")
    return name


def _check_subject(subject):
    subject = " ".join(str(subject).split())
    if not subject:
        raise ValueError("설명을 적어 주세요. (영어가 가장 잘 돼요)")
    if len(subject) > 300:
        raise ValueError("설명은 300자 안으로 적어 주세요.")
    return subject


# ── 명령 만들기 ───────────────────────────────────────

def prep_single(name, n, subject, kind="character", out_px=2048):
    if not 8 <= int(n) <= 128:
        raise ValueError("크기는 8–128칸만 돼요.")
    if kind not in KINDS:
        raise ValueError("모양 종류가 이상해요.")
    return [python_exe(), str(GEMINI_PIXEL), "prep", _check_name(name), str(int(n)), _check_subject(subject),
            "--kind", kind, "--out-px", str(int(out_px))]


def prep_anim(name, ref_png, action, subject, out_px=2048):
    if action not in ACTIONS:
        raise ValueError("동작 종류가 이상해요.")
    act, frames, _, _ = ACTIONS[action]
    cmd = [python_exe(), str(ANIM), "prep", _check_name(name), str(ref_png), "--action", act, "--subject", _check_subject(subject),
           "--out-px", str(int(out_px))]
    if act in ("walk", "run", "idle"):
        cmd += ["--frames", str(frames)]
    return cmd


def import_command(name, image):
    """받은 그림을 작업 폴더로 복사하면서 오른쪽 아래 Gemini 표시(✦)를 배경색으로 덮음"""
    image = Path(image)
    return [python_exe(), str(GEMINI_IMPORT), _check_name(name), "--magenta", "--from", image.name], {"PIXELBANANA_DOWNLOADS": str(image.parent)}


def read_single(name):
    return [python_exe(), str(GEMINI_PIXEL), "read", _check_name(name), "--image", str(imported(name))]


def read_anim(name):
    return [python_exe(), str(ANIM), "read", _check_name(name), "--image", str(imported(name))]


def run(cmd, extra_env=None, timeout=600):
    """막는 실행 (테스트·스크립트용). UI 는 QProcess 로 같은 명령을 돌림"""
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       env=dict(env(), **(extra_env or {})), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.returncode, (r.stdout or "") + (r.stderr or "")


# ── 결과 위치 ─────────────────────────────────────────

def canvas(name):
    return WORK / "templates" / "gemini" / f"{name}.png"


def canvas_preview(name):
    return WORK / "templates" / "gemini" / f"{name}_1x.png"


def prompt(name):
    p = WORK / "prompts" / "canvas" / f"_{name}.txt"
    return p.read_text(encoding="utf-8").strip() if p.exists() else ""


def imported(name):
    return WORK / "gen" / "gemini" / f"{name}.png"


def single_result(name):
    """1배 도트 PNG (<name>_<W>x<H>.png)"""
    d = WORK / "out" / "gemini" / "pixel" / name
    hits = [f for f in d.glob(f"{name}_*x*.png") if re.fullmatch(rf"{re.escape(name)}_\d+x\d+", f.stem)]
    return hits[0] if hits else None


def anim_frames(name):
    d = WORK / "out" / "anim" / name
    return sorted(f for f in d.glob(f"{name}_[0-9][0-9].png"))


def anim_gif(name):
    f = WORK / "out" / "anim" / name / f"{name}.gif"
    return f if f.exists() else None


def newest_gemini_download(folder=None):
    folder = Path(folder or Path.home() / "Downloads")
    files = [f for f in folder.glob("Gemini_Generated_Image_*") if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
    return max(files, key=lambda f: f.stat().st_mtime) if files else None


def verdict(text, ok):
    """도구 출력에서 사용자에게 보여 줄 한 줄"""
    if "REJECTED" in text:
        if "split" in text:
            return "Gemini 가 칸을 반으로 쪼개 그렸어요. 이 그림은 못 써요. 같은 캔버스를 새 채팅에서 다시 보내 주세요."
        if "clumped" in text:
            return "도트가 2×2 로 뭉쳐 있어요(실제로는 절반 크기). 같은 캔버스를 새 채팅에서 다시 보내 주세요."
        return "칸에 맞지 않게 그려졌어요. 이 그림은 못 써요. 같은 캔버스를 새 채팅에서 다시 보내 주세요."
    if not ok:
        last = [line for line in text.strip().splitlines() if line.strip()]
        return "실패: " + (last[-1][:300] if last else "알 수 없는 오류")
    return ""


# ── 펫 프레임으로 ─────────────────────────────────────

def to_cells(pngs, cell=CELL, fill=0.78, floor=6):
    """1배 도트 PNG 들 → 펫 프레임 PNG 바이트들. 모두 같은 정수배·같은 바닥선(같은 크기 시트 기준)이라 이어 붙여도 안 흔들림"""
    from PyQt5.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PyQt5.QtGui import QImage, QPainter
    images = [QImage(str(p)).convertToFormat(QImage.Format_ARGB32) for p in pngs]
    if not images or any(i.isNull() for i in images):
        raise ValueError("도트 그림을 읽지 못했어요.")
    w = max(i.width() for i in images)
    h = max(i.height() for i in images)
    k = max(1, min(int(cell * fill) // h, (cell - 4) // w))
    out = []
    for img in images:
        big = img.scaled(img.width() * k, img.height() * k, Qt.IgnoreAspectRatio, Qt.FastTransformation)
        frame = QImage(cell, cell, QImage.Format_ARGB32)
        frame.fill(Qt.transparent)
        p = QPainter(frame)
        p.drawImage((cell - w * k) // 2 + (w - img.width()) * k // 2, cell - floor - h * k + (h - img.height()) * k, big)
        p.end()
        data = QByteArray()
        buf = QBuffer(data)
        buf.open(QIODevice.WriteOnly)
        frame.save(buf, "PNG")
        out.append(bytes(data))
    return out, k


def anim_mapping(action, count):
    """시트 순번 → 펫 프레임 번호 (시트에 없는 순번은 뺌)"""
    return [(i, n) for i, n in ACTIONS[action][2] if i < count]
