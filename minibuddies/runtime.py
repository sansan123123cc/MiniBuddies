"""Application paths, Qt startup and crash reporting."""

import datetime
import os
import shutil
import sys
import threading


def _fix_qt_plugins():
    try:
        import PyQt5
        src = os.path.join(os.path.dirname(PyQt5.__file__), "Qt5", "plugins")
        if not os.path.isdir(src):
            src = os.path.join(os.path.dirname(PyQt5.__file__), "Qt", "plugins")
        if not src.isascii():
            dst = os.path.join(os.environ.get("PROGRAMDATA", "C:\\ProgramData"), "RabbitPet", "plugins")
            if not os.path.isdir(os.path.join(dst, "platforms")):
                shutil.copytree(src, dst, dirs_exist_ok=True)
            src = dst
        os.environ["QT_PLUGIN_PATH"] = src
        os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] = os.path.join(src, "platforms")
    except Exception:
        pass
_fix_qt_plugins()


ENTRY_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "buddies.py")
BASE = getattr(sys, "_MEIPASS", os.path.dirname(ENTRY_SCRIPT))
CHARS_DIR = os.path.join(BASE, "chars")      # chars/<이름>/0.png ... + meta.json + name.txt


# ── 꺼짐 방지·원인 기록 ─────────────────────────────
# PyQt5 는 타이머·버튼 처리 중 예외가 하나라도 나면 프로그램을 통째로 꺼 버림(abort) → 조용히 사라지던 원인.
# 예외는 crash.log 에 적고 계속 돌게, 진짜 튕김(세그폴트)도 crash.log 에 남게.
CRASH_LOG = os.path.join(BASE, "crash.log")
CRASH_MAX, CRASH_KEEP = 512 * 1024, 128 * 1024        # 이만큼 차면 통째로 crash.log.old 에 두고 뒤쪽만 남김 (방금 튕겼는지 켤 때 봐야 해서)
CRASH_LINES = 80                                      # 오류 하나에 이만큼만. 끝없이 도는 오류는 하나가 188KB 라 세 번이면 꽉 찼음
_fault_f = None
def _crash_trim():
    """이름을 바꿔서(os.replace) 치우면 안 됨 — 튕김 기록용으로 이 프로그램이 늘 열어 두는 파일이라 윈도우에선 언제나 실패함.
    그 실패가 적으려던 글까지 버려서, 한 번 꽉 차면 그 뒤로 오류가 하나도 안 남았음. 그래서 제자리에서 줄임."""
    try:
        if os.path.getsize(CRASH_LOG) <= CRASH_MAX:
            return
        with open(CRASH_LOG, "r+b") as f:
            data = f.read()
            with open(CRASH_LOG + ".old", "wb") as old:
                old.write(data)
            keep = data[-CRASH_KEEP:]
            f.seek(0); f.truncate(); f.write(keep[keep.find(b"\n") + 1:])
    except OSError:
        pass
def _crash_write(text):
    _crash_trim()                                     # 못 줄여도 적기는 함
    try:
        with open(CRASH_LOG, "a", encoding="utf-8") as f:
            f.write(text)
    except Exception:
        pass
def _crash_short(msg):
    lines, h = msg.splitlines(keepends=True), CRASH_LINES // 2
    if len(lines) <= CRASH_LINES:
        return msg
    return "".join(lines[:h]) + f"  … 가운데 {len(lines) - 2 * h}줄 뺌 …\n" + "".join(lines[-h:])
_crash_seen = {}
def _excepthook(tp, val, tb):
    import traceback
    msg = _crash_short("".join(traceback.format_exception(tp, val, tb)))
    n = _crash_seen.get(msg, 0); _crash_seen[msg] = n + 1
    if n < 3:                                         # 같은 오류가 매 틱 반복되면 3번만 적기
        _crash_write(f"\n[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] 오류 (프로그램은 계속 실행)\n{msg}")
def _thread_hook(args):
    _excepthook(args.exc_type, args.exc_value, args.exc_traceback)


def install_crash_handlers():
    global _fault_f
    sys.excepthook = _excepthook
    threading.excepthook = _thread_hook
    try:
        import faulthandler
        _crash_write(f"\n[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] 켜짐\n")      # 아래에 쌓이는 튕김 기록이 언제 것인지 알게
        _fault_f = open(CRASH_LOG, "a", encoding="utf-8")
        faulthandler.enable(_fault_f)
    except Exception:
        pass


MCP_HOME = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "DesktopPet")
