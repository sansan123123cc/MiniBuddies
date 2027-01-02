"""환경설정 다이어트 (기획안 4탄 ②).

- 왼쪽 목록(nav.py)의 칸마다 'N개 바꿈' (기본값과 다른 설정 수)
- 검색칸 옆 [내가 바꾼 설정 (N)] → 기본값과 다른 설정 목록, 누르면 그 칸으로
- 잘 안 쓰는 칸은 '▾ 자세히'에 접어 둠 (설정 찾기로 찾으면 펼쳐서 보여 줌)

칸 이름·순서는 그대로 → 설정 찾기·말로 설정·팔레트 경로가 안 깨짐.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QCheckBox, QFormLayout, QLabel

# 기본값을 cfg 로 못 구하는 것 (앱 속성에서 읽는 설정) · 상태라서 '바꾼 것'이 아닌 것
DEF_OVERRIDE = {"on_top": True, "climb": True, "move_fps": 1, "size": 100}
NOT_SETTING = {"game_mode", "focus", "sleep_mode", "rest_mode"}
# 저장하는 값이 영어인 것 → 보이는 말
CHOICE_TEXT = {"game_scope": {"one": "게임하는 모니터만", "all": "전부"}, "brief_when": {"auto": "앉는 시간에 맞춰", "fix": "정한 시각"},
               "upd_when": {"away": "자리 비웠을 때", "now": "받자마자"},
               "text_size": {0: "작게", 1: "보통", 2: "크게", 3: "아주 크게"}, "theme": {"night": "밤에만 어둡게", "light": "늘 밝게", "dark": "늘 어둡게"},
               "menu_style": {"ring": "동그란 단추", "list": "줄 메뉴"}, "type_way": {"side": "옆으로", "fade": "비치게", "off": "그대로"},
               "name_card": {"click": "한 번 누르면", "hover": "올려 두면", "off": "안 띄우기"}}
# '▾ 자세히'에 접을 줄 (줄 이름이나 체크 글자의 시작)
FOLD = {"화면": ("장면이 나올 때 화면 흔들림", "펫 움직임의 부드러움", "항상 위에 두기", "다른 창·전체화면 위에도")}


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
            nav.set_counts(self.diet_counts)
        if getattr(self, "diet_btn", None) is not None:
            self.diet_btn.setText(f"내가 바꾼 설정 ({len(self.diet_list)})")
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
            it = QListWidgetItem(f"{name}: {show_val(cur)}   (기본 {show_val(dflt)})")
            it.setData(Qt.UserRole + 1, name); it.setData(Qt.UserRole + 2, tab or "기타")
            r.addItem(it)
        self.found_fit()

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
            tog.setStyleSheet("color:#a83b65;font-weight:bold;padding:6px 0 2px;")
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
