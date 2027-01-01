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


def _win_all():
    """{pid: (파일 이름, 메모리 바이트)} 를 한 번에 — 작업 관리자가 쓰는 길이라 열 수 없는 시스템 프로그램까지 나옴 (못 하면 빈 값)"""
    import ctypes
    from ctypes import wintypes as wt

    class US(ctypes.Structure):
        _fields_ = [("len", wt.USHORT), ("max", wt.USHORT), ("buf", ctypes.c_void_p)]

    class SPI(ctypes.Structure):
        _fields_ = [("next", wt.ULONG), ("threads", wt.ULONG), ("ws_private", ctypes.c_longlong), ("hard", wt.ULONG), ("hwm", wt.ULONG),
                    ("cycles", ctypes.c_ulonglong), ("created", ctypes.c_longlong), ("user", ctypes.c_longlong), ("kernel", ctypes.c_longlong),
                    ("name", US), ("pri", wt.LONG), ("pid", ctypes.c_void_p)]
    nt = ctypes.WinDLL("ntdll")
    nt.NtQuerySystemInformation.argtypes = [wt.ULONG, ctypes.c_void_p, wt.ULONG, ctypes.POINTER(wt.ULONG)]
    nt.NtQuerySystemInformation.restype = ctypes.c_ulong
    size, need = 1 << 20, wt.ULONG(0)
    for _ in range(6):
        buf = ctypes.create_string_buffer(size)
        st = nt.NtQuerySystemInformation(5, buf, size, ctypes.byref(need))         # SystemProcessInformation
        if st == 0:
            break
        if st != 0xC0000004:                                                       # STATUS_INFO_LENGTH_MISMATCH: 더 크게
            return {}
        size = max(size * 2, need.value + 65536)
    else:
        return {}
    out, at = {}, 0
    while True:
        p = SPI.from_buffer(buf, at)
        nm = ctypes.wstring_at(p.name.buf, p.name.len // 2) if p.name.buf and p.name.len else ""
        if p.pid:
            out[int(p.pid)] = (nm, max(0, p.ws_private))
        if not p.next or at + p.next >= size:
            return out
        at += p.next


def names():
    """{pid: 프로그램 파일 이름}"""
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
                    out[e.pid] = e.exe
                    go = k.Process32NextW(snap, ctypes.byref(e))
            finally:
                k.CloseHandle(snap)
        else:
            for p in os.listdir("/proc"):
                if p.isdigit():
                    try:
                        with open(f"/proc/{p}/comm") as f:
                            out[int(p)] = f.read().strip()
                    except OSError:
                        continue
    except Exception:
        pass
    return out


def ram():
    """(전체 바이트, 쓰는 중 바이트) — 못 재면 (0, 0)"""
    try:
        if WIN:
            ctypes, wt, k, _, _m = _win()

            class MS(ctypes.Structure):
                _fields_ = [("len", wt.DWORD), ("load", wt.DWORD)] + [(n, ctypes.c_ulonglong) for n in ("total", "avail", "a", "b", "c", "d", "e")]
            s = MS(); s.len = ctypes.sizeof(MS)
            return (s.total, s.total - s.avail) if k.GlobalMemoryStatusEx(ctypes.byref(s)) else (0, 0)
        with open("/proc/meminfo") as f:
            m = {a.split(":")[0]: int(a.split()[1]) * 1024 for a in f if ":" in a}
        return m["MemTotal"], m["MemTotal"] - m["MemAvailable"]
    except Exception:
        return 0, 0


def top_memory(mine=(), n=5):
    """메모리 많이 쓰는 프로그램 [(파일 이름, 바이트)] 큰 것부터 n개 + 못 잰 개수. mine = 펫이 띄운 pid 들 → '' 이름으로 한데 모음"""
    total, miss, mine = {}, 0, set(mine)
    try:
        every = _win_all() if WIN else {}
    except Exception:
        every = {}
    for pid, name in ({p: v[0] for p, v in every.items()} or names()).items():
        if pid in (0, 4):
            continue
        m = (every[pid][1],) if every else measure(pid)
        if m is None:
            miss += 1; continue
        k = "" if pid in mine else name
        total[k] = total.get(k, 0) + m[0]
    top = sorted(total.items(), key=lambda x: -x[1])
    out = top[:n]
    if "" in total and not any(k == "" for k, _v in out):            # 펫은 순위 밖이어도 보여 줌
        out.append(("", total[""]))
    return out, miss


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
