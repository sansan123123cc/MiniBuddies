"""트레이 빠른 패널: 트레이 아이콘 왼쪽 클릭 → 작은 분홍 패널 (기획안 ①).

상태 한 줄 · 토글 4개(게임·집중·배경 멈춤·말풍선) · 집중 진행 · 최근 알림 3개 · 친구 부르기·환경설정·다시 시작.
게임 모드 중 클릭은 바로 돌아오기, 두 번 클릭은 환경설정(예전 그대로).
"""

from PyQt5.QtCore import QPoint, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (
    QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QProgressBar, QPushButton, QVBoxLayout, QWidget,
)
from minibuddies.ui import theme as th

QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10pt;color:#5a3a4c;background:transparent;}
QLabel#name{font-size:11.5pt;font-weight:bold;}
QLabel#status{color:#7d6573;font-size:9pt;}
QLabel#sec{color:#c23f72;font-weight:bold;}
QLabel#sub{color:#7d6573;font-size:8.5pt;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:9px;padding:6px 8px;}
QPushButton:hover{background:#f7cfe0;}
QPushButton#tg{background:white;color:#9a4d6e;border-radius:12px;padding:8px 2px;font-size:9pt;}
QPushButton#tg:checked{background:#cf3f76;border-color:#cf3f76;color:white;font-weight:bold;}
QPushButton#tg:disabled{color:#d6bcc8;background:#fdf6f9;}
QPushButton#seg{background:white;color:#9a4d6e;padding:5px 2px;font-size:9pt;}
QPushButton#seg:hover{background:#fbe3ee;}
QPushButton#seg:checked{background:#cf3f76;border-color:#cf3f76;color:white;font-weight:bold;}
QPushButton#link{background:transparent;border:none;color:#7d6573;text-decoration:underline;padding:0;font-size:9pt;}
QPushButton#x{background:transparent;border:none;color:#7d6573;font-size:11pt;padding:0 4px;}
QFrame#box{background:white;border:1px solid #f3c6d8;border-radius:12px;}
QProgressBar{background:#fbe3ee;border:none;border-radius:3px;max-height:6px;}
QProgressBar::chunk{background:#e86a9b;border-radius:3px;}
"""
DOT = {"claude": "#e86a9b", "remind": "#f0a040", "brief": "#9b8ad6", "update": "#5fb3a8", "diary": "#e0a050", "attend": "#d65f9c", "usage": "#5b8def", "mail": "#1aa35a"}


class QuickPanel(QWidget):
    def __init__(self, app):
        super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.app = app
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(QSS)
        self.setFixedWidth(th.px(360))
        self.t = QTimer(self, timeout=self.refresh); self.t.setInterval(5000)
        v = QVBoxLayout(self); v.setContentsMargins(16, 14, 16, 14); v.setSpacing(10)
        # 머리
        hd = QHBoxLayout(); hd.setSpacing(10)
        self.av = QLabel(); self.av.setFixedSize(38, 38); self.av.setAlignment(Qt.AlignCenter)
        self.av.setStyleSheet("background:#fbe3ee;border:1px solid #f3c6d8;border-radius:19px;")
        hd.addWidget(self.av)
        nm = QVBoxLayout(); nm.setSpacing(0)
        from minibuddies.catalog import APP_NAME
        a = QLabel(APP_NAME); a.setObjectName("name"); nm.addWidget(a)
        self.status = QLabel(); self.status.setObjectName("status"); nm.addWidget(self.status)
        hd.addLayout(nm, 1)
        x = QPushButton("✕"); x.setObjectName("x"); x.clicked.connect(self.close); hd.addWidget(x, 0, Qt.AlignTop)
        v.addLayout(hd)
        fs = QPushButton("⌕  무엇이든 쓰기"); fs.setStyleSheet("text-align:left;background:white;color:#7d6573;padding:7px 10px;border-radius:10px;")
        fs.setCursor(Qt.PointingHandCursor); fs.clicked.connect(lambda: (self.close(), self.app.open_palette()))
        self.find_btn = fs; fr = QHBoxLayout(); fr.setSpacing(6); fr.addWidget(fs, 1); hb = QPushButton("🏠 꼬마 집"); hb.setToolTip("오늘 챙길 것 · 브리핑 · 알림 · 일기 · 친구를 한 창에서"); hb.setStyleSheet("padding:7px 10px;border-radius:10px;font-weight:bold;"); hb.clicked.connect(lambda: (self.close(), self.app.open_home())); fr.addWidget(hb); v.addLayout(fr)
        # 토글 4개
        g = QGridLayout(); g.setSpacing(8)
        self.tg = {}
        for i, (k, ic, lab) in enumerate((("game", "🎮", "게임 모드"), ("focus", "⏱", "집중 모드"), ("wall", "⏸", "배경 멈춤"), ("bubble", "💬", "말풍선"))):
            b = QPushButton(f"{ic}\n{lab}"); b.setObjectName("tg"); b.setCheckable(True); b.setMinimumHeight(58)
            b.clicked.connect(lambda _c, k=k: self.toggle(k))
            g.addWidget(b, 0, i); self.tg[k] = b
        v.addLayout(g)
        # 수다스러운 정도 (5탄 ④: 설정 창까지 안 가고 여기서)
        from minibuddies.controllers.quiet import CHAT_NAMES
        cr = QHBoxLayout(); cr.setSpacing(4)
        cl = QLabel("수다"); cl.setObjectName("sec"); cl.setToolTip("수다스러운 정도 — 혼잣말을 얼마나 자주 할지"); cr.addWidget(cl)
        self.chat = []
        for i, n in enumerate(CHAT_NAMES):
            b = QPushButton(n); b.setObjectName("seg"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c, i=i: self.set_chat(i)); cr.addWidget(b, 1); self.chat.append(b)
        v.addLayout(cr)
        # 받아 둔 업데이트 · Claude 한도 (있을 때만, 6탄 ⑤)
        self.notes = QVBoxLayout(); self.notes.setSpacing(6); v.addLayout(self.notes)
        # 집중 진행
        self.fbox = QFrame(); self.fbox.setObjectName("box")
        fl = QVBoxLayout(self.fbox); fl.setContentsMargins(12, 8, 12, 10); fl.setSpacing(6)
        self.flab = QLabel(); self.flab.setStyleSheet("font-weight:bold;"); fl.addWidget(self.flab)
        self.fbar = QProgressBar(); self.fbar.setRange(0, 1000); self.fbar.setTextVisible(False); fl.addWidget(self.fbar)
        fr = QHBoxLayout(); fr.setSpacing(6)
        self.fpause = QPushButton(); self.fpause.clicked.connect(lambda: (self.app.focus_pause(), self.refresh()))
        self.fskip = QPushButton(); self.fskip.clicked.connect(lambda: (self.app.focus_skip(), self.refresh()))
        fstop = QPushButton("끝내기"); fstop.clicked.connect(lambda: (self.app.focus_stop(), self.refresh()))
        for b in (self.fpause, self.fskip, fstop):
            b.setStyleSheet("padding:3px 8px;font-size:9pt;"); fr.addWidget(b, 1)
        fl.addLayout(fr)
        v.addWidget(self.fbox)
        # 최근 알림
        sec = QHBoxLayout(); s = QLabel("최근 알림"); s.setObjectName("sec"); sec.addWidget(s); sec.addStretch(1)
        self.open_ib = QPushButton(); self.open_ib.setObjectName("link"); self.open_ib.setCursor(Qt.PointingHandCursor)
        self.open_ib.clicked.connect(lambda: (self.close(), self.app.open_inbox()))
        sec.addWidget(self.open_ib); v.addLayout(sec)
        self.recent = QVBoxLayout(); self.recent.setSpacing(0); v.addLayout(self.recent)
        # 지금 쓰는 양 (4탄 ④)
        lr = QHBoxLayout(); lr.setSpacing(6)
        self.light = QLabel(); self.light.setWordWrap(True); self.light.setObjectName("sub"); lr.addWidget(self.light, 1)
        self.light_btn = QPushButton("가볍게"); self.light_btn.setStyleSheet("padding:3px 10px;font-size:9pt;")
        self.light_btn.setToolTip("펫은 초당 30번, 움직이는 배경은 15번만 그리고 기억해 둔 그림을 비워요. 다시 누르면 원래대로.")
        self.light_btn.clicked.connect(self.toggle_light); lr.addWidget(self.light_btn, 0, Qt.AlignVCenter)
        v.addLayout(lr)
        # 아래 버튼
        line = QFrame(); line.setFixedHeight(1); line.setStyleSheet("background:#f6d6e4;"); v.addWidget(line)
        ft = QHBoxLayout(); ft.setSpacing(6)
        call = QPushButton("친구 부르기 ▾"); call.clicked.connect(lambda: self.call_menu(call)); ft.addWidget(call, 1)
        st = QPushButton("환경설정"); st.clicked.connect(lambda: (self.close(), self.app.open_settings())); ft.addWidget(st, 1)
        rs = QPushButton("다시 시작"); rs.clicked.connect(lambda: (self.close(), self.app.restart_with_update())); ft.addWidget(rs, 1)
        v.addLayout(ft)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath(); path.addRoundedRect(r, 16, 16)
        p.fillPath(path, th.bg(QColor(255, 240, 247, 248)))
        p.setPen(QPen(th.line(QColor(232, 106, 155, 90)), 1)); p.drawPath(path)

    # ── 채우기 ──
    def refresh(self):
        a = self.app
        hk = a.hotkey_label("palette") if hasattr(a, "hotkey_label") else ""
        self.find_btn.setText("⌕  무엇이든 쓰기" + (f"   ({hk})" if hk else ""))
        live = [b for b in a.buddies if b.state not in ("balloon", "dig")]
        if live:
            try:
                from minibuddies.ui.dialogs.settings.chargrid import thumb
                pm = thumb(a, live[0].char)
                if not pm.isNull():
                    self.av.setPixmap(pm.scaledToHeight(34, Qt.SmoothTransformation))
            except Exception:
                pass
        if getattr(a, "game_on", False):
            st = "게임 모드 · 숨어 있어요"
        elif getattr(a, "game_side", None):
            st = a.game_side_text()
        elif a.focus_phase:
            st = a.focus_label()
        else:
            st = f"{len(live)}명 놀고 있어요" if live else "다 들어가 있어요"
        qn = getattr(a, "quiet_now", None)
        if qn and not getattr(a, "game_on", False) and not getattr(a, "game_side", None):
            st += " · 🌙 조용히" + (" (회의 중)" if qn == "meet" else " (밤)")
        self.status.setText(st)
        on = {"game": bool(getattr(a, "game_on", False)), "focus": bool(a.focus_phase),
              "wall": bool(getattr(a, "wall_paused", False)), "bubble": bool(a.cfg.get("bubbles", True))}
        for k, b in self.tg.items():
            b.setChecked(on[k])
        self.tg["wall"].setEnabled(bool(a.wcfg().get("on")))
        self.refresh_notes()
        self.fbox.setVisible(bool(a.focus_phase))
        if a.focus_phase:
            total, left, frac = a.focus_progress()
            self.flab.setText(a.focus_label())
            self.fpause.setText("계속" if getattr(a, "focus_paused", None) is not None else "잠깐 멈춤")
            self.fskip.setText("지금 쉬기" if a.focus_phase == "work" else "다시 집중")
            self.fbar.setValue(int(frac * 1000))
        items = a.inbox_load()
        self.open_ib.setText(f"알림함 열기 ({len(items)})")
        while self.recent.count():
            w = self.recent.takeAt(0).widget()
            if w:
                w.deleteLater()
        from minibuddies.controllers.inbox import when_text
        for n in items[:3]:
            row = QWidget(); h = QHBoxLayout(row); h.setContentsMargins(0, 6, 0, 6); h.setSpacing(8)
            dot = QLabel(); dot.setFixedSize(8, 8); dot.setStyleSheet(f"background:{DOT.get(n.get('kind'), '#e86a9b')};border-radius:4px;")
            h.addWidget(dot, 0, Qt.AlignTop)
            txt = n.get("text", ""); txt = txt if len(txt) <= 44 else txt[:44] + "…"
            name = n.get("name") or {"update": "업데이트", "remind": "예약 알림", "brief": "브리핑"}.get(n.get("kind"), "")
            lb = QLabel(f"<b>{_esc(name)}</b> {_esc(txt)}<br><span style='color:#7d6573;font-size:8.5pt'>{when_text(n.get('at'))}"
                        + (" · 게임 중에 온 알림" if n.get("game") else "") + "</span>")
            lb.setWordWrap(True); h.addWidget(lb, 1)
            row.setStyleSheet("QWidget{border-top:1px solid #f6d6e4;} QLabel{border:none;}")
            self.recent.addWidget(row)
        if not items:
            e = QLabel("아직 알림이 없어요"); e.setObjectName("sub"); self.recent.addWidget(e)
        lv = a.chat_level()
        for i, b in enumerate(self.chat):
            b.setChecked(i == lv)
        self.refresh_light()
        self.adjustSize()

    def refresh_notes(self):
        """받아 둔 업데이트·Claude 한도 줄 — 있을 때만"""
        a = self.app; rows = []
        lim = a.limit_row() if hasattr(a, "limit_row") else None
        if lim:
            rows.append(lim)
        at = a.attend_row() if hasattr(a, "attend_row") else None
        if at:
            rows.append((*at, lambda: (self.close(), a.attend_start())))
        ml = a.mail_row() if hasattr(a, "mail_row") else None
        if ml:
            rows.append((*ml, lambda: (self.close(), a.open_mail())))
        et = a.errand_turns()
        if et:
            rows.append(("🧳", f"맡긴 일이 기다려요 {len(et)}", et[-1]["text"].splitlines()[0][:30], "보기", lambda: (self.close(), a.errand_open(et[-1]["id"]))))
        wr = a.watch_row() if hasattr(a, "watch_row") else None
        if wr:
            rows.append((*wr, lambda: (self.close(), a.open_watch())))
        if getattr(a, "night", None):
            rows.append(("🌙", "잘 자 준비 중", "끝나면 " + {"off": "컴퓨터를 꺼요", "sleep": "절전해요", "keep": "그냥 둬요"}[a.night["how"]], "그만두기", lambda: (self.close(), a.night_cancel())))
        if getattr(a, "upd_ready", None):
            rows.append(("⬆", "업데이트 받아 둠", "자리 비우면 켤게요 · 그때까진 그대로", "지금 켜기", lambda: (self.close(), a.upd_install("빠른 패널"))))
        key = [r[:4] for r in rows]
        if key == getattr(self, "_notes_key", []):
            return
        self._notes_key = key
        while self.notes.count():
            w = self.notes.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()
        for ic, title, sub, btn, fn in rows:
            bx = QFrame(); bx.setObjectName("box"); h = QHBoxLayout(bx); h.setContentsMargins(12, 7, 10, 7); h.setSpacing(8)
            i = QLabel(ic); i.setStyleSheet("font-size:12pt;"); h.addWidget(i)
            t = QLabel(f"<b>{_esc(title)}</b><br><span style='color:#7d6573;font-size:8.5pt'>{_esc(sub)}</span>"); t.setWordWrap(True); h.addWidget(t, 1)
            if btn:
                b = QPushButton(btn); b.setStyleSheet("padding:4px 10px;font-size:9pt;"); b.clicked.connect(lambda _c, fn=fn: fn()); h.addWidget(b)
            self.notes.addWidget(bx)

    def refresh_light(self):
        a = self.app
        try:
            u = a.light_usage()
        except Exception as e:
            a.ask_log(f"light: {e}")
            self.light.hide(); self.light_btn.hide(); return
        col = {"ok": "#3fae6a", "mid": "#f0a040"}.get(u["grade"], "#e0526a")
        word = {"ok": "가벼워요", "mid": "조금 무거워요"}.get(u["grade"], "무거워요")
        on = a.light_on()
        cpu = "" if u["cpu"] is None else f" · CPU {u['cpu']:.0f}%"
        line = f"<span style='color:{col}'>●</span> {'가볍게 도는 중' if on else word} · {u['mb']:,}MB{cpu}"
        why = "" if on else a.light_why(u)
        self.light.setText(line + (f"<br>{why}" if why else ""))
        tip = "\n".join(f"{n}: {m:,}MB" + ("" if c is None else f" · CPU {c:.0f}%") for n, m, c in u["parts"])
        self.light.setToolTip(tip + (f"\n켜는 데 {a.boot_secs}초 걸렸어요" if a.boot_secs else ""))
        self.light_btn.setText("원래대로" if on else "가볍게")

    def toggle_light(self):
        self.app.light_set(not self.app.light_on()); self.refresh()

    def set_chat(self, i):
        a = self.app
        a.cfg["chat"] = i; a.save_cfg()
        try:
            a.quiet_tick()
        except Exception:
            pass
        self.refresh()

    # ── 동작 ──
    def toggle(self, k):
        a = self.app
        if k == "game":
            self.close()
            a.game_mode(not a.game_on)
            return
        if k == "focus":
            a.focus_stop() if a.focus_phase else a.focus_start()
        elif k == "wall":
            a.wall_pause_all(not getattr(a, "wall_paused", False))
        elif k == "bubble":
            a.cfg["bubbles"] = not a.cfg.get("bubbles", True); a.save_cfg()
        self.refresh()

    def call_menu(self, btn):
        a = self.app
        m = QMenu(self)
        team = list(a.live_team()) if (a.one_each and a.team) else list(a.team or [a.mode])
        here = {b.char for b in a.buddies}
        away = [c for c in team if c not in here]
        if len(away) > 1:
            m.addAction("다 같이 부르기", lambda: [QTimer.singleShot(i * 500, lambda c=c: a.add(None, "drop", c)) for i, c in enumerate(away)])
        for c in away:
            m.addAction(f"{a.chars[c]['label']} 부르기", lambda c=c: a.add(None, "drop", c))
        if not away:
            m.addAction("한 명 더 부르기", lambda: a.add(None, "drop"))
        teams = a.teams_list() if hasattr(a, "teams_list") else []
        if teams:                                        # 팀으로 바꾸기 (4탄)
            m.addSeparator()
            now = a.team_now()
            for t in teams:
                ac = m.addAction(f"팀: {t['name']}" + ("  ✓" if t["name"] == now else ""), lambda n=t["name"]: (self.close(), a.team_apply(n)))
        m.exec_(btn.mapToGlobal(QPoint(0, -m.sizeHint().height())))

    def show_near(self, anchor=None):
        self.refresh()
        sc = QApplication.screenAt(anchor) if anchor else None
        sc = sc or QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        g = sc.availableGeometry()
        p = anchor or QCursor.pos()
        x = max(g.left() + 8, min(p.x() - self.width() // 2, g.right() - self.width() - 8))
        y = g.bottom() - self.height() - 8 if p.y() > g.center().y() else g.top() + 8   # 작업표시줄 쪽에 붙임
        self.move(x, y)
        self.show(); self.raise_(); self.activateWindow()
        self.t.start()

    def hideEvent(self, e):
        self.t.stop()
        super().hideEvent(e)


class QuickPanelController:
    def open_quick_panel(self, anchor=None):
        if getattr(self, "game_on", False):            # 게임 모드 중엔 돌아오기 (예전 그대로)
            self.game_mode(False)
            return
        qp = getattr(self, "quick_panel", None)
        if qp is None:
            qp = self.quick_panel = QuickPanel(self)
        if qp.isVisible():
            qp.close(); return
        if anchor is None:
            tray = getattr(self, "tray", None)
            try:
                r = tray.geometry() if tray is not None else None
                anchor = r.center() if r is not None and r.isValid() and not r.isEmpty() else None
            except Exception:
                anchor = None
        qp.show_near(anchor)
        self.ask_log("quick panel: open")


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
