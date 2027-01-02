"""설정 찾기: 설정 하나에 한 줄, 이름이 맞는 것부터.

예전엔 화면의 글자를 그대로 늘어놓아서 '조용히'를 찾으면 도움말 문장, 고르기 칸의 보기("조용히만 / 펫도 숨기기"),
같은 설정의 쌍둥이 칸까지 섞여 나왔고, '알림'을 찾으면 '알림·노래' 칸의 모든 줄이 걸렸음.

- 고르기·숫자 칸은 줄 이름으로 부르고 지금 값을 같이 보여 줌 (예: 회의 중이면: 조용히만)
- 도움말 글에만 있는 말은 그 글이 든 카드 이름으로 나옴
- 칸 이름(알림·노래 …)에만 맞으면 그 칸의 카드만 나옴
- 속성 find(문자열) = 화면엔 없지만 찾을 때 쓰는 말, nosearch(True) = 찾기에서 뺌
"""

import html
import re

from PyQt5 import sip
from PyQt5.QtCore import QRect, Qt
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QAbstractSpinBox, QBoxLayout, QCheckBox, QComboBox, QDateTimeEdit, QFormLayout, QGroupBox, QLabel, QLayout, QLineEdit,
    QPushButton, QRadioButton, QSlider, QStyle, QStyledItemDelegate, QWidget,
)
from minibuddies.ui import theme as th

from minibuddies.ui.dialogs.settings.cards import Card, leaves

CTRL = (QComboBox, QAbstractSpinBox, QLineEdit, QSlider)
PATH = Qt.UserRole + 2                       # 결과 줄 오른쪽에 회색으로 적을 '칸 › 카드'
HELP_LEN = 42                                # 이보다 긴 글은 이름이 아니라 도움말
NOISE = re.compile(r"^(\(|▾|▴|🔇|🔊|없음$|기능$|키$|~$|지금 쓰는 앱|배경을 고르면)")   # 설정이 아닌 글


# 이름을 바꾼 설정: 예전 이름으로도 찾아지게 {새 이름의 시작: 예전 말}
OLD = {"친구": "캐릭터", "장면이 나올 때 화면 흔들림": "합동 장면 흔들림", "펫 움직임의 부드러움": "화면 그리기 프레임", "전체화면이면 알아서 숨기": "자동 게임 모드 전체화면 게임 동영상",
       "나갈 때 땅굴로만": "하늘로 안 올라가기 풍선", "한 번에 나오는 친구 수": "화면 최대 등장 인원", "말풍선으로 바로 대답": "숨겨서 바로 대답 받기", "클릭 통과": "터치 켜기 끄기",
       "다른 친구도 같이 움직이게": "다른 친구들에게도 동작 말 장면", "가끔 두 친구가": "진짜 수다", "더 볼 소식": "이런 거 더 그만", "자리를 비웠다고": "자리 비움 판단",
       "Claude가 내 컴퓨터에서": "작업 권한", "Claude가 펫을": "MCP 연결", "수다스러운 정도": "말 많기", "내가 바꾼 설정": "바꾼 것만", "고급 설정까지": "전부 보기"}


def old_names(name):
    return " ".join(v for k, v in OLD.items() if k in name)


def clean(t):
    t = html.unescape(re.sub(r"<br[^>]*>", " ", t or "")) if "<" in (t or "") else (t or "").replace("&&", "\0").replace("&", "").replace("\0", "&")
    t = re.sub(r"<[^>]+>", "", t).replace("\xa0", " ").strip()
    return re.sub(r"\s+새로$", "", t).rstrip(":").strip()                # 단축키 이름 뒤의 '새로' 딱지


def key(w):
    """위젯을 가리키는 번호. id(w) 는 Qt 가 만든 이름표(addRow 의 글자)면 부를 때마다 달라져서 못 씀"""
    return sip.unwrapinstance(w)


def norm(t):
    return t.lower().replace(" ", "")


def row_names(page):
    """{조작칸: 줄 이름}, 그렇게 쓰인 이름표들 (둘 다 key 로)"""
    out, used = {}, set()
    for lay in page.findChildren(QLayout):
        if isinstance(lay, QFormLayout):
            for r in range(lay.rowCount()):
                lab, fld = lay.itemAt(r, QFormLayout.LabelRole), lay.itemAt(r, QFormLayout.FieldRole)
                lw = lab.widget() if lab else None
                if isinstance(lw, QLabel) and clean(lw.text()):
                    ws = [w for w in leaves(fld) if isinstance(w, CTRL)]
                    for w in ws:
                        out[key(w)] = clean(lw.text())
                    if ws:
                        used.add(key(lw))
        elif isinstance(lay, QBoxLayout) and lay.direction() in (QBoxLayout.LeftToRight, QBoxLayout.RightToLeft):
            last = None
            for k in range(lay.count()):
                w = lay.itemAt(k).widget()
                if isinstance(w, CTRL):
                    if last is not None and key(w) not in out:
                        out[key(w)] = clean(last.text())
                        if isinstance(last, QLabel):
                            used.add(key(last))
                elif isinstance(w, (QLabel, QCheckBox, QRadioButton)) and 1 < len(clean(w.text())) <= HELP_LEN and not NOISE.match(clean(w.text())):
                    last = w
    return out, used


def value_text(w):
    if isinstance(w, QComboBox):
        return clean(w.currentText()).split(" (")[0]
    if isinstance(w, QDateTimeEdit):
        return w.time().toString("HH:mm")
    if isinstance(w, QAbstractSpinBox):
        return w.text()
    return ""                                # 글 칸은 비밀번호·키일 수 있어서 안 보여 줌


def entries(tabs):
    """[{i, tab, card, w, name, val, more}] — more = 이름 말고 찾을 때 볼 글"""
    out = []
    for i in range(tabs.count()):
        page, tab = tabs.widget(i), tabs.tabText(i)
        names, used = row_names(page)
        here, by_card = {}, {}

        def add(w, name, card, val="", more="", top=False):
            head = re.sub(r"\s*\([^)]*\)?$", "", name)            # 괄호 안은 설명 → 이름에서 떼고 찾을 때만 씀
            if len(head) > 1:
                more += " " + name[len(head):]; name = head
            old = here.get(name)
            if old is not None:                  # 한 줄에 칸이 여러 개면 하나로 (예: 밤에는 조용히 + 몇 시부터 몇 시까지)
                old["more"] += " " + more
                return old
            e = {"i": i, "tab": tab, "card": card, "w": w, "name": name, "val": val, "top": top, "find": (str(w.property("find") or "") + " " + old_names(name)).strip(),
                 "more": " ".join((more, clean(w.toolTip())))}
            here[name] = e; out.append(e)
            return e
        helps = []
        for w in page.findChildren(QWidget):
            if w.property("nosearch") or (w.isHidden() and not w.property("mbfold")):    # 접힌 줄은 찾기엔 나옴
                continue
            box = w if isinstance(w, QGroupBox) else None
            c = w.parentWidget()
            while c is not None and not isinstance(c, Card):
                c = c.parentWidget()
            card = clean(c.title.text()) if c is not None else ""
            if box is not None:
                if len(clean(box.title())) > 1:
                    by_card[key(box)] = add(box, clean(box.title()), "", top=True)
            elif isinstance(w, QLabel):
                t = clean(w.text())
                if c is not None and w is c.title:
                    by_card[key(c)] = add(w, t, "", more=clean(c.sub.text()), top=True)
                elif key(w) in used or len(t) < 2 or NOISE.match(t):
                    continue
                elif len(t) <= HELP_LEN and not w.wordWrap() and "#7d6573" not in w.styleSheet():
                    add(w, t, card)
                else:
                    helps.append((w, c, t))
            elif isinstance(w, (QCheckBox, QRadioButton, QPushButton)):
                t = clean(w.text()).replace("\n", " ")
                if len(t) > 1 and not NOISE.match(t):
                    add(w, t, card)
            elif isinstance(w, CTRL):
                if isinstance(w, QLineEdit) and isinstance(w.parentWidget(), (QAbstractSpinBox, QComboBox)):
                    continue
                t = names.get(key(w)) or card
                if t and not NOISE.match(t):
                    one = list(names.values()).count(t) < 2       # 한 줄에 칸이 여럿이면(캐릭터별 크기: 누구 · 몇 %) 값은 안 적음
                    opts = " ".join(clean(w.itemText(k)) for k in range(min(40, w.count()))) if isinstance(w, QComboBox) else ""
                    add(w, t, card, value_text(w) if one else "", opts)
        for w, c, t in helps:                    # 도움말은 그 글이 든 카드(없으면 제목 상자)의 찾는 말로
            box = w.parentWidget()
            while box is not None and not isinstance(box, QGroupBox):
                box = box.parentWidget()
            e = (c is not None and by_card.get(key(c))) or (box is not None and by_card.get(key(box))) or None
            if e is not None:
                e["more"] += " " + t
            elif len(t) > 1:
                add(w, t[:120], "")
    return out


def search(tabs, text, cho, limit=30):
    """text 에 맞는 것들 — 이름이 그 말로 시작 > 이름(이나 find)에 있음 > 설명·보기에 있음 > 칸 이름만 맞음"""
    q = norm(text)
    if not q:
        return []
    only = all("ㄱ" <= ch <= "ㅎ" for ch in q)
    f = (lambda t: cho(norm(t))) if only else norm
    got = []
    for k, e in enumerate(entries(tabs)):
        name = f(e["name"])
        if name.startswith(q):
            r = 0
        elif q in name or q in f(e["find"]):
            r = 1
        elif q in f(e["more"]):
            r = 2
        elif e["top"] and q in f(e["tab"]):
            r = 3
        else:
            continue
        got.append((r, k, e))
    got.sort(key=lambda x: x[:2])
    return [e for _r, _k, e in got[:limit]]


class FoundDelegate(QStyledItemDelegate):
    """왼쪽 = 설정 이름(과 지금 값), 오른쪽 = 어디에 있는지"""

    def paint(self, p, opt, index):
        super().paint(p, opt, index)
        path = index.data(PATH)
        if not path:
            return
        p.save()
        f = QFont(opt.font); f.setPointSizeF(th.pt(9)); p.setFont(f)
        p.setPen(th.fg(QColor("#856174") if not opt.state & QStyle.State_Selected else QColor("#9a4d6e")))
        p.drawText(QRect(opt.rect.x(), opt.rect.y(), opt.rect.width() - 12, opt.rect.height()), Qt.AlignRight | Qt.AlignVCenter, path)
        p.restore()
