"""알림함: 사람이 다시 볼 만한 말풍선(Claude 대답·예약 알림·브리핑·업데이트)을 최근 200개 보관 + 보는 창.

저장: %APPDATA%\\DesktopPet\\inbox.json (이 PC 에만, 진단 묶음에 안 넣음). 깨졌으면 inbox.json.bad 로 남기고 빈 걸로 시작.
기록은 force_say(…, log="claude"|"remind"|"brief"|"update") 로 부른 것만. 수다 말풍선은 안 넣음.
"""

import datetime
import json
import os

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from minibuddies.runtime import MCP_HOME

KEEP = 200
KIND = {"all": "전체", "claude": "Claude 대답", "remind": "예약 알림", "brief": "브리핑", "diary": "일기", "update": "업데이트", "game": "게임 중 놓친 것"}
DOT = {"claude": "#e86a9b", "remind": "#f0a040", "brief": "#9b8ad6", "update": "#5fb3a8", "diary": "#e0a050"}


def inbox_path():
    return os.path.join(MCP_HOME, "inbox.json")


def when_text(ts):
    try:
        t = datetime.datetime.fromtimestamp(float(ts))
    except (TypeError, ValueError, OSError):
        return ""
    today = datetime.date.today()
    if t.date() == today:
        return t.strftime("%H:%M")
    if (today - t.date()).days == 1:
        return "어제 " + t.strftime("%H:%M")
    return f"{t.month}월 {t.day}일 {t:%H:%M}"


class InboxController:
    def inbox_load(self):
        if getattr(self, "_inbox", None) is not None:
            return self._inbox
        p = inbox_path()
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            self._inbox = [x for x in data if isinstance(x, dict) and x.get("text")] if isinstance(data, list) else []
        except FileNotFoundError:
            self._inbox = []
        except Exception:
            try:
                os.replace(p, p + ".bad")
            except OSError:
                pass
            self._inbox = []
        return self._inbox

    def inbox_save(self):
        try:
            os.makedirs(MCP_HOME, exist_ok=True)
            tmp = inbox_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._inbox[:KEEP], f, ensure_ascii=False)
            os.replace(tmp, inbox_path())
        except Exception as e:
            self.ask_log(f"inbox save error: {e}")

    def inbox_add(self, kind, b, text):
        text = str(text or "").strip()
        if not text:
            return
        lst = self.inbox_load()
        char = getattr(b, "char", None) if b is not None and not isinstance(b, str) else b
        label = (self.chars.get(char) or {}).get("label", "") if char else ""
        n = {"id": int(datetime.datetime.now().timestamp() * 1000), "kind": kind, "char": char or "", "name": label,
             "text": text[:1200], "at": datetime.datetime.now().timestamp(), "game": bool(getattr(self, "game_on", False))}
        lst.insert(0, n)
        del lst[KEEP:]
        self.inbox_save()
        for fn in list(getattr(self, "inbox_listeners", [])):
            try:
                fn()
            except Exception:
                pass

    def inbox_items(self, kind="all", q=""):
        q = (q or "").strip().lower()
        out = []
        for n in self.inbox_load():
            if kind == "game" and not n.get("game"):
                continue
            if kind not in ("all", "game") and n.get("kind") != kind:
                continue
            if q and q not in (n.get("text", "") + n.get("name", "")).lower():
                continue
            out.append(n)
        return out

    def inbox_again(self, n):
        """다시 띄우기: 그 캐릭터가, 없으면 화면의 아무 친구가"""
        bs = [b for b in self.buddies if b.char == n.get("char")] or [b for b in self.buddies if b.surface] or self.buddies
        if not bs:
            return False
        self.force_say(bs[0], n.get("text", ""), None)
        self.ask_log("inbox: again")
        return True

    def inbox_delete(self, nid=None):
        lst = self.inbox_load()
        lst[:] = [] if nid is None else [x for x in lst if x.get("id") != nid]
        self.inbox_save()

    def open_inbox(self):
        w = getattr(self, "inbox_win", None)
        try:
            if w is not None and w.isVisible():
                w.raise_(); w.activateWindow(); return
        except RuntimeError:
            pass
        self.inbox_win = InboxWindow(self)
        self.inbox_win.show(); self.inbox_win.raise_(); self.inbox_win.activateWindow()
        self.ask_log("inbox: open")


class InboxWindow(QDialog):
    def __init__(self, app):
        super().__init__(None, Qt.Window)
        from minibuddies.ui.dialogs.settings.dialog import settings_qss
        self.app = app
        self.kind = "all"
        self.setWindowTitle("알림함")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(settings_qss() + """
            QPushButton[chip="1"]{border-radius:13px;padding:3px 12px;background:white;color:#9a4d6e;}
            QPushButton[chip="1"]:checked{background:#e86a9b;color:white;border-color:#e86a9b;font-weight:bold;}
            QListWidget{background:white;border:1px solid #f3c6d8;border-radius:12px;}
            QListWidget::item{border-bottom:1px solid #f6e3ec;}
            QListWidget::item:selected{background:#fff4f8;}""")
        self.resize(640, 600)
        v = QVBoxLayout(self)
        self.q = QLineEdit(); self.q.setPlaceholderText("알림 찾기 — 예: 회의, 브리핑")
        self.q.textChanged.connect(lambda _t: self.fill())
        v.addWidget(self.q)
        chips = QHBoxLayout(); self.grp = QButtonGroup(self); self.grp.setExclusive(True)
        for k, lab in KIND.items():
            b = QPushButton(lab); b.setCheckable(True); b.setProperty("chip", "1"); b.setChecked(k == "all")
            b.clicked.connect(lambda _c, k=k: (setattr(self, "kind", k), self.fill()))
            self.grp.addButton(b); chips.addWidget(b)
        chips.addStretch(1); v.addLayout(chips)
        self.list = QListWidget(); self.list.setSelectionMode(QListWidget.NoSelection)
        self.list.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        v.addWidget(self.list, 1)
        bot = QHBoxLayout()
        note = QLabel(f"최근 {KEEP}개까지 이 PC 에만 남아요"); note.setStyleSheet("color:#8a7080;")
        bot.addWidget(note); bot.addStretch(1)
        clr = QPushButton("모두 지우기"); clr.clicked.connect(self.clear_all); bot.addWidget(clr)
        v.addLayout(bot)
        self.fill()
        app.inbox_listeners = [f for f in getattr(app, "inbox_listeners", []) if f is not self.fill_later] + [self.fill_later]

    def fill_later(self):
        def go():
            try:
                if self.isVisible():
                    self.fill()
            except RuntimeError:                   # 창이 이미 닫혀 지워짐
                pass
        QTimer.singleShot(0, go)

    def closeEvent(self, e):
        self.app.inbox_listeners = [f for f in getattr(self.app, "inbox_listeners", []) if f is not self.fill_later]
        super().closeEvent(e)

    def fill(self):
        self.list.clear()
        items = self.app.inbox_items(self.kind, self.q.text())
        if not items:
            it = QListWidgetItem("여기에 맞는 알림이 없어요"); it.setTextAlignment(Qt.AlignCenter); it.setFlags(Qt.NoItemFlags)
            self.list.addItem(it); return
        for n in items:
            w = self.row(n)
            it = QListWidgetItem(); it.setFlags(Qt.ItemIsEnabled)
            it.setSizeHint(w.sizeHint())
            self.list.addItem(it); self.list.setItemWidget(it, w)

    def row(self, n):
        w = QWidget(); w.setStyleSheet("background:transparent;")
        h = QHBoxLayout(w); h.setContentsMargins(12, 10, 12, 10); h.setSpacing(12)
        av = QLabel(); av.setFixedSize(40, 40); av.setAlignment(Qt.AlignCenter)
        av.setStyleSheet("background:#fbe3ee;border:1px solid #f3c6d8;border-radius:20px;color:#d0588a;font-weight:bold;")
        pm = None
        if n.get("char"):
            try:
                from minibuddies.ui.dialogs.settings.chargrid import thumb
                pm = thumb(self.app, n["char"])
            except Exception:
                pm = None
        if pm is not None and not pm.isNull():
            av.setPixmap(pm.scaledToHeight(36, Qt.SmoothTransformation))
        else:
            av.setText({"update": "↑", "remind": "⏰", "brief": "✦", "diary": "✎"}.get(n.get("kind"), "♥"))
        h.addWidget(av, 0, Qt.AlignTop)
        col = QVBoxLayout(); col.setSpacing(4)
        name = n.get("name") or {"update": "업데이트", "remind": "예약 알림", "brief": "브리핑"}.get(n.get("kind"), "꼬마 친구들")
        tags = f"<span style='color:#b0476f;background:#fbe3ee;'>&nbsp;{KIND.get(n.get('kind'), '')}&nbsp;</span>"
        if n.get("game"):
            tags += " <span style='color:#b0476f;background:#fbe3ee;'>&nbsp;게임 중&nbsp;</span>"
        top = QLabel(f"<b style='color:#5a3a4c'>{_esc(name)}</b> &nbsp;<span style='color:#a0708a'>{when_text(n.get('at'))}</span> &nbsp;{tags}")
        col.addWidget(top)
        body = QLabel(n.get("text", "")); body.setWordWrap(True); body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.setStyleSheet("color:#4a3a44;")
        col.addWidget(body)
        acts = QHBoxLayout(); acts.setSpacing(6)
        for lab, fn in (("다시 띄우기", lambda: self.again(n)), ("복사", lambda: self.copy(n)), ("지우기", lambda: self.delete(n))):
            b = QPushButton(lab); b.clicked.connect(fn); acts.addWidget(b)
        acts.addStretch(1); col.addLayout(acts)
        h.addLayout(col, 1)
        w.setMinimumWidth(560)
        return w

    def again(self, n):
        if not self.app.inbox_again(n):
            self.app.usage_note("화면에 친구가 없어서 못 띄웠어요", 4) if hasattr(self.app, "usage_note") else None

    def copy(self, n):
        QApplication.clipboard().setText(n.get("text", ""))

    def delete(self, n):
        self.app.inbox_delete(n.get("id")); self.fill()

    def clear_all(self):
        if QMessageBox.question(self, "알림함", "알림을 모두 지울까요? 지운 알림은 되돌릴 수 없어요.") == QMessageBox.Yes:
            self.app.inbox_delete(None); self.fill()


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
