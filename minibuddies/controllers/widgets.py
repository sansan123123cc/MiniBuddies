"""바탕화면 위젯 관리: 띄우기 · 저장 · 우클릭 메뉴 · 위젯마다 설정 창 · Ctrl+Alt+W(모두 잠그기/풀기).

cfg["widgets"] = {"on": True, "items": [위젯 한 줄 (minibuddies/widgets/desk.py 설명)], "hotkey": True}
"""

import datetime as dt
import uuid

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QMenu,
    QPlainTextEdit, QVBoxLayout, QWidget,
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
        self.hotkeys_register()                                    # 전역 단축키 전부 (환경설정 › 단축키)

    def widgets_tick(self):
        try:
            self.widget_auto_tick()
        except Exception as e:
            self.ask_log(f"widget auto: {e!r}")
        for win in list(getattr(self, "widget_wins", {}).values()):
            try:
                win.tick()
            except Exception:
                pass

    def widget_open(self, item):
        if not hasattr(self, "widget_wins"):                       # 켠 지 얼마 안 돼 아직 준비 전 → widgets_boot 가 띄움
            return None
        old = self.widget_wins.pop(item["id"], None)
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
        win = getattr(self, "widget_wins", {}).pop(iid, None)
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
            self.usage_note("위젯을 모두 잠갔어" if lock else "위젯 잠금을 풀었어 — 끌어서 옮기고 모서리로 크기 조절!", 4)
        return lock

    # ── 위젯 정렬 도우미 (기획안 3탄 ④) ──
    def snap_guides(self, win, lines):
        """끌 때 분홍 가이드 선 (화면 전체 투명 창, 클릭 통과)"""
        ov = getattr(self, "_snap_ov", None)
        if not lines:
            if ov is not None:
                ov.hide()
            return
        if ov is None:
            ov = self._snap_ov = _GuideOverlay()
        sc = QApplication.screenAt(win.geometry().center()) or QApplication.primaryScreen()
        ov.setGeometry(sc.geometry()); ov.lines = lines; ov.show(); ov.update()
        win.raise_()

    def widgets_tidy(self, win, mode="right"):
        """우클릭 › 위젯 정리하기: right = 그 모니터 오른쪽 위부터 줄 세우기, even = 지금 자리 두고 줄·간격만 맞춤"""
        from minibuddies.widgets.desk import EDGE, GAP
        sc = QApplication.screenAt(win.geometry().center()) or QApplication.primaryScreen()
        g = sc.availableGeometry()
        ws = [w for w in self.widget_wins.values() if w.isVisible() and g.intersects(w.geometry()) and not w.item.get("lock")]
        if not ws:
            return
        before = {w.item["id"]: w.pos() for w in ws}
        if mode == "right":
            ws.sort(key=lambda w: (w.y(), w.x()))
            x_right, y = g.right() - EDGE + 1, g.top() + EDGE
            col_w = 0
            for w in ws:
                if y + w.height() > g.bottom() - EDGE and col_w:          # 아래가 모자라면 왼쪽에 한 줄 더
                    x_right -= col_w + GAP; y = g.top() + EDGE; col_w = 0
                w.move(x_right - w.width(), y); y += w.height() + GAP; col_w = max(col_w, w.width())
        else:
            ws.sort(key=lambda w: w.x())
            cols = []
            for w in ws:                                                   # 가로로 겹치는 것끼리 한 줄
                for c in cols:
                    if abs(c[0].geometry().center().x() - w.geometry().center().x()) < max(c[0].width(), w.width()) / 2:
                        c.append(w); break
                else:
                    cols.append([w])
            for c in cols:
                c.sort(key=lambda w: w.y())
                right = max(w.geometry().right() for w in c)
                y = c[0].y()
                for w in c:
                    w.move(right - w.width() + 1, y); y += w.height() + GAP
        for w in ws:
            w.remember()

        def back():
            for w in list(self.widget_wins.values()):
                p = before.get(w.item["id"])
                if p is not None:
                    w.move(p); w.remember()
        self.undo_toast(f"위젯 {len(ws)}개를 정리했어요", back)

    def widget_hotkey(self, lock_key=True):
        """예전 이름 — 이제 전역 단축키는 controllers/hotkeys.py"""
        self.hotkeys_register()
        return True

    # ── 위젯 우클릭 메뉴 ──
    def widget_menu(self, win, pos):
        it = win.item; iid = it["id"]
        m = QMenu()
        name = desk.TYPES.get(it["type"], (it["type"],))[0]
        a = m.addAction(f"{name} 위젯"); a.setEnabled(False)
        m.addAction("바탕화면에서 꾸미기" + (f"  ({self.hotkey_label('lock')})" if self.hotkey_label("lock") else ""), self.widgets_deco)
        m.addAction("설정…", lambda: self.widget_settings(iid))
        m.addAction("잠금 풀기 (옮기기·크기)" if it.get("lock") else "잠그기 (안 움직이게)",
                    lambda: self.widget_set(iid, lock=not it.get("lock")))
        bm = m.addMenu("묶음으로 바꾸기")
        for n in self.widget_sets():
            bm.addAction(n, lambda n=n: self.widget_set_use(n, mon=it.get("mon")))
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
        tidy = m.addMenu("위젯 정리하기")
        tidy.addAction("오른쪽 위로 줄 세우기", lambda: self.widgets_tidy(win, "right"))
        tidy.addAction("같은 간격으로 맞추기", lambda: self.widgets_tidy(win, "even"))
        m.addAction("모든 위젯 잠그기/풀기", self.widgets_lock_all)
        m.addAction("위젯 관리… (환경설정)", lambda: self.open_settings("위젯"))
        m.addAction("이 위젯 지우기", lambda: self.undo_widget_remove(iid))   # 바로 지우고 6초 동안 되돌리기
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


class _GuideOverlay(QWidget):
    def __init__(self):
        from PyQt5.QtCore import Qt as _Qt
        super().__init__(None, _Qt.Tool | _Qt.FramelessWindowHint | _Qt.WindowStaysOnTopHint | _Qt.WindowTransparentForInput | _Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(_Qt.WA_TranslucentBackground); self.setAttribute(_Qt.WA_TransparentForMouseEvents)
        self.setAttribute(_Qt.WA_ShowWithoutActivating)
        self.lines = []

    def paintEvent(self, e):
        from PyQt5.QtGui import QColor, QPainter, QPen
        p = QPainter(self); p.setPen(QPen(QColor(255, 79, 163), 1))
        for kind, v in self.lines:
            if kind == "v":
                x = v - self.x(); p.drawLine(x, 0, x, self.height())
            else:
                y = v - self.y(); p.drawLine(0, y, self.width(), y)

