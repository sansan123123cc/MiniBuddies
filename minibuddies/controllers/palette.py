"""명령 팔레트 (기획안 3탄 ①): Win+Alt+Space(바꿀 수 있음) → 화면 위쪽 찾기 칸.

목록 = 우클릭 메뉴(그때 만든 메뉴를 훑음, 앞 친구 기준) + 친구(부르기/물어보기) + 설정(settings_talk 목록 → 그 칸 열기)
     + 배경화면(찾을 때만). 이름·경로·비슷한 말, 초성으로 찾음. 최근 쓴 것 3개가 위. 없으면 "…물어보기".
"""

from PyQt5.QtCore import QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QApplication, QLabel, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget
from minibuddies.ui import theme as th

CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
SKIP = ("종료",)
QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;color:#4a3a44;background:transparent;}
QLineEdit{background:white;border:none;border-bottom:1px solid #f3d3e1;padding:12px 14px;font-size:13pt;border-top-left-radius:16px;border-top-right-radius:16px;}
QListWidget{background:transparent;border:none;outline:none;font-size:10.5pt;padding:4px;}
QListWidget::item{padding:7px 10px;border-radius:9px;}
QListWidget::item:selected{background:#cf3f76;color:white;}
QScrollBar:vertical{width:10px;background:transparent;margin:2px;} QScrollBar::handle:vertical{background:#f0c3d6;border-radius:3px;min-height:30px;} QScrollBar::add-line,QScrollBar::sub-line{height:0;}
QLabel#ft{color:#7d6573;font-size:8.5pt;padding:6px 14px;border-top:1px solid #f3d3e1;}
"""


def cho(s):
    return "".join(CHO[(ord(ch) - 0xAC00) // 588] if "가" <= ch <= "힣" else ch for ch in s)


def match(item, q):
    if not q:
        return True
    hay = (item["label"] + " " + item["path"] + " " + item.get("words", "")).lower()
    ql = q.lower()
    if all(w in hay for w in ql.split()):
        return True
    return bool(q) and all("ㄱ" <= ch <= "ㅎ" for ch in q.replace(" ", "")) and q.replace(" ", "") in cho(item["label"]).replace(" ", "")


class Palette(QWidget):
    def __init__(self, app):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.app = app
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(QSS); self.setFixedWidth(th.px(600))
        v = QVBoxLayout(self); v.setContentsMargins(1, 1, 1, 1); v.setSpacing(0)
        self.q = QLineEdit(); self.q.setPlaceholderText("무엇이든 찾기 — 리제 부르기, 집중, ㅂㄱ(초성), 배경…")
        self.q.textChanged.connect(self.fill); self.q.installEventFilter(self)
        v.addWidget(self.q)
        self.lst = QListWidget(); self.lst.setFixedHeight(th.px(380)); self.lst.itemActivated.connect(lambda it: self.run(it))
        self.lst.itemClicked.connect(lambda it: self.run(it))
        v.addWidget(self.lst)
        hk = app.hotkey_label("palette")
        ft = QLabel("↑↓ 고르기 · Enter 실행 · Esc 닫기" + (f" · {hk}" if hk else "") + " · 최근 쓴 것이 위에 와요"); ft.setObjectName("ft"); v.addWidget(ft)
        self.items = self.collect()
        self.fill("")

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath(); path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        p.fillPath(path, th.bg(QColor(255, 244, 248, 252))); p.setPen(QPen(th.line(QColor(232, 106, 155, 120)), 1)); p.drawPath(path)

    # ── 목록 모으기 ──
    def collect(self):
        a = self.app
        out = []
        cur = QCursor.pos()
        bs = [b for b in a.buddies if b.state not in ("balloon", "dig")]
        who = min(bs, key=lambda x: (x.geometry().center() - cur).manhattanLength()) if bs else None
        if who is not None:
            try:
                self._menu = a.menu(cur, who, build_only=True)        # 실행할 때까지 붙잡아 둠

                def walk(mn, pre):
                    for ac in mn.actions():
                        if ac.isSeparator() or not ac.text() or not ac.isEnabled():
                            continue
                        t = ac.text().replace("&", "").strip()
                        if ac.menu():
                            walk(ac.menu(), pre + [t]); continue
                        if t in SKIP or t.startswith("★"):
                            continue
                        if "멤버 부르기" in pre and ac.isChecked():      # 이미 나와 있는 친구 — 누르면 부르는 게 아니라 보내 버림
                            continue
                        play = bool(pre) and (pre[0].startswith("다 같이") or pre[0].endswith(" 놀기"))   # 놀이는 많아서 글자를 쳤을 때만
                        import re
                        hk = re.search(r"\s+((?:(?:Ctrl|Alt|Shift|Win)\+)+\S+)$", t)   # 메뉴 글자 끝 단축키는 경로 쪽으로
                        if hk:
                            t = t[:hk.start()].rstrip()
                        out.append({"group": "할 일", "label": t, "path": " › ".join(["우클릭"] + pre) + (f" · {hk.group(1)}" if hk else ""), "run": ac.trigger, "only_q": play})
                walk(self._menu, [])
            except Exception as e:
                a.ask_log(f"palette menu error: {e}")
        here = {b.char: b for b in a.buddies}
        team = [c for c in (a.team or []) if c in a.chars] or list(here)
        for c in team:
            lab = a.chars[c]["label"]
            if c in here:
                out.append({"group": "친구", "label": f"{lab}에게 물어보기", "path": "따닥 · 우클릭 › 물어보기", "run": lambda b=here[c]: a.ask_claude(b), "char": c})
                out.append({"group": "친구", "label": f"{lab} 이름표 · 도감", "path": "우클릭 › 도구 › 친구 도감", "run": lambda c=c: a.open_dex(c), "char": c})
            else:
                out.append({"group": "친구", "label": f"{lab} 부르기", "path": "우클릭 › 다 같이 · 부르기", "run": lambda c=c: a.add(None, "drop", c), "char": c})
        now = a.team_now() if hasattr(a, "team_now") else None
        for t in (a.teams_list() if hasattr(a, "teams_list") else []):     # 팀 바꾸기 (4탄)
            out.append({"group": "친구", "label": f"팀: {t['name']}" + (" (지금)" if t["name"] == now else ""), "path": "환경설정 › 친구 › 팀",
                        "words": "팀 바꾸기 " + " ".join(a.chars[c]["label"] for c in t["chars"] if c in a.chars),
                        "run": lambda n=t["name"]: a.team_apply(n)})
        try:
            from minibuddies.controllers.settings_talk import SETTINGS
            for s in SETTINGS:
                out.append({"group": "설정", "label": s[1], "path": "환경설정" + (f" › {s[6]}" if s[6] else ""), "words": s[2],
                            "run": lambda n=s[1]: a.open_settings_search(n)})
        except Exception:
            pass
        out.append({"group": "설정", "label": "단축키", "path": "환경설정 › 단축키", "words": "키 단축키", "run": lambda: a.open_settings("단축키")})
        try:
            if a.wcfg().get("on") or True:
                mons = a.wall_monitors()
                sc = QApplication.screenAt(cur)
                mon = next((m[0] for m in mons if sc is not None and m[0] == sc.name()), mons[0][0] if mons else None)
                for it in a.wall_scan():
                    if it.get("type") == "application" or not mon:
                        continue
                    out.append({"group": "배경화면", "label": it.get("title", ""), "path": "배경화면 › 목록", "words": "배경",
                                "run": lambda iid=it["id"], m=mon: a.wall_undoable(lambda: a.wall_set(m, iid)), "only_q": True})
        except Exception:
            pass
        mine = {i["label"] for i in out if i["group"] == "친구"}      # 같은 일이 메뉴와 친구 쪽에 둘 다 있으면 친구 쪽 하나만
        return [i for i in out if i["group"] != "할 일" or i["label"].rstrip("…") not in mine]

    def key(self, it):
        return it["group"] + "|" + it["label"]

    def fill(self, q=None):
        q = (self.q.text() if q is None else q).strip()
        rec = self.app.cfg.get("palette_recent") or []
        rows = []
        if not q:
            by = {self.key(i): i for i in self.items}
            rows += [("최근 쓴 것", by[k]) for k in rec if k in by]
            rows += [(i["group"], i) for i in self.items if not i.get("only_q") and i["group"] != "설정"][:14]
        else:
            ms = [i for i in self.items if match(i, q)]
            ms.sort(key=lambda i: (0 if i["label"].lower().startswith(q.lower()) else 1, ["할 일", "친구", "설정", "배경화면"].index(i["group"])))
            rows += [(i["group"], i) for i in ms[:40]]
            try:                                          # 시키는 말이면 맨 위에 '바로' (6탄 ④: 껐다 켜, 램 뭐가 먹어…)
                acts = [x for x in self.app.quick_match(q) if x["sure"]][:2]
            except Exception:
                acts = []
            rows = [("바로", {"group": "바로", "label": f"{x['ic']} {x['name']}", "path": x["sub"], "run": lambda x=x: self.app.quick_run(x, self.app.brief_pet())}) for x in acts] + rows
        self.lst.clear(); self.rows = []
        g = None
        for grp, i in rows:
            if grp != g:
                g = grp
                h = QListWidgetItem(grp); h.setFlags(Qt.NoItemFlags); h.setForeground(th.fg(QColor("#a83b65")))
                f = h.font(); f.setBold(True); f.setPointSizeF(th.pt(8.5)); h.setFont(f)
                self.lst.addItem(h)
            it = QListWidgetItem(f"{i['label']}    ·  {i['path']}")
            it.setData(Qt.UserRole, len(self.rows)); self.rows.append(i)
            self.lst.addItem(it)
        if q and not rows:
            it = QListWidgetItem(f"찾는 게 없어요 — \"{q}\" 앞 친구에게 물어보기"); it.setData(Qt.UserRole, -1)
            self.lst.addItem(it)
        for n in range(self.lst.count()):
            if self.lst.item(n).flags() & Qt.ItemIsEnabled:
                self.lst.setCurrentRow(n); break

    def eventFilter(self, obj, e):
        from PyQt5.QtCore import QEvent
        if obj is self.q and e.type() == QEvent.KeyPress:
            k = e.key()
            if k in (Qt.Key_Down, Qt.Key_Up):
                self.move_sel(1 if k == Qt.Key_Down else -1); return True
            if k in (Qt.Key_Return, Qt.Key_Enter):
                it = self.lst.currentItem()
                if it is not None:
                    self.run(it)
                return True
            if k == Qt.Key_Escape:
                self.close(); return True
        return super().eventFilter(obj, e)

    def move_sel(self, d):
        n = self.lst.count(); r = self.lst.currentRow()
        for _ in range(n):
            r = (r + d) % max(1, n)
            if self.lst.item(r).flags() & Qt.ItemIsEnabled:
                self.lst.setCurrentRow(r); return

    def run(self, it):
        idx = it.data(Qt.UserRole)
        if idx is None:
            return
        a = self.app
        if idx == -1:
            q = self.q.text().strip()
            bs = [b for b in a.buddies if b.state not in ("balloon", "dig")]
            self.close()
            if bs:
                cur = QCursor.pos()
                b = min(bs, key=lambda x: (x.geometry().center() - cur).manhattanLength())
                a.ask_log("palette: ask fallback")
                a.ask_send(b, q)
            return
        i = self.rows[idx]
        if i["group"] != "바로":
            rec = [self.key(i)] + [k for k in (a.cfg.get("palette_recent") or []) if k != self.key(i)]
            a.cfg["palette_recent"] = rec[:3]; a.save_cfg()
        a.ask_log(f"palette: run {i['group']} {i['label']}")
        fn = i["run"]
        self.hide()

        def go():
            try:
                fn()
            except Exception as ex:            # 고른 일이 실패해도 펫은 안 꺼지게
                a.ask_log(f"palette: run failed {ex!r}")
            try:
                self.close()
            except RuntimeError:
                pass
        QTimer.singleShot(0, go)

    def changeEvent(self, e):
        from PyQt5.QtCore import QEvent
        if e.type() == QEvent.ActivationChange:
            if self.isActiveWindow():
                self._was_active = True
            elif self.isVisible() and getattr(self, "_was_active", False):   # 한 번 앞에 왔다가 다른 데를 누르면 닫음
                QTimer.singleShot(150, self._close_if_inactive)
        super().changeEvent(e)

    def _close_if_inactive(self):
        try:                                   # 그새 닫혀 지워졌을 수 있음 (PyQt 는 타이머 안 오류로 프로그램을 끔)
            if not self.isActiveWindow():
                self.close()
        except RuntimeError:
            pass


class PaletteController:
    def open_palette(self):
        old = getattr(self, "palette", None)
        try:
            if old is not None and old.isVisible():
                old.close(); return
        except RuntimeError:
            pass
        qp = getattr(self, "quick_panel", None)
        if qp is not None and qp.isVisible():
            qp.close()
        self.palette = Palette(self)
        sc = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        g = sc.availableGeometry()
        self.palette.adjustSize()
        self.palette.move(g.center().x() - self.palette.width() // 2, g.top() + int(g.height() * 0.16))
        self.palette.show(); self.palette.raise_(); self.palette.activateWindow(); self.palette.q.setFocus()
        self.ask_log("palette: open")
