"""환경설정 요약 카드 · 쉬운 모드 (기획안 5탄 ①②).

- 제목 상자 하나 = 카드 한 줄: 이름 + 지금 상태 한 줄. 누르면 그 카드만 펼쳐짐(한 번에 하나)
- 쉬운 모드(기본): 카드 안에서 잘 안 쓰는 줄은 '▾ 고급 N개 더'에 접음. 기본값에서 바꾼 줄은 고급이라도 늘 보임
- 왼쪽 목록 아래 [고급 설정까지 보기] (cfg.settings_all) → 고급 줄까지 전부
- 설정 찾기는 언제나 전부에서 찾고, 찾은 줄이 접혀 있으면 그 카드를 열어 보여 줌

저장·읽기 코드는 그대로: 조작칸을 옮기지 않고 상자를 감싸고 숨기기만 함 → 새 설정을 더해도 여기 안 적으면 그냥 다 보임.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAbstractButton, QAbstractSpinBox, QBoxLayout, QCheckBox, QComboBox, QDateTimeEdit, QFormLayout, QFrame, QGridLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

QSS = """
QFrame#card{background:#ffffff;border:1px solid #f3c6d8;border-radius:12px;}
QFrame#card[open="true"]{border-color:#e86a9b;}
QPushButton#cardhead{background:transparent;border:none;padding:0;text-align:left;min-height:54px;}
QPushButton#cardhead:hover{background:#fff4f8;border-radius:12px;}
QPushButton#cardhead:focus{background:#fff4f8;border:1px solid #e86a9b;border-radius:12px;}
QGroupBox#cardbody{border:none;border-top:1px dashed #f3c6d8;border-radius:0;margin:0;padding:4px 12px 4px 34px;background:transparent;}
QPushButton#adv{background:transparent;border:none;color:#a83b65;font-weight:bold;padding:4px 0;text-align:left;}
QPushButton#adv:hover{color:#e86a9b;}
"""


def small(text):
    """설정 줄 아래 작은 회색 설명"""
    w = QLabel(text); w.setWordWrap(True); w.setStyleSheet("color:#7d6573;font-size:9pt;"); w.setProperty("note", True)
    return w


def value_of(w):
    if isinstance(w, QComboBox):
        d = w.currentData()
        return d if d is not None else w.currentIndex()
    if isinstance(w, QAbstractButton):
        return w.isChecked()
    if isinstance(w, QLineEdit):
        return w.text().strip()
    if isinstance(w, QDateTimeEdit):
        return w.time().toString("HH:mm")
    if isinstance(w, QAbstractSpinBox):
        return w.value()
    return None


def _short(t):
    return t.split(" (")[0].strip()


def _on(self, *pairs):
    """켜져 있는 것들의 짧은 이름을 4개까지"""
    got = [name for attr, name in pairs if getattr(self, attr, None) is not None and getattr(self, attr).isChecked()]
    return " · ".join(got[:4]) + (f" 외 {len(got) - 4}" if len(got) > 4 else "") if got else "다 꺼져 있어요"


def _quiet(self):
    from minibuddies.controllers.quiet import CHAT_NAMES
    out = [CHAT_NAMES[max(0, self.chat_grp.checkedId())]]
    if self.q_night.isChecked():
        out.append(f"밤 {self.q_from.currentData()}~{self.q_to.currentData()}시 조용히")
    if self.q_meet.isChecked():
        out.append("회의 중 " + ("숨기" if self.q_how.currentData() == "hide" else "조용히"))
    return " · ".join(out)


def _play(self):
    t = _on(self, ("ag", "알아서 같이 놀기"), ("bb", "말풍선"), ("wx_cb", "날씨 따라"), ("cav", "커서 피하기"),
            ("stay_cb", "한 자리에"), ("nosky_cb", "하늘로 안 감"))
    return t + f" · 최대 {self.maxon_sp.value()}명"


def _alarm(self):
    on = [te.time().toString("HH:mm") for cb, te in self.al.values() if cb.isChecked()]
    return " · ".join(on[:5]) + (f" 외 {len(on) - 5}" if len(on) > 5 else "") if on else "다 꺼져 있어요"


def _music(self):
    return f"{self.music_tbl.rowCount()}곡 · {_short(self.music_player.currentText())}" + (" · 춤추기" if self.music_dance.isChecked() else "")


def _ask(self):
    out = [_short(self.ask_engine.currentText()), _short(self.ask_mode.currentText())]
    if self.app.gest("dbl") == "ask":
        out.append("따닥 = 물어보기")
    if self.my_name.text().strip():
        out.append(f"호칭 '{self.my_name.text().strip()}'")
    return " · ".join(out)


def _brief(self):
    if not self.brief_on.isChecked():
        return "꺼져 있어요"
    k = [x.text().strip() for x in self.brief_keys if x.text().strip()]
    when = "앉는 시간에 맞춰" if self.when_grp.checkedId() == 0 else f"매일 {self.brief_time.text().strip() or '09:00'}"
    return when + " · " + (", ".join(k[:3]) if k else "관심사를 아직 안 적었어요")


def _games(self):
    on = [nm.text() for nm, _t, cb in self.games_rows.values() if cb.isChecked()]
    return ("안 한 날 알려 줘요: " + ", ".join(on[:3])) if on else "알려 줄 게임이 없어요" if self.games_rows else "전체화면 게임을 하면 생겨요"


def _zone(self):
    n = sum(len(v) for v in self.zmap.zones.values())
    way = {"side": "글 쓸 때 비켜요", "fade": "글 쓸 때 비쳐요"}.get(self.type_way.currentData(), "")
    out = [f"못 가는 곳 {n}군데" if n else "어디든 다녀요", ("집에만 있기" if self.zone_home.isChecked() else "집 있음") if self.zmap.home else "", way]
    return " · ".join(x for x in out if x)


def _attend(self):
    on = [s["name"] for s in self.att if s.get("on", True)]
    return ("꺼져 있어요" if not self.att_on.isChecked() else ", ".join(on[:4]) + (f" 외 {len(on) - 4}" if len(on) > 4 else "")) if on else "출석할 사이트를 더해 주세요"


def _idle(self):
    return f"{self.idle_min.value()}분 비우면 마중" if self.idle_welcome.isChecked() else "꺼져 있어요"


# 상자 제목의 시작: (그림, 카드 이름, 요약, 고급 줄 [(속성 이름, 기본값)], 고급 줄 글자의 시작, 통째로 고급?)
CARDS = {
    "수다스러운 정도": ("🌙", None, _quiet, [("q_how", "quiet")], (), False),
    "혼자 노는 방식": ("🎈", None, _play, [("cav", True), ("stay_cb", False), ("stay_side", "right"), ("stay_x", 80),
                                     ("nosky_cb", False), ("maxon_sp", 5)], (), False),
    "다니는 곳": ("🚧", None, _zone, [], (), False),
    "주변 반응": ("💤", None, lambda s: _on(s, ("slp_cb", "수면 모드"), ("rst_cb", "제자리 모드"), ("cp_cb", "커서랑 놀기"), ("sy_cb", "PC 상태 반응")),
              [("cp_cb", True), ("sy_cb", True)], (), False),
    "자리 비움 마중": ("👋", None, _idle, [("idle_min", 5)], (), False),
    "알림 시각": ("⏰", None, _alarm, [], (), False),
    "매일 하는 게임": ("🎮", None, _games, [], (), False),
    "출석 한 바퀴": ("📅", None, _attend, [], (), False),
    "잘 자": ("🌙", None, lambda s: ("새벽 2시에 물어봐요 · " if s.night_ask.isChecked() else "부를 때만 · ") + "끝나면 " + s.night_how.currentText(), [], (), False),
    "노래 목록": ("🎵", None, _music, [("music_player", "hidden"), ("music_min", 60)], (), False),
    "친구에게 물어보기": ("💬", None, _ask,
                   [("gemini_key", ""), ("ask_ctl", True), ("ask_web", False), ("ask_screen", "auto"), ("ask_room", "one"),
                    ("ask_where", "app"), ("ask_send", True), ("quick_do", True)],
                   ("Claude Code:", "Claude 연결 가이드", "ChatGPT 연결", "대화 기록 보기", "친구들과 나눈"), False),
    "Claude가 내 컴퓨터에서": ("🔐", None, lambda s: _short(s.ask_power.currentText()), [("ask_power", "none")], (), True),
    "친구끼리 수다": ("👭", "친구끼리 수다", lambda s: f"{s.ai_chat_gap.value()}분마다 · 하루 {s.ai_chat_max.value()}번까지" if s.ai_chat.isChecked() else "꺼져 있어요",
                [("ai_chat_max", 5), ("ai_chat_gap", 40)], (), False),
    "관심사 브리핑": ("📰", "관심사 브리핑", _brief, [], (), False),
    "시작": ("🚀", None, lambda s: "윈도우 켤 때 같이 켜져요" if s.au.isChecked() else "직접 켜야 해요", [], (), False),
    "사용량 창": ("📊", "사용량 창", lambda s: "다 쓰기 전 · 풀렸을 때 알려 줘요" if s.ua_cb.isChecked() else "알림 꺼짐", [], (), False),
    "Claude 연결": ("🔌", None, lambda s: "켜짐 · Claude가 펫을 움직일 수 있어요" if s.mcp_on.isChecked() else "꺼져 있어요", [], (), False),
}
TABS = ("움직임·놀이", "알림·노래", "AI 대화", "연결·도구")
# 화면엔 없지만 설정 찾기에서 통할 말
FIND = {"수다스러운 정도": "조용히 가끔 보통 수다쟁이 말수 말 많이 혼잣말 시끄러", "알림 시각": "알람 시간 인사", "노래 목록": "음악 유튜브", "잘 자": "밤 마무리 끄기 절전 종료 예약 자러 갈게", "출석 한 바퀴": "출석체크 크랙 바베챗 챗플 출첵",
        "관심사 브리핑": "뉴스 소식", "시작": "자동 실행 부팅 시작 프로그램", "자리 비움 마중": "인사 다녀왔어", "다니는 곳": "금지 구역 못 가는 곳 집 글 쓸 때 비키기 자리 모니터 대기 위치",
        "Claude가 내 컴퓨터에서": "작업 권한 파일 명령"}


def leaves(item):
    """레이아웃 칸 하나 안의 위젯 전부"""
    if item is None:
        return []
    if item.widget() is not None:
        return [item.widget()]
    lay = item.layout()
    return [w for i in range(lay.count()) for w in leaves(lay.itemAt(i))] if lay is not None else []


def rows(lay):
    """눈에 보이는 줄 단위로 묶은 위젯들. 껍데기 위젯(그 자체론 조작칸이 아닌 것)은 안으로 들어감"""
    if lay is None:
        return []
    if isinstance(lay, QFormLayout):
        cells = []
        for r in range(lay.rowCount()):
            span = lay.itemAt(r, QFormLayout.SpanningRole)
            cells.append(leaves(span) if span else leaves(lay.itemAt(r, QFormLayout.LabelRole)) + leaves(lay.itemAt(r, QFormLayout.FieldRole)))
    elif isinstance(lay, QGridLayout):
        by = {}
        for i in range(lay.count()):
            by.setdefault(lay.getItemPosition(i)[0], []).extend(leaves(lay.itemAt(i)))
        cells = [by[k] for k in sorted(by)]
    elif isinstance(lay, QBoxLayout) and lay.direction() in (QBoxLayout.LeftToRight, QBoxLayout.RightToLeft):
        cells = [[w for i in range(lay.count()) for w in leaves(lay.itemAt(i))]]
    else:
        out = []
        for i in range(lay.count()):
            it = lay.itemAt(i)
            w = it.widget()
            if w is not None and type(w) is QWidget and w.layout() is not None:
                out += rows(w.layout())
            elif it.layout() is not None and not isinstance(it.layout(), QHBoxLayout):
                out += rows(it.layout())
            else:
                out.append(leaves(it))
        return [r for r in out if r]
    return [r for r in cells if r]


class Card(QFrame):
    def __init__(self, dlg, box, icon, name, summary, adv, adv_text, whole):
        super().__init__()
        self.dlg, self.box, self.summary, self.whole = dlg, box, summary, whole
        self.adv_spec = [(getattr(dlg, a), d) for a, d in adv if getattr(dlg, a, None) is not None]
        self.adv_text, self.adv_open = adv_text, False
        self.setObjectName("card"); self.setStyleSheet(QSS)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.head = QPushButton(); self.head.setObjectName("cardhead"); self.head.setCursor(Qt.PointingHandCursor)
        self.head.setAutoDefault(False)
        h = QHBoxLayout(self.head); h.setContentsMargins(12, 6, 14, 6); h.setSpacing(10)
        ic = QLabel(icon); ic.setFixedWidth(22); ic.setStyleSheet("font-size:13pt;"); h.addWidget(ic)
        tx = QVBoxLayout(); tx.setSpacing(1)
        self.title = QLabel(name or box.title()); self.title.setStyleSheet("font-weight:bold;color:#4a3a44;")
        self.sub = QLabel(); self.sub.setStyleSheet("color:#7d6573;font-size:9pt;")
        tx.addWidget(self.title); tx.addWidget(self.sub); h.addLayout(tx, 1)
        self.go = QLabel(); self.go.setStyleSheet("color:#a83b65;font-size:9pt;"); h.addWidget(self.go)
        for w in (ic, self.title, self.sub, self.go):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
            w.setProperty("nosearch", w is not self.title)         # 요약 글이 설정 찾기에 걸리지 않게
        self.head.setToolTip(box.title())
        v.addWidget(self.head)
        self.rows = rows(box.layout())
        box.setTitle(""); box.setObjectName("cardbody")
        v.addWidget(box)
        self.adv = QPushButton(); self.adv.setObjectName("adv"); self.adv.setCursor(Qt.PointingHandCursor); self.adv.setAutoDefault(False)
        self.adv.setProperty("nosearch", True)
        self.adv.clicked.connect(lambda: self.set_adv(not self.adv_open))
        ab = QHBoxLayout(); ab.setContentsMargins(42, 0, 12, 8); ab.addWidget(self.adv); ab.addStretch(1)
        self.adv_wrap = QWidget(); self.adv_wrap.setLayout(ab); v.addWidget(self.adv_wrap)
        self.head.clicked.connect(lambda: dlg.cards_open(self, self.box.isHidden()))
        self.watch()
        self.set_open(False)

    def watch(self):
        """조작칸이 바뀌면 요약 글도 바로"""
        up = lambda *_: self.refresh_sub()
        for w in self.box.findChildren(QWidget):
            if isinstance(w, QComboBox):
                w.currentIndexChanged.connect(up)
            elif isinstance(w, QCheckBox) or (isinstance(w, QPushButton) and w.isCheckable()):
                w.toggled.connect(up)
            elif isinstance(w, QDateTimeEdit):
                w.timeChanged.connect(up)
            elif isinstance(w, QAbstractSpinBox):
                w.valueChanged.connect(up)
            elif isinstance(w, QLineEdit) and not isinstance(w.parent(), QAbstractSpinBox):
                w.textChanged.connect(up)

    def refresh_sub(self):
        try:
            self.sub.setText(self.summary(self.dlg))
        except Exception:                            # 요약은 꾸밈일 뿐 — 못 만들면 비움
            self.sub.setText("")

    def changed(self):
        return [w for w, d in self.adv_spec if value_of(w) != d]

    def adv_rows(self):
        """접을 줄 — 기본값 그대로인 고급 줄만"""
        keep = self.changed()
        mine = [w for w, _ in self.adv_spec]
        stay = getattr(self.dlg, "stay_cb", None)
        out, last = [], False
        for r in self.rows:
            if last and len(r) == 1 and r[0].property("note"):
                out.append(r); continue              # 접은 줄 아래의 작은 설명도 같이
            last = False
            if any(w in keep for w in r):
                continue
            if stay is not None and stay.isChecked() and any(w in r for w in (self.dlg.stay_side, self.dlg.stay_x)):
                continue                             # 한 자리에 있기를 켰으면 어디에 있을지도 같이 보임
            if any(w in mine for w in r) or any(t and t.startswith(self.adv_text) for t in
                                                (w.text() for w in r if isinstance(w, (QLabel, QAbstractButton))) if self.adv_text):
                out.append(r); last = True
        return out

    def whole_hidden(self):
        return self.whole and not self.dlg.cards_all and not self.changed()

    def set_adv(self, on):
        self.adv_open = on
        self.layout_rows()

    def layout_rows(self):
        fold = [] if self.whole else self.adv_rows()
        ids = {id(w) for r in fold for w in r}
        for r in self.rows:
            for w in r:
                mine = id(w) in ids
                hide = mine and not (self.dlg.cards_all or self.adv_open)
                if mine or w.property("mbcard"):
                    w.setVisible(not hide)
                    w.setProperty("mbcard", mine); w.setProperty("mbfold", hide)
        n = len(fold)
        self.adv.setText("▴ 고급 접기" if self.adv_open else f"▾ 고급 {n}개 더")
        self.adv_wrap.setVisible(bool(n) and not self.dlg.cards_all and not self.box.isHidden())

    def set_open(self, on):
        self.box.setVisible(on)
        self.setProperty("open", "true" if on else "false"); self.style().unpolish(self); self.style().polish(self)
        self.go.setText("접기 ▴" if on else "바꾸기 ▾")
        if on:
            self.adv_open = False
        self.layout_rows(); self.refresh_sub()


class CardsMixin:
    cards_all = False

    def cards_setup(self, tabs):
        self.cards = []
        self.cards_foot = []
        self.cards_all = bool(self.app.cfg.get("settings_all", False))
        for i in range(tabs.count()):
            if tabs.tabText(i) not in TABS:
                continue
            sa = tabs.widget(i)
            page = sa.widget() if hasattr(sa, "widget") else sa
            self._cards_lift(page)
            mine = []
            for box in [g for g in page.findChildren(QGroupBox) if g.parentWidget() is page]:
                key = next((k for k in CARDS if box.title().startswith(k)), None)
                if key is None:
                    continue
                lay = page.layout()
                hold = QWidget(page)
                lay.replaceWidget(box, hold)
                card = Card(self, box, *CARDS[key])
                card.title.setProperty("find", FIND.get(key, ""))
                lay.replaceWidget(hold, card); hold.setParent(None); hold.deleteLater()
                mine.append(card)
            self.cards += mine
            foot = QWidget(); fh = QHBoxLayout(foot); fh.setContentsMargins(6, 2, 6, 2)
            lab = QLabel(); lab.setStyleSheet("color:#7d6573;"); fh.addWidget(lab); fh.addStretch(1)
            b = QPushButton("고급 설정까지 보기"); b.setAutoDefault(False); b.clicked.connect(lambda: self.cards_sw.setChecked(True)); fh.addWidget(b)
            lay = page.layout()
            if isinstance(lay, QFormLayout):
                lay.addRow(foot)
            else:
                lay.insertWidget(max(0, lay.count() - 1), foot)          # 맨 아래 늘어나는 빈칸 앞
            self.cards_foot.append((foot, lab, mine))
        self.cards_refresh()

    def _cards_lift(self, page):
        """상자 안의 상자를 밖으로 꺼내 카드 하나로 (작업 권한 · 자리 비움 마중)"""
        for g in page.findChildren(QGroupBox):
            if g.parentWidget() is page or not any(g.title().startswith(k) for k in CARDS):
                continue
            outer = g.parentWidget()
            while outer is not None and outer.parentWidget() is not page:
                outer = outer.parentWidget()
            g.parentWidget().layout().removeWidget(g)
            lay = page.layout()
            if isinstance(lay, QFormLayout):
                lay.insertRow(lay.getWidgetPosition(outer)[0] + 1, g)
            else:
                lay.insertWidget(lay.indexOf(outer) + 1, g)

    def cards_switch(self, nav):
        """왼쪽 목록 + 아래 [고급 설정까지 보기]"""
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(6)
        w.setFixedWidth(nav.width() if nav.minimumWidth() == 0 else nav.minimumWidth())
        v.addWidget(nav, 1)
        self.cards_sw = QCheckBox("고급 설정까지 보기"); self.cards_sw.setChecked(self.cards_all)
        self.cards_sw.setToolTip("꺼 두면 자주 쓰는 설정과 내가 바꾼 설정만 보여요. 설정 찾기는 언제나 전부에서 찾아요.")
        self.cards_sw.setStyleSheet("padding:2px 8px 4px;")
        self.cards_sw.toggled.connect(self.cards_set_all)
        v.addWidget(self.cards_sw)
        return w

    def cards_set_all(self, on):
        self.cards_all = bool(on)
        self.app.cfg["settings_all"] = self.cards_all; self.app.save_cfg()
        self.cards_refresh()

    def cards_refresh(self):
        for c in self.cards:
            c.setVisible(not c.whole_hidden())
            c.layout_rows(); c.refresh_sub()
        for foot, lab, mine in self.cards_foot:
            hid = [c for c in mine if c.whole_hidden()]
            foot.setVisible(bool(hid))
            lab.setText("고급 묶음 %d개가 더 있어요 (%s)" % (len(hid), ", ".join(c.title.text() for c in hid)) if hid else "")

    def cards_open(self, card, on=True):
        """한 번에 하나만 펼침 (같은 칸 안에서)"""
        if on:
            for c in self.cards:
                if c is not card and c.parentWidget() is card.parentWidget() and not c.box.isHidden():
                    c.set_open(False)
        card.set_open(on)

    def cards_reveal(self, w):
        """찾은 줄이 접혀 있으면 그 카드를 열어 줌"""
        for c in getattr(self, "cards", []):
            if w is c or c.isAncestorOf(w):
                if c.isHidden():
                    c.show()
                if c.box.isHidden():
                    self.cards_open(c)
                if w.property("mbfold"):
                    c.set_adv(True)
                return
