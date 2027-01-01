"""윈도우 바탕화면 도우미: 아이콘 뒤 창(WorkerW) · 모니터 목록 · 전체화면 감지.
윈도우가 아니면 모든 함수가 조용히 빈 값을 돌려줌."""

import ctypes
import os
import sys

WIN = sys.platform == "win32"

if WIN:
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowExW.restype = wintypes.HWND
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.GetParent.restype = wintypes.HWND

    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", ctypes.c_ulong),
                    ("szDevice", ctypes.c_wchar * 32)]


def dpi_aware():
    if not WIN:
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)          # 모니터마다 배율이 달라도 진짜 픽셀로
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def monitors():
    """[{"name": "\\\\.\\DISPLAY1", "rect": (l, t, r, b), "primary": bool}] — 진짜 픽셀"""
    if not WIN:
        return []
    out = []
    MONENUM = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM)

    def cb(hmon, hdc, rc, lp):
        mi = MONITORINFOEXW(); mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcMonitor
            out.append({"name": mi.szDevice, "rect": (r.left, r.top, r.right, r.bottom), "primary": bool(mi.dwFlags & 1)})
        return 1
    user32.EnumDisplayMonitors(None, None, MONENUM(cb), 0)
    return out


def virtual_origin():
    if not WIN:
        return 0, 0
    return user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)     # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN


def _find_worker():
    progman = user32.FindWindowW("Progman", None)
    if not progman:
        return None, None
    child = user32.FindWindowExW(progman, None, "WorkerW", None)                        # 24H2: Progman 안에 WorkerW
    if child:
        return progman, child
    found = [None]
    ENUM = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, lp):
        if user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
            found[0] = user32.FindWindowExW(None, hwnd, "WorkerW", None)
        return True
    user32.EnumWindows(ENUM(cb), 0)
    return progman, found[0]


def worker_w():
    """배경을 붙일 창 (바탕화면 아이콘 바로 뒤). 윈도우 11 24H2 새 구조와 예전 구조 둘 다.
    이미 있으면 그대로 씀 — 만들어 달라는 신호를 또 보내면 윈도우가 WorkerW 를 새로 만들면서
    거기 붙어 있던 우리 배경 창이 같이 사라짐"""
    if not WIN:
        return None
    progman, w = _find_worker()
    if not progman:
        return None
    if w:
        return w
    res = wintypes.DWORD()
    user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, 0, 1000, ctypes.byref(res))     # WorkerW 만들어 달라는 신호
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, ctypes.byref(res))
    _p, w = _find_worker()
    return w or progman


def is_window(hwnd):
    return bool(WIN and hwnd and user32.IsWindow(hwnd))


def parent_of(hwnd):
    if not WIN or not hwnd:
        return None
    return user32.GetParent(hwnd)


def attach(hwnd, rect):
    """창을 아이콘 뒤로 붙이고 그 모니터 자리에 맞춤 (rect = 화면 진짜 픽셀)"""
    if not WIN or not hwnd:
        return False
    host = worker_w()
    if not host:
        return False
    GWL_STYLE, GWL_EXSTYLE = -16, -20
    WS_CHILD, WS_POPUP, WS_CAPTION, WS_THICKFRAME = 0x40000000, 0x80000000, 0x00C00000, 0x00040000
    WS_EX_TOOLWINDOW, WS_EX_APPWINDOW, WS_EX_NOACTIVATE = 0x80, 0x40000, 0x08000000
    st = user32.GetWindowLongW(hwnd, GWL_STYLE)
    user32.SetWindowLongW(hwnd, GWL_STYLE, (st | WS_CHILD) & ~(WS_POPUP | WS_CAPTION | WS_THICKFRAME))
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, (ex | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) & ~WS_EX_APPWINDOW)
    user32.SetParent(hwnd, host)
    # 부모 창 기준 좌표로 (WorkerW 는 가상 화면 왼쪽 위에서 시작)
    pr = RECT(); user32.GetWindowRect(host, ctypes.byref(pr))
    l, t, r, b = rect
    user32.SetWindowPos(hwnd, None, l - pr.left, t - pr.top, r - l, b - t, 0x0010 | 0x0040)   # NOACTIVATE|SHOWWINDOW, 맨 앞(HWND_TOP)
    return True


def above_siblings(hwnd, ours=()):
    """같은 바탕화면 층 안에서 우리 창 위에 다른 프로그램 창(예: 월페이퍼 엔진)이 있으면 우리를 맨 앞으로"""
    if not WIN or not hwnd:
        return False
    user32.GetWindow.restype = wintypes.HWND
    h = user32.GetWindow(hwnd, 3)                  # GW_HWNDPREV: 바로 위 형제
    moved = False
    while h:
        if int(h) not in ours and user32.IsWindowVisible(h):
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)    # NOSIZE|NOMOVE|NOACTIVATE → 맨 앞
            moved = True
            break
        h = user32.GetWindow(h, 3)
    return moved


def window_rect(hwnd):
    if not WIN or not hwnd:
        return None
    r = RECT(); user32.GetWindowRect(hwnd, ctypes.byref(r))
    return (r.left, r.top, r.right, r.bottom)


def refresh_desktop():
    """우리 배경을 다 내렸을 때 원래 윈도우 배경을 다시 그리게"""
    if not WIN:
        return
    buf = ctypes.create_unicode_buffer(520)
    if user32.SystemParametersInfoW(0x0073, 520, buf, 0):          # SPI_GETDESKWALLPAPER
        user32.SystemParametersInfoW(0x0014, 0, buf, 0x02)          # SPI_SETDESKWALLPAPER, SPIF_SENDCHANGE


def fullscreen_monitors():
    """지금 앞에 있는 창이 덮고 있는 모니터 이름들 (게임·전체화면 동영상이면 그 모니터 배경 멈춤)"""
    if not WIN:
        return set()
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return set()
    cls = ctypes.create_unicode_buffer(64); user32.GetClassNameW(hwnd, cls, 64)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return set()
    r = RECT(); user32.GetWindowRect(hwnd, ctypes.byref(r))
    out = set()
    for m in monitors():
        l, t, rr, b = m["rect"]
        if r.left <= l and r.top <= t and r.right >= rr and r.bottom >= b:
            out.add(m["name"])
    return out



def fullscreen_app():
    """앞에 있는 창이 전체화면 앱(게임·전체화면 동영상)인지 — 테두리 없이 모니터를 통째로 덮을 때만.
    최대화한 보통 창(제목 표시줄 있음)은 아님. 맞으면 (모니터 이름들, 창 hwnd), 아니면 (set(), 0)"""
    if not WIN:
        return set(), 0
    mons = fullscreen_monitors()
    if not mons:
        return set(), 0
    hwnd = user32.GetForegroundWindow()
    try:
        user32.GetWindowLongW.restype = ctypes.c_long
        style = user32.GetWindowLongW(hwnd, -16) & 0xFFFFFFFF          # GWL_STYLE
    except Exception:
        return set(), 0
    if style & 0x00C00000 == 0x00C00000:                               # WS_CAPTION: 제목 표시줄 있는 보통 창
        return set(), 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == os.getpid():                                        # 펫 자기 창
        return set(), 0
    return mons, int(hwnd)


def still_full(hwnd):
    """아까 전체화면이던 창이 아직 그대로인지 — 살아 있고, 제목 표시줄이 안 생겼고, 내려가 있거나(최소화) 모니터를 덮고 있으면 True.
    True 면 사용자가 잠깐 다른 창을 본 것, False 면 게임을 끄거나 전체화면을 끝낸 것"""
    try:
        if not WIN or not hwnd or not user32.IsWindow(hwnd):
            return False
        user32.GetWindowLongW.restype = ctypes.c_long
        if user32.GetWindowLongW(hwnd, -16) & 0x00C00000 == 0x00C00000:     # WS_CAPTION: 보통 창으로 돌아옴
            return False
        if user32.IsIconic(hwnd):
            return True
        if not user32.IsWindowVisible(hwnd):
            return False
        r = RECT(); user32.GetWindowRect(hwnd, ctypes.byref(r))
        return any(r.left <= l and r.top <= t and r.right >= rr and r.bottom >= b for l, t, rr, b in (m["rect"] for m in monitors()))
    except Exception:
        return False


def title_of(hwnd):
    """그 창의 제목 (게임은 보통 게임 이름)"""
    if not WIN or not hwnd:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(hwnd, buf, 200)
        return buf.value.strip()
    except Exception:
        return ""


def usage_window():
    """따로 도는 사용량 창 (hwnd, 놓인 모니터 이름) — 안 떠 있거나 숨어 있으면 (0, '')"""
    if not WIN:
        return 0, ""
    try:
        h = user32.FindWindowW(None, "사용량")
        if not h or not user32.IsWindowVisible(h) or not exe_of(h).lower().startswith("python"):
            return 0, ""
        r = RECT(); user32.GetWindowRect(h, ctypes.byref(r))
        cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        return int(h), next((m["name"] for m in monitors() if m["rect"][0] <= cx < m["rect"][2] and m["rect"][1] <= cy < m["rect"][3]), "")
    except Exception:
        return 0, ""


def show_window(hwnd, on):
    """다른 프로그램 창 숨기기·되살리기 (포커스는 안 뺏음)"""
    try:
        if WIN and hwnd and user32.IsWindow(hwnd):
            user32.ShowWindow(hwnd, 8 if on else 0)                         # SW_SHOWNA / SW_HIDE
    except Exception:
        pass


def exe_of(hwnd):
    """그 창 프로그램의 파일 이름 ('game.exe') — 모르면 빈 글자"""
    if not WIN or not hwnd:
        return ""
    try:
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        k = ctypes.WinDLL("kernel32")                                   # 따로 연 것 (다른 데서 쓰는 windll 설정을 안 건드리게)
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        h = k.OpenProcess(0x1000, False, pid.value)                     # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024); n = wintypes.DWORD(1024)
            return os.path.basename(buf.value) if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
        finally:
            k.CloseHandle(h)
    except Exception:
        return ""


def covered_monitors():
    """최대화된 창이 꽉 채우고 있는 모니터 이름들 (그 모니터 배경은 안 보이니 멈춰도 됨). 최소화·숨김·다른 가상 데스크톱 창은 뺌"""
    if not WIN:
        return set()
    mons = monitors()
    out = set()
    dwm = getattr(ctypes.windll, "dwmapi", None)
    ENUM = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(h, lp):
        if not user32.IsWindowVisible(h) or user32.IsIconic(h) or not user32.IsZoomed(h):
            return True
        if dwm is not None:
            cloaked = ctypes.c_int(0)
            try:
                if dwm.DwmGetWindowAttribute(h, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
                    return True                          # DWMWA_CLOAKED: 다른 가상 데스크톱 등
            except Exception:
                pass
        r = RECT(); user32.GetWindowRect(h, ctypes.byref(r))
        cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        for m in mons:
            l, t, rr, b = m["rect"]
            if l <= cx < rr and t <= cy < b:
                out.add(m["name"])
        return True
    try:
        user32.EnumWindows(ENUM(cb), 0)
    except Exception:
        return set()
    return out

def on_battery():
    if not WIN:
        return False
    class SPS(ctypes.Structure):
        _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte), ("BatteryLifePercent", ctypes.c_byte),
                    ("SystemStatusFlag", ctypes.c_byte), ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]
    s = SPS()
    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
        return s.ACLineStatus == 0
    return False


