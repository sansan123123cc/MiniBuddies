"""Settings dialog layout, search and application of options."""

import os
import random
import re
from PyQt5.QtCore import QPoint, QTimer, Qt
from PyQt5.QtGui import QPainter, QPixmap
from PyQt5.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from minibuddies.ui import theme as th
from minibuddies.catalog import ALARMS, APP_NAME, TICK
from minibuddies.desktop import CHAR_SCREEN, target_screen
from minibuddies.runtime import BASE
from minibuddies.ui.dialogs.settings.activities import ActivityTabs
from minibuddies.ui.dialogs.settings.sit_tab import SitTab
from minibuddies.ui.dialogs.settings.appearance import AppearanceTabs
from minibuddies.ui.dialogs.settings.characters import CharacterTabs
from minibuddies.ui.dialogs.settings.integrations import IntegrationTabs
from minibuddies.ui.dialogs.settings.market import MarketPanel
from minibuddies.ui.dialogs.settings.packs import InstalledPacks
from minibuddies.ui.dialogs.settings.quick import QuickTab
from minibuddies.ui.dialogs.settings.hotkeys_tab import HotkeysTab
from minibuddies.ui.dialogs.settings.quiet_tab import QuietTab
from minibuddies.ui.theme import level_of
from minibuddies.ui.dialogs.settings.attend_tab import AttendTab
from minibuddies.ui.dialogs.settings.mail_tab import MailTab
from minibuddies.ui.dialogs.settings.errand_tab import ErrandTab
from minibuddies.ui.dialogs.settings.cards import CardsMixin
from minibuddies.ui.dialogs.settings.touch_tab import TouchTab
from minibuddies.ui.dialogs.settings.zone_tab import ZoneTab
from minibuddies.ui.dialogs.settings.diet import DietMixin
from minibuddies.ui.dialogs.settings.find import PATH as FOUND_PATH, FoundDelegate, search as settings_search
from minibuddies.ui.dialogs.settings.wall import WallpaperTab
from minibuddies.ui.dialogs.settings.widgets_tab import WidgetsTab
from minibuddies.ui.widgets import Bubble


def settings_qss():
    """환경설정 창 분홍 테마 (체크 표시 그림은 처음 한 번 임시 폴더에 그려 둠)"""
    import tempfile
    tmp = tempfile.gettempdir()
    ck = os.path.join(tmp, "minibuddies_check.png")
    up, dn = os.path.join(tmp, "minibuddies_up.png"), os.path.join(tmp, "minibuddies_dn.png")
    for path, pts in ((up, ((2, 10), (8, 3), (14, 10))), (dn, ((2, 3), (8, 10), (14, 3)))):
        if not os.path.exists(path):
            try:
                from PyQt5.QtGui import QColor, QPolygon
                pm = QPixmap(16, 13); pm.fill(Qt.transparent)
                pa = QPainter(pm); pa.setRenderHint(QPainter.Antialiasing)
                pa.setPen(Qt.NoPen); pa.setBrush(QColor("#c23f72"))
                pa.drawPolygon(QPolygon([QPoint(x, y) for x, y in pts])); pa.end()
                pm.save(path)
            except Exception:
                pass
    if not os.path.exists(ck):
        try:
            from PyQt5.QtGui import QPen, QColor
            pm = QPixmap(32, 32); pm.fill(Qt.transparent)
            pa = QPainter(pm); pa.setRenderHint(QPainter.Antialiasing)
            pa.setPen(QPen(QColor("white"), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            pa.drawPolyline(QPoint(7, 17), QPoint(13, 23), QPoint(25, 9)); pa.end()
            pm.save(ck)
        except Exception:
            pass
    ck, up, dn = (x.replace("\\", "/") for x in (ck, up, dn))
    return """
QDialog{background:#fff4f8;}
QDialog QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;color:#4a3a44;}
QTabWidget::pane{border:1px solid #f3c6d8;border-radius:12px;background:#fffafc;top:-1px;}
QTabBar::tab{background:#fbe3ee;color:#9a4d6e;border:1px solid #f3c6d8;border-bottom:none;padding:7px 18px;margin-right:3px;
  border-top-left-radius:10px;border-top-right-radius:10px;}
QTabBar::tab:selected{background:#fffafc;color:#c23f72;font-weight:bold;}
QTabBar::tab:hover:!selected{background:#f7d3e3;}
QGroupBox{border:1px solid #f3c6d8;border-radius:12px;margin-top:16px;padding:12px 8px 8px;background:#ffffff;}
QGroupBox QGroupBox{background:#fff8fb;}
QGroupBox::title{subcontrol-origin:margin;left:14px;padding:0 6px;color:#c23f72;font-weight:bold;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:9px;padding:5px 14px;min-height:20px;}
QPushButton:hover{background:#f7cfe0;}
QPushButton:pressed{background:#f0b7cf;}
QPushButton:default{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;}
QPushButton:disabled{color:#c9a9b8;background:#f8eef3;}
QCheckBox{spacing:8px;}
QCheckBox::indicator,QListWidget::indicator{width:17px;height:17px;border:1px solid #e3a3bf;border-radius:5px;background:white;}
QCheckBox::indicator:hover{border-color:#e86a9b;}
QCheckBox::indicator:checked,QListWidget::indicator:checked{background:#e86a9b;border-color:#e86a9b;image:url(%(ck)s);}
QComboBox,QSpinBox,QTimeEdit,QLineEdit{background:white;border:1px solid #f0c3d6;border-radius:8px;padding:3px 8px;min-height:22px;}
QComboBox:focus,QSpinBox:focus,QLineEdit:focus,QTimeEdit:focus{border-color:#e86a9b;}
QComboBox::drop-down{border:none;width:22px;}
QComboBox::down-arrow{image:url(%(dn)s);width:12px;height:9px;margin-right:8px;}
QAbstractSpinBox::up-button,QAbstractSpinBox::down-button{width:16px;border:none;background:transparent;}
QAbstractSpinBox::up-arrow{image:url(%(up)s);width:10px;height:7px;}
QAbstractSpinBox::down-arrow{image:url(%(dn)s);width:10px;height:7px;}
QComboBox QAbstractItemView{background:white;border:1px solid #f0c3d6;selection-background-color:#fbe3ee;selection-color:#a83b65;}
QSlider::groove:horizontal{height:6px;background:#f3d9e5;border-radius:3px;}
QSlider::sub-page:horizontal{background:#e86a9b;border-radius:3px;}
QSlider::handle:horizontal{background:white;border:2px solid #e86a9b;width:14px;margin:-6px 0;border-radius:9px;}
QScrollArea{background:transparent;border:none;}
QScrollArea > QWidget > QWidget{background:transparent;}
QScrollBar:vertical{background:transparent;width:10px;margin:2px;}
QScrollBar::handle:vertical{background:#f0c3d6;border-radius:4px;min-height:30px;}
QScrollBar:horizontal{background:transparent;height:10px;margin:2px;}
QScrollBar::handle:horizontal{background:#f0c3d6;border-radius:4px;min-width:30px;}
QScrollBar::add-line,QScrollBar::sub-line{height:0;width:0;}
QScrollBar::add-page,QScrollBar::sub-page{background:transparent;}
QListWidget,QTableWidget,QTextBrowser{background:white;border:1px solid #f0c3d6;border-radius:8px;}
QListWidget#found::item{padding:4px 6px;}
QHeaderView::section{background:#fbe3ee;color:#9a4d6e;border:none;padding:4px;}
QListWidget#nav{background:transparent;border:none;padding:0;outline:0;font-size:10.5pt;}
""" % {"ck": ck, "up": up, "dn": dn}


class SideTabs(QTabWidget):
    """탭 대신 왼쪽 카테고리 목록 (QTabWidget 그대로라 검색·스크롤 감싸기 코드는 그대로 씀)"""

    def __init__(self):
        super().__init__()
        from minibuddies.ui.dialogs.settings.nav import Nav
        self.tabBar().hide()
        self.nav = Nav()
        self.nav.currentRowChanged.connect(lambda i: i >= 0 and self.setCurrentIndex(i))
        self.currentChanged.connect(lambda i: self.nav.currentRow() != i and self.nav.setCurrentRow(i))

    def tabInserted(self, index):
        super().tabInserted(index)
        self.nav.insertItem(index, self.tabText(index))
        if self.currentIndex() == index:
            self.nav.setCurrentRow(index)

    def tabRemoved(self, index):
        super().tabRemoved(index)
        self.nav.takeItem(index)


def soften(page):
    """창이 좁거나 글자가 클 때 오른쪽이 안 잘리게: 긴 글은 줄을 바꾸고, 고르기 칸은 줄어들 수 있게"""
    from PyQt5.QtWidgets import QComboBox
    for x in page.findChildren(QLabel):
        if not x.wordWrap() and x.pixmap() is None and not x.property("mbline") and len(re.sub(r"<[^>]*>", "", x.text())) > 26:
            x.setWordWrap(True)
    for x in page.findChildren(QComboBox):
        if x.minimumWidth() < 40:
            x.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); x.setMinimumContentsLength(min(14, max([len(x.itemText(i)) for i in range(x.count())] or [6])))


class SettingsDialog(CardsMixin, DietMixin, QuickTab, HotkeysTab, QuietTab, SitTab, AttendTab, MailTab, ErrandTab, TouchTab, ZoneTab, CharacterTabs, WallpaperTab, WidgetsTab, AppearanceTabs, ActivityTabs, IntegrationTabs, QDialog):
    """환경설정 창 — 고른 값은 [확인]/[적용]을 눌러야 반영되고 settings.json 에 저장됨"""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle(f"환경설정 — {APP_NAME}")
        self.setWindowFlags(Qt.Dialog | Qt.WindowCloseButtonHint | Qt.WindowMinimizeButtonHint | Qt.WindowMaximizeButtonHint)   # 항상 위 X (보고 있을 때만 펫보다 위)
        self.setMinimumWidth(th.px(900))
        self.setStyleSheet(settings_qss())
        tabs = SideTabs()
        self.picks = {}
        self.group_btns = []
        self.group_scr = []
        self.outfit_box = {}
        # 왼쪽 목록의 묶음은 nav.PLACE: 펫 · 바탕화면 · 비서 · 컴퓨터 · 창작 (같은 묶음끼리 붙여서 더할 것)
        etc_w = self.tab_etc()                 # AI 대화 (여기서 만든 사용량 창·MCP·자동 실행은 '연결·도구'로)
        tabs.addTab(self.tab_chars(), "친구")
        if app.outfits:
            tabs.addTab(self._stack([("옷장", self.tab_outfit())]), "의상")
        tabs.addTab(self._stack([("모니터 · 창 · 말풍선", self.tab_screen()), ("펫을 만지면", self.tab_touch())]), "화면")
        tabs.addTab(self._stack([("수다스러운 정도 · 방해 금지", self.tab_quiet()),
                                 ("혼자 노는 방식 · 같이 놀기", self.tab_play()),
                                 ("다니는 곳", self.tab_zone()),
                                 ("주변 반응 · 모드", self.tab_more())]), "움직임·놀이")
        try:
            tabs.addTab(self.tab_wall(), "배경화면")
        except Exception as error:                      # 배경화면 화면이 고장 나도 환경설정은 열리게
            from minibuddies.runtime import _crash_write
            _crash_write(f"[환경설정 배경화면] {error}\n")
        try:
            tabs.addTab(self._stack([("", self.tab_widgets())]), "위젯")
        except Exception as error:
            from minibuddies.runtime import _crash_write
            _crash_write(f"[환경설정 위젯] {error}\n")
        tabs.addTab(self._stack([("알림 시각", self.tab_alarm()), ("매일 하는 게임", self.tab_games()), ("출석 한 바퀴", self.tab_attend()), ("잘 자", self.tab_night()), ("노래 목록", self.tab_music())]), "알림·노래")
        self.tabs = tabs
        tabs.addTab(self._stack([("붙인 메일", self.tab_mail()), ("알림 · AI", self.tab_mail_how())]), "편지함")
        tabs.addTab(self._stack([("맡기기", self.tab_errand()), ("어디까지 맡길까", self.tab_errand_ok()), ("웨일 · 내 연결", self.tab_errand_far())]), "맡기는 일")
        tabs.addTab(etc_w, "AI 대화")
        tabs.addTab(self._stack([("단축키", self.tab_hotkeys())]), "단축키")
        tabs.addTab(self._stack([("시작", self.au), ("", self.usage_box), ("", self.mcp_box)]), "연결·도구")
        tabs.addTab(self._stack([("", self.tab_update()),
                                 ("", QLabel("설정은 프로그램 폴더의 settings.json에 저장돼요."))]), "업데이트")
        editor_button = QPushButton("제작 에디터 열기…")
        editor_button.clicked.connect(self.open_pack_editor)
        editor_page = QWidget(); editor_layout = QVBoxLayout(editor_page)
        editor_layout.addWidget(editor_button, alignment=Qt.AlignLeft)
        self.installed_packs = InstalledPacks(app, editor_page)
        self.installed_packs.removed.connect(self.refresh_character_list)
        editor_layout.addWidget(self.installed_packs)
        self.installed_packs.installed.connect(self.refresh_character_list)
        self.market = MarketPanel(app, editor_page)          # 창작마당 — 팩 둘러보기·받기·올리기
        self.market.installed.connect(self.installed_packs.refresh)
        self.market.installed.connect(self.refresh_character_list)
        self.installed_packs.removed.connect(self.market.fill)
        self.installed_packs.installed.connect(self.market.fill)
        editor_layout.addStretch()
        tabs.addTab(editor_page, "만들기")
        market_page = QWidget(); market_layout = QVBoxLayout(market_page)
        market_layout.addWidget(self.market, 1)
        tabs.addTab(market_page, "창작마당")
        tabs.insertTab(0, self._stack([("자주 쓰는 것", self.tab_quick())]), "자주 쓰는 것")   # 다른 칸을 다 만든 뒤 (원래 칸과 이어야 해서)
        # 탭 내용이 길어도 창이 모니터 밖으로 넘치지 않게 — 탭마다 스크롤 영역으로 감싸기
        from PyQt5.QtWidgets import QScrollArea, QFrame
        _nat = tabs.sizeHint()
        for _i in range(tabs.count()):
            _w = tabs.widget(_i)
            if isinstance(_w, QScrollArea):
                continue
            _t = tabs.tabText(_i)
            soften(_w)
            tabs.removeTab(_i)
            _sa = QScrollArea(); _sa.setWidgetResizable(True); _sa.setFrameShape(QFrame.NoFrame)
            _sa.setWidget(_w)
            tabs.insertTab(_i, _sa, _t)
        tabs.setCurrentIndex(0)
        tabs.currentChanged.connect(
            lambda index: (self.installed_packs.refresh(), self.market.ensure_loaded()) if tabs.tabText(index) in ("만들기", "창작마당") else None)
        ok, cancel, apply_ = QPushButton("확인"), QPushButton("취소"), QPushButton("적용")
        ok.setDefault(True)
        ok.clicked.connect(lambda: (self.apply(), self.close()))
        cancel.clicked.connect(self.close)
        apply_.clicked.connect(self.apply)
        bot = QHBoxLayout(); bot.addStretch(1)
        for bt in (ok, cancel, apply_):
            bot.addWidget(bt)
        lay = QVBoxLayout(self)
        _bn = os.path.join(BASE, "settings_banner.png")      # 위쪽 분홍 배너 (그림 파일이 있을 때만)
        if os.path.exists(_bn):
            self.banner = QLabel(); self.banner.setMinimumHeight(10)
            self.banner_pix = QPixmap(_bn)
            self.banner.setAlignment(Qt.AlignCenter)
            self.banner.setStyleSheet("border-radius:10px;")
            lay.addWidget(self.banner)
        lay.addLayout(self.search_bar(tabs))
        self.diet_setup(tabs)                                # 목록 묶음·바꿈 수·자세히 접기 (4탄)
        self.cards_setup(tabs)                               # 요약 카드 · 쉬운 모드 (5탄)
        from minibuddies.ui.dialogs.newcard import mark_settings
        mark_settings(self)                                  # 분홍 '새로' (23탄)
        self.quick_tiles()                                   # '자주 쓰는 것' › 바로 가기의 지금 상태
        tabs.currentChanged.connect(lambda index: tabs.tabText(index) == "자주 쓰는 것" and self.quick_tiles())
        body = QHBoxLayout(); body.addWidget(self.cards_switch(tabs.nav)); body.addWidget(tabs, 1)
        lay.addLayout(body, 1); lay.addLayout(bot)
        self.adjustSize()
        cur = target_screen().availableGeometry()
        # 모니터 해상도·배율에 맞춰 창 크기를 화면 안으로 제한 (넘치는 부분은 스크롤)
        _w = min(max(self.width(), _nat.width() + 40, 1240), cur.width() - 40)
        _h = min(max(self.height(), _nat.height() + 90, 900), cur.height() - 70)
        self.resize(_w, _h)
        self.move(max(cur.left() + 10, cur.center().x() - _w // 2), max(cur.top() + 30, cur.center().y() - _h // 2))

    def reopen(self):
        try:
            if self.isVisible():
                tab = self.tabs.tabText(self.tabs.currentIndex()); g = self.pos()
                self.close(); self.app.open_settings(tab)
                if self.app.settings_dlg is not None:
                    self.app.settings_dlg.move(g)
        except RuntimeError:
            pass

    def open_pack_editor(self):
        from minibuddies.ui.editor.dialog import PackEditor

        from minibuddies.ui import theme
        with theme.plain():                                  # 제작 에디터는 밤에도 그대로
            ed = PackEditor(self.app, self)
        ed.setProperty("mbplain", True); ed.exec_()
        self.installed_packs.refresh()
        self.refresh_character_list()

    def refresh_character_list(self):
        self.reload_char_cards()
        self.refresh_character_sizes()
        self.refresh_settings_search()

    # 움직임: 흔들림 · 자동 단체 놀이 · 말풍선
    def search_bar(self, tabs):
        """설정 검색: 글자(초성도 OK)로 항목을 찾아 그 탭으로 데려가고 반짝 표시"""
        from PyQt5 import sip
        from PyQt5.QtWidgets import QLineEdit, QListWidget, QListWidgetItem, QCheckBox
        box = QVBoxLayout()
        self.set_q = QLineEdit(); self.set_q.setClearButtonEnabled(True)
        self.set_q.setPlaceholderText("설정 찾기 — 예: 크기, 알림, 검색, Gemini, 자동 실행 (초성 ㅋㄱ 도 돼요)")
        self.set_res = QListWidget(); self.set_res.setObjectName("found"); self.set_res.setMaximumHeight(th.px(226)); self.set_res.hide()
        qrow = QHBoxLayout(); qrow.addWidget(self.set_q, 1)
        self.diet_btn = QPushButton("내가 바꾼 설정"); self.diet_btn.setToolTip("기본값에서 바꾼 설정만 모아 보기")
        self.diet_btn.clicked.connect(lambda: self.diet_show())
        qrow.addWidget(self.diet_btn)
        self.set_hint = QLabel("바꾼 건 아래 [확인]이나 [적용]을 누르면 저장돼요."); self.set_hint.setStyleSheet("color:#a83b65;"); self.set_hint.hide()
        box.addLayout(qrow); box.addWidget(self.set_res); box.addWidget(self.set_hint)
        self.set_res.setItemDelegate(FoundDelegate(self.set_res))

        def find(text):
            self.set_res.clear(); self.set_hint.hide()
            if not text.strip():
                self.set_res.hide(); return
            for e in settings_search(tabs, text, self._cho):
                w = e["w"]
                it = QListWidgetItem(e["name"] + (f": {e['val']}" if e["val"] else ""))
                it.setData(Qt.UserRole, (e["i"], w))
                it.setData(FOUND_PATH, e["tab"] + (f" › {e['card']}" if e["card"] and e["card"] != e["name"] else ""))
                if isinstance(w, QCheckBox) and w.isEnabled():            # 켜고 끄기는 결과 줄에서 바로
                    it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
                    it.setCheckState(Qt.Checked if w.isChecked() else Qt.Unchecked)
                self.set_res.addItem(it)
            if not self.set_res.count():
                self.set_res.addItem("찾는 설정이 없어요 — 다른 말로 찾아봐 주세요")
            self.found_fit()

        def go(item):
            d = item.data(Qt.UserRole)
            if not d or sip.isdeleted(d[1]):
                return
            i, w = d
            self.diet_unfold_for(w); self.cards_reveal(w)
            tabs.setCurrentIndex(i)
            self.settings_flash(w, tabs.widget(i))
            try:
                w.setFocus()
            except Exception:
                pass
        self.refresh_settings_search = lambda: find(self.set_q.text())
        self.set_q.textChanged.connect(find)
        self.set_q.returnPressed.connect(lambda: self.set_res.count() and go(self.set_res.item(0)))
        def flipped(it):
            """결과 줄의 체크를 누름 → 원래 칸을 바꿈 (저장은 다른 설정처럼 [확인]/[적용] 때)"""
            d = it.data(Qt.UserRole)
            if not d or sip.isdeleted(d[1]) or not isinstance(d[1], QCheckBox):
                return
            on = it.checkState() == Qt.Checked
            if d[1].isChecked() != on:
                self._flip = it                         # 바로 뒤에 오는 itemClicked 는 '그 칸으로'가 아님
                d[1].setChecked(on); self.set_hint.show()
        def clicked(it):
            was, self._flip = getattr(self, "_flip", None), None
            if was is not it:
                self.diet_go(it) or go(it)
        self.set_res.itemChanged.connect(flipped)
        self.set_res.itemClicked.connect(clicked)
        self.set_res.itemActivated.connect(go)
        return box

    def found_fit(self):
        """결과 목록 높이를 줄 수에 맞춤 (8줄까지)"""
        r = self.set_res
        r.setFixedHeight(min(226, 12 + sum(r.sizeHintForRow(k) for k in range(min(8, r.count())))))
        r.show()

    def settings_flash(self, w, page, show=None):
        """데려간 칸을 노랗게 반짝 (1.8초). show = 화면 안으로 들어오게 할 것 (없으면 w)"""
        from PyQt5 import sip
        from PyQt5.QtWidgets import QScrollArea
        show = show or w
        if isinstance(page, QScrollArea):
            QTimer.singleShot(50, lambda: not sip.isdeleted(show) and not sip.isdeleted(page) and page.ensureWidgetVisible(show, 40, 80))
        if w.property("flash"):
            return
        old = w.styleSheet()
        w.setProperty("flash", True)
        w.setStyleSheet(old + ";background:#ffe36e;border-radius:4px;")

        def back():
            if not sip.isdeleted(w):
                w.setStyleSheet(old); w.setProperty("flash", False)
        QTimer.singleShot(1800, back)

    def _stack(self, parts):
        """여러 탭 내용을 제목 상자로 묶어 한 탭에 위아래로"""
        w = QWidget(); v = QVBoxLayout(w)
        for title, wid in parts:
            if wid is None:
                continue
            if title:
                g = QGroupBox(title); gl = QVBoxLayout(g); gl.setContentsMargins(8, 6, 8, 6)
                gl.addWidget(wid); v.addWidget(g)
            else:
                v.addWidget(wid)
        v.addStretch(1)
        return w

    def resizeEvent(self, e):
        super().resizeEvent(e)
        bn = getattr(self, "banner", None)
        if bn is None or self.banner_pix.isNull():
            return
        w = max(200, self.width() - 24)
        h = max(70, min(130, w // 5))
        src = self.banner_pix
        pic = src.scaledToHeight(h, Qt.SmoothTransformation)
        canvas = QPixmap(w, h)
        pa = QPainter(canvas)
        col = src.copy(int(src.width() * 0.3), 0, 1, src.height())       # 빈 하늘 한 줄을 늘려서 왼쪽을 채움
        pa.drawPixmap(0, 0, w, h, col)
        from PyQt5.QtGui import QLinearGradient, QColor
        fade = QPixmap(pic.size()); fade.fill(Qt.transparent)              # 그림 왼쪽 끝을 부드럽게 흐려서 이음매 없애기
        p2 = QPainter(fade); p2.drawPixmap(0, 0, pic)
        p2.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        g = QLinearGradient(0, 0, pic.width() * 0.4, 0)
        g.setColorAt(0, QColor(0, 0, 0, 0)); g.setColorAt(1, QColor(0, 0, 0, 255))
        p2.fillRect(fade.rect(), g); p2.end()
        pa.drawPixmap(w - pic.width(), 0, fade)                           # 그림은 오른쪽에 맞춤
        pa.end()
        bn.setPixmap(canvas)
        bn.setFixedHeight(h)

    def apply(self):
        app, cfg = self.app, self.app.cfg
        self.save_update_cfg()
        try:
            t = self.music_tbl
            lst = []
            for r in range(t.rowCount()):
                nm = (t.item(r, 0).text() if t.item(r, 0) else "").strip()
                u = (t.item(r, 1).text() if t.item(r, 1) else "").strip()
                if u.startswith("http") and u.rstrip("/") not in ("https://www.youtube.com", "https://youtube.com"):
                    old = next((x for x in app.music_list() if x.get("url") == u and x.get("songs")), None)
                    lst.append({"name": nm or f"노래 {len(lst) + 1}", "url": u, **({"songs": old["songs"]} if old else {})})
            cfg["music"] = lst
            cfg["music_dance"] = self.music_dance.isChecked()
            cfg["music_min"] = int(self.music_min.value())
            cfg["music_player"] = self.music_player.currentData() or "hidden"
        except Exception:
            pass
        # 친구별 모니터 (그룹 칸·자세히·모니터 배치에서 고른 값)
        moved = []
        for c, want in getattr(self, "char_mon", {}).items():
            if True:
                if c in app.chars and CHAR_SCREEN.get(c, "") != want:
                    moved.append(c)
                    if want:
                        CHAR_SCREEN[c] = want
                    else:
                        CHAR_SCREEN.pop(c, None)
        if moved:
            cfg["char_screen"] = dict(CHAR_SCREEN)
            if app.group:
                app.group_break()
            if app.scene:
                app.scene_end()
            app.scan()
            for i, b in enumerate([b for b in app.buddies if b.char in moved]):
                scr = b.scr()
                b.fx = float(random.uniform(scr.left() + 50, scr.right() - b.S - 50))
                b.fy = float(scr.top() - b.S - i * 40); b.vy = 0
                b.drop_rope(); b.fall(vx=0)
        # 캐릭터 (한 명도 안 고르면 그대로 둠)
        if self.picks:
            sel = [c for c in app.roster if c in self.picks and self.picks[c].isChecked()]
            if not sel:
                self.pick_note.setText("한 명 이상 골라 주세요 (친구는 그대로 뒀어요)")
                self.pick_set(app.team)
            elif set(sel) != set(app.team):
                self.pick_note.setText("")
                app.set_team(sel)
        # 의상
        for base, cb in self.outfit_box.items():
            app.set_outfit(base, cb.currentData())
        if getattr(self, "oauto", None) is not None:
            cfg["outfit_auto"] = self.oauto.isChecked(); self.ward.apply()
        if getattr(self, "doro_mo", None) is not None and self.doro_mo.isChecked() != bool(cfg.get("doro_motion", False)):
            cfg["doro_motion"] = self.doro_mo.isChecked()
            if app.outfit.get("dorothy") == "doro":          # 지금 도로롱이면 바로 바꿔 입기
                app.apply_outfit("dorothy", "doro")
                for b in app.buddies:
                    if b.char == "dorothy":
                        b.update()
        # 움직임·알림·기타 (값만 바꾸면 되는 것들)
        app.set_shake(self.sh.currentData())
        if self.fps.currentData() != app.substeps:
            app.substeps = cfg["fps"] = self.fps.currentData()
            app.t.setInterval(TICK * app.substeps)
        cfg["auto_group"] = self.ag.isChecked()
        cfg["bubbles"] = self.bb.isChecked()
        if hasattr(self, "cav"):
            cfg["cursor_avoid"] = self.cav.isChecked()
        if hasattr(self, "wx_cb"):
            cfg["weather"] = self.wx_cb.isChecked()
        if self.theme_cb.currentData() != cfg.get("theme", "night"):
            cfg["theme"] = self.theme_cb.currentData(); cfg["night_told"] = True
        if self.txt_size.currentData() != level_of(cfg):
            app.set_text_size(self.txt_size.currentData())
            QTimer.singleShot(0, self.reopen)                # 칸 너비까지 새 크기에 맞추려고 창을 다시 엶 ([확인]이면 이미 닫혀서 안 엶)
        QTimer.singleShot(0, app.theme_tick)
        app.climb_windows = cfg["climb"] = self.climb.isChecked()
        if getattr(self, "game_auto", None) is not None:
            cfg["game_auto"] = self.game_auto.isChecked()
            cfg["remember_pos"] = self.remember_pos.isChecked()
        self.quiet_apply()
        self.sit_apply(); self.attend_apply(); self.touch_apply(); self.zone_apply()                                     # 브리핑 찾는 때·게임할 때·매일 하는 게임·업데이트 (6탄)
        if getattr(self, "hk_draft", None) is not None:
            self.hk_apply()                                  # 단축키 저장 + 다시 등록
        if self.ontop.isChecked() != app.on_top:
            app.set_on_top(self.ontop.isChecked())
        cfg["alarms"] = {k: te.time().toString("HH:mm") for k, (on, te) in self.al.items()
                         if te.time().toString("HH:mm") != ALARMS[k]}
        cfg["alarms_off"] = sorted(k for k, (on, te) in self.al.items() if not on.isChecked())
        cfg["ask_where"] = self.ask_where.currentData()
        cfg["ask_mode"] = self.ask_mode.currentData()
        cfg["ask_engine"] = self.ask_engine.currentData() or "claude"
        cfg["gemini_key"] = self.gemini_key.text().strip()
        cfg["ask_control"] = self.ask_ctl.isChecked()
        cfg["ask_web"] = self.ask_web.isChecked()
        cfg["ask_power"] = self.ask_power.currentData() or "none"
        cfg["ask_screen"] = self.ask_screen.currentData() or "auto"
        cfg["ai_chat"] = self.ai_chat.isChecked()
        cfg["ai_chat_max"] = int(self.ai_chat_max.value())
        cfg["ai_chat_gap"] = int(self.ai_chat_gap.value())
        cfg["brief_on"] = self.brief_on.isChecked()
        cfg["brief_keys"] = [k.text().strip() for k in self.brief_keys if k.text().strip()][:5]
        bt = self.brief_time.text().strip()
        if re.fullmatch(r"\d{1,2}:\d{2}", bt) and int(bt.split(":")[0]) < 24 and int(bt.split(":")[1]) < 60:
            cfg["brief_time"] = f"{int(bt.split(':')[0]):02d}:{bt.split(':')[1]}"
        cfg["idle_welcome"] = self.idle_welcome.isChecked()
        cfg["idle_min"] = int(self.idle_min.value())
        cfg["ask_dirs"] = [self.ask_dirs.item(i).text() for i in range(self.ask_dirs.count())]
        if self.ask_room.currentData() != cfg.get("ask_room", "one"):
            cfg["ask_room"] = self.ask_room.currentData()
        if self.my_name.text().strip() != cfg.get("my_name", ""):
            cfg["my_name"] = self.my_name.text().strip()
            cfg.pop("ask_sessions", None)                 # 호칭이 바뀌면 대화를 새로 시작
        cfg["ask_send"] = self.ask_send.isChecked()
        if self.mcp_on.isChecked() != bool(cfg.get("mcp", True)):
            cfg["mcp"] = self.mcp_on.isChecked()
            app.start_bridge() if cfg["mcp"] else app.stop_bridge()
        if self.au.isChecked() != self.au_start:
            app.set_autostart(self.au.isChecked()); self.au_start = self.au.isChecked()
        # 크기
        if self.varied.isChecked() != bool(cfg.get("varied", False)):
            cfg["varied"] = self.varied.isChecked()
            for b in app.buddies:
                b.scale = random.uniform(0.8, 1.15) if cfg["varied"] else 1.0
            app.set_size(self.sl.value())
        elif self.sl.value() != app.size:
            app.set_size(self.sl.value())
        if hasattr(self, "cs_vals") and self.cs_vals != {k: int(v) for k, v in dict(cfg.get("char_scale") or {}).items()}:
            cfg["char_scale"] = dict(self.cs_vals)
            app.set_size(self.sl.value())
        if hasattr(self, "stay_cb"):
            _on = self.stay_cb.isChecked(); _side = self.stay_side.currentData()
            if _on and (not cfg.get("stay", False) or _side != cfg.get("stay_side", "right")):
                for b in app.buddies:
                    b._home = b.cx
            cfg["stay"] = _on; cfg["stay_side"] = _side; cfg["stay_x"] = self.stay_x.value()
            cfg["no_sky"] = self.nosky_cb.isChecked()
            if _on:
                for b in app.buddies:
                    b.goal = None
        if hasattr(self, "maxon_sp") and self.maxon_sp.value() != app.cap():
            cfg["max_on"] = self.maxon_sp.value()
            app.max_changed()
        if hasattr(self, "cp_cb"):
            cfg["cursor_play"] = self.cp_cb.isChecked()
            cfg["sys_react"] = self.sy_cb.isChecked()
            if self.slp_cb.isChecked() != bool(cfg.get("sleep_mode", False)):
                app.set_sleep(self.slp_cb.isChecked())
            if self.rst_cb.isChecked() != bool(cfg.get("rest_mode", False)):
                app.set_rest(self.rst_cb.isChecked())
        if hasattr(self, "ua_cb"):
            cfg["usage_alert"] = self.ua_cb.isChecked()
        app.save_cfg()
        # 모니터 (바뀌었을 때만 이사)
        i = self.mon.currentIndex()
        if i != self.mon_start and i < len(self.scs) and self.scs[i] in QApplication.screens():
            self.mon_start = i
            app.set_screen(self.scs[i])
