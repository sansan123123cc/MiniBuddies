"""펫에게 말하기 (기획안 20탄 ③): 표정 하나 + 한 줄 + (고르면) 펫 그림 → 창작마당 서버 /feedback (devkit/market_worker.js)

서버에 그 칸이 있을 때만 메뉴·설정에 나옴(하루 한 번 /feedback/ok 로 봄 → cfg.fb_ok). 보내는 것은 창에 그대로 적음
누구인지는 이 PC 에서 만든 임의의 글자(cfg.fb_key). 보낸 번호는 cfg.fb_sent → whatsnew.json 의 그 판에 "fb": [번호] 가 있으면 '네가 말한 거야'
"""

import base64
import json
import platform
import secrets
import threading
import time

from PyQt5.QtCore import QBuffer, QIODevice, Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QButtonGroup, QCheckBox, QDialog, QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout

from minibuddies.controllers.gameside import tone
from minibuddies.ui import theme as th

FACES = (("good", "😊", "좋아"), ("soso", "😐", "그냥 그래"), ("bad", "😣", "불편해"))
MAX = 300


def png64(pm):
    b = QBuffer(); b.open(QIODevice.WriteOnly); pm.save(b, "PNG"); return base64.b64encode(bytes(b.data())).decode()


class FeedbackDialog(QDialog):
    def __init__(self, app, pic):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint); from minibuddies.ui.dialogs.settings.cards import small
        from minibuddies.ui.dialogs.settings.dialog import settings_qss
        self.app, self.pic, self.face = app, pic, None; self.setWindowTitle("펫에게 말하기"); self.setAttribute(Qt.WA_DeleteOnClose); self.setStyleSheet(settings_qss()); self.setFixedWidth(th.px(460)); v = QVBoxLayout(self); v.setContentsMargins(20, 16, 20, 16); v.setSpacing(10); v.addWidget(QLabel("<b style='font-size:13pt'>써 보니까 어때요?</b>")); h = QHBoxLayout(); g = QButtonGroup(self); self.fb = {}
        for k, ic, n in FACES:
            b = QPushButton(f"{ic}\n{n}"); b.setCheckable(True); b.setAutoDefault(False); b.setStyleSheet("QPushButton{background:white;font-size:12pt;padding:10px;border-radius:13px;} QPushButton:checked{background:#fdeaf2;border:2px solid #cf3f76;font-weight:bold;}"); b.clicked.connect(lambda _c=False, k=k: self.pick(k)); g.addButton(b); h.addWidget(b); self.fb[k] = b
        v.addLayout(h); self.ed = QPlainTextEdit(); self.ed.setFixedHeight(th.px(78)); self.ed.setPlaceholderText("한 줄만 적어도 돼요. 안 적어도 돼요."); self.ed.textChanged.connect(self.sync); v.addWidget(self.ed); h = QHBoxLayout(); self.ck = QCheckBox("펫 그림 붙이기"); self.ck.setChecked(False); self.ck.setVisible(not pic.isNull()); h.addWidget(self.ck); self.im = QLabel(); self.im.setPixmap(pic.scaledToHeight(th.px(64), Qt.SmoothTransformation) if not pic.isNull() else pic); self.im.hide(); self.ck.toggled.connect(self.im.setVisible); h.addWidget(self.im); h.addStretch(1); self.n = QLabel(); self.n.setStyleSheet("color:#7d6573;"); h.addWidget(self.n); v.addLayout(h)
        v.addWidget(small("보내는 것: 고른 표정, 적은 글, 펫 버전, 윈도우 버전" + (" (고르면 펫 그림)" if not pic.isNull() else "") + ". 이름이나 화면은 안 보내요. 90일 뒤에 지워요.")); self.er = QLabel(); self.er.setStyleSheet("color:#c0392b;"); self.er.setWordWrap(True); self.er.hide(); v.addWidget(self.er); h = QHBoxLayout(); h.addStretch(1); c = QPushButton("취소"); c.setAutoDefault(False); c.clicked.connect(self.close); h.addWidget(c); self.ok = QPushButton("보내기"); self.ok.setStyleSheet("background:#cf3f76;color:white;font-weight:bold;border-color:#cf3f76;padding:7px 18px;"); self.ok.clicked.connect(self.send); h.addWidget(self.ok); v.addLayout(h); self.sync()

    def pick(self, k):
        self.face = k; self.sync()

    def sync(self):
        t = self.ed.toPlainText(); self.n.setText(f"{len(t)} / {MAX}" if t else ""); self.ok.setEnabled(bool(self.face or t.strip()) and len(t) <= MAX)

    def send(self):
        self.ok.setEnabled(False); self.ok.setText("보내는 중…"); self.er.hide(); self.app.feedback_send(self.face, self.ed.toPlainText().strip(), self.pic if self.ck.isChecked() else None, self.done_)

    def done_(self, err):
        try:
            if err:
                self.er.setText(err); self.er.show(); self.ok.setText("다시 보내기"); self.sync()
            else:
                self.close()
        except RuntimeError:                                # 그사이 닫음
            pass


class FeedbackController:
    def feedback_check(self):
        """하루 한 번: 서버에 의견 칸이 있나"""
        if time.time() - float(self.cfg.get("fb_at") or 0) < 86400:
            return
        self.cfg["fb_at"] = time.time()

        def work():
            from minibuddies.ui.dialogs.settings.market import market_request
            try:
                ok = bool(json.loads(market_request("/feedback/ok", timeout=10, limit=4096).decode("utf-8")).get("feedback"))
            except Exception:
                ok = False
            self.uiq.put(lambda: self.cfg.__setitem__("fb_ok", ok))
        threading.Thread(target=work, daemon=True).start()

    def open_feedback(self):
        b = self.brief_pet(); self.fb_win = FeedbackDialog(self, b.grab() if b is not None else QPixmap()); self.fb_win.show(); self.fb_win.raise_(); self.fb_win.activateWindow()

    def feedback_send(self, face, text, pic, done):
        from minibuddies.updates import upd_load
        key = self.cfg.get("fb_key")
        if not key:
            key = self.cfg["fb_key"] = secrets.token_hex(16); self.save_cfg()
        body = {"face": face, "text": text[:MAX], "ver": upd_load("manifest.json").get("version") or "dev", "os": f"{platform.system()} {platform.release()}"}
        if pic is not None and not pic.isNull():
            body["pic"] = png64(pic.scaled(360, 360, Qt.KeepAspectRatio, Qt.SmoothTransformation) if max(pic.width(), pic.height()) > 360 else pic)

        def work():
            from minibuddies.ui.dialogs.settings.market import MarketError, market_request
            try:
                r = json.loads(market_request("/feedback", data=json.dumps(body).encode("utf-8"), headers={"content-type": "application/json", "x-owner-key": key}, limit=4096).decode("utf-8")); self.uiq.put(lambda: self.feedback_sent(r.get("id"), done))
            except MarketError as e:
                m = str(e).replace("창작마당에 연결", "서버에 연결"); self.uiq.put(lambda: done(m))
            except Exception as e:
                m = f"못 보냈어요. ({type(e).__name__})"; self.uiq.put(lambda: done(m))
        threading.Thread(target=work, daemon=True).start()

    def feedback_sent(self, i, done):
        if i:
            self.cfg["fb_sent"] = (self.cfg.get("fb_sent") or [])[-49:] + [i]; self.save_cfg()
        done(""); b = self.brief_pet()
        if b is not None:
            b.set("happy", 90); self.force_say(b, tone(b.char, "말해 줘서 고마워! 꼭 전할게.", "말해 줘서 고마워요! 꼭 전할게요."), 7, raw=True)

    def feedback_thanks(self, notes):
        """이번에 고친 것 중 내가 말한 것이 있으면 한마디"""
        mine = set(self.cfg.get("fb_sent") or [])
        if any(mine & set(n.get("fb") or []) for n in notes):
            b = self.brief_pet()
            if b is not None:
                self.force_say(b, tone(b.char, "이번에 고친 것 중에 네가 말한 것도 있어!", "이번에 고친 것 중에 말해 준 것도 있어요!"), 12, raw=True)
