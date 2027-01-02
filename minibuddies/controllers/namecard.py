"""이름표 카드 (기획안 2탄 ②): 캐릭터를 한 번 누르면 옆에 작은 카드.

처음엔 마우스를 1.5초 올려 두면 떴는데, 쓰다듬는 것과 똑같은 동작이라 언제 뜨는지 알 수 없었음 → 누르면 뜨는 걸 기본으로.
가만히 올려 두기 = 쓰다듬기만. 설정 › 화면 › 이름표 카드 띄우기 = 누르면(click) / 올려 두면(hover) / 안 띄우기.

- 한 번 더 누르거나 마우스가 펫·카드 밖으로 나가면(0.6초) 닫힘. 따닥(물어보기)이면 안 뜸
- 게임·끌기·합동 장면 중엔 안 뜸. 집중 모드에서는 직접 눌렀을 때만
- 떠 있는 동안 펫은 걸어가지 않음
"""

from PyQt5.QtCore import QRect, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget
from minibuddies.ui import theme as th

from minibuddies.catalog import AFF_LV, AFF_NAME

STATE_TEXT = {
    "idle": "가만히 쉬는 중", "stand": "가만히 쉬는 중", "walk": "산책 중", "run": "뛰어다니는 중", "sit": "앉아서 쉬는 중",
    "sleep": "자는 중 zZ", "nap": "꾸벅꾸벅 조는 중", "read": "책 읽는 중", "game": "게임하는 중", "happy": "기분 좋은 중",
    "climb": "벽 타는 중", "wallclimb": "벽 타는 중", "hang": "매달려 노는 중", "dance": "춤추는 중", "eat": "간식 먹는 중",
    "roll": "뒹굴뒹굴하는 중", "pout": "삐친 중", "cheer": "만세 하는 중",
}
QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:9.5pt;color:#5a3a4c;background:transparent;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:9px;padding:5px 4px;}
QPushButton:hover{background:#f7cfe0;} QPushButton:disabled{color:#d6bcc8;background:#fdf6f9;}
QPushButton#gear{background:transparent;border:none;color:#c79aaf;font-size:11pt;padding:0;} QPushButton#gear:hover{color:#e86a9b;}
QLabel#now{background:white;border:1px solid #f3c6d8;border-radius:9px;padding:5px 8px;}
QProgressBar{background:#fbe3ee;border:none;border-radius:3px;max-height:7px;}
QProgressBar::chunk{background:#e86a9b;border-radius:3px;}
"""


class NameCard(QWidget):
    def __init__(self, app):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        self.app = app; self.b = None
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(QSS); self.setFixedWidth(th.px(250))
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(5)
        hd = QHBoxLayout(); hd.setSpacing(4)
        self.nm = QLabel(); hd.addWidget(self.nm, 1)
        gear = QPushButton("⚙"); gear.setObjectName("gear"); gear.setFixedSize(24, 22); gear.setCursor(Qt.PointingHandCursor)
        gear.setToolTip("이 카드를 언제 띄울지 정하기"); gear.clicked.connect(lambda: (self.hide(), self.app.open_settings_search("이름표 카드 띄우기")))
        hd.addWidget(gear, 0, Qt.AlignTop); v.addLayout(hd)
        self.aff = QLabel(); v.addWidget(self.aff)
        self.bar = QProgressBar(); self.bar.setRange(0, 1000); self.bar.setTextVisible(False); v.addWidget(self.bar)
        self.sub = QLabel(); self.sub.setStyleSheet("color:#7d6573;font-size:8.5pt;"); v.addWidget(self.sub)
        self.now = QLabel(); self.now.setObjectName("now"); v.addWidget(self.now)
        g = QGridLayout(); g.setSpacing(5)
        self.btn = {}
        for i, (k, lab) in enumerate((("ask", "물어보기"), ("pat", "쓰다듬기"), ("outfit", "옷 갈아입기"), ("out", "잠깐 외출"))):
            b = QPushButton(lab); b.clicked.connect(lambda _c, k=k: self.act(k)); g.addWidget(b, i // 2, i % 2); self.btn[k] = b
        v.addLayout(g)
        self.looks = QHBoxLayout(); self.looks.setSpacing(5); v.addLayout(self.looks); self._looks_key = None      # 옷 그림 세 장 (14탄)
        self.tip = QLabel(); self.tip.setAlignment(Qt.AlignCenter); self.tip.setWordWrap(True); self.tip.setStyleSheet("color:#7d6573;font-size:8.5pt;"); v.addWidget(self.tip)
        self.out = 0
        self.t = QTimer(self, timeout=self.watch); self.t.setInterval(200)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath(); path.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 14, 14)
        p.fillPath(path, th.bg(QColor(255, 240, 247, 248))); ed = self.app.edge_of(self.b.char) if self.b is not None else None; p.setPen(QPen(QColor(ed), 3) if ed else QPen(th.line(QColor(232, 106, 155, 100)), 1)); p.drawPath(path)

    def fill(self):
        a, b = self.app, self.b
        c = b.char
        pts = int(a.aff(c)); lv = a.aff_level(pts)
        of = a.outfit.get(c)
        ofl = a.outfit_label(c, of) if len(a.outfits.get(c, {})) > 1 and of else ""
        self.nm.setText(f"<b style='font-size:12pt'>{a.nick(c)}</b> <span style='color:#7d6573'>{ofl}</span>")
        self.aff.setText(f"<span style='color:#e86a9b;font-size:11pt'>{'♥' * (lv + 1)}{'♡' * (len(AFF_LV) - lv - 1)}</span> <b>{AFF_NAME[lv]}</b>")
        nxt = AFF_LV[lv + 1] if lv + 1 < len(AFF_LV) else None
        self.bar.setValue(int((pts - AFF_LV[lv]) / (nxt - AFF_LV[lv]) * 1000) if nxt else 1000)
        mins = int(((a.cfg.get("day_stats") or {}).get(_today(), {}).get("chars") or {}).get(c, 0))
        together = f"{mins // 60}시간 {mins % 60}분" if mins >= 60 else f"{mins}분"
        self.sub.setText((f"'{AFF_NAME[lv + 1]}'까지 ♥ {nxt - pts}" if nxt else "최고 단계예요") + f" · 오늘 같이 {together}")
        self.now.setText("지금 · " + STATE_TEXT.get(b.state, "같이 노는 중"))
        self.fill_looks(c)
        self.btn["out"].setEnabled(bool(b.surface) and not (a.chars.get(c) or {}).get("stay"))   # LD 는 외출 없음
        self.adjustSize()

    def fill_looks(self, c):
        a = self.app; n = len(a.outfits.get(c, {})); ofs = a.outfit_recent(c) if n > 1 else []; key = (c, tuple(ofs), a.outfit.get(c))
        self.btn["outfit"].setVisible(n > 1); self.btn["outfit"].setText("옷장 열기" + (f" ({n}벌)" if n > 3 else ""))
        if key == self._looks_key:
            return
        self._looks_key = key
        while self.looks.count():
            w = self.looks.takeAt(0).widget(); w.hide(); w.setParent(None); w.deleteLater()
        if not ofs:
            return
        from PyQt5.QtCore import QSize
        from PyQt5.QtGui import QIcon
        from minibuddies.ui.dialogs.settings.chargrid import outfit_thumb
        for o in ofs:
            b = QPushButton(); b.setIcon(QIcon(outfit_thumb(a, c, o))); b.setIconSize(QSize(th.px(58), th.px(54))); b.setCheckable(True); b.setChecked(a.outfit.get(c) == o); b.setToolTip(a.outfit_label(c, o)); b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet("QPushButton{background:#fff8fb;border:2px solid #f3c6d8;padding:3px;} QPushButton:checked{border-color:#cf3f76;background:#fdeaf2;}"); b.clicked.connect(lambda _c=False, o=o: a.set_outfit(c, o)); self.looks.addWidget(b, 1)

    def show_for(self, b):
        self.b = b; self.out = 0
        n = int(self.app.cfg.get("name_card_n", 0) or 0)
        click = self.app.name_card_how() == "click"
        self.tip.setText("누르면 열리고, 마우스를 치우면 닫혀요" if click else "마우스를 올려 두면 열려요 (⚙ 에서 바꿔요)")
        self.tip.setVisible(n < 3)                                # 처음 세 번만
        if n < 3:
            self.app.cfg["name_card_n"] = n + 1; self.app.save_cfg()
        self.fill()
        g = b.geometry(); sc = b.scr()
        x = g.right() + 6 if g.right() + 6 + self.width() <= sc.right() else g.left() - 6 - self.width()
        y = max(sc.top() + 4, min(g.top() + g.height() // 4, sc.bottom() - self.height() - 4))
        self.move(int(x), int(y)); self.show(); self.raise_()
        self.t.start()
        self.app.ask_log("name card: open")

    def watch(self):
        b = self.b
        if b is None or b not in self.app.buddies:
            self.hide(); return
        cur = QCursor.pos()
        zone = b.geometry().united(self.geometry()).adjusted(-12, -12, 12, 12)
        if QApplication.activePopupWidget() is not None:   # 옷 고르기 메뉴가 떠 있는 동안은 그대로
            return
        self.out = 0 if zone.contains(cur) else self.out + 1       # 잠깐 스쳐 나간 건 봐줌
        if self.out >= 3 or (getattr(b, "drag", None) is not None and getattr(b, "moved", False)):
            self.hide(); return
        if b.surface is not None and b.state in ("walk", "run", "crawl", "roll"):   # 카드를 두고 걸어가지 않게
            b.vx = 0; b.goal = None; b.set("idle", 60)
        self.fill()

    def hideEvent(self, e):
        self.t.stop(); super().hideEvent(e)

    def act(self, k):
        a, b = self.app, self.b
        if b is None or b not in a.buddies:
            return
        if k == "ask":
            self.hide(); a.ask_claude(b)
        elif k == "pat":
            b.vx = 0; b.set("happy", 150); a.touch(b, "pat"); self.fill()
        elif k == "outfit":
            self.hide(); a.open_wardrobe(b.char)
        elif k == "out":
            self.hide(); a.leave(b, travel=True)


def _today():
    import datetime
    return datetime.date.today().isoformat()


class NameCardController:
    def name_card_how(self):
        """click(한 번 누르면) | hover(올려 두면) | off"""
        return "hover" if self.gest("pat") == "card" else "click" if self.gest("tap") == "card" else "off"

    def gest(self, k):
        """손짓 k 의 결과. 아직 안 정했으면 예전 설정(name_card · ask_dbl)대로"""
        g = self.cfg.get("gest") or {}
        if k in g:
            return g[k]
        card = (self.cfg.get("name_card_how") or "click") if self.cfg.get("name_card", True) else "off"
        return {"tap": "card" if card == "click" else "none", "dbl": "ask" if self.cfg.get("ask_dbl", True) else "none", "pat": "card" if card == "hover" else "pat", "wheel": "none"}[k]

    def name_card_set(self, how):
        self.cfg["name_card"] = how != "off"
        if how != "off":
            self.cfg["name_card_how"] = how
        g = self.cfg.get("gest") or {}
        if g:                                            # '펫을 만지면'에서 정한 것도 같이
            g["tap"] = "card" if how == "click" else ("none" if g.get("tap") == "card" else g.get("tap", "none"))
            g["pat"] = "card" if how == "hover" else "pat"

    def name_card_hide(self):
        nc = getattr(self, "name_card", None)
        if nc is not None and nc.isVisible():
            nc.hide()

    def name_card_click(self, b):
        """한 번 누름: 열기, 이미 떠 있으면 닫기"""
        if self.gest("tap") != "card":
            return
        nc = getattr(self, "name_card", None)
        if nc is not None and nc.isVisible() and nc.b is b:
            nc.hide(); return
        self.name_card_open(b)

    def name_card_maybe(self, b):
        """펫 input.check_pat 이 1.5초 지났을 때 부름"""
        if self.name_card_how() == "hover" and getattr(self, "focus_phase", None) != "work":
            self.name_card_open(b)

    def name_card_open(self, b):
        if getattr(self, "game_on", False) or b not in self.buddies or getattr(self, "scene", None) or b.surface is None \
                or getattr(b, "drag", None) is not None:
            return
        nc = getattr(self, "name_card", None)
        if nc is None:
            nc = self.name_card = NameCard(self)
        if nc.isVisible() and nc.b is b:
            return
        nc.show_for(b)
