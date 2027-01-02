"""우정 수첩 (기획안 19탄): 친구 도감 오른쪽 — 길 · 생긴 것 · 편지, 그리고 추억 카드"""

import os
import shutil

from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from minibuddies.catalog import AFF_LV, AFF_NAME
from minibuddies.controllers.assistant.briefdata import josa
from minibuddies.controllers.bond import EDGE, UNLOCK, day_ko
from minibuddies.ui import theme as th
from minibuddies.ui.dialogs.settings.cards import small


class Path(QWidget):
    """단계 다섯 정거장을 잇는 길. 아직 못 간 정거장에는 거기서 생기는 것의 그림"""

    def __init__(self, pts):
        super().__init__(); self.pts = pts; self.setFixedHeight(th.px(92)); self.setMinimumWidth(th.px(420))

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); n = len(AFF_LV); r = th.px(17); y = th.px(30); x0 = th.px(44); w = self.width() - 2 * x0
        xs = [x0 + w * i / (n - 1) for i in range(n)]; lv = max(i for i, v in enumerate(AFF_LV) if self.pts >= v)
        part = (self.pts - AFF_LV[lv]) / (AFF_LV[lv + 1] - AFF_LV[lv]) if lv + 1 < n else 0; at = xs[lv] + part * (w / (n - 1))
        p.setPen(QPen(th.bg(QColor("#f3c6d8")), 6, Qt.SolidLine, Qt.RoundCap)); p.drawLine(int(xs[0]), y, int(xs[-1]), y)
        p.setPen(QPen(QColor("#e86a9b"), 6, Qt.SolidLine, Qt.RoundCap)); p.drawLine(int(xs[0]), y, int(at), y); f = p.font()
        for i, x in enumerate(xs):
            on = i <= lv; p.setPen(QPen(QColor("#e86a9b") if on else th.line(QColor("#e3a3bf")), 2)); p.setBrush(QColor("#e86a9b") if on else th.bg(QColor("#ffffff"))); box = QRectF(x - r, y - r, 2 * r, 2 * r); p.drawEllipse(box)
            f.setPixelSize(th.px(15)); f.setBold(False); p.setFont(f); p.setPen(QColor("white") if on else th.fg(QColor("#7d6573"))); p.drawText(box, Qt.AlignCenter, "♥" if on else UNLOCK[i][0][1])
            f.setPixelSize(th.px(12)); f.setBold(i == lv); p.setFont(f); p.setPen(th.fg(QColor("#a83b65" if i == lv else "#7d6573"))); p.drawText(QRectF(x - th.px(55), y + r + 4, th.px(110), th.px(34)), Qt.AlignHCenter | Qt.AlignTop, f"{AFF_NAME[i]}\n♥ {AFF_LV[i]}")


def _btn(t, fn, strong=False):
    b = QPushButton(t); b.setAutoDefault(False); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c=False: fn())
    if strong:
        b.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;")
    return b


def about_me(app, parent=None):
    """나를 부르는 이름·내 생일"""
    d = QDialog(parent); d.setWindowTitle("친구들에게 알려 주기"); f = QFormLayout(d); n = QLineEdit(app.cfg.get("my_name", "")); n.setMaxLength(12); n.setPlaceholderText("예: 지우"); b = QLineEdit((app.cfg.get("my_birthday") or "").replace("-", "월 ")); b.setPlaceholderText("예: 3월 14일")
    f.addRow("나를 부르는 이름", n); f.addRow("내 생일", b); f.addRow("", small("생일엔 단짝 친구들이 축하해 줘요. 이 PC에만 저장돼요."))
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.button(QDialogButtonBox.Ok).setText("확인"); bb.button(QDialogButtonBox.Cancel).setText("취소"); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); f.addRow(bb)
    if d.exec_() != QDialog.Accepted:
        return False
    return save_me(app, n.text(), b.text())


def save_me(app, name, birth):
    import re
    name = name.strip()
    if name != app.cfg.get("my_name", ""):
        app.cfg["my_name"] = name; app.cfg.pop("ask_sessions", None)                     # 호칭이 바뀌면 대화를 새로 시작
    m = re.findall(r"\d+", birth); ok = len(m) == 2 and 1 <= int(m[0]) <= 12 and 1 <= int(m[1]) <= 31
    app.cfg["my_birthday"] = f"{int(m[0]):02d}-{int(m[1]):02d}" if ok else ""; app.save_cfg()
    return True


class Book:
    """DexWindow 에 섞는 칸들 (self.app, self.fill_detail)"""

    def book(self, v, c, lv, pts):
        a = self.app; v.addWidget(Path(pts)); v.addWidget(small(a.aff_today_text(c) + " · 같이 있기 1시간에 1점, 쓰다듬기 세 번까지 2점씩, 물어보기 1점, 집중이나 출석 2점"))
        if lv + 1 < len(AFF_LV):
            nx = " · ".join(f"{i} {n}" for _k, i, n, _d in UNLOCK[lv + 1]); t = QLabel(f"<b>다음에 생길 것</b>  {nx}  <span style='color:#7d6573'>♥ {AFF_LV[lv + 1] - pts} 남음</span>"); t.setObjectName("line"); t.setWordWrap(True); v.addWidget(t)
        new = any(not x.get("read") for x in ((a.cfg.get("bond") or {}).get(c) or {}).get("letters") or [])
        if new:                                                       # 새 편지가 왔으면 맨 위에
            self.letters(v, c)
        v.addWidget(QLabel("<b>지금까지 생긴 것</b>"))
        for n in range(1, lv + 1):
            for k, i, name, desc in UNLOCK[n]:
                if k == "letter":                                      # 편지는 아래에 따로
                    continue
                v.addWidget(self.gift(c, k, i, name, desc))
        if lv == 0:
            v.addWidget(small("아직 없어요. 하루 몇 시간씩 같이 있으면 일주일 안에 친구가 돼요."))
        if not new:
            self.letters(v, c)

    def gift(self, c, k, icon, name, desc):
        a = self.app; f = QFrame(); f.setObjectName("box"); h = QHBoxLayout(f); h.setContentsMargins(10, 6, 8, 6); r = a.bond(c)
        if k == "nick" and r.get("nick"):
            desc = f"지금 별명: {r['nick']}"
        elif k == "greet":
            me = a.my_call(c); desc = f"'{me}'{josa(me, '으로', '로')} 불러요" if me else "나를 부르는 이름을 알려 주세요"
        t = QLabel(f"{icon}  <b>{name}</b><br><span style='color:#7d6573;font-size:8.5pt'>{desc}</span>"); t.setWordWrap(True); h.addWidget(t, 1)
        if k == "nick":
            h.addWidget(_btn("바꾸기" if r.get("nick") else "지어 주기", lambda: self.ask_nick(c)))
        elif k in ("greet", "anniv"):
            h.addWidget(_btn("이름·생일", lambda: about_me(a, self) and self.fill_detail()))
        elif k == "pose":
            h.addWidget(_btn("손 키스", lambda: self.pose(c))); h.addWidget(_btn("찰칵", lambda: self.shot(c, None)))
        elif k == "photo":
            o = next((b.char for b in a.buddies if b.char != c), None) or next((x for x in a.friends_list() if x != c), None); h.addWidget(_btn(f"{a.nick(o)}{th_wa(a.nick(o))} 찍기" if o else "찍기", lambda: self.shot(c, o)))
        elif k == "edge":
            for col, lab in EDGE:
                b = QPushButton("✓" if r.get("edge") == col else ""); b.setAutoDefault(False); b.setFixedSize(24, 24); b.setToolTip(lab); b.setStyleSheet(f"background:{col};color:white;border:none;border-radius:12px;padding:0;font-weight:bold;"); b.clicked.connect(lambda _c=False, col=col: self.edge(c, col)); h.addWidget(b)
        return f

    def ask_nick(self, c):
        s, ok = QInputDialog.getText(self, "별명", f"{self.app.chars[c]['label']}의 별명 (12자까지, 비우면 원래 이름)", text=self.app.bond(c).get("nick") or "")
        if ok:
            self.app.set_nick(c, s); self.fill_grid()

    def edge(self, c, col):
        r = self.app.bond(c); r["edge"] = None if r.get("edge") == col else col; self.app.save_cfg(); self.fill_detail()

    def pose(self, c):
        b = next((x for x in self.app.buddies if x.char == c and x.surface), None)
        if b is None:
            self.note("화면에 나와 있을 때 부탁할 수 있어요"); return
        b.vx = 0; b.set("kiss", 110)

    def shot(self, c, other):
        self.photo_view(self.app.photo_take(c, other))

    def note(self, t):
        self.hint.setText(t)

    def photo_view(self, path):
        d = QDialog(self); d.setWindowTitle("찰칵"); v = QVBoxLayout(d); im = QLabel(); im.setPixmap(QPixmap(path).scaledToWidth(th.px(560), Qt.SmoothTransformation)); v.addWidget(im); h = QHBoxLayout()
        h.addWidget(_btn("액자에 걸기", lambda: (self.app.photo_hang(path), d.accept()), True)); h.addWidget(_btn("복사", lambda: QApplication.clipboard().setPixmap(QPixmap(path)))); h.addWidget(_btn("폴더 열기", lambda: _open(os.path.dirname(path)))); h.addStretch(1); h.addWidget(_btn("닫기", d.accept)); v.addLayout(h); self.photo_dlg = d; d.show()

    def letters(self, v, c):
        a = self.app; r = (a.cfg.get("bond") or {}).get(c) or {}; ls = r.get("letters") or []
        if not ls and not r.get("wait"):
            return
        h = QHBoxLayout(); h.addWidget(QLabel("<b>편지</b>"), 1); ck = QCheckBox("Claude가 쓰기"); ck.setToolTip("끄면 정해 둔 글로 써요"); ck.setChecked(bool(a.cfg.get("letter_claude"))); ck.toggled.connect(lambda x: (a.cfg.__setitem__("letter_claude", x), a.save_cfg())); h.addWidget(ck); v.addLayout(h)
        for x in ls:
            t = QLabel(f"<span style='color:#7d6573;font-size:8.5pt'>{day_ko(x['d'])} · {AFF_NAME[x['k']]}{'' if x.get('read') else ' · 새 편지'}</span><br>" + x["text"].replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")); t.setObjectName("line"); t.setWordWrap(True); v.addWidget(t)
        if any(not x.get("read") for x in ls):
            for x in ls:
                x["read"] = True
            a.save_cfg()
        if r.get("wait"):
            v.addWidget(small(f"쓰고 있는 편지 {len(r['wait'])}통 · 하루에 한 통씩 와요"))

    # ── 추억 카드 ──
    def memories(self, i=-1):
        a = self.app; ms = a.cfg.get("memories") or []; w = QWidget(); v = QVBoxLayout(w); v.setAlignment(Qt.AlignTop)
        if not ms:
            v.addStretch(1); t = QLabel("<b style='font-size:12pt'>아직 추억 카드가 없어요</b><br><br>매일 밤 쓰는 일기를 모아서, 달이 바뀌면 한 장씩 만들어요."); t.setAlignment(Qt.AlignCenter); v.addWidget(t); v.addStretch(1); return w
        i = max(0, min(len(ms) - 1, i if i >= 0 else len(ms) - 1)); m = ms[i]; pm = a.memory_pic(m); h = QHBoxLayout(); pv = _btn("‹ 지난달", lambda: self.show_memories(i - 1)); pv.setEnabled(i > 0); nx = _btn("다음 달 ›", lambda: self.show_memories(i + 1)); nx.setEnabled(i < len(ms) - 1)
        h.addWidget(pv); t = QLabel(f"<b>{m['ym'][:4]}년 {int(m['ym'][5:])}월</b>"); t.setAlignment(Qt.AlignCenter); h.addWidget(t, 1); h.addWidget(nx); v.addLayout(h)
        im = QLabel(); im.setAlignment(Qt.AlignCenter); im.setPixmap(pm.scaledToWidth(th.px(600), Qt.SmoothTransformation)); v.addWidget(im); path = os.path.join(a.photo_dir(), f"추억 {m['ym']}.png"); h = QHBoxLayout(); h.addStretch(1)
        h.addWidget(_btn("액자에 걸기", lambda: (pm.save(path), a.photo_hang(path), self.note("바탕화면 액자에 걸었어요")), True)); h.addWidget(_btn("다운로드 폴더에 저장", lambda: (pm.save(path), shutil.copy(path, _down()), self.note("다운로드 폴더에 저장했어요")))); h.addStretch(1); v.addLayout(h)
        return w


def th_wa(w):
    n = ord(w[-1]) - 0xAC00
    return "이랑" if 0 <= n < 11172 and n % 28 else "랑"


def _down():
    d = os.path.join(os.path.expanduser("~"), "Downloads")
    return d if os.path.isdir(d) else os.path.expanduser("~")


def _open(d):
    from PyQt5.QtCore import QUrl
    from PyQt5.QtGui import QDesktopServices
    QDesktopServices.openUrl(QUrl.fromLocalFile(d))
