"""친구 기록 + 친구 도감 (기획안 2탄 ③).

cfg["friend_stats"][캐릭터] = {first: 처음 만난 날, pats, pokes, asks, min: 같이 있던 분}
cfg["day_stats"][날짜] = {min: 펫이 켜져 있던 분, pats, asks, game_min, focus_n, focus_min, chars: {캐릭터: 분}} — 최근 3일
1분마다 화면에 있는 친구 시간을 더함(게임 모드 중엔 game_min 만).
들은 말은 따로 기록하지 않고 호감도 단계가 열리면 그 단계 대사를 보여 줌.
"""

import datetime

from PyQt5.QtCore import QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)
from minibuddies.ui import theme as th

from minibuddies.catalog import AFF_LV, AFF_NAME


def today_key(d=None):
    return (d or datetime.date.today()).isoformat()


def hearts(lv):
    return "♥" * (lv + 1) + "♡" * (len(AFF_LV) - lv - 1)


class FriendsController:
    def friends_start(self):
        self.frt = QTimer(timeout=self.friends_minute); self.frt.start(60000)

    def fstat(self, c):
        fs = self.cfg.setdefault("friend_stats", {})
        s = fs.get(c)
        if s is None:
            s = fs[c] = {"first": today_key(), "pats": 0, "pokes": 0, "asks": 0, "min": 0}
        return s

    def dstat(self, d=None):
        ds = self.cfg.setdefault("day_stats", {})
        k = today_key(d)
        s = ds.get(k)
        if s is None:
            s = ds[k] = {"min": 0, "pats": 0, "asks": 0, "game_min": 0, "focus_n": 0, "focus_min": 0, "chars": {}}
            for old in sorted(ds)[:-3]:                    # 최근 3일만
                ds.pop(old, None)
        return s

    def friends_count(self, c, kind):
        """kind = pats | pokes | asks"""
        try:
            self.fstat(c)[kind] = self.fstat(c).get(kind, 0) + 1
            if kind in ("pats", "asks"):
                d = self.dstat(); d[kind] = d.get(kind, 0) + 1
        except Exception:
            pass

    def friends_minute(self):
        d = self.dstat()
        if getattr(self, "boots_alive", None):
            self.boots_alive()
        if (getattr(self, "game_on", False) or getattr(self, "game_side", None)) \
                and not getattr(self, "game_lock", False) and self.idle_seconds() < 1800:     # 켜 둔 채 자리를 비운 시간은 게임으로 안 셈
            d["game_min"] = d.get("game_min", 0) + 1
        if getattr(self, "games_minute", None):
            self.games_minute()
        if getattr(self, "attend_minute", None):
            self.attend_minute()
        if getattr(self, "night_minute", None):
            self.night_minute()
        if not getattr(self, "game_on", False):
            here = {b.char for b in self.buddies if b.state not in ("balloon", "dig")}
            if here:
                d["min"] = d.get("min", 0) + 1
            for c in here:
                s = self.fstat(c); s["min"] = s.get("min", 0) + 1
                d["chars"][c] = d["chars"].get(c, 0) + 1
        self.save_cfg()
        if getattr(self, "diary_tick", None):
            self.diary_tick()

    def friends_list(self):
        """도감에 보일 친구: 고른 친구들(팀) → 없으면 호감도가 있거나 화면에 있는 친구"""
        team = [c for c in (self.team or []) if c in self.chars]
        if team:
            return team
        seen = set(self.cfg.get("affinity", {})) | {b.char for b in self.buddies}
        return [c for c in self.chars if c in seen]

    def open_dex(self, char=None):
        w = getattr(self, "dex_win", None)
        try:
            if w is not None and w.isVisible():
                if char:
                    w.pick(char)
                w.raise_(); w.activateWindow(); return
        except RuntimeError:
            pass
        self.dex_win = DexWindow(self, char)
        self.dex_win.show(); self.dex_win.raise_(); self.dex_win.activateWindow()
        self.ask_log("dex: open")


class LevelBar(QWidget):
    """0~1000 막대 + 단계 표시"""
    def __init__(self):
        super().__init__(); self.pts = 0; self.setFixedHeight(th.px(40))

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w = self.width() - 2; y = th.px(24)
        p.setPen(Qt.NoPen); p.setBrush(th.bg(QColor("#fbe3ee"))); p.drawRoundedRect(QRectF(1, y, w, 9), 4.5, 4.5)
        p.setBrush(th.bg(QColor("#e86a9b"))); p.drawRoundedRect(QRectF(1, y, max(9, w * min(1, self.pts / 1000)), 9), 4.5, 4.5)
        p.setPen(QPen(th.line(QColor("#e3a3bf")), 1)); f = p.font(); f.setPixelSize(th.px(11)); p.setFont(f)
        end = -99
        for v, nm in zip(AFF_LV[1:], AFF_NAME[1:]):
            x = 1 + w * v / 1000
            p.drawLine(int(x), y - 6, int(x), y + 9)
            p.setPen(th.fg(QColor("#7d6573")))
            tw = p.fontMetrics().horizontalAdvance(nm)
            tx = int(max(end + 5, 0, min(w - tw, x - tw / 2))); end = tx + tw
            p.drawText(tx, y - 9, nm)
            p.setPen(QPen(th.line(QColor("#e3a3bf")), 1))


class DexWindow(QDialog):
    def __init__(self, app, char=None):
        super().__init__(None, Qt.Window)
        from minibuddies.ui.dialogs.settings.dialog import settings_qss
        self.app = app; self.flt = "all"; self.sel = char
        self.setWindowTitle("친구 도감"); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(settings_qss() + """
            QPushButton[chip="1"]{border-radius:13px;padding:3px 12px;background:white;color:#9a4d6e;}
            QPushButton[chip="1"]:checked{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}
            QFrame#fc{background:white;border:1px solid #f3c6d8;border-radius:12px;}
            QFrame#fc[sel="1"]{border:2px solid #e86a9b;}
            QFrame#box{background:#fff4f8;border:1px solid #f6d6e4;border-radius:10px;}
            QLabel#line{background:#fffafc;border:1px solid #f6e3ec;border-radius:9px;padding:5px 9px;}
            QLabel#lock{background:#fffafc;border:1px dashed #f3c6d8;border-radius:9px;padding:5px 9px;color:#c9a9b8;}""")
        self.resize(*th.size(1000, 640))
        v = QVBoxLayout(self)
        top = QHBoxLayout(); self.grp = QButtonGroup(self)
        self.chips = {}
        for k, lab in (("all", "전체"), ("on", "화면에 있는 친구"), ("best", "단짝 이상")):
            b = QPushButton(lab); b.setCheckable(True); b.setProperty("chip", "1"); b.setChecked(k == "all")
            b.clicked.connect(lambda _c, k=k: (setattr(self, "flt", k), self.fill_grid()))
            self.grp.addButton(b); top.addWidget(b); self.chips[k] = b
        top.addStretch(1); hint = QLabel("호감도순 · 고른 친구만 보여요"); hint.setStyleSheet("color:#7d6573;"); top.addWidget(hint)
        v.addLayout(top)
        body = QHBoxLayout(); v.addLayout(body, 1)
        self.gscroll = QScrollArea(); self.gscroll.setWidgetResizable(True); self.gscroll.setFixedWidth(th.px(452))
        body.addWidget(self.gscroll)
        self.dscroll = QScrollArea(); self.dscroll.setWidgetResizable(True)
        body.addWidget(self.dscroll, 1)
        self.fill_grid()

    def pts(self, c):
        return int(self.app.aff(c))

    def fill_grid(self):
        a = self.app
        here = {b.char for b in a.buddies}
        lst = a.friends_list()
        if self.flt == "on":
            lst = [c for c in lst if c in here]
        elif self.flt == "best":
            lst = [c for c in lst if a.aff_level(self.pts(c)) >= 3]
        lst.sort(key=lambda c: -self.pts(c))
        self.chips["all"].setText(f"전체 {len(a.friends_list())}명")
        w = QWidget(); g = QGridLayout(w); g.setSpacing(8); g.setAlignment(Qt.AlignTop)
        from minibuddies.ui.dialogs.settings.chargrid import thumb
        if self.sel not in lst:
            self.sel = lst[0] if lst else None
        for i, c in enumerate(lst):
            f = QFrame(); f.setObjectName("fc"); f.setProperty("sel", "1" if c == self.sel else "0"); f.setCursor(Qt.PointingHandCursor)
            f.setFixedSize(th.px(100), th.px(128))
            fl = QVBoxLayout(f); fl.setContentsMargins(4, 6, 4, 6); fl.setSpacing(2)
            pic = QLabel(); pic.setAlignment(Qt.AlignCenter); pic.setFixedHeight(th.px(70))
            pm = thumb(a, c)
            if not pm.isNull():
                pic.setPixmap(pm.scaled(th.px(88), th.px(68), Qt.KeepAspectRatio, Qt.SmoothTransformation))
            fl.addWidget(pic)
            nm = QLabel(a.chars[c]["label"]); nm.setAlignment(Qt.AlignCenter); nm.setStyleSheet("font-weight:bold;"); fl.addWidget(nm)
            ht = QLabel(hearts(a.aff_level(self.pts(c)))); ht.setAlignment(Qt.AlignCenter); ht.setStyleSheet("color:#e86a9b;font-size:9pt;"); fl.addWidget(ht)
            f.mousePressEvent = lambda _e, c=c: self.pick(c)
            g.addWidget(f, i // 4, i % 4)
        if not lst:
            e = QLabel("여기에 맞는 친구가 없어요"); e.setStyleSheet("color:#7d6573;padding:30px;"); g.addWidget(e, 0, 0, 1, 4)
        self.gscroll.setWidget(w)
        self.fill_detail()

    def pick(self, c):
        self.sel = c; self.fill_grid()

    def fill_detail(self):
        a, c = self.app, self.sel
        w = QWidget(); v = QVBoxLayout(w); v.setAlignment(Qt.AlignTop)
        if not c:
            self.dscroll.setWidget(w); return
        p = self.pts(c); lv = a.aff_level(p)
        top = QHBoxLayout()
        from minibuddies.ui.dialogs.settings.chargrid import thumb
        pic = QLabel(); pm = thumb(a, c)
        if not pm.isNull():
            pic.setPixmap(pm.scaledToHeight(120, Qt.SmoothTransformation))
        top.addWidget(pic)
        info = QLabel(f"<span style='font-size:16pt;font-weight:bold'>{a.chars[c]['label']}</span><br>"
                      f"<span style='color:#e86a9b'>{hearts(lv)}</span> {AFF_NAME[lv]} · {p}점"
                      + (f"<br><span style='color:#7d6573'>'{AFF_NAME[lv + 1]}'까지 ♥ {AFF_LV[lv + 1] - p}</span>" if lv + 1 < len(AFF_LV) else "<br><span style='color:#7d6573'>최고 단계예요</span>"))
        top.addWidget(info, 1, Qt.AlignBottom); v.addLayout(top)
        bar = LevelBar(); bar.pts = p; v.addWidget(bar)
        s = (a.cfg.get("friend_stats") or {}).get(c) or {}
        st = QHBoxLayout()
        first = s.get("first", "")
        try:
            d = datetime.date.fromisoformat(first); first = f"{d.month}월 {d.day}일"
        except ValueError:
            first = "오늘부터 세요"
        mins = int(s.get("min", 0))
        for val, lab in ((first, "처음 만난 날"), (f"{s.get('pats', 0)}번", "쓰다듬기"), (f"{s.get('asks', 0)}번", "물어보기"),
                         (f"{mins // 60}시간 {mins % 60}분" if mins >= 60 else f"{mins}분", "같이 있던 시간")):
            bx = QFrame(); bx.setObjectName("box"); bl = QVBoxLayout(bx); bl.setContentsMargins(6, 6, 6, 6)
            t = QLabel(f"<b style='font-size:12pt'>{val}</b><br><span style='color:#7d6573;font-size:8.5pt'>{lab}</span>")
            t.setAlignment(Qt.AlignCenter); bl.addWidget(t); st.addWidget(bx)
        v.addLayout(st)
        L = a.touch_lines(c)
        heard = sum(len(L["pat"][i]) for i in range(min(lv + 1, len(L["pat"]))))
        total = sum(len(x) for x in L["pat"])
        hd = QLabel(f"<b>들은 말</b> <span style='color:#7d6573'>쓰다듬을 때 · {heard}/{total}</span>"); v.addWidget(hd)
        for i, nm in enumerate(AFF_NAME):
            if i >= len(L["pat"]):
                break
            up = L.get("up") or []
            t = QLabel(f"<span style='color:#c23f72;font-weight:bold'>{nm}</span>"
                       + (f" <span style='color:#7d6573'>· 단계 오를 때 \"{up[i - 1]}\"</span>" if i > 0 and i - 1 < len(up) and i <= lv else ""))
            v.addWidget(t)
            for line in L["pat"][i]:
                if i <= lv:
                    q = QLabel(f"\"{line}\""); q.setObjectName("line")
                else:
                    q = QLabel(f"♡ {nm}{_josa(nm)} 되면 들을 수 있어요"); q.setObjectName("lock")
                q.setWordWrap(True); v.addWidget(q)
        self.dscroll.setWidget(w)


def _josa(w):
    c = ord(w[-1]) - 0xAC00
    return "이" if 0 <= c < 11172 and c % 28 else "가"
