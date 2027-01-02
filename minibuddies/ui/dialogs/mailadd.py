"""메일 붙이기: 네이버·지메일, 세 걸음. 비밀번호 칸의 글은 이 PC 에 잠가 둘 때만 쓰고 기록·말풍선·AI 로 안 나감"""

from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from minibuddies.ui import theme as th

STEPS = {
    "naver": (("IMAP 켜기", "네이버 메일 왼쪽 아래 <b>환경설정</b> › <b>POP3/IMAP 설정</b> › <b>IMAP/SMTP 설정</b>에서 <b>사용함</b>을 고르고 저장해요.", "https://mail.naver.com/"),
              ("앱 비밀번호 만들기", "네이버 <b>보안설정</b> › <b>2단계 인증</b> › <b>애플리케이션 비밀번호 관리</b>에서 하나 만들어요. 이름은 아무거나 괜찮아요. 2단계 인증을 안 켰으면 먼저 켜야 나와요.", "https://nid.naver.com/user2/help/myInfoV2?m=viewSecurity"),
              ("붙여 넣기", "방금 만든 비밀번호를 넣어요. <b>네이버에 로그인할 때 쓰는 비밀번호가 아니에요.</b>", "")),
    "gmail": (("2단계 인증 확인", "구글 계정에 2단계 인증이 켜져 있어야 앱 비밀번호가 나와요. 이미 켰으면 넘어가요.", "https://myaccount.google.com/security"),
              ("앱 비밀번호 만들기", "구글 <b>앱 비밀번호</b>에서 하나 만들어요. 이름은 아무거나 괜찮아요. 열여섯 글자가 나와요.", "https://myaccount.google.com/apppasswords"),
              ("붙여 넣기", "나온 열여섯 글자를 넣어요. 띄어쓰기는 있어도 돼요. <b>구글에 로그인할 때 쓰는 비밀번호가 아니에요.</b>", ""))}
WHY = {"pw": "안 맞대요. 로그인 비밀번호가 아니라 <b>앱 비밀번호</b>를 넣었는지 봐 주세요.", "naverpw": "안 맞대요. ① IMAP을 <b>사용함</b>으로 저장했는지 ② 로그인 비밀번호가 아니라 <b>앱 비밀번호</b>를 넣었는지 봐 주세요.", "off": "IMAP이 꺼져 있어요. 첫 번째 걸음에서 <b>사용함</b>으로 바꿔 주세요.",
       "block": "회사나 학교가 막아 둔 계정이라 붙일 수 없어요.", "net": "메일 회사에 닿지 않았어요. 인터넷을 보고 다시 해 주세요.", "busy": "메일 회사가 잠깐 막았어요. 몇 분 뒤에 다시 해 주세요.", "addr": "메일 주소를 다시 봐 주세요.", "same": "이미 붙어 있는 메일이에요.", "save": "비밀번호를 이 PC에 잠가 두지 못해서 그만뒀어요. 아무것도 안 남겼어요."}
QSS = """QLineEdit,QPlainTextEdit{background:white;border:1px solid #f3c6d8;border-radius:9px;padding:5px 9px;color:#4a3a44;} QLineEdit:focus,QPlainTextEdit:focus{border-color:#cf3f76;} QDialog{background:#fff7fb;} QFrame#step{background:white;border:1px solid #f3c6d8;border-radius:12px;} QFrame#step[now="1"]{border:2px solid #cf3f76;} QLabel{color:#4a3a44;} QPushButton#who{background:white;border:1px solid #f3c6d8;border-radius:11px;color:#4a3a44;} QPushButton#who:checked{background:#cf3f76;border-color:#cf3f76;color:white;font-weight:bold;}"""


class MailAdd(QDialog):
    def __init__(self, app, kind="naver", again=None):
        super().__init__(None, Qt.Window); from minibuddies.ui.dialogs.settings.dialog import settings_qss
        self.app, self.again, self.s = app, again, 2 if again else 0; self.setAttribute(Qt.WA_DeleteOnClose); self.setWindowTitle("메일 다시 붙이기" if again else "메일 붙이기"); self.setStyleSheet(settings_qss() + QSS); self.resize(*th.size(560, 560)); self.kind = kind if kind in STEPS else "naver"
        v = QVBoxLayout(self); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(9); r = QHBoxLayout(); self.g = QButtonGroup(self); self.kb = {}
        for k, n in (("naver", "네이버"), ("gmail", "지메일")):
            b = QPushButton(n); b.setObjectName("who"); b.setCheckable(True); b.setAutoDefault(False); b.setMinimumHeight(th.px(34)); b.clicked.connect(lambda _c=False, k=k: self.pick(k)); b.setEnabled(not again or k == self.kind); self.g.addButton(b); self.kb[k] = b; r.addWidget(b, 1)
        v.addLayout(r); self.box = QVBoxLayout(); self.box.setSpacing(8); v.addLayout(self.box)
        self.form = QWidget(); f = QVBoxLayout(self.form); f.setContentsMargins(0, 4, 0, 0); f.setSpacing(6); self.addr = QLineEdit(); self.pw = QLineEdit(); self.pw.setEchoMode(QLineEdit.Password); self.pw.setPlaceholderText("앱 비밀번호"); self.pw.setInputMethodHints(Qt.ImhHiddenText | Qt.ImhNoPredictiveText)
        r = QHBoxLayout(); r.addWidget(self.pw, 1); self.go = QPushButton("붙이기"); self.go.setDefault(True); self.go.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;"); self.go.clicked.connect(lambda _c=False: self.join()); r.addWidget(self.go); f.addWidget(self.addr); f.addLayout(r)
        a = app.mail_acct(again) if again else None
        if a:
            self.addr.setText(a["addr"])
        self.msg = QLabel(); self.msg.setWordWrap(True); self.msg.hide(); v.addWidget(self.msg); v.addStretch(1)
        t = QLabel("비밀번호는 윈도우가 잠가서 이 PC에만 둬요. 설정 백업이나 진단 묶음에는 안 들어가요. 그만 쓰고 싶으면 네이버나 구글에서 그 앱 비밀번호만 지우면 바로 끊겨요."); t.setWordWrap(True); t.setStyleSheet("color:#7d6573;font-size:9pt;"); v.addWidget(t); self.pick(self.kind)

    def pick(self, k):
        if k != self.kind:
            self.s = 0; self.pw.clear()
        self.kind = k; self.kb[k].setChecked(True); self.addr.setPlaceholderText("네이버 아이디 또는 메일 주소" if k == "naver" else "지메일 주소"); self.say(""); self.fill()

    def step(self, i):
        self.s = i; self.fill()
        if i == 2:
            (self.pw if self.addr.text() else self.addr).setFocus()

    def fill(self):
        self.form.setParent(None)
        while self.box.count():
            w = self.box.takeAt(0).widget()
            if w is not None:
                w.hide(); w.setParent(None); w.deleteLater()
        for i, (t, d, url) in enumerate(STEPS[self.kind]):
            f = QFrame(); f.setObjectName("step"); f.setProperty("now", "1" if i == self.s else ""); v = QVBoxLayout(f); v.setContentsMargins(13, 9, 11, 9); h = QHBoxLayout(); v.addLayout(h); n = QPushButton(f"{'✓' if i < self.s else i + 1}   {t}"); n.setAutoDefault(False); n.setCursor(Qt.PointingHandCursor)
            n.setStyleSheet("text-align:left;border:none;background:transparent;font-weight:bold;font-size:11pt;padding:3px 0;" + ("color:#4a3a44;" if i == self.s else "color:#7d6573;")); n.clicked.connect(lambda _c=False, i=i: self.step(i)); h.addWidget(n, 1)
            if i == self.s:
                if url:
                    o = QPushButton("열어 줘"); o.setAutoDefault(False); o.clicked.connect(lambda _c=False, u=url: QDesktopServices.openUrl(QUrl(u))); h.addWidget(o); k = QPushButton("했어요"); k.setAutoDefault(False); k.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;"); k.clicked.connect(lambda _c=False, i=i: self.step(i + 1)); h.addWidget(k)
                la = QLabel(d); la.setWordWrap(True); v.addWidget(la)
                if i == 2:
                    v.addWidget(self.form); self.form.show()
            self.box.addWidget(f)

    def say(self, t, ok=False):
        self.msg.setText(t); self.msg.setVisible(bool(t)); self.msg.setStyleSheet("background:#eef9f2;border:1px solid #bfe5d0;border-radius:10px;padding:9px 11px;color:#1d6a45;" if ok else "background:#fff4f0;border:1px solid #f2c7b5;border-radius:10px;padding:9px 11px;color:#a33a1c;")

    def join(self):
        if not self.addr.text().strip() or not self.pw.text().strip():
            self.say("메일 주소와 앱 비밀번호를 둘 다 넣어 주세요."); return
        self.go.setEnabled(False); self.go.setText("붙이는 중…"); self.say(""); self.app.mail_try(self.kind, self.addr.text(), self.pw.text(), self.joined, self.again)

    def joined(self, err):                       # done 으로 지으면 안 됨: 창을 닫을 때 Qt 가 부르는 이름이라, 닫기만 해도 "붙었어요"가 뜨고 안 닫혔음
        try:
            self.go.setEnabled(True); self.go.setText("붙이기")
            if err:
                self.say(WHY["naverpw"] if err == "pw" and self.kind == "naver" else WHY.get(err, WHY["net"])); return
            self.pw.clear(); self.addr.clear(); self.s = 3; self.fill(); self.say("붙었어요! 지난 2주 동안 온 메일을 보고 있어요.", True); self.again = None
            w = QWidget(); r = QHBoxLayout(w); r.setContentsMargins(0, 0, 0, 0)
            for t, fn in (("편지함 열기", lambda: (self.close(), self.app.open_mail())), ("하나 더 붙이기", lambda: (self.say(""), self.step(0)))):
                b = QPushButton(t); b.setAutoDefault(False); b.clicked.connect(lambda _c=False, fn=fn: fn()); r.addWidget(b)
            r.addStretch(1); self.box.addWidget(w)
        except RuntimeError:                       # 붙는 동안 창을 닫음 (붙이기는 그대로 끝남)
            pass

    def closeEvent(self, e):
        self.pw.clear(); super().closeEvent(e)
