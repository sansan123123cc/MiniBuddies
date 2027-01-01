"""환경설정 다이어트 (기획안 4탄 ②).

- 왼쪽 목록에 묶음 이름(기본 · 더 하기 · 만드는 사람)과 칸마다 '바꿈 N' (기본값과 다른 설정 수)
- 검색칸 옆 [바꾼 것만 (N)] → 기본값과 다른 설정 목록, 누르면 그 칸으로
- 잘 안 쓰는 칸은 '▾ 자세히'에 접어 둠 (설정 찾기로 찾으면 펼쳐서 보여 줌)

칸 이름·순서는 그대로 → 설정 찾기·말로 설정·팔레트 경로가 안 깨짐.
"""

from PyQt5.QtCore import QRect, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QPainter
from PyQt5.QtWidgets import QCheckBox, QFormLayout, QLabel, QStyledItemDelegate

GROUPS = {"자주 쓰는 것": "기본", "알림·노래": "더 하기", "만들기": "만드는 사람", "업데이트": " "}
HEAD = 22
# 기본값을 cfg 로 못 구하는 것 (앱 속성에서 읽는 설정) · 상태라서 '바꾼 것'이 아닌 것
DEF_OVERRIDE = {"on_top": True, "climb": True, "move_fps": 1, "size": 100}
NOT_SETTING = {"game_mode", "focus", "sleep_mode", "rest_mode"}
# 저장하는 값이 영어인 것 → 보이는 말
CHOICE_TEXT = {"game_scope": {"one": "게임하는 모니터만", "all": "전부"}, "brief_when": {"auto": "앉는 시간에 맞춰", "fix": "정한 시각"},
               "upd_when": {"away": "자리 비웠을 때", "now": "받자마자"}}
# '▾ 자세히'에 접을 줄 (줄 이름이나 체크 글자의 시작)
FOLD = {"화면": ("합동 장면 흔들림", "화면 그리기", "항상 위에 두기", "다른 창·전체화면 위에도")}


def _same(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return a == b


def changed_settings(app):
    """[(칸 이름, 설정 이름, 지금, 기본)] — settings_talk.SETTINGS 에서 기본값과 다른 것"""
    from minibuddies.controllers.settings_talk import SETTINGS
    out = []
    real = app.cfg
    for s in SETTINGS:
        key, name, tab = s[0], s[1], s[6]
        if key in NOT_SETTING:
            continue
        try:
            cur = s[3](app)
            if key in DEF_OVERRIDE:
                dflt = DEF_OVERRIDE[key]
            else:
                app.cfg = {}
                try:
                    dflt = s[3](app)
                finally:
                    app.cfg = real
        except Exception:
            app.cfg = real
            continue
        if not _same(cur, dflt):
            if key == "chat":
                from minibuddies.controllers.quiet import CHAT_NAMES
                cur, dflt = CHAT_NAMES[int(cur)], CHAT_NAMES[int(dflt)]
            elif key in CHOICE_TEXT:
                cur, dflt = CHOICE_TEXT[key].get(cur, cur), CHOICE_TEXT[key].get(dflt, dflt)
            out.append((tab or "", name, cur, dflt))
    return out


def show_val(v):
    if v is True:
        return "켬"
    if v is False:
        return "끔"
    if v is None:
        return "없음"
    return str(v)


class NavDelegate(QStyledItemDelegate):
    """왼쪽 칸 목록: 묶음 머리글 + '바꿈 N' 표시"""
    def __init__(self, nav, counts):
        super().__init__(nav)
        self.counts = counts

    def head(self, index):
        return GROUPS.get(index.data())

    def sizeHint(self, opt, index):
        s = super().sizeHint(opt, index)
        return QSize(s.width(), s.height() + (HEAD if self.head(index) else 0))

    def paint(self, p, opt, index):
        h = self.head(index)
        r = opt.rect
        if h:
            p.save()
            f = QFont(opt.font); f.setPointSizeF(max(7.5, f.pointSizeF() - 1.5)); f.setBold(True); p.setFont(f)
            p.setPen(QColor("#b0476f"))
            p.drawText(QRect(r.x() + 12, r.y() + 2, r.width() - 12, HEAD - 2), Qt.AlignLeft | Qt.AlignBottom, h.strip())
            p.restore()
            opt.rect = QRect(r.x(), r.y() + HEAD, r.width(), r.height() - HEAD)
        super().paint(p, opt, index)
        n = self.counts.get(index.data(), 0)
        if n:
            rr = opt.rect
            p.save(); p.setRenderHint(QPainter.Antialiasing)
            f = QFont(opt.font); f.setPointSizeF(max(7.0, f.pointSizeF() - 2)); p.setFont(f)
            txt = f"바꿈 {n}"
            w = p.fontMetrics().horizontalAdvance(txt) + 10
            box = QRect(rr.right() - w - 8, rr.center().y() - 8, w, 16)
            sel = bool(opt.state & 0x0002)          # QStyle.State_Selected
            p.setBrush(QColor(255, 255, 255, 70) if sel else QColor("#fbe3ee")); p.setPen(Qt.NoPen)
            p.drawRoundedRect(box, 8, 8)
            p.setPen(QColor("white") if sel else QColor("#b0476f"))
            p.drawText(box, Qt.AlignCenter, txt)
            p.restore()


class DietMixin:
    def diet_setup(self, tabs):
        self.diet_counts = {}
        try:
            self.diet_list = changed_settings(self.app)
        except Exception:
            self.diet_list = []
        names = [tabs.tabText(i) for i in range(tabs.count())]
        fixed = []
        for tab, name, cur, dflt in self.diet_list:
            t = next((n for n in names if tab and n.startswith(tab)), None)
            if t:
                self.diet_counts[t] = self.diet_counts.get(t, 0) + 1
            fixed.append((t or tab, name, cur, dflt))
        self.diet_list = fixed
        nav = getattr(tabs, "nav", None)
        if nav is not None:
            nav.setItemDelegate(NavDelegate(nav, self.diet_counts))
        if getattr(self, "diet_btn", None) is not None:
            self.diet_btn.setText(f"바꾼 것만 ({len(self.diet_list)})")
            self.diet_btn.setEnabled(bool(self.diet_list))
        self.diet_folds = []
        for i, n in enumerate(names):
            if n in FOLD:
                self.diet_fold(tabs.widget(i), FOLD[n])

    def diet_show(self):
        """검색 결과 칸에 바꾼 설정 목록"""
        from PyQt5.QtWidgets import QListWidgetItem
        r = self.set_res
        r.clear()
        if not self.diet_list:
            r.addItem("기본값에서 바꾼 설정이 없어요"); r.show(); return
        for tab, name, cur, dflt in self.diet_list:
            it = QListWidgetItem(f"{tab or '기타'}  ›  {name}: {show_val(cur)}   (기본 {show_val(dflt)})")
            it.setData(Qt.UserRole + 1, name)
            r.addItem(it)
        r.setFixedHeight(min(170, 12 + sum(r.sizeHintForRow(k) for k in range(min(8, r.count())))))
        r.show()

    def diet_go(self, item):
        name = item.data(Qt.UserRole + 1)
        if not name:
            return False
        self.set_q.setText(name)
        if self.set_res.count() and self.set_res.item(0).data(Qt.UserRole):
            self.set_q.returnPressed.emit()
        return True

    # ── 자세히 접기 ──
    def diet_fold(self, page, texts):
        forms = [f for f in page.findChildren(QFormLayout)]
        for f in forms:
            rows = []
            for r in range(f.rowCount()):
                lab = f.itemAt(r, QFormLayout.LabelRole)
                fld = f.itemAt(r, QFormLayout.FieldRole)
                lw = lab.widget() if lab else None
                fw = fld.widget() if fld else None
                t = (lw.text() if isinstance(lw, QLabel) else "") or \
                    (fw.text() if isinstance(fw, (QCheckBox, QLabel)) else "")
                if t and any(t.strip().startswith(x) for x in texts):
                    rows.append([w for w in (lw, fw) if w is not None])
            if not rows:
                continue
            ws = [w for row in rows for w in row]
            tog = QLabel(); tog.setCursor(Qt.PointingHandCursor)
            tog.setStyleSheet("color:#b0476f;font-weight:bold;padding:6px 0 2px;")
            fold = {"ws": ws, "tog": tog, "open": False, "n": len(rows)}

            def setopen(on, fold=fold):
                fold["open"] = on
                for w in fold["ws"]:
                    w.setVisible(on)
                    w.setProperty("mbfold", not on)
                fold["tog"].setText(("▴ 자세히 접기" if on else f"▾ 자세히 ({fold['n']}개 더)"))
            tog.mousePressEvent = lambda e, fold=fold, setopen=setopen: setopen(not fold["open"])
            fold["set"] = setopen
            f.addRow("", tog)
            setopen(False)
            self.diet_folds.append(fold)

    def diet_unfold_for(self, w):
        for fold in getattr(self, "diet_folds", []):
            if w in fold["ws"] and not fold["open"]:
                fold["set"](True)
