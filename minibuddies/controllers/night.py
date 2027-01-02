"""잘 자 — 밤 마무리 (기획안 13탄).

'자러 갈게' → 카드(빠뜨린 출석 · 받는 중인 것 · 펫이 할 일 · 컴퓨터는) → [잘 자] → 정리 → 기다림 → 60초 → 끄기/절전 → 다음 날 '밤사이 한 장'
- 끝난 것: 받는 중 표시 파일이 사라지고 1분 / 고른 프로그램이 꺼지거나 5분 동안 거의 안 움직임 / 지켜보던 것(18탄)이 다 끝남. 최대 8시간
- 끄기는 윈도우 정상 종료(강제로 안 끔) — 저장 안 한 문서가 막으면 안 꺼짐. 원격 접속 중이면 켜 둠, 배터리 20% 아래면 절전
- 취소: 60초 세는 동안 마우스·키보드를 만지면 바로. 기다리는 동안 다시 앉아서 쓰면 펫이 물어봄
- 먼저 묻기: 새벽 2시 뒤, 게임이 끝났을 때(또는 그냥 앉아 있을 때) 하루 한 번. 사흘 내리 [10분만 더]면 일주일 쉼
cfg["night"] = {how, do {wall, sleep, update}, ask, asked 날짜, more [날짜], rest 시각, note {...}}
"""

import datetime
import subprocess
import sys
import time

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from minibuddies import winwatch as ww
from minibuddies.controllers.gameside import tone
from minibuddies.ui import theme as th

WAIT_MAX, GRACE, FILE_CALM, IDLE_CALM = 8 * 3600, 60, 60, 300
HOWS = (("sleep", "절전"), ("off", "끄기"), ("keep", "그냥 두기"))
DO = (("wall", "배경 멈추고 노래 끄기"), ("sleep", "펫 재우기"), ("update", "받아 둔 업데이트 켜기"))
QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;color:#4a3a44;background:transparent;}
QFrame#card{background:#fffafc;border:2px solid #e86a9b;border-radius:18px;} QFrame#box{background:#ffffff;border:1px solid #f3c6d8;border-radius:12px;}
QLabel#h{font-size:13pt;font-weight:bold;} QLabel#s{color:#7d6573;font-size:9pt;} QLabel#g{color:#c23f72;font-weight:bold;font-size:9pt;} QLabel#big{font-size:15pt;font-weight:bold;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:10px;padding:6px 13px;} QPushButton:hover{background:#f7cfe0;}
QPushButton#pri{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;padding:8px 18px;}
QPushButton:checked{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}
QComboBox{background:#ffffff;border:1px solid #f3c6d8;border-radius:8px;padding:4px 8px;} QComboBox::drop-down{border:none;width:18px;}
"""


def check_qss():
    """체크 네모 (바탕을 비운 창에선 윈도우 기본 네모가 안 보임)"""
    import os
    import tempfile
    from minibuddies.ui.dialogs.settings.dialog import settings_qss
    settings_qss()                                          # 체크 그림을 한 번 만들어 둠
    ck = os.path.join(tempfile.gettempdir(), "minibuddies_check.png").replace("\\", "/")
    return ("QCheckBox{spacing:8px;} QCheckBox::indicator{width:15px;height:15px;border:1.5px solid #c9a9b8;border-radius:5px;background:#ffffff;}"
            "QCheckBox::indicator:checked{background:#cf3f76;border-color:#cf3f76;image:url(%s);}" % ck)


def remote():
    """원격으로 접속해서 쓰는 중"""
    if sys.platform != "win32":
        return False
    import ctypes
    return bool(ctypes.windll.user32.GetSystemMetrics(0x1000))


def battery():
    """배터리로 쓰는 중이면 남은 %, 아니면 None"""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        class S(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("sys", ctypes.c_ubyte), ("a", ctypes.c_ulong), ("b", ctypes.c_ulong)]
        s = S(); ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
        return s.pct if s.ac == 0 and s.pct <= 100 else None
    except Exception:
        return None


def power(how):
    """진짜로 끄거나 재움 (강제 아님)"""
    if sys.platform != "win32":
        return
    if how == "off":
        subprocess.Popen(["shutdown", "/s", "/t", "0"], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    else:
        import ctypes
        ctypes.windll.powrprof.SetSuspendState(0, 0, 0)


class Wait:
    """기다릴 것 하나"""

    def __init__(self, kind, name, key=None):
        self.kind, self.name, self.key, self.calm, self.last, self.done = kind, name, key, None, None, None

    def look(self, now, W, jobs):
        if self.done:
            return True
        if self.kind == "file":
            ok, need = not any(p in self.key for p, _n in W.downloads()), FILE_CALM
        elif self.kind == "job":
            ok, need = not any(id(j) == self.key for j in jobs), 0
        else:
            c = W.cpu_secs(self.key)
            if c is None:
                self.done = now; return True
            old, self.last = self.last, (now, c)
            if old is None or now <= old[0]:
                return False
            ok, need = (c - old[1]) / (now - old[0]) < .05, IDLE_CALM
        self.calm = (self.calm or now) if ok else None
        if self.calm is not None and now - self.calm >= need:
            self.done = now
        return bool(self.done)


class Card(QWidget):
    def __init__(self, app, center=True):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.app, self.center, self._drag = app, center, None
        self.setAttribute(Qt.WA_TranslucentBackground); self.setStyleSheet(QSS + check_qss()); self.setFixedWidth(th.px(430))
        v = QVBoxLayout(self); v.setContentsMargins(4, 4, 4, 4); f = QFrame(); f.setObjectName("card"); v.addWidget(f)
        self.v = QVBoxLayout(f); self.v.setContentsMargins(18, 16, 18, 16); self.v.setSpacing(9)

    @staticmethod
    def lab(t, n=""):
        w = QLabel(t); w.setObjectName(n); w.setWordWrap(True); return w

    @staticmethod
    def btn(t, fn, pri=False, check=False):
        b = QPushButton(t); b.setObjectName("pri" if pri else ""); b.setCheckable(check); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c=False: fn()); return b

    def head(self, h, s=""):
        r = QHBoxLayout(); c = QVBoxLayout(); c.setSpacing(0); c.addWidget(self.lab(h, "h")); s and c.addWidget(self.lab(s, "s")); r.addLayout(c, 1); r.addWidget(self.btn("✕", self.close), 0, Qt.AlignTop); self.v.addLayout(r)

    def box(self, title):
        f = QFrame(); f.setObjectName("box"); v = QVBoxLayout(f); v.setContentsMargins(12, 9, 12, 9); v.setSpacing(5); v.addWidget(self.lab(title, "g")); self.v.addWidget(f); return v

    def pop(self, focus=True):
        self.layout().activate(); self.adjustSize()
        g = (QApplication.screenAt(self.app.buddies[0].geometry().center()) if self.app.buddies else None) or QApplication.primaryScreen(); g = g.availableGeometry()
        self.move(g.center().x() - self.width() // 2, g.center().y() - self.height() // 2 if self.center else g.bottom() - self.height() - 40)
        self.show(); self.raise_()
        if focus:
            self.activateWindow()

    def mousePressEvent(self, e):
        self._drag = e.globalPos() - self.pos()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPos() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()


class NightController:
    night = None                     # 기다리는 중: {t0, how, wait [Wait], left, slept, paused, used}
    night_win = None

    def night_cfg(self):
        c = self.cfg.get("night")
        if not isinstance(c, dict):
            c = self.cfg["night"] = {}
        c.setdefault("how", "sleep"); c.setdefault("do", {k: True for k, _n in DO}); c.setdefault("ask", True)
        return c

    def night_start(self):
        self.nt_ = QTimer(timeout=self.night_tick); self.nt_.setInterval(1000)
        QTimer.singleShot(15000, self.night_note)
        self._night_idle = 0

    # ── 카드 ──
    def night_open(self, b=None):
        old = self.night_win
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass
        b = b if b in self.buddies else self.brief_pet(); c = self.night_cfg()
        w = self.night_win = Card(self); char = b.char if b else ""
        w.head(tone(char, "이제 자는 거야?", "이제 주무실 거예요?"), tone(char, "나머지는 내가 정리할게", "나머지는 제가 정리할게요"))
        left = self.attend_sites(True) if self.attend_cfg()["on"] else []
        waits = []
        fs = ww.downloads()
        if fs:
            waits.append(Wait("file", f"받는 것 {len(fs)}개", [p for p, _n in fs]))
        waits += [Wait("job", j.name, id(j)) for j in getattr(self, "jobs", [])]
        try:
            from minibuddies.controllers.quickdo import EXE_NAME
            waits += [Wait("prog", f"{EXE_NAME.get(n.lower()) or n.rsplit('.', 1)[0]} (CPU {u}%)", p) for n, p, u in ww.busy(3)]
        except Exception as e:
            self.ask_log(f"night: {e}")
        if left:
            v = w.box("자기 전에"); r = QHBoxLayout(); r.addWidget(w.lab("📅 출석 아직 안 했어요: " + ", ".join(s["name"] for s in left)), 1); r.addWidget(w.btn("지금 하기", lambda: (w.close(), self.attend_start()))); v.addLayout(r)
        picks = []
        if waits:
            v = w.box("이것들이 끝나면")
            for i, x in enumerate(waits):
                ck = QCheckBox(x.name); ck.setChecked(x.kind != "prog"); v.addWidget(ck); picks.append((ck, x))
        v = w.box(tone(char, "내가 할 일", "제가 할 일")); dos = {}
        for k, name in DO:
            if k == "update" and not getattr(self, "upd_ready", None) or k == "wall" and not (self.wcfg().get("on") or getattr(self, "music_on", None)):
                continue
            dos[k] = QCheckBox(name); dos[k].setChecked(bool(c["do"].get(k, True))); v.addWidget(dos[k])
        v = w.box("컴퓨터는"); r = QHBoxLayout(); seg = {}; v.addLayout(r)
        note = w.lab("", "s")

        def pick(h):
            for k, x in seg.items():
                x.setChecked(k == h)
            note.setText({"off": "저장 안 한 것이 있으면 꺼지지 않고 기다려요", "sleep": "아침에 바로 켜지고 창이 그대로예요", "keep": "켜 둘게요"}[h] if not remote() else "원격으로 접속 중이라 켜 둬야 해요")
            wake.setEnabled(h == "keep"); wake.setToolTip("" if h == "keep" else "꺼져 있거나 자는 컴퓨터는 깨울 수 없어요")
        for k, name in HOWS:
            seg[k] = w.btn(name, lambda k=k: pick(k), check=True); r.addWidget(seg[k], 1)
        v.addWidget(note); r = QHBoxLayout(); r.addWidget(QLabel("내일 깨우기")); wake = QComboBox(); wake.addItem("안 깨움", "")
        for t in ("07:00", "08:00", "09:00", "10:00", "11:00", "12:30", "15:00", "18:00"):
            wake.addItem(t, t)
        r.addWidget(wake); r.addStretch(1); v.addLayout(r); pick("keep" if remote() else c["how"])
        r = QHBoxLayout(); r.addStretch(1); r.addWidget(w.btn("10분만 더", lambda: self.night_more(w)))

        def good():
            how = next(k for k, x in seg.items() if x.isChecked())
            c["how"] = how; c["do"].update({k: x.isChecked() for k, x in dos.items()}); w.close()
            self.night_go(how, [x for ck, x in picks if ck.isChecked()], {k for k, x in dos.items() if x.isChecked()}, wake.currentData() if how == "keep" else "")
        g = w.btn("잘 자 🌙", good, True); r.addWidget(g); w.v.addLayout(r)
        w.pop(); g.setFocus()
        self.ask_log(f"night: 카드 (기다릴 것 {len(waits)})")

    def night_more(self, w):
        w.close(); c = self.night_cfg(); d = datetime.date.today().isoformat()
        m = [x for x in c.get("more", []) if x != d][-4:] + [d]; c["more"] = m
        days = [datetime.date.fromisoformat(x) for x in m]
        if len(days) >= 3 and (days[-1] - days[-3]).days == 2:                       # 사흘 내리 미뤘으면 일주일 쉼
            c["rest"] = time.time() + 7 * 86400
        self.save_cfg(); QTimer.singleShot(600000, lambda: self.night_open() if self.night is None and not self.game_busy() else None)

    # ── 정리하고 기다리기 ──
    def night_go(self, how, waits, dos, wake=""):
        now = time.time(); n = self.night = {"t0": now, "how": how, "wait": waits, "left": None, "slept": False, "paused": False, "used": 0, "update": "update" in dos}
        if "wall" in dos:
            if self.wcfg().get("on") and not getattr(self, "wall_paused", False):
                self.wall_pause_all(True); n["paused"] = True
            if getattr(self, "music_on", None):
                self.stop_music(say=False)
        if "sleep" in dos and not self.cfg.get("sleep_mode"):
            self.set_sleep(True); n["slept"] = True
        if wake:
            self.add_reminder("일어날 시간!", at=wake)
        self.night_cfg()["note"] = {"t0": now, "how": how, "done": [], "names": [w.name for w in waits], "off": None, "why": ""}
        self.save_cfg()
        b = self.brief_pet()
        if b:
            names = ", ".join(w.name.split(" (")[0] for w in waits[:3]); what = dict(HOWS)[how]
            b.say(tone(b.char, "잘 자!", "잘 자요!") + ("" if how == "keep" else tone(b.char, f" {names} 끝나면 {'끌게' if how == 'off' else '재울게'}", f" {names} 끝나면 {'끌게요' if how == 'off' else '재울게요'}") if waits else tone(b.char, f" 곧 {what} 할게", f" 곧 {what} 할게요")), 200, force=True)
        self.ask_log(f"night: 잘 자 ({how}, 기다림 {len(waits)})")
        if "update" in dos and getattr(self, "upd_ready", None) and how == "keep" and not waits:
            QTimer.singleShot(5000, lambda: self.upd_install("밤 마무리"))
        if how == "keep":
            self.night = None if not waits else n
        if self.night:
            self.nt_.start()

    def night_tick(self):
        n = self.night
        if not n:
            self.nt_.stop(); return
        now = time.time(); idle = self.idle_seconds(); note = self.night_cfg().get("note") or {}
        if n["left"] is not None:                                             # 60초 세는 중
            if idle < 1.5 and now - n["count0"] > 1.5:
                self.night_cancel(); return
            n["left"] = max(0, int(GRACE - (now - n["count0"]))); self.night_lab.setText(f"{n['left']}초 뒤에 {'끌게요' if n['how'] == 'off' else '절전할게요'}")
            if n["left"] <= 0:
                self.night_off()
            return
        if now - n["t0"] > 60:                                                # 다시 앉아서 쓰고 있으면 물어봄
            n["used"] = n["used"] + 1 if idle < 2 else max(0, n["used"] - 1)
            if idle > 120:
                n["asked"] = False
            if n["used"] > 25 and not n.get("asked"):
                n["asked"], n["used"] = True, 0; b = self.brief_pet()
                if b:
                    self.force_say(b, tone(b.char, "아직 안 자? 끄는 거 그만둘까?", "아직 안 자요? 끄는 거 그만둘까요?"), None, raw=True); self.say_buttons(b, [("그만두기", self.night_cancel), ("아니, 곧 잘 거야", lambda: None)])
        if int(now - n["t0"]) % 2:
            return
        for w in n["wait"]:
            was = w.done
            if w.look(now, ww, getattr(self, "jobs", [])) and not was:
                note.setdefault("done", []).append([w.name.split(" (")[0], now]); self.save_cfg()
        if now - n["t0"] > WAIT_MAX:
            note["why"] = "여덟 시간이 지나도 안 끝나서 켜 뒀어요"; self.night_end(); return
        if all(w.done for w in n["wait"]) and (n["wait"] or now - n["t0"] > 8):
            if n["how"] == "keep":
                self.night_end(); return
            if remote():
                note["why"] = "원격으로 접속 중이라 켜 뒀어요"; self.night_end(); return
            if idle < 20 and n["wait"]:                                       # 마침 쓰고 있으면 손을 뗄 때까지
                return
            self.night_count()

    def night_count(self):
        n = self.night; n["left"], n["count0"] = GRACE, time.time()
        b = battery()
        if b is not None and b < 20:
            n["how"] = "sleep"
        w = self.night_win = Card(self, center=False); self.night_lab = w.lab("", "big"); self.night_lab.setAlignment(Qt.AlignCenter); w.v.addWidget(self.night_lab)
        s = w.lab("마우스나 키보드를 만지면 그만둬요", "s"); s.setAlignment(Qt.AlignCenter); w.v.addWidget(s)
        r = QHBoxLayout(); r.addStretch(1); r.addWidget(w.btn("그만두기", self.night_cancel)); r.addWidget(w.btn("지금 바로", self.night_off, True)); r.addStretch(1); w.v.addLayout(r)
        self.night_lab.setText(f"{GRACE}초 뒤에 {'끌게요' if n['how'] == 'off' else '절전할게요'}"); w.pop(focus=False); self.nt_.start()

    def _night_back(self):
        """배경·펫을 원래대로"""
        n, self.night = self.night, None; self.nt_.stop()
        if self.night_win is not None:
            try:
                self.night_win.close()
            except RuntimeError:
                pass
        if n and n["paused"]:
            self.wall_pause_all(False)
        if n and n["slept"]:
            self.set_sleep(False)
        return n

    def night_cancel(self):
        self._night_back(); self.night_cfg().pop("note", None); self.save_cfg(); b = self.brief_pet()
        if b:
            b.say(tone(b.char, "알았어, 안 끌게!", "알겠어요, 안 끌게요!"), 150, force=True)
        self.ask_log("night: 그만둠")

    def night_end(self):
        """끄지 않고 끝 (그냥 두기 · 못 끔)"""
        n = self.night
        if n:                                                                 # 펫은 아침에 사람이 올 때까지 계속 잠
            self.night = None; self.nt_.stop(); self._night_keep = n
            if n.get("update") and getattr(self, "upd_ready", None):
                QTimer.singleShot(5000, lambda: self.upd_install("밤 마무리"))
        self.save_cfg(); self.ask_log("night: 켜 둔 채 끝")

    def night_off(self):
        n = self._night_back(); note = self.night_cfg().setdefault("note", {"t0": time.time(), "done": []})
        note["off"] = time.time(); note["how"] = n["how"]; self.boots_alive(); self.save_cfg()
        self.ask_log(f"night: {n['how']}")
        power(n["how"])
        if n["how"] == "off":
            QTimer.singleShot(180000, self._night_stuck)
        elif n.get("update") and getattr(self, "upd_ready", None):
            QTimer.singleShot(4000, lambda: self.upd_install("밤 마무리"))           # 깨어나자마자 새 버전으로 (밤사이 한 장은 다시 켜진 뒤에)
        else:
            QTimer.singleShot(60000, self.night_note)                          # 절전에서 깨어나면 여기서부터 이어짐

    def _night_stuck(self):
        """3분이 지나도 켜져 있음 = 저장 안 한 것이 막음"""
        note = self.night_cfg().get("note")
        if note and note.get("off"):
            note["off"] = None; note["why"] = "저장 안 한 것이 있어서 못 껐어요"; self.save_cfg(); self.night_note()

    def night_done(self, name):
        """지켜보던 것이 끝남 (18탄이 부름)"""
        note = self.night_cfg().get("note")
        if note and self.night is None and name not in [d[0] for d in note.get("done", [])]:
            note.setdefault("done", []).append([name, time.time()]); self.save_cfg()

    # ── 다음 날 ──
    def night_note(self):
        """밤사이 한 장: 자리에 돌아왔을 때 한 번"""
        note = self.night_cfg().get("note")
        if not note or self.night is not None:
            return
        now = time.time(); ok = now - float(note.get("t0") or 0) > (3600 if not note.get("off") else 60)
        if not ok or self.idle_seconds() > 30 or self.game_busy() or self.brief_pet() is None:
            QTimer.singleShot(20000, self.night_note); return
        k = getattr(self, "_night_keep", None)
        if k:
            self._night_keep = None; self.night = k; self._night_back()
        self.night_cfg().pop("note", None); self.save_cfg()
        clock = lambda t: datetime.datetime.fromtimestamp(t).strftime("%H:%M")
        done = note.get("done") or []; left = [x.split(" (")[0] for x in note.get("names", []) if x.split(" (")[0] not in [d[0] for d in done]]
        rows = ([f"⚠ {note['why']}"] if note.get("why") else []) + ([f"⚠ 아직 안 끝난 것: {', '.join(left)}"] if left else []) + [f"✓ {clock(t)} {n} 끝남" for n, t in done]
        if note.get("off"):
            rows.append(f"🌙 {clock(note['off'])} {'컴퓨터 끔' if note.get('how') == 'off' else '절전'}")
        if not rows:
            return
        b = self.brief_pet(); h = datetime.datetime.now().hour
        w = self.night_win = Card(self); hi = ("좋은 아침", "좋은 아침이에요") if 5 <= h < 12 else ("잘 잤어?", "잘 잤어요?")
        w.head(tone(b.char, *hi), "밤사이 있었던 일")
        for r in rows:
            w.v.addWidget(w.lab(r))
        r = QHBoxLayout(); r.addStretch(1)
        if any(n.startswith("받는 것") for n, _t in done):
            from PyQt5.QtCore import QStandardPaths, QUrl
            from PyQt5.QtGui import QDesktopServices
            r.addWidget(w.btn("받은 폴더 열기", lambda: (w.close(), QDesktopServices.openUrl(QUrl.fromLocalFile(QStandardPaths.writableLocation(QStandardPaths.DownloadLocation))))))
        r.addWidget(w.btn("확인", w.close, True)); w.v.addLayout(r); w.pop(focus=False)
        self.inbox_add("remind", b, "밤사이: " + " / ".join(rows)); b.set("wave", 90) if b.surface else None

    # ── 먼저 묻기 ──
    def night_minute(self):
        """1분마다: 새벽 2시 뒤 하루 한 번"""
        c = self.night_cfg(); now = datetime.datetime.now(); busy = self.game_busy(); was, self._night_busy = getattr(self, "_night_busy", False), busy
        self._night_sit = 0 if busy else getattr(self, "_night_sit", 0) + 1
        if not c["ask"] or self.night or not 2 <= now.hour < 5 or busy or c.get("asked") == now.date().isoformat() or time.time() < float(c.get("rest") or 0) \
                or self.idle_seconds() > 90 or self.quiet_now == "meet" or getattr(self, "focus_phase", None) == "work" or not (was or self._night_sit > 30):
            return
        b = self.brief_pet()
        if b is None or (b.bubble and b.bubble.sticky):
            return
        c["asked"] = now.date().isoformat(); self.save_cfg()
        self.force_say(b, tone(b.char, "벌써 새벽이야. 슬슬 잘까?", "벌써 새벽이에요. 슬슬 잘까요?"), None, raw=True)
        self.say_buttons(b, [("자러 갈래", lambda: self.night_open(b)), ("10분만 더", lambda: self.night_more(_Nope())), ("오늘은 안 물어봐도 돼", lambda: None)])


class _Nope:
    def close(self):
        pass
