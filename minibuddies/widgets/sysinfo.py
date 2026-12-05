"""컴퓨터 상태: CPU · 메모리 · GPU · 화면 FPS · 배터리 (윈도우 기본 기능만, 따로 깔 것 없음).

- CPU: GetSystemTimes 두 번 사이 차이
- 메모리: GlobalMemoryStatusEx
- GPU: 성능 카운터 "\\GPU Engine(*engtype_3D)\\Utilization Percentage" 합 (PDH)
- FPS: 아직 못 잼 ('—') — 관리자 권한 도구(PresentMon)가 필요
윈도우가 아니면 None.
"""

import ctypes
import sys

WIN = sys.platform == "win32"


class _FT(ctypes.Structure):
    _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]


def _ft(f):
    return (f.hi << 32) | f.lo


class SysInfo:
    def __init__(self):
        self.prev_cpu = None
        self.prev_frames = None
        self.pdh_q = None
        self.pdh_c = None
        self.gpu_ok = None

    # CPU %
    def cpu(self):
        if not WIN:
            return None
        i, k, u = _FT(), _FT(), _FT()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
            return None
        idle, total = _ft(i), _ft(k) + _ft(u)
        prev, self.prev_cpu = self.prev_cpu, (idle, total)
        if not prev or total == prev[1]:
            return None
        return max(0.0, min(100.0, 100.0 * (1 - (idle - prev[0]) / (total - prev[1]))))

    # 메모리 (쓴 %, 쓴 GB, 전체 GB)
    def mem(self):
        if not WIN:
            return None

        class MS(ctypes.Structure):
            _fields_ = [("len", ctypes.c_uint32), ("load", ctypes.c_uint32), ("total", ctypes.c_uint64),
                        ("avail", ctypes.c_uint64), ("tp", ctypes.c_uint64), ("ap", ctypes.c_uint64),
                        ("tv", ctypes.c_uint64), ("av", ctypes.c_uint64), ("ae", ctypes.c_uint64)]
        m = MS(); m.len = ctypes.sizeof(MS)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return None
        used = (m.total - m.avail) / 2 ** 30
        return m.load, used, m.total / 2 ** 30

    # GPU % (3D 엔진 사용률 합)
    def gpu(self):
        if not WIN or self.gpu_ok is False:
            return None
        try:
            pdh = ctypes.windll.pdh
            if self.pdh_q is None:
                q = ctypes.c_void_p(); c = ctypes.c_void_p()
                if pdh.PdhOpenQueryW(None, 0, ctypes.byref(q)) != 0:
                    self.gpu_ok = False; return None
                if pdh.PdhAddEnglishCounterW(q, "\\GPU Engine(*engtype_3D)\\Utilization Percentage", 0, ctypes.byref(c)) != 0:
                    self.gpu_ok = False; return None
                self.pdh_q, self.pdh_c = q, c
                pdh.PdhCollectQueryData(q)
                return None
            pdh.PdhCollectQueryData(self.pdh_q)

            class FMT(ctypes.Structure):
                _fields_ = [("status", ctypes.c_uint32), ("pad", ctypes.c_uint32), ("val", ctypes.c_double)]

            class ITEM(ctypes.Structure):
                _fields_ = [("name", ctypes.c_wchar_p), ("v", FMT)]
            size = ctypes.c_uint32(0); count = ctypes.c_uint32(0)
            PDH_FMT_DOUBLE = 0x200
            pdh.PdhGetFormattedCounterArrayW(self.pdh_c, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), None)
            if not size.value:
                return 0.0
            buf = (ctypes.c_byte * size.value)()
            if pdh.PdhGetFormattedCounterArrayW(self.pdh_c, PDH_FMT_DOUBLE, ctypes.byref(size), ctypes.byref(count), buf) != 0:
                return None
            items = ctypes.cast(buf, ctypes.POINTER(ITEM))
            per = {}
            for n in range(count.value):
                it = items[n]
                if it.v.status in (0, 1):                  # 프로세스·엔진마다 → 어댑터별 합, 가장 큰 어댑터
                    key = (it.name or "").split("_eng_")[0].split("_luid_")[-1][:40]
                    per[key] = per.get(key, 0.0) + it.v.val
            self.gpu_ok = True
            return max(0.0, min(100.0, max(per.values()))) if per else 0.0
        except Exception:
            self.gpu_ok = False
            return None

    # FPS: 윈도우가 DWM 값을 더 이상 진짜로 안 줘서(실제 PC 확인: 부를 때마다 1씩만 늘어남) 못 잼.
    # 게임 FPS 는 화면 그리기 기록(ETW)을 읽어야 하는데 관리자 권한이 있어야 함 → 다음에 PresentMon 연결로
    def fps(self):
        return None

    def battery(self):
        if not WIN:
            return None

        class SPS(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_byte), ("pct", ctypes.c_byte), ("sf", ctypes.c_byte),
                        ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]
        s = SPS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return None
        if s.flag & 128 or (s.pct & 0xFF) == 255:          # 배터리 없음 (데스크톱)
            return None
        return s.pct & 0xFF, s.ac == 1
