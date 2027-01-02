"""환경설정 왼쪽 목록: 묶음마다 상자 하나.

예전엔 묶음 이름이 칸 사이에 글자로만 끼어 있어서 (칸 간격 41px, 묶음 이름은 위로 35px) 어디까지가 한 묶음인지 안 보였음.
묶음끼리는 떨어뜨리고, 묶음 안은 붙이고, 칸마다 그림을 달아서 글자를 안 읽어도 찾게 함.

줄 = 탭 번호 그대로(줄을 더 끼우지 않음) → 설정 찾기·말로 설정·팔레트가 쓰는 칸 이름과 번호가 안 깨짐.
새 칸을 더하면 PLACE 에 (묶음, 그림)을 적을 것. 안 적으면 묶음 없이 맨 아래에 따로 보임.
"""

from PyQt5.QtCore import QRect, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QPainter, QPen
from PyQt5.QtWidgets import QListWidget, QStyle, QStyledItemDelegate
from minibuddies.ui import theme as th

PLACE = {
    "자주 쓰는 것": ("", "⭐"),
    "친구": ("펫", "🧸"), "의상": ("펫", "👗"), "화면": ("펫", "🖥️"), "움직임·놀이": ("펫", "🎈"),
    "배경화면": ("바탕화면", "🌄"), "위젯": ("바탕화면", "🧩"),
    "알림·노래": ("비서", "🔔"), "편지함": ("비서", "✉️"), "맡기는 일": ("비서", "🧳"), "AI 대화": ("비서", "💬"),
    "단축키": ("컴퓨터", "⌨️"), "연결·도구": ("컴퓨터", "🔌"), "업데이트": ("컴퓨터", "🔄"),
    "만들기": ("창작", "🎨"), "창작마당": ("창작", "🎁"),
}
ROW, HEAD, GAP, PAD = 29, 22, 7, 2          # 칸 높이 · 묶음 이름 높이 · 묶음 사이 · 상자 아래 여백
WIDTH = 190


class NavDelegate(QStyledItemDelegate):
    def __init__(self, nav):
        super().__init__(nav)
        self.nav = nav

    def sizeHint(self, opt, index):
        first, last, head = self.nav.edge(index.row())
        h = th.px(ROW) + (th.px(HEAD) if first and head else PAD if first else 0) + (PAD if last else 0) + (GAP if first and index.row() else 0)
        return QSize(th.px(WIDTH) - 20, h)

    def paint(self, p, opt, index):
        row = index.row()
        name = index.data() or ""
        first, last, head = self.nav.edge(row)
        r = self.nav.cell(row, opt.rect)
        p.save(); p.setRenderHint(QPainter.Antialiasing)
        if first and head:
            f = QFont(opt.font); f.setPointSizeF(th.pt(9)); f.setBold(True); p.setFont(f)
            p.setPen(th.fg(QColor("#c23f72")))
            hr = QRect(r.x() + 7, r.y() - th.px(HEAD), r.width() - 14, th.px(HEAD))
            p.drawText(hr, Qt.AlignLeft | Qt.AlignVCenter, head)
            x = hr.x() + p.fontMetrics().horizontalAdvance(head) + 8
            p.setPen(QPen(th.line(QColor("#f6d6e4")), 1)); p.drawLine(x, hr.center().y() + 1, hr.right(), hr.center().y() + 1)
        on = bool(opt.state & QStyle.State_Selected)
        if on or opt.state & QStyle.State_MouseOver:
            p.setPen(Qt.NoPen); p.setBrush(th.bg(QColor("#cf3f76") if on else QColor("#fdeaf2"))); p.drawRoundedRect(QRectF(r), 8, 8)
        f = QFont(opt.font); f.setPointSizeF(th.pt(10.5)); p.setFont(f)
        p.setPen(th.fg(QColor("white") if on else QColor("#4a3a44")))
        p.drawText(QRect(r.x() + 7, r.y(), 24, r.height()), Qt.AlignCenter, PLACE.get(name, ("", "•"))[1])
        f.setBold(on); p.setFont(f)
        p.drawText(QRect(r.x() + 37, r.y(), r.width() - 40, r.height()), Qt.AlignLeft | Qt.AlignVCenter, name)
        n = self.nav.counts.get(name, 0)
        if name in self.nav.fresh:
            f.setBold(True); f.setPointSizeF(th.pt(8)); p.setFont(f); w = p.fontMetrics().horizontalAdvance("새로") + 12; b = QRectF(r.right() - w - 7, r.y() + (r.height() - th.px(17)) / 2, w, th.px(17)); p.setPen(Qt.NoPen); p.setBrush(QColor("white") if on else QColor("#cf3f76")); p.drawRoundedRect(b, 8, 8); p.setPen(QColor("#cf3f76") if on else QColor("white")); p.drawText(b, Qt.AlignCenter, "새로")
        elif n:
            f.setBold(False); f.setPointSizeF(th.pt(8.5)); p.setFont(f)
            p.setPen(th.fg(QColor(255, 255, 255, 220) if on else QColor("#856174")))
            p.drawText(QRect(r.x(), r.y(), r.width() - 9, r.height()), Qt.AlignRight | Qt.AlignVCenter, f"{n}개 바꿈")
        p.restore()


class Nav(QListWidget):
    """줄 번호 = 탭 번호. 상자는 칸을 그리기 전에 뒤에 깔아 둠"""

    def __init__(self):
        super().__init__()
        self.counts = {}; self.fresh = set()          # fresh = '새로' 표시가 붙은 칸 (기획안 23탄)
        self.setObjectName("nav"); self.setFixedWidth(th.px(WIDTH))
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setItemDelegate(NavDelegate(self))

    def group(self, row):
        it = self.item(row)
        return PLACE.get(it.text(), (None, ""))[0] if it is not None else None

    def edge(self, row):
        """(묶음의 첫 칸?, 마지막 칸?, 묶음 이름)"""
        g = self.group(row)
        alone = g is None or g == ""                 # 묶음이 없는 칸은 혼자 상자 하나
        return (row == 0 or alone or self.group(row - 1) != g), (row == self.count() - 1 or alone or self.group(row + 1) != g), g or ""

    def cell(self, row, rect):
        """눌리는 칸 자리 (위의 묶음 이름·간격, 아래 여백을 뺀 것)"""
        first, last, head = self.edge(row)
        top = rect.bottom() + 1 - (PAD if last else 0) - th.px(ROW)
        return QRect(rect.x() + 5, top, rect.width() - 10, th.px(ROW))

    def set_counts(self, counts):
        self.counts = dict(counts)
        for i in range(self.count()):
            n = self.counts.get(self.item(i).text(), 0)
            self.item(i).setToolTip(f"기본값에서 바꾼 설정 {n}개 — 위의 [내가 바꾼 설정]에서 볼 수 있어요" if n else "")
        self.viewport().update()

    def insertItem(self, row, text):
        super().insertItem(row, text)
        self.scheduleDelayedItemsLayout()           # 묶음의 첫 칸·마지막 칸이 바뀌면 높이도 바뀜

    def takeItem(self, row):
        it = super().takeItem(row)
        self.scheduleDelayedItemsLayout()
        return it

    def paintEvent(self, e):
        p = QPainter(self.viewport()); p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(th.line(QColor("#f3c6d8")), 1)); p.setBrush(th.bg(QColor("white")))
        top = None
        for i in range(self.count()):
            first, last, head = self.edge(i)
            r = self.visualItemRect(self.item(i))
            if first:
                top = r.y() + (GAP if i else 0)
            if last and top is not None:
                p.drawRoundedRect(QRectF(r.x() + 0.5, top + 0.5, r.width() - 1, r.bottom() - top), 11, 11)
        p.end()
        super().paintEvent(e)
