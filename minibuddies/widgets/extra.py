"""위젯 셋 더 (기획안 15탄): 출석 · 오늘 한 줄 · AI 사용량"""

import json
import time

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QWidget

from minibuddies.widgets.desk import DeskWidget


class _Press(DeskWidget):
    """누르면(끌지 않고) 여는 위젯"""
    at = None

    def mousePressEvent(self, e):
        self.at = e.globalPos() if e.button() == Qt.LeftButton else None; super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        hit = self.at is not None and (e.globalPos() - self.at).manhattanLength() < 5 and not self._resize; self.at = None; super().mouseReleaseEvent(e)
        if hit:
            self.go()


class AttendW(_Press):
    def build(self):
        self.t = self.label(15, True); self.lay.addWidget(self.t); self.rows = self.label(13); self.rows.setWordWrap(True); self.rows.setAlignment(Qt.AlignTop); self.lay.addWidget(self.rows, 1); self.s = self.label(11, sub=True); self.lay.addWidget(self.s); self.setToolTip("누르면 남은 곳을 열어요"); self.n = 0; self.fill()

    def fill(self):
        a = self.app; ss = a.attend_sites(); left = {x["name"] for x in a.attend_sites(left_only=True)}; n = max(1, int((self.item.get("h") or 150) / self.k - 74) // 20)
        self.t.setText(f"출석 {len(ss) - len(left)} / {len(ss)}" if ss else "출석"); self.rows.setText("<br>".join(f"{'⬜' if x['name'] in left else '✅'} {x['name']}" for x in ss[:n]) + (f"<br>… {len(ss) - n}곳 더" if len(ss) > n else "") if ss else "아직 사이트가 없어요. 누르면 더하는 칸이 열려요."); self.s.setText("" if not ss else "오늘 다 했어요!" if not left else "누르면 시작해요")

    def tick(self):
        self.n += 1
        if self.n % 5 == 0:
            self.fill()

    def go(self):
        a = self.app
        if a.attend_sites(left_only=True):
            a.attend_start()
        elif not a.attend_sites():
            a.open_settings("알림·노래"); a.settings_dlg.settings_goto("알림·노래", "출석 한 바퀴")


class TodayW(_Press):
    def build(self):
        self.t = self.label(16, True); self.t.setWordWrap(True); self.s = self.label(12, sub=True); self.s.setWordWrap(True); self.lay.addStretch(1); self.lay.addWidget(self.t); self.lay.addWidget(self.s); self.lay.addStretch(1); self.setToolTip("누르면 꼬마 집이 열려요"); self.n = 0; self.fill()

    def fill(self):
        from minibuddies.ui.dialogs.home import hello, musts
        a = self.app; m = musts(a); new = (a.cfg.get("brief_card") or {}).get("st") in ("ready", "later"); un = len(a.inbox_unread())
        self.t.setText(f"오늘 챙길 것 {len(m)}개" if m else hello(a)[1]); self.s.setText(" · ".join([x[2] for x in m[:3]] + (["새 브리핑"] if new else []) + ([f"안 본 알림 {un}개"] if un else [])) or (hello(a)[2] or "챙길 것은 다 했어요"))

    def tick(self):
        self.n += 1
        if self.n % 20 == 0:
            self.fill()

    def go(self):
        self.app.open_home()


class Bars(QWidget):
    def __init__(self, w):
        super().__init__(); self.w = w; self.rows = []

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w = self.w; y = 0; step = int(33 * w.k); p.setFont(w.font_px(12))
        for name, pct, warn in self.rows:
            if y + step > self.height() + 4:
                break
            r = QRectF(0, y, self.width(), int(17 * w.k)); p.setPen(QColor(w.th["fg"])); v = f"{pct:.0f}%"; vw = p.fontMetrics().horizontalAdvance(v) + 8; p.drawText(r.adjusted(0, 0, -vw, 0), Qt.AlignVCenter, p.fontMetrics().elidedText(name, Qt.ElideRight, int(r.width() - vw))); p.drawText(r, Qt.AlignRight | Qt.AlignVCenter, v)
            b = QRectF(0, y + 20 * w.k, self.width(), 6 * w.k); c = QColor(w.th["acc"]); g = QColor(c); g.setAlpha(50); p.setPen(Qt.NoPen); p.setBrush(g); p.drawRoundedRect(b, 3, 3); b.setWidth(b.width() * min(1, pct / 100)); p.setBrush(QColor("#e0552f") if warn else c); p.drawRoundedRect(b, 3, 3); y += step


def usage_rows(d):
    """usage.json → [(이름, %, 경고)] 많이 쓴 것부터, 서비스마다 둘까지"""
    out, n = [], {}
    for r in sorted(d.get("rows") or [], key=lambda r: -float(r.get("pct") or 0)):
        s = r.get("svc") or "Claude"
        if s == "Cloudflare" or n.get(s, 0) >= 2:
            continue
        n[s] = n.get(s, 0) + 1; out.append((f"{s} {r.get('label', '')}", float(r.get("pct") or 0), bool((r.get("fc") or {}).get("warn"))))
    for r in (d.get("nai") or {}).get("rows") or []:
        out.append((f"그림 {r.get('label', '')}".strip(), float(r.get("pct") or 0), False))
    return out


class UsageW(_Press):
    def build(self):
        self.t = self.label(15, True); self.t.setText("AI 사용량"); self.lay.addWidget(self.t); self.b = Bars(self); self.lay.addWidget(self.b, 1); self.s = self.label(11, sub=True); self.s.setWordWrap(True); self.lay.addWidget(self.s); self.setToolTip("누르면 사용량 창이 열려요"); self.n = 0; self.fill()

    def fill(self):
        try:
            with open(self.app.USAGE_JSON, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            d = {}
        self.b.rows = usage_rows(d); self.b.update(); old = time.time() - float(d.get("ts") or 0); top = next((r for r in sorted(d.get("rows") or [], key=lambda r: -float(r.get("pct") or 0)) if (r.get("fc") or {}).get("say")), None)
        self.s.setText("아직 읽은 값이 없어요. 누르면 사용량 창이 열려요." if not self.b.rows else f"{int(old // 3600)}시간 전 값이에요" if old > 7200 else (top["fc"]["say"] if top else "")); self.s.setVisible(bool(self.s.text()))

    def tick(self):
        self.n += 1
        if self.n % 30 == 0:
            self.fill()

    def go(self):
        self.app.open_usage()
