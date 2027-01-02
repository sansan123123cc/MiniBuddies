"""다른 프로그램이 끝났는지 볼 때 쓰는 것들 (기획안 18·13탄). 읽기만 함 — 윈도우가 아니면 빈 값."""

import os
import sys

WIN = sys.platform == "win32"
SKIP_CLASS = ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow")
PART = (".crdownload", ".part", ".partial", ".opdownload", ".download", ".!ut", ".aria2")
BROWSER = ("whale.exe", "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe")


def _info(h):
    """창 하나 → {hwnd, title, exe, pid, rect} (셀 만한 창이 아니면 None)"""
    import ctypes
    from ctypes import wintypes as wt
    from minibuddies.wallpaper import desktop_win as dw
    u = ctypes.windll.user32
    if not u.IsWindowVisible(h) or u.IsIconic(h):
        return None
    pid = wt.DWORD(0); u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if pid.value == os.getpid():
        return None
    cls = ctypes.create_unicode_buffer(80); u.GetClassNameW(h, cls, 80)
    title = dw.title_of(h)
    if cls.value in SKIP_CLASS or not title:
        return None
    c = ctypes.c_int(0)
    try:
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(c), 4) == 0 and c.value:
            return None
    except Exception:
        pass
    r = wt.RECT(); u.GetWindowRect(h, ctypes.byref(r))
    if r.right - r.left < 120 or r.bottom - r.top < 60:
        return None
    return {"hwnd": int(h), "title": title, "exe": dw.exe_of(h), "pid": int(pid.value), "rect": (r.left, r.top, r.right, r.bottom)}


def windows():
    """앞에 있는 것부터 보이는 창들 (펫 창 빼고)"""
    if not WIN:
        return []
    import ctypes
    from ctypes import wintypes as wt
    out = []
    CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

    def cb(h, _l):
        try:
            i = _info(h)
            if i:
                out.append(i)
        except Exception:
            pass
        return True
    ctypes.windll.user32.EnumWindows(CB(cb), 0)
    return out


def under(x, y):
    """그 자리에서 맨 앞에 있는 창"""
    return next((w for w in windows() if w["rect"][0] <= x < w["rect"][2] and w["rect"][1] <= y < w["rect"][3]), None)


def alive(hwnd):
    if not WIN:
        return False
    import ctypes
    return bool(ctypes.windll.user32.IsWindow(hwnd))


def hidden(hwnd):
    """내려가 있거나 안 보임"""
    if not WIN:
        return False
    import ctypes
    u = ctypes.windll.user32
    return bool(u.IsIconic(hwnd)) or not u.IsWindowVisible(hwnd)


def title(hwnd):
    from minibuddies.wallpaper import desktop_win as dw
    return dw.title_of(hwnd)


def front(hwnd):
    """그 창을 앞으로"""
    if WIN:
        import ctypes
        u = ctypes.windll.user32
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)
        u.SetForegroundWindow(hwnd)


def pid_alive(pid):
    from minibuddies import procinfo
    return procinfo.measure(pid) is not None


def cpu_secs(pid):
    """그 프로그램과 아래 프로그램이 지금까지 쓴 CPU 초. 꺼졌으면 None"""
    from minibuddies import procinfo
    if procinfo.measure(pid) is None:
        return None
    return sum((procinfo.measure(p) or (0, 0, 0))[1] for p in procinfo.tree(pid, procinfo.parents()))


def downloads():
    """받는 중인 파일 [(경로, 크기)] — 다운로드 폴더의 받는 중 표시 파일만 봄"""
    from PyQt5.QtCore import QStandardPaths
    d = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation); out = []
    try:
        for e in os.scandir(d):
            if e.is_file() and e.name.lower().endswith(PART):
                out.append((e.path, e.stat().st_size))
    except OSError:
        pass
    return out


def busy(n=4):
    """지금 CPU 를 많이 쓰는 프로그램 [(이름, pid, %)] — 0.6초 동안 재 봄. 펫 것은 뺌"""
    import time
    from minibuddies import procinfo
    mine = set(procinfo.tree(os.getpid(), procinfo.parents())); names = procinfo.names()
    skip = {"dwm.exe", "csrss.exe", "system", "explorer.exe", "svchost.exe", "msmpeng.exe", "audiodg.exe", "searchindexer.exe", "wmiprvse.exe", "services.exe", "lsass.exe", "winlogon.exe", "taskmgr.exe", "registry", "ctfmon.exe", "runtimebroker.exe"}
    a = {p: (procinfo.measure(p) or (0, None))[1] for p, nm in names.items() if p not in mine and nm.lower() not in skip}
    t = time.perf_counter(); time.sleep(.6); dt = time.perf_counter() - t; out = []
    for p, v in a.items():
        m = procinfo.measure(p) if v is not None else None
        if m and (m[1] - v) / dt * 100 >= 25:
            out.append((names[p], p, int((m[1] - v) / dt * 100)))
    return sorted(out, key=lambda x: -x[2])[:n]
