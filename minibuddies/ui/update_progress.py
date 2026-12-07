"""업데이트 진행 창 — 받는 중인지 멈춘 건지 보이게 (몇 개째 · 남은 시간 · 단계)"""

import time

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

QSS = """
QWidget#card{background:#fff4f8;border:1px solid #f3c6d8;border-radius:14px;}
QLabel{font-family:'Malgun Gothic','맑은 고딕',sans-serif;color:#4a3a44;font-size:10pt;}
QLabel#title{color:#c8467e;font-weight:bold;font-size:11pt;}
QLabel#sub{color:#9a7a8a;font-size:9pt;}
QProgressBar{background:#f3d9e5;border:none;border-radius:6px;height:12px;text-align:center;color:transparent;}
QProgressBar::chunk{background:#e86a9b;border-radius:6px;}
QPushButton{background:#fbe3ee;color:#b0476f;border:1px solid #f3c6d8;border-radius:8px;padding:3px 10px;font-size:9pt;}
"""


class UpdateProgress(QWidget):
    """화면 오른쪽 아래 작은 창. set_stage / set_progress 는 UI 스레드에서 부름"""

    def __init__(self, version=""):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setStyleSheet(QSS)
        card = QWidget(self); card.setObjectName("card")
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.addWidget(card)
        lay = QVBoxLayout(card); lay.setContentsMargins(16, 12, 16, 12); lay.setSpacing(6)
        top = QHBoxLayout()
        self.title = QLabel("업데이트 확인 중…"); self.title.setObjectName("title")
        top.addWidget(self.title, 1)
        self.hide_btn = QPushButton("숨기기"); self.hide_btn.clicked.connect(self.hide)
        top.addWidget(self.hide_btn)
        lay.addLayout(top)
        self.bar = QProgressBar(); self.bar.setRange(0, 0)          # 처음엔 왔다 갔다 (얼마나 걸릴지 모름)
        lay.addWidget(self.bar)
        self.line = QLabel(""); lay.addWidget(self.line)
        self.sub = QLabel(""); self.sub.setObjectName("sub"); lay.addWidget(self.sub)
        self.version = version
        self.t0 = None
        self.last = time.time()
        self.setMinimumWidth(340)
        self.place()

    def place(self):
        self.adjustSize()
        g = QApplication.primaryScreen().availableGeometry()
        self.move(g.right() - self.width() - 24, g.bottom() - self.height() - 24)

    def set_stage(self, stage, sub=""):
        """check · download · replace · restart · done · fail"""
        v = f" v{self.version}" if self.version else ""
        texts = {"check": "업데이트 확인 중…", "download": f"새 버전{v} 받는 중", "replace": "파일 바꾸는 중…",
                 "restart": "다 됐어요! 잠깐 다시 켜질게요", "done": "최신 버전이에요", "fail": "업데이트 못 했어요"}
        self.title.setText(texts.get(stage, stage))
        if stage in ("replace", "check"):
            self.bar.setRange(0, 0)
        elif stage in ("restart", "done"):
            self.bar.setRange(0, 1); self.bar.setValue(1)
        elif stage == "fail":
            self.bar.setRange(0, 1); self.bar.setValue(0)
        self.sub.setText(sub)
        self.place()
        self.show()

    def set_version(self, version):
        self.version = version

    def set_progress(self, done, total, unit=None):
        now = time.time()
        if unit:                                       # 묶음 받기: MB 로 표시
            self.bar.setRange(0, max(1, total)); self.bar.setValue(done)
            self.line.setText(f"한 번에 받는 중 {done} / {total} {unit}")
            if not self.isVisible() and not getattr(self, "_hidden_by_user", False):
                self.show()
            return
        if self.t0 is None:
            self.t0 = now - 0.001
        self.last = now
        self.bar.setRange(0, max(1, total)); self.bar.setValue(done)
        pct = int(done * 100 / max(1, total))
        left = ""
        if done >= 3 and done < total:
            sec = (now - self.t0) / done * (total - done)
            left = f" · 남은 시간 약 {int(sec // 60)}분 {int(sec % 60)}초" if sec >= 60 else f" · 남은 시간 약 {max(1, int(sec))}초"
        self.line.setText(f"파일 {done} / {total}  ({pct}%){left}")
        if not self.isVisible() and not getattr(self, "_hidden_by_user", False):
            self.show()

    def hideEvent(self, e):
        self._hidden_by_user = True
        super().hideEvent(e)
