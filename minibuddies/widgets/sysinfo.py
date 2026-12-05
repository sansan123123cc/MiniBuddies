"""컴퓨터 상태: CPU · 메모리 · GPU · 화면 FPS · 배터리 (윈도우 기본 기능만, 따로 깔 것 없음).

- CPU: GetSystemTimes 두 번 사이 차이
- 메모리: GlobalMemoryStatusEx
- GPU: 성능 카운터 "\\GPU Engine(*engtype_3D)\\Utilization Percentage" 합 (PDH)
- 화면 FPS: DwmGetCompositionTimingInfo 의 그린 장 수 차이 (창 모드 게임·영상이면 그 게임 FPS 와 거의 같음,
  전체화면 독점 게임은 못 잼 → '—')
윈도우가 아니면 None.
"""

import ctypes
import sys
import time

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

    # 화면 FPS (DWM 이 1초에 그린 장 수)
    def fps(self):
        if not WIN:
            return None

        class UR(ctypes.Structure):
            _pack_ = 1
            _fields_ = [("num", ctypes.c_uint32), ("den", ctypes.c_uint32)]

        class TI(ctypes.Structure):
            _pack_ = 1                                     # dwmapi.h 구조체는 1바이트 정렬
            _fields_ = [("cbSize", ctypes.c_uint32), ("rateRefresh", UR), ("qpcRefreshPeriod", ctypes.c_uint64),
                        ("rateCompose", UR), ("qpcVBlank", ctypes.c_uint64), ("cRefresh", ctypes.c_uint64),
                        ("cDXRefresh", ctypes.c_uint32), ("qpcCompose", ctypes.c_uint64), ("cFrame", ctypes.c_uint64),
                        ("cDXPresent", ctypes.c_uint32), ("cRefreshFrame", ctypes.c_uint64), ("cFrameSubmitted", ctypes.c_uint64),
                        ("cDXPresentSubmitted", ctypes.c_uint32), ("cFrameConfirmed", ctypes.c_uint64),
                        ("cDXPresentConfirmed", ctypes.c_uint32), ("cRefreshConfirmed", ctypes.c_uint64),
                        ("cDXRefreshConfirmed", ctypes.c_uint32), ("cFramesLate", ctypes.c_uint64),
                        ("cFramesOutstanding", ctypes.c_uint32), ("cFrameDisplayed", ctypes.c_uint64),
                        ("qpcFrameDisplayed", ctypes.c_uint64), ("cRefreshFrameDisplayed", ctypes.c_uint64),
                        ("cFrameComplete", ctypes.c_uint64), ("qpcFrameComplete", ctypes.c_uint64),
                        ("cFramePending", ctypes.c_uint64), ("qpcFramePending", ctypes.c_uint64),
                        ("cFramesDisplayed", ctypes.c_uint64), ("cFramesComplete", ctypes.c_uint64),
                        ("cFramesPending", ctypes.c_uint64), ("cFramesAvailable", ctypes.c_uint64),
                        ("cFramesDropped", ctypes.c_uint64), ("cFramesMissed", ctypes.c_uint64),
                        ("cRefreshNextDisplayed", ctypes.c_uint64), ("cRefreshNextPresented", ctypes.c_uint64),
                        ("cRefreshesDisplayed", ctypes.c_uint64), ("cRefreshesPresented", ctypes.c_uint64),
                        ("cRefreshStarted", ctypes.c_uint64), ("cPixelsReceived", ctypes.c_uint64),
                        ("cPixelsDrawn", ctypes.c_uint64), ("cBuffersEmpty", ctypes.c_uint64)]
        t = TI(); t.cbSize = ctypes.sizeof(TI)
        try:
            if ctypes.windll.dwmapi.DwmGetCompositionTimingInfo(None, ctypes.byref(t)) != 0:
                return None
        except Exception:
            return None
        now = time.time()
        self._diag(t, now)
        prev, self.prev_frames = self.prev_frames, (now, t.cFrame)
        if not prev or now - prev[0] < 0.2:
            return None
        if t.cFrame <= prev[1]:
            self.fps_zero = getattr(self, "fps_zero", 0) + 1
            return None if self.fps_zero > 2 else 0.0       # 계속 0 이면 이 PC 에선 못 잼 → '—'
        self.fps_zero = 0
        return max(0.0, (t.cFrame - prev[1]) / (now - prev[0]))

    def _diag(self, t, now):
        """처음 몇 번: DWM 값들이 1초에 얼마나 느는지 기록 (FPS 를 어느 값으로 잴지 찾는 용)"""
        n = getattr(self, "_dn", 0)
        if n > 6:
            return
        self._dn = n + 1
        keys = ("cRefresh", "cDXRefresh", "cFrame", "cDXPresent", "cFrameSubmitted", "cFrameConfirmed", "cFrameDisplayed",
                "cFramesDisplayed", "cFrameComplete", "cFramesComplete", "cRefreshesPresented", "cRefreshStarted", "cPixelsDrawn")
        cur = {k: getattr(t, k) for k in keys}
        old = getattr(self, "_dprev", None); self._dprev = (now, cur)
        if old:
            dtm = now - old[0]
            try:
                import os
                from minibuddies.runtime import BASE
                with open(os.path.join(BASE, "widget_diag.log"), "a", encoding="utf-8") as f:
                    f.write(time.strftime("%H:%M:%S ") + " ".join(f"{k}={(cur[k] - old[1][k]) / dtm:.1f}" for k in keys) + "\n")
            except Exception:
                pass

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
