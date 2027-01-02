"""환경설정 › 편지함 (기획안 27탄). 바꾸면 바로 저장 (계정 붙이기가 창을 따로 열어서 [확인]을 기다리지 않음)"""

from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QButtonGroup, QCheckBox, QColorDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QRadioButton, QVBoxLayout, QWidget

from minibuddies.controllers.mail import err_text
from minibuddies.ui import theme as th
from minibuddies.ui.dialogs.settings.cards import small
from minibuddies.ui.flow import FlowLayout

AI = ((0, "안 보내기", "갈래만 나누고 제목을 그대로 보여 줘요"), (1, "제목과 앞 두 줄", "한 줄로 줄여 줘요. 본문은 그 메일을 물었을 때만 봐요"), (2, "본문까지", "한 줄이 더 정확해요. 사용량을 더 써요"))


class MailTab:
    def tab_mail(self):
        a = self.app; w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        v.addWidget(small("네이버와 지메일을 몇 개든 붙여요. 15분마다 새 메일을 보고 챙길 것만 알려 줘요. 답장은 직접 [보내기]를 눌러야만 가고, 메일을 지우지는 않아요."))
        self.ml_box = QVBoxLayout(); self.ml_box.setSpacing(6); v.addLayout(self.ml_box); r = FlowLayout(7)
        for k, n in (("naver", "+ 네이버 붙이기"), ("gmail", "+ 지메일 붙이기")):
            b = QPushButton(n); b.setAutoDefault(False); b.clicked.connect(lambda _c=False, k=k: a.mail_add(k)); r.addWidget(b)
        self.ml_open = QPushButton("편지함 열기"); self.ml_open.setAutoDefault(False); self.ml_open.clicked.connect(lambda _c=False: a.open_mail()); r.addWidget(self.ml_open); v.addLayout(r); self.mail_refresh(); return w

    def mail_refresh(self):
        a = self.app; self.ml_open.setEnabled(bool(a.mail_accts()))
        while self.ml_box.count():
            w = self.ml_box.takeAt(0).widget(); w.hide(); w.setParent(None); w.deleteLater()
        for x in a.mail_accts():
            w = QWidget(); r = QHBoxLayout(w); r.setContentsMargins(0, 0, 0, 0); r.setSpacing(7); e = (a.mails.err.get(x["id"]) or {}).get("k")
            d = QPushButton(); d.setProperty("nosearch", True); d.setAutoDefault(False); d.setFixedSize(th.px(26), th.px(26)); d.setToolTip("색 바꾸기"); d.setStyleSheet(f"background:{x['color']};border:3px solid white;border-radius:{th.px(26) // 2}px;padding:0;"); d.clicked.connect(lambda _c=False, x=x: self.mail_color(x)); r.addWidget(d)
            n = QLineEdit(x["name"]); n.setProperty("nosearch", True); n.setFixedWidth(th.px(130)); n.setToolTip("‘가게 메일만 보여 줘’처럼 부를 이름"); n.textEdited.connect(lambda t, x=x: x.update(name=t.strip()[:14] or "메일")); n.editingFinished.connect(a.save_cfg); r.addWidget(n)
            s = QLabel(("⚠ " + err_text(e, x)) if e else x["addr"]); s.setProperty("nosearch", True); s.setWordWrap(True); s.setStyleSheet("color:#a33a1c;" if e else "color:#7d6573;"); r.addWidget(s, 1)
            for t, fn in ((("다시 붙이기", lambda x=x: a.mail_add(x["kind"], again=x["id"])),) if e else ()) + (("떼기", lambda x=x: self.mail_off(x)),):
                b = QPushButton(t); b.setProperty("nosearch", True); b.setAutoDefault(False); b.clicked.connect(lambda _c=False, fn=fn: QTimer.singleShot(0, fn)); r.addWidget(b)
            self.ml_box.addWidget(w)
        if not a.mail_accts():
            self.ml_box.addWidget(small("아직 붙인 메일이 없어요."))

    def mail_color(self, x):
        c = QColorDialog.getColor(QColor(x["color"]), self, "색 고르기")
        if c.isValid():
            x["color"] = c.name(); self.app.save_cfg(); QTimer.singleShot(0, self.app.mail_changed)

    def mail_off(self, x):
        if QMessageBox.question(self, "메일 떼기", f"{x['name']}을(를) 뗄까요?\n이 PC에 둔 비밀번호와 메일 목록을 지워요. 메일함의 메일은 그대로예요.") == QMessageBox.Yes:
            self.app.mail_remove(x["id"])

    def tab_mail_how(self):
        a = self.app; c = a.mail_cfg() if a.mail_accts() else {"ai": 1, "tell": True, "claude": False, **(a.cfg.get("mail") or {})}; w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(7)
        put = lambda k, x: (a.mail_cfg().__setitem__(k, x), a.save_cfg()); self.ml_tell = QCheckBox("챙길 메일이 오면 말해 주기"); self.ml_tell.setProperty("find", "편지 알림 이메일"); self.ml_tell.setChecked(c["tell"]); self.ml_tell.toggled.connect(lambda x: put("tell", x)); v.addWidget(self.ml_tell)
        v.addWidget(small("하루 세 번까지만 말해요. 게임, 회의, 집중할 때와 밤에는 기다려요.")); v.addWidget(QLabel("<b>AI에게 어디까지 보낼까요?</b>")); self.ml_ai = QButtonGroup(self)
        for i, n, d in AI:
            b = QRadioButton(n); b.setChecked(c["ai"] == i); b.toggled.connect(lambda on, i=i: on and put("ai", i) and None); self.ml_ai.addButton(b, i); v.addWidget(b); s = small(d); s.setContentsMargins(th.px(24), 0, 0, 3); v.addWidget(s)
        v.addWidget(small("인증번호와 비밀번호 메일은 무엇을 골라도 안 보내요. 메일을 읽는 AI는 글만 돌려줄 수 있어서, 메일에 나쁜 말이 적혀 있어도 할 수 있는 일이 없어요." + ("" if a.claude_cli() or a.cfg.get("gemini_key") else " 지금은 Claude Code도 Gemini 키도 없어서 제목을 그대로 보여 줘요.")))
        self.ml_claude = QCheckBox("Claude 앱에서도 메일 제목 볼 수 있게"); self.ml_claude.setProperty("find", "클로드 데스크톱 플러그인 연결 메일"); self.ml_claude.setChecked(c["claude"]); self.ml_claude.toggled.connect(lambda x: put("claude", x)); v.addWidget(self.ml_claude)
        v.addWidget(small("켜면 Claude 앱에 ‘오늘 온 메일 정리해 줘’라고 해도 돼요. 보낸 사람, 제목, 한 줄만 보이고 본문은 안 보여요. 연결·도구에서 Claude를 연결해 둬야 해요.")); return w
