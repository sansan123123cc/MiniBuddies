"""펫이 쓰는 메모리·CPU 재기 — psutil 없이 (Windows 는 ctypes, 리눅스는 /proc). 못 재면 빈 값."""

import os
import sys

WIN = sys.platform == "win32"


def _win_api():
    import ctypes
    from ctypes import wintypes as wt

    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("pid", wt.DWORD), ("heap", ctypes.c_size_t),
                    ("mod", wt.DWORD), ("threads", wt.DWORD), ("ppid", wt.DWORD), ("pri", wt.LONG), ("flags", wt.DWORD),
                    ("exe", wt.WCHAR * 260)]

    class MEM(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("faults", wt.DWORD)] + [(n, ctypes.c_size_t) for n in
                    ("peak_ws", "ws", "a", "b", "c", "d", "pagefile", "peak_pagefile", "private")]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PE)]
    k.OpenProcess.restype = wt.HANDLE
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.CloseHandle.argtypes = [wt.HANDLE]
    k.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(MEM), wt.DWORD]
    k.GetProcessTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(wt.FILETIME)] * 4
    return ctypes, wt, k, PE, MEM


_api = None


def _win():
    global _api
    if _api is None:
        _api = _win_api()
    return _api


def parents():
    """{pid: 부모 pid}"""
    out = {}
    try:
        if WIN:
            ctypes, wt, k, PE, _ = _win()
            snap = k.CreateToolhelp32Snapshot(2, 0)
            if not snap or snap == ctypes.c_void_p(-1).value:
                return out
            try:
                e = PE(); e.dwSize = ctypes.sizeof(PE)
                go = k.Process32FirstW(snap, ctypes.byref(e))
                while go:
                    out[e.pid] = e.ppid
                    go = k.Process32NextW(snap, ctypes.byref(e))
            finally:
                k.CloseHandle(snap)
        else:
            for p in os.listdir("/proc"):
                if p.isdigit():
                    try:
                        with open(f"/proc/{p}/stat") as f:
                            out[int(p)] = int(f.read().rsplit(")", 1)[1].split()[1])
                    except (OSError, IndexError, ValueError):
                        continue
    except Exception:
        pass
    return out


def tree(root, table):
    """root 와 그 아래 프로세스 전부 (순환이 있어도 안전)"""
    kids = {}
    for p, pp in table.items():
        kids.setdefault(pp, []).append(p)
    seen, todo = [], [root]
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.append(p); todo += kids.get(p, [])
    return seen


def measure(pid):
    """(메모리 바이트, 지금까지 쓴 CPU 초, 켜진 시각 epoch 초) 또는 None"""
    try:
        if WIN:
            ctypes, wt, k, _, MEM = _win()
            h = k.OpenProcess(0x1000, False, pid)                 # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return None
            try:
                m = MEM(); m.cb = ctypes.sizeof(MEM)
                if not k.K32GetProcessMemoryInfo(h, ctypes.byref(m), m.cb):
                    return None
                ft = [wt.FILETIME() for _ in range(4)]
                if not k.GetProcessTimes(h, *[ctypes.byref(x) for x in ft]):
                    return None
                v = [(x.dwHighDateTime << 32 | x.dwLowDateTime) / 1e7 for x in ft]
                return min(m.ws, m.private), v[2] + v[3], v[0] - 11644473600
            finally:
                k.CloseHandle(h)
        with open(f"/proc/{pid}/stat") as f:
            s = f.read().rsplit(")", 1)[1].split()
        hz = os.sysconf("SC_CLK_TCK")
        with open("/proc/stat") as f:
            boot = next(int(line.split()[1]) for line in f if line.startswith("btime"))
        return int(s[21]) * os.sysconf("SC_PAGE_SIZE"), (int(s[11]) + int(s[12])) / hz, boot + int(s[19]) / hz
    except Exception:
        return None
