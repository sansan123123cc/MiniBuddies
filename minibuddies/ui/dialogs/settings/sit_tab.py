"""환경설정 · 네 시간에 맞추기 (기획안 6탄): 브리핑 찾는 때(앉는 시각 그래프) · 더/그만 목록 · 매일 하는 게임.

저장은 [확인]/[적용] 때 sit_apply. 더/그만 목록·게임 지우기는 바로.
"""

import datetime

from PyQt5.QtCore import QRectF, Qt, QTime
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QPushButton, QTimeEdit, QVBoxLayout, QWidget,
)
from minibuddies.ui import theme as th

from minibuddies.controllers.assistant import briefdata as bd
from minibuddies.controllers.games import RESET, parse_hm
from minibuddies.controllers.gameside import fmt_mins

SEG = ("QPushButton{border:1px solid #f3c6d8;background:white;color:#9a4d6e;border-radius:9px;padding:6px 10px;}"
       "QPushButton:checked{background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;}")
NOTE = "color:#7d6573;"


class SitHist(QWidget):
    """시각마다 앉은 횟수 (0~24시). 늘 앉는 시각 둘레는 진하게"""
    def __init__(self, hist, mid):
        super().__init__(); self.hist, self.mid = hist, mid
        self.setFixedHeight(th.px(78)); self.setMinimumWidth(th.px(300))

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        w, h = self.width() / 24, self.height() - 18; top = max(self.hist + [1])
        for i, n in enumerate(self.hist):
            near = self.mid is not None and min(abs(i - self.mid), 24 - abs(i - self.mid)) <= 1
            p.setBrush(th.bg(QColor("#e86a9b" if near and n else "#f4bdd2")))
            bh = max(3, (h - 4) * n / top)
            p.drawRoundedRect(QRectF(i * w + 1.5, h - bh, w - 3, bh), 2, 2)
        p.setPen(th.fg(QColor("#7d6573"))); f = p.font(); f.setPointSizeF(th.pt(7.5)); p.setFont(f)
        for i in (0, 6, 12, 18, 24):
            a = Qt.AlignLeft if i == 0 else Qt.AlignRight if i == 24 else Qt.AlignHCenter
            x = 0 if i == 0 else self.width() - 40 if i == 24 else i * w - 20
            p.drawText(QRectF(x, h + 2, 40, 15), a, f"{i}시")


class SitTab:
    # ── 브리핑: 언제 찾아 둘까 ──
    def brief_when_box(self):
        app = self.app; now = datetime.datetime.now()
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 4, 0, 4); v.setSpacing(6)
        row = QHBoxLayout(); row.setSpacing(6)
        self.when_grp = QButtonGroup(w); self.when_grp.setExclusive(True)
        auto = app.cfg.get("brief_when", "auto") == "auto"
        for i, (lab, on) in enumerate((("앉는 시간에 맞춰", auto), ("직접 정하기", not auto))):
            b = QPushButton(lab); b.setCheckable(True); b.setChecked(on); b.setAutoDefault(False); b.setStyleSheet(SEG)
            self.when_grp.addButton(b, i); row.addWidget(b, 1)
        v.addLayout(row)
        sits = app.cfg.get("sits") or []
        mid = bd.sit_minute(sits, now); days = len(bd.first_sits(sits, now))
        hist = [0] * 24
        for s in sits:
            t = datetime.datetime.fromtimestamp(s)
            if (now - t).days < bd.SIT_DAYS:
                hist[t.hour] += 1
        self.when_auto = QWidget(); av = QVBoxLayout(self.when_auto); av.setContentsMargins(0, 0, 0, 0); av.setSpacing(4)
        if mid is not None:
            av.addWidget(SitHist(hist, mid // 60))
            f = lambda m: bd.hour_text(datetime.datetime(2000, 1, 1, m // 60, 30 if 15 <= m % 60 < 45 else 0) + datetime.timedelta(hours=1 if m % 60 >= 45 else 0))
            t = QLabel(f"최근 2주 동안 자리에 앉은 시각이에요. 보통 <b>{f(mid)}</b>쯤 → <b>{f((mid - 60) % 1440)}</b>쯤 찾아 두고, 앉으면 보여 줘요.")
        else:
            t = QLabel(f"앉는 시각을 배우는 중이에요 (지금 {days}일 치). 사흘 치가 모이면 앉기 1시간 전에 찾아 둬요. 그때까지는 {app.cfg.get('brief_time', '09:00')}에 찾아요.")
        t.setWordWrap(True); t.setStyleSheet(NOTE); av.addWidget(t)
        n2 = QLabel("3시간 넘게 컴퓨터를 안 만지다가 처음 만진 시각만, 이 PC에만 남겨요."); n2.setStyleSheet(NOTE); n2.setWordWrap(True); av.addWidget(n2)
        v.addWidget(self.when_auto)
        self.when_fix = QWidget(); fh = QHBoxLayout(self.when_fix); fh.setContentsMargins(0, 0, 0, 0)
        fh.addWidget(QLabel("시각")); self.brief_time.setFixedWidth(th.px(80)); fh.addWidget(self.brief_time)
        n3 = QLabel("이때 찾아 두고, 보여 주는 건 자리에 있을 때예요."); n3.setStyleSheet(NOTE); fh.addWidget(n3, 1)
        v.addWidget(self.when_fix)

        def show(*_):
            a = self.when_grp.checkedId() == 0
            self.when_auto.setVisible(a); self.when_fix.setVisible(not a)
        self.when_grp.buttonClicked.connect(show); show()
        return w

    def brief_like_row(self):
        """'이런 거 더·그만' 누른 목록 보기·지우기"""
        b = QPushButton(); b.setAutoDefault(False)

        def name():
            c = self.app.cfg
            b.setText(f"더 {len(c.get('brief_more') or [])}개 · 그만 {len(c.get('brief_less') or [])}개 — 보기·지우기…")

        def go():
            d = QDialog(self); d.setWindowTitle("더 볼 소식 · 안 볼 소식"); d.resize(*th.size(460, 380)); v = QVBoxLayout(d)
            tip = QLabel("브리핑에서 누른 소식이에요. 다음에 찾을 때 비슷한 걸 더 찾거나 빼요. 골라서 지울 수 있어요."); tip.setWordWrap(True); v.addWidget(tip)
            lst = QListWidget(); lst.setSelectionMode(QListWidget.ExtendedSelection); v.addWidget(lst, 1)
            for k, lab in (("brief_more", "더"), ("brief_less", "그만")):
                for t in self.app.cfg.get(k) or []:
                    lst.addItem(f"[{lab}] {t}"); lst.item(lst.count() - 1).setData(Qt.UserRole, (k, t))
            r = QPushButton("고른 것 지우기"); r.setAutoDefault(False)

            def rm():
                for it in lst.selectedItems():
                    k, t = it.data(Qt.UserRole)
                    self.app.cfg[k] = [x for x in self.app.cfg.get(k) or [] if x != t]; lst.takeItem(lst.row(it))
                self.app.save_cfg(); name()
            r.clicked.connect(rm); v.addWidget(r)
            d.exec_()
        b.clicked.connect(go); name()
        return b

    # ── 매일 하는 게임 ──
    def tab_games(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        self.games_rows = {}
        grid = QGridLayout(); grid.setHorizontalSpacing(12); grid.setVerticalSpacing(6); v.addLayout(grid)
        games = self.app.games_cfg()

        def fill():
            while grid.count():
                x = grid.takeAt(0).widget()
                if x:
                    x.hide(); x.deleteLater()
            self.games_rows.clear()
            if not games:
                e = QLabel("아직 없어요. 전체화면 게임을 하면 여기 생기고, 처음 10분 넘게 한 게임은 펫이 한 번 물어봐요."); e.setStyleSheet(NOTE); e.setWordWrap(True)
                grid.addWidget(e, 0, 0, 1, 5); return
            for c, t in enumerate(("게임", "초기화", "오늘", "안 한 날 알려 주기")):
                h = QLabel(t); h.setStyleSheet("color:#a83b65;font-weight:bold;"); grid.addWidget(h, 0, c)
            for r, (k, g) in enumerate(sorted(games.items(), key=lambda x: (not x[1].get("daily"), -sum((x[1].get("log") or {}).values()))), 1):
                nm = QLineEdit(g.get("name") or k); nm.setToolTip(k); grid.addWidget(nm, r, 0)
                hh, mm = parse_hm(g.get("reset", RESET))
                te = QTimeEdit(QTime(hh, mm)); te.setDisplayFormat("HH:mm"); grid.addWidget(te, r, 1)
                n = self.app.game_today(k)
                td = QLabel(f"{fmt_mins(n)} ✓" if n >= 3 else "아직"); td.setStyleSheet("color:#2e9d5b;" if n >= 3 else NOTE); grid.addWidget(td, r, 2)
                on = QCheckBox(); on.setChecked(bool(g.get("daily"))); grid.addWidget(on, r, 3, Qt.AlignHCenter)
                x = QPushButton("✕"); x.setAutoDefault(False); x.setToolTip("목록에서 지우기"); x.setFixedWidth(th.px(30)); x.setStyleSheet("padding:3px 0;")
                x.clicked.connect(lambda _c, k=k: (games.pop(k, None), self.app.save_cfg(), fill())); grid.addWidget(x, r, 4)
                self.games_rows[k] = (nm, te, on)
            grid.setColumnStretch(0, 1)
        fill()
        tip = QLabel("초기화 1시간 반 전에 컴퓨터 앞에 있고, 그날 3분도 안 했을 때만 한 번 말해요. 게임 안 정보는 안 보고, 전체화면으로 떠 있던 시간만 세요.")
        tip.setWordWrap(True); tip.setStyleSheet(NOTE); v.addWidget(tip)
        return w

    def sit_apply(self):
        c = self.app.cfg
        if getattr(self, "when_grp", None) is not None:
            c["brief_when"] = "auto" if self.when_grp.checkedId() == 0 else "fix"
        if getattr(self, "quick_do", None) is not None:
            c["quick_do"] = self.quick_do.isChecked()
        if getattr(self, "game_scope", None) is not None:
            c["game_scope"] = self.game_scope.currentData()
        if getattr(self, "upd_away", None) is not None:
            c["upd_when"] = "away" if self.upd_away.isChecked() else "now"
        games = self.app.games_cfg()
        for k, (nm, te, on) in getattr(self, "games_rows", {}).items():
            g = games.get(k)
            if g is None:
                continue
            g["name"] = nm.text().strip()[:30] or g.get("name") or k
            g["reset"] = te.time().toString("HH:mm")
            if on.isChecked() != bool(g.get("daily")):
                g["daily"] = on.isChecked()
