"""바탕화면 위젯 관리: 띄우기 · 저장 · 우클릭 메뉴 · 위젯마다 설정 창 · Ctrl+Alt+W(모두 잠그기/풀기).

cfg["widgets"] = {"on": True, "items": [위젯 한 줄 (minibuddies/widgets/desk.py 설명)], "hotkey": True}
"""

import datetime as dt
import uuid

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QMenu,
    QPlainTextEdit, QVBoxLayout,
)

from minibuddies.widgets import desk


class WidgetController:
    def wgcfg(self):
        w = self.cfg.setdefault("widgets", {})
        w.setdefault("on", True); w.setdefault("items", []); w.setdefault("hotkey", True)
        return w

    # ── 켜기 ──
    def widgets_boot(self):
        self.widget_wins = {}
        w = self.wgcfg()
        if w.get("on"):
            for it in w["items"]:
                self.widget_open(it)
        self.widget_t = QTimer(timeout=self.widgets_tick); self.widget_t.start(1000)
        self.widget_saver = QTimer(singleShot=True, timeout=self.save_cfg)
        self.widget_hotkey(lock_key=w.get("hotkey", True))        # Ctrl+Alt+G(게임 모드)는 늘, Ctrl+Alt+W 는 설정 따라

    def widgets_tick(self):
        for win in list(getattr(self, "widget_wins", {}).values()):
            try:
                win.tick()
            except Exception:
                pass

    def widget_open(self, item):
        old = self.widget_wins.pop(item["id"], None) if hasattr(self, "widget_wins") else None
        if old is not None:
            old.close(); old.deleteLater()
        try:
            win = desk.make(self, item)
        except Exception as e:
            self.ask_log("widget %s: %s" % (item.get("type"), e))
            return None
        if win is None:
            return None
        win.changed.connect(lambda _id: self.widget_saver.start(600))
        self.widget_wins[item["id"]] = win
        win.show()
        return win

    def widget_add(self, kind, mon=None):
        w = self.wgcfg()
        sc = next((s for s in QApplication.screens() if s.name() == mon), None) or QApplication.primaryScreen()
        g = sc.availableGeometry()
        dw, dh = desk.TYPES[kind][2]
        n = sum(1 for it in w["items"] if it.get("mon") == sc.name())
        item = {"id": uuid.uuid4().hex[:8], "type": kind, "mon": sc.name(), "x": g.width() - dw - 40 - (n % 3) * (dw + 16),
                "y": 40 + (n // 3) * 200, "w": dw, "h": dh, "theme": "pink", "opacity": 100, "scale": 100,
                "layer": "desk", "through": False, "lock": False, "opts": {}}
        w["items"].append(item); w["on"] = True
        self.save_cfg()
        self.widget_open(item)
        return item

    def widget_remove(self, iid):
        w = self.wgcfg()
        w["items"] = [it for it in w["items"] if it["id"] != iid]
        win = self.widget_wins.pop(iid, None)
        if win is not None:
            win.close(); win.deleteLater()
        self.save_cfg()

    def widget_item(self, iid):
        return next((it for it in self.wgcfg()["items"] if it["id"] == iid), None)

    def widget_set(self, iid, **kw):
        """설정 바꾸고 그 위젯 다시 그림"""
        it = self.widget_item(iid)
        if not it:
            return
        it.update(kw)
        self.save_cfg()
        if self.wgcfg().get("on"):
            self.widget_open(it)

    def widgets_show(self, on):
        w = self.wgcfg(); w["on"] = bool(on); self.save_cfg()
        for win in list(self.widget_wins.values()):
            win.close(); win.deleteLater()
        self.widget_wins = {}
        if on:
            for it in w["items"]:
                self.widget_open(it)

    def widgets_lock_all(self, lock=None):
        items = self.wgcfg()["items"]
        if lock is None:
            lock = not all(it.get("lock") for it in items)
        for it in items:
            it["lock"] = bool(lock)
        self.save_cfg()
        for it in items:
            win = self.widget_wins.get(it["id"])
            if win is not None:
                win.update()
        if items:
            self.usage_note("위젯을 모두 잠갔어 (Ctrl+Alt+W 로 다시 풀어)" if lock else "위젯 잠금을 풀었어 — 끌어서 옮기고 모서리로 크기 조절!", 4)
        return lock

    # ── Ctrl+Alt+W ──
    def widget_hotkey(self, lock_key=True):
        try:
            import ctypes
            from ctypes import wintypes
            from PyQt5.QtCore import QAbstractNativeEventFilter
            MOD_ALT, MOD_CONTROL, MOD_NOREPEAT, WM_HOTKEY, HK = 0x1, 0x2, 0x4000, 0x0312, 0x5711
            app = self
            keys = {HK: lambda: app.widgets_lock_all(), HK + 1: lambda: app.game_toggle()}     # Ctrl+Alt+W 위젯 잠금 · Ctrl+Alt+G 게임 모드
            ok = [k for k, ch in (((HK, "W"),) if lock_key else ()) + ((HK + 1, "G"),)
                  if ctypes.windll.user32.RegisterHotKey(None, k, MOD_ALT | MOD_CONTROL | MOD_NOREPEAT, ord(ch))]
            if not ok:
                return False

            class F(QAbstractNativeEventFilter):
                def nativeEventFilter(self, etype, msg):
                    try:
                        m = wintypes.MSG.from_address(int(msg))
                        if m.message == WM_HOTKEY and m.wParam in keys:
                            QTimer.singleShot(0, keys[m.wParam])
                            return True, 0
                    except Exception:
                        pass
                    return False, 0
            self._hk_filter = F()
            QApplication.instance().installNativeEventFilter(self._hk_filter)
            return True
        except Exception:
            return False

    # ── 위젯 우클릭 메뉴 ──
    def widget_menu(self, win, pos):
        it = win.item; iid = it["id"]
        m = QMenu()
        name = desk.TYPES.get(it["type"], (it["type"],))[0]
        a = m.addAction(f"{name} 위젯"); a.setEnabled(False)
        m.addAction("설정…", lambda: self.widget_settings(iid))
        m.addAction("잠금 풀기 (옮기기·크기)" if it.get("lock") else "잠그기 (안 움직이게)",
                    lambda: self.widget_set(iid, lock=not it.get("lock")))
        lm = m.addMenu("어디에 둘까")
        for k, lab in (("desk", "바탕화면 (다른 창 뒤)"), ("normal", "보통 창처럼"), ("top", "항상 맨 위")):
            act = lm.addAction(lab, lambda k=k: self.widget_set(iid, layer=k)); act.setCheckable(True); act.setChecked(it.get("layer", "desk") == k)
        tm = m.addMenu("색")
        for k, lab in desk.THEME_NAME.items():
            act = tm.addAction(lab, lambda k=k: self.widget_set(iid, theme=k)); act.setCheckable(True); act.setChecked(it.get("theme") == k)
        om = m.addMenu("투명도")
        for v in (100, 90, 75, 60, 45):
            act = om.addAction(f"{v}%", lambda v=v: self.widget_set(iid, opacity=v)); act.setCheckable(True); act.setChecked(it.get("opacity", 100) == v)
        sm = m.addMenu("글자 크기")
        for v in (80, 100, 120, 140):
            act = sm.addAction(f"{v}%", lambda v=v: self.widget_set(iid, scale=v, w=0, h=0)); act.setCheckable(True); act.setChecked(it.get("scale", 100) == v)
        if len(QApplication.screens()) > 1:
            mm = m.addMenu("다른 모니터로")
            for i, sc in enumerate(QApplication.screens()):
                mm.addAction(f"모니터 {i + 1}" + (" (주)" if sc is QApplication.primaryScreen() else ""),
                             lambda n=sc.name(): self.widget_set(iid, mon=n, x=40, y=40))
        act = m.addAction("클릭 통과 (눌러도 뒤 창이 눌림)", lambda: self.widget_set(iid, through=not it.get("through")))
        act.setCheckable(True); act.setChecked(bool(it.get("through")))
        m.addSeparator()
        m.addAction("모든 위젯 잠그기/풀기  (Ctrl+Alt+W)", self.widgets_lock_all)
        m.addAction("위젯 관리… (환경설정)", lambda: self.open_settings("위젯"))
        m.addAction("이 위젯 지우기", lambda: self.widget_remove(iid))
        m.exec_(pos)

    # ── 위젯마다 설정 창 ──
    def widget_settings(self, iid):
        it = self.widget_item(iid)
        if not it:
            return
        o = it.setdefault("opts", {})
        d = QDialog(); d.setWindowTitle(desk.TYPES[it["type"]][0] + " 위젯 설정")
        v = QVBoxLayout(d); f = QFormLayout(); v.addLayout(f)
        get = {}
        k = it["type"]
        if k == "clock":
            a = QCheckBox("초 보이기"); a.setChecked(bool(o.get("sec"))); f.addRow(a); get["sec"] = a.isChecked
            b = QCheckBox("24시간제"); b.setChecked(o.get("h24", True)); f.addRow(b); get["h24"] = b.isChecked
        elif k == "calendar":
            f.addRow(QLabel("<b>구글·네이버 캘린더 iCal 주소</b> (한 줄에 하나)<br>"
                            "<span style='color:#888'>구글: 설정 › 내 캘린더 › 캘린더 통합 › 'iCal 형식의 비공개 주소'<br>"
                            "네이버: 캘린더 환경설정 › 캘린더 관리 › 'iCal 주소/구독 주소'<br>"
                            "주소는 이 PC에만 저장돼요. 읽기만 해요 (15분마다 새로 받음).</span>"))
            ed = QPlainTextEdit("\n".join(o.get("ical") or [])); ed.setMinimumSize(460, 90); f.addRow(ed)
            get["ical"] = lambda: [x.strip() for x in ed.toPlainText().splitlines() if x.strip()]
        elif k == "dday":
            n = QLineEdit(o.get("name", "")); n.setPlaceholderText("예: 생일, 시험"); f.addRow("이름", n); get["name"] = n.text
            de = QDateEdit(); de.setCalendarPopup(True); de.setDisplayFormat("yyyy-MM-dd")
            try:
                t = dt.date.fromisoformat(o.get("date") or "")
            except ValueError:
                t = dt.date.today() + dt.timedelta(days=30)
            from PyQt5.QtCore import QDate
            de.setDate(QDate(t.year, t.month, t.day)); f.addRow("날짜", de)
            get["date"] = lambda: de.date().toString("yyyy-MM-dd")
        elif k == "todo":
            n = QLineEdit(o.get("title", "할 일")); f.addRow("제목", n); get["title"] = n.text
        elif k == "sys":
            show = set(o.get("show") or ["cpu", "ram", "gpu", "bat"]); boxes = {}
            for key, lab in desk.SysW.ROWS:
                cb = QCheckBox(lab); cb.setChecked(key in show); f.addRow(cb); boxes[key] = cb
            get["show"] = lambda: [key for key, cb in boxes.items() if cb.isChecked()]
            f.addRow(QLabel("<span style='color:#888'>FPS는 관리자 권한 도구(PresentMon)가 필요해서 아직 '—'로 나와요.</span>"))
        elif k == "friend":
            cb = QComboBox(); cb.addItem("고른 친구들 돌아가며", "")
            for c in self.roster:
                if c in self.chars:
                    cb.addItem(self.chars[c].get("label", c), c)
            cb.setCurrentIndex(max(0, cb.findData(o.get("char", "")))); f.addRow("친구", cb); get["char"] = cb.currentData
        elif k == "launcher":
            f.addRow(QLabel("한 줄에 하나: <b>이름 | 경로나 주소</b><br><span style='color:#888'>예: 메모장 | C:\\Windows\\notepad.exe<br>"
                            "     유튜브 | https://youtube.com</span>"))
            ed = QPlainTextEdit("\n".join(f"{a} | {b}" for a, b in o.get("links") or [])); ed.setMinimumSize(420, 120); f.addRow(ed)

            def links():
                out = []
                for line in ed.toPlainText().splitlines():
                    if "|" in line:
                        a, b = line.split("|", 1); out.append([a.strip(), b.strip()])
                    elif line.strip():
                        out.append(["", line.strip()])
                return out
            get["links"] = links
        else:
            f.addRow(QLabel("이 위젯은 따로 정할 게 없어요.\n색·투명도·크기·자리는 위젯 우클릭 메뉴에서 바꿔요."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
        v.addWidget(bb)
        if d.exec_() == QDialog.Accepted and get:
            for key, fn in get.items():
                o[key] = fn()
            self.widget_set(iid, opts=o)

    # ── 위젯이 쓰는 것 ──
    def music_now(self):
        return f"♪ {self.music_on}" if getattr(self, "music_on", None) else ""

    def call_char(self, c):
        if not c or c not in self.chars:
            return
        here = next((b for b in self.buddies if b.char == c), None)
        if here is not None:
            try:
                here.say("불렀어?", 80)
            except Exception:
                pass
            return
        try:
            self.add(None, "drop", c)
        except Exception:
            pass
