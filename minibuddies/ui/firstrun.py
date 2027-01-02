"""처음 5분 (기획안 20탄 ①): 처음 깐 사람의 네 걸음 — 친구 고르기 · 말수 · 같이 지내기 · 손으로 배우기.

고르면 서고 걷는 그림만(STARTER, 한 명에 1MB 안팎) 먼저 받아 화면 아래를 걸어 다니고(Walker), 나머지는 뒤에서 받음(upd_apply).
고른 것은 그때그때 update.json(chars)·settings.json 에 남김 → 중간에 꺼도 이어짐. 인터넷이 없으면 설치 파일에 든 아리사(first/arisa)가 먼저 나오고 10초마다 다시 해 봄
"""

import json
import os
import random
import sys
import threading

from PyQt5.QtCore import QEventLoop, QRect, QRectF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QTransform
from PyQt5.QtWidgets import QApplication, QCheckBox, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QToolButton, QVBoxLayout, QWidget

from minibuddies import updates as up

SIX = (("arisa", "아리사"), ("lize", "리제"), ("frieren", "프리렌"), ("chiikawa", "치이카와"), ("pekora", "페코라"), ("remilia", "레밀리아"))
STARTER = (0, 1, 2, 3, 11, 12, 31) + tuple(range(300, 308))
CHAT = ((0, "조용히", "먼저 말 걸지 않아요", ""), (1, "가끔", "아주 가끔 한마디", "안녕!"), (2, "보통", "심심할 때 한마디씩", "오늘 뭐 해?"), (3, "수다쟁이", "자주 말 걸어요", "있잖아, 있잖아! 오늘 재밌는 일 있었어?"))
QSS = """
QWidget{font-family:'Malgun Gothic','맑은 고딕',sans-serif;font-size:10.5pt;color:#4a3a44;} QWidget#first{background:#fff7fb;}
QPushButton{background:#fbe3ee;color:#a83b65;border:1px solid #f3c6d8;border-radius:11px;padding:8px 16px;} QPushButton:hover{background:#f7cfe0;} QPushButton:disabled{color:#b9a3ae;background:#fdf6f9;}
QPushButton#pri{background:#cf3f76;color:white;border-color:#cf3f76;font-weight:bold;} QPushButton#pri:disabled{background:#e9b7ca;border-color:#e9b7ca;} QPushButton#link{background:transparent;border:none;color:#7d6573;text-decoration:underline;padding:4px;}
QToolButton,QPushButton#pick{background:white;border:2px solid #f3c6d8;border-radius:14px;padding:6px;text-align:left;color:#4a3a44;} QToolButton:hover,QPushButton#pick:hover{border-color:#e86a9b;} QToolButton:checked,QPushButton#pick:checked{border:3px solid #cf3f76;background:#fdeaf2;font-weight:bold;}
QLabel#sub{color:#7d6573;} QLabel#row{background:white;border:1px solid #f3c6d8;border-radius:12px;padding:11px 14px;} QLabel#row[ok="1"]{background:#eaf7ef;border-color:#9fd3b2;}
QProgressBar{background:#fbe3ee;border:none;border-radius:4px;max-height:8px;} QProgressBar::chunk{background:#e86a9b;border-radius:4px;}
"""


def starter_files(files, d):
    return [r for r in (f"chars/{d}/{n}.png" for n in STARTER) if r in files]


class Walker(QWidget):
    """화면 아래를 걸어 다니는 친구 (진짜 펫이 켜지기 전의 가벼운 것)"""

    def __init__(self, c, folder, done=lambda k: None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus); self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating); self.c, self.done = c, done
        self.px = {n: QPixmap(os.path.join(folder, f"{n}.png")) for n in STARTER if os.path.exists(os.path.join(folder, f"{n}.png"))}; self.walk = [n for n in range(300, 308) if n in self.px] or [n for n in range(4) if n in self.px] or [0]
        self.g = QApplication.primaryScreen().availableGeometry(); self.S = 190 if self.g.height() > 980 else 150; self.setFixedSize(300, self.S + 64); self.move(random.randint(self.g.left() + 20, max(self.g.left() + 21, self.g.right() - 320)), self.g.bottom() - self.height()); self.face = random.choice((-1, 1)); self.i = 0; self.text = ""; self.left = 0; self.pose = None; self.hold = 0; self.drag = None; self.taps = 0
        self.t = QTimer(self, timeout=self.step); self.t.start(40); self.setCursor(Qt.PointingHandCursor); self.say("안녕! 만나서 반가워", 90); self.act(12, 50)

    def say(self, s, n=100):
        self.text, self.left = s, n; self.update()

    def act(self, n, hold):
        self.pose, self.hold = (n if n in self.px else None), hold

    def step(self):
        self.i += 1; self.left = max(0, self.left - 1); self.hold = max(0, self.hold - 1)
        if not self.left:
            self.text = ""
        if self.drag is None:
            bottom = self.g.bottom() - self.height()
            if self.y() < bottom:
                self.move(self.x(), min(bottom, self.y() + 22))
            elif not self.hold and not self.text:
                x = self.x() + self.face * 2
                if not self.g.left() - 40 < x < self.g.right() - self.width() + 40:
                    self.face *= -1
                self.move(x, self.y())
        self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform); still = self.hold or self.text or self.drag is not None; n = self.pose if self.hold and self.pose is not None else 0 if still else self.walk[(self.i // (3 if len(self.walk) > 4 else 5)) % len(self.walk)]; q = self.px.get(n) or self.px.get(0)
        if q is not None and not q.isNull():
            q = q.scaled(self.S, self.S, Qt.KeepAspectRatio, Qt.SmoothTransformation); q = q.transformed(QTransform().scale(-1, 1)) if self.face < 0 else q; p.drawPixmap((self.width() - q.width()) // 2, self.height() - q.height(), q)
        if self.text:
            f = p.font(); f.setFamily("Malgun Gothic"); f.setPixelSize(15); p.setFont(f); r = p.fontMetrics().boundingRect(QRect(0, 0, 250, 60), Qt.TextWordWrap | Qt.AlignCenter, self.text); w, h = r.width() + 26, r.height() + 16; b = QRectF((self.width() - w) / 2, 2, w, h); path = QPainterPath(); path.addRoundedRect(b, 12, 12); p.fillPath(path, QColor("white")); p.setPen(QPen(QColor("#4a3a44"), 1.6)); p.drawPath(path); p.drawText(b, Qt.TextWordWrap | Qt.AlignCenter, self.text)

    def mousePressEvent(self, e):
        self.at = e.globalPos(); self.off = e.globalPos() - self.pos(); self.moved = False; self.drag = self.off

    def mouseMoveEvent(self, e):
        if (e.globalPos() - self.at).manhattanLength() > 8:
            self.moved = True
        if self.moved:
            self.move(e.globalPos() - self.off)

    def mouseReleaseEvent(self, e):
        self.drag = None
        if self.moved:
            self.say("우와, 날았다!", 60); self.done("drag")
        elif not getattr(self, "dbl", False):
            self.taps += 1; QTimer.singleShot(260, self.tap)
        self.dbl = False

    def tap(self):
        if self.taps:
            self.taps = 0; self.act(31, 50); self.say("누르면 내 이름표가 떠", 80); self.done("tap")

    def mouseDoubleClickEvent(self, e):
        self.taps = 0; self.dbl = True; self.moved = False; self.at = e.globalPos(); self.off = e.globalPos() - self.pos(); self.act(11, 60); self.say("두 번 누르면 무엇이든 물어볼 수 있어", 100); self.done("dbl")


class FirstRun(QWidget):
    def __init__(self, remote=None, fetch=None):
        super().__init__(None, Qt.Window | Qt.WindowStaysOnTopHint); self.setObjectName("first"); self.setAttribute(Qt.WA_StyledBackground); self.setWindowTitle("꼬마 친구들"); self.setStyleSheet(QSS); self.remote, self.get = remote, fetch or up.upd_get; self.picked, self.walkers, self.ready, self.dir = [], {}, {}, {}; self.q = []; self.st = {"done": 0, "all": 1, "err": None, "run": False, "end": False}; self.choice = {"chat": 2, "quiet_night": True, "game_auto": True, "auto": True}; self.learn = set(); self.result = None; self.stepn = 0
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 20); v.setSpacing(12); self.dots = QLabel(); self.dots.setAlignment(Qt.AlignCenter); v.addWidget(self.dots); self.tl = QLabel(); self.tl.setStyleSheet("font-size:17pt;font-weight:bold;"); v.addWidget(self.tl); self.sb = QLabel(); self.sb.setObjectName("sub"); self.sb.setWordWrap(True); v.addWidget(self.sb); self.box = QVBoxLayout(); self.box.setSpacing(9); v.addLayout(self.box, 1)
        self.pg = QProgressBar(); self.pg.setTextVisible(False); self.pt = QLabel(); self.pt.setObjectName("sub"); v.addWidget(self.pt); v.addWidget(self.pg); h = QHBoxLayout(); self.skip = QPushButton("건너뛰기"); self.skip.setObjectName("link"); self.skip.clicked.connect(lambda: self.finish()); h.addWidget(self.skip); h.addStretch(1); self.bk = QPushButton("뒤로"); self.bk.clicked.connect(lambda: self.go(self.stepn - 1)); h.addWidget(self.bk); self.nx = QPushButton("다음"); self.nx.setObjectName("pri"); self.nx.clicked.connect(self.next); h.addWidget(self.nx); v.addLayout(h)
        g = QApplication.primaryScreen().availableGeometry(); self.resize(min(640, g.width() - 40), min(520, g.height() - 60)); self.move(g.center().x() - self.width() // 2, g.top() + max(34, min(int((g.height() - self.height()) * .3), g.height() - self.height() - 290)))
        self.t = QTimer(self, timeout=self.tick); self.t.start(120); self.loop = None
        if remote:
            self.start()
        else:
            self.offline()

    # ── 걸음 ──
    def start(self):
        from minibuddies.ui.picker import upd_char_dirs
        self.files = self.remote["files"]; self.dir = upd_char_dirs(self.files); self.six = [(c, n) for c, n in SIX if c in self.dir]; more = [(c, c) for c in self.dir if c not in dict(SIX)]; self.six = (self.six + more)[:6]; self.names = dict(self.six)
        for c, _n in self.six:
            self.early(c, [f"chars/{self.dir[c]}/0.png"])                     # 고르기 그림 먼저
        self.go(0)

    def clear(self):
        while self.box.count():
            x = self.box.takeAt(0); w = x.widget()
            if w is not None:
                w.hide(); w.setParent(None); w.deleteLater()
            elif x.layout() is not None:
                while x.layout().count():
                    y = x.layout().takeAt(0).widget()
                    if y is not None:
                        y.hide(); y.setParent(None); y.deleteLater()

    def go(self, n):
        self.stepn = n; self.clear(); self.dots.setText("  ".join("<span style='color:%s;font-size:15pt'>●</span>" % ("#cf3f76" if i == n else "#f3c6d8") for i in range(4))); self.skip.setVisible(n > 0); self.bk.setVisible(n > 1); self.nx.setText("시작하기" if n == 3 else "다음"); t, s = (("누구랑 같이 살까요?", "여러 명 골라도 돼요. 나중에 언제든 바꿀 수 있어요."), ("얼마나 말을 걸까요?", "골라 보세요. 친구가 그만큼 말해요."), ("같이 지내는 방법", "이대로 두어도 괜찮아요. 모두 환경설정에서 바꿀 수 있어요."), ("손으로 배워요", "화면 아래 친구에게 직접 해 보세요. 안 하고 시작해도 돼요."))[n]; self.tl.setText(t); self.sb.setText(s); (self.page_pick, self.page_chat, self.page_live, self.page_hand)[n](); self.sync()

    def page_pick(self):
        g = QGridLayout(); g.setSpacing(10); self.tb = {}
        for i, (c, n) in enumerate(self.six):
            b = QToolButton(); b.setCheckable(True); b.setChecked(c in self.picked); b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon); b.setText(n); b.setFixedSize(182, 138); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c=False, c=c: self.toggle(c)); g.addWidget(b, i // 3, i % 3); self.tb[c] = b
        self.box.addLayout(g); m = QPushButton(f"{len(self.dir)}명 모두 보기"); m.setObjectName("link"); m.clicked.connect(self.more); self.box.addWidget(m, 0, Qt.AlignCenter); self.box.addStretch(1); self.icons()

    def icons(self):
        from PyQt5.QtCore import QSize
        from PyQt5.QtGui import QIcon
        for c, b in getattr(self, "tb", {}).items():
            p = up.upd_path(f"chars/{self.dir[c]}/0.png") if os.path.exists(up.upd_path(f"chars/{self.dir[c]}/0.png")) else self.tmp(f"chars/{self.dir[c]}/0.png")
            if os.path.exists(p) and b.icon().isNull():
                b.setIcon(QIcon(QPixmap(p))); b.setIconSize(QSize(96, 96))

    def page_chat(self):
        for k, n, s, line in CHAT:
            b = QPushButton(f"{n}\n{s}"); b.setObjectName("pick"); b.setCheckable(True); b.setChecked(self.choice["chat"] == k); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _c=False, k=k, line=line: self.pick_chat(k, line)); self.box.addWidget(b)
        self.box.addStretch(1)

    def pick_chat(self, k, line):
        self.choice["chat"] = k
        for i in range(self.box.count()):
            w = self.box.itemAt(i).widget()
            if w is not None:
                w.setChecked(i == k)
        for n, w in enumerate(self.walkers.values()):
            QTimer.singleShot(n * 500, lambda w=w: w.say(line, 110) if line else w.say("", 0))
        self.save()

    def page_live(self):
        import minibuddies.app  # noqa: F401 — 설정 창 모양을 빌려 쓰는데, 앱을 먼저 읽어야 서로 물고 안 걸림
        from minibuddies.controllers.night import check_qss
        for k, t, s in (("auto", "컴퓨터를 켜면 같이 나오기", "끄면 바탕화면 아이콘을 눌러서 불러요"), ("quiet_night", "밤 11시부터 아침 7시까지는 조용히", ""), ("game_auto", "게임이나 영상을 크게 보면 비켜 주기", "끝나면 알아서 돌아와요")):
            b = QCheckBox(t + (f"\n{s}" if s else "")); b.setChecked(self.choice[k]); b.setStyleSheet("QCheckBox{background:white;border:1px solid #f3c6d8;border-radius:12px;padding:12px 14px;spacing:10px;}" + check_qss()); b.setCursor(Qt.PointingHandCursor); b.toggled.connect(lambda on, k=k: (self.choice.__setitem__(k, on), self.save())); self.box.addWidget(b)
        self.box.addStretch(1)

    def page_hand(self):
        self.rows = {}
        for k, t in (("tap", "한 번 누르기 — 이름표가 떠요"), ("dbl", "따닥 두 번 누르기 — 무엇이든 물어봐요"), ("drag", "꾹 눌러 끌기 — 옮겨요")):
            la = QLabel(); la.setObjectName("row"); self.box.addWidget(la); self.rows[k] = (la, t)
        self.box.addStretch(1); self.marks()

    def marks(self):
        for k, (la, t) in getattr(self, "rows", {}).items():
            ok = k in self.learn; la.setText(("✅  " if ok else "⬜  ") + t + ("   했어요!" if ok else "")); la.setProperty("ok", "1" if ok else ""); la.style().unpolish(la); la.style().polish(la)

    def did(self, k):
        self.learn.add(k)
        if self.stepn == 3:
            self.marks()
            if len(self.learn) == 3:
                self.sb.setText("다 배웠어요! [시작하기]를 누르면 진짜로 놀러 나와요.")

    def next(self):
        if self.stepn == 0:
            self.save(); self.fetch_all()
        self.finish() if self.stepn == 3 else self.go(self.stepn + 1)

    def more(self):
        from minibuddies.ui.picker import CharPicker
        d = CharPicker(self.files, set(self.picked), first=True)
        if d.exec_():
            self.picked = [c for c in self.picked if c in d.chosen()] + sorted(d.chosen() - set(self.picked)); self.names.update({c: n for c, n in d.names.items()})
            for c in list(self.walkers):
                if c not in self.picked:
                    self.walkers.pop(c).close()
            for c in self.picked[:4]:
                self.come(c)
            self.go(0)

    # ── 고르기 · 먼저 받기 ──
    def toggle(self, c):
        if c in self.picked:
            self.picked.remove(c); w = self.walkers.pop(c, None)
            if w:
                w.close(); w.deleteLater()
        else:
            self.picked.append(c); self.come(c)
        self.sync(); self.save()

    def come(self, c):
        if c not in self.walkers and len(self.walkers) < 4:
            self.early(c, starter_files(self.files, self.dir[c]), show=True)

    def tmp(self, rel):
        return os.path.join(up.upd_path("_update_tmp"), rel)               # 나머지를 받을 때 그대로 이어 씀

    def early(self, c, rels, show=False):
        """그림 몇 장만 뒤에서 받음 → 다 되면 걸어 나옴"""
        cfg = up.upd_load("update.json"); repo, br = self.remote.get("repo") or cfg.get("repo"), self.remote.get("branch", "main")

        def work():
            from concurrent.futures import ThreadPoolExecutor

            def one(rel):
                out = self.tmp(rel)
                if os.path.exists(up.upd_path(rel)) or up.upd_sha(out) == self.files[rel]:
                    return
                data = self.get(repo, rel, cfg.get("token"), br); os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out + ".part", "wb") as f:
                    f.write(data)
                os.replace(out + ".part", out)
            try:
                with ThreadPoolExecutor(6) as ex:
                    list(ex.map(one, rels))
                self.q.append(("show" if show else "icon", c))
            except Exception as e:
                self.q.append(("fail", f"{type(e).__name__}"))
        threading.Thread(target=work, daemon=True).start()

    def fetch_all(self):
        """고른 친구의 나머지 그림"""
        if self.st["run"]:
            return
        self.st.update(run=True, err=None, end=False)

        def work():
            try:
                up.upd_apply(self.remote, progress=lambda d, a, unit=None: self.st.update(done=d, all=max(1, a)))
                self.st["end"] = True
            except Exception as e:
                self.st["err"] = str(e)
            self.st["run"] = False
        threading.Thread(target=work, daemon=True).start()

    def retry(self):
        self._again = False
        if self.result in (None, "wait"):                        # 창을 닫았으면 더 안 받음
            self.fetch_all()

    def tick(self):
        while self.q:
            k, c = self.q.pop(0)
            if k == "fail":
                self.pt.setText("그림을 받다가 멈췄어요. 인터넷 연결을 봐 주세요."); continue
            self.icons()
            if k == "show" and c in self.picked and c not in self.walkers:
                d = f"chars/{self.dir[c]}"; self.walkers[c] = w = Walker(c, self.tmp(d) if os.path.exists(self.tmp(d + "/0.png")) else up.upd_path(d), self.did); w.show(); self.raise_()
        s = self.st; self.pg.setVisible(s["run"] or bool(s["err"])); self.pt.setVisible(bool(self.pt.text()))
        if s["run"]:
            self.pg.setRange(0, s["all"]); self.pg.setValue(s["done"]); self.pt.setText(f"나머지 그림을 뒤에서 받고 있어요 · {s['done'] * 100 // s['all']}%")
        elif s["err"]:
            self.pt.setText(f"받다가 멈췄어요: {s['err']}\n잠시 뒤에 받던 데서 이어서 해 볼게요.")
            if not getattr(self, "_again", False):
                self._again = True; QTimer.singleShot(15000, self.retry)
        elif s["end"]:
            self.pt.setText("")
            if self.result == "wait":
                self.end()

    def sync(self):
        self.nx.setEnabled(self.stepn > 0 or bool(self.picked)); n = len(self.picked)
        if self.stepn == 0 and n:
            self.nx.setText(f"{n}명이랑 시작" if n > 1 else "다음")

    # ── 저장 · 끝 ──
    def save(self):
        uc = up.upd_load("update.json"); uc["chars"] = sorted(self.picked); uc["chars_known"] = up.upd_all_chars(self.files); up.upd_save_cfg(uc); p = up.upd_path("settings.json")
        try:
            with open(p, encoding="utf-8") as f:
                c = json.load(f)
        except Exception:
            c = {}
        import time
        c.update(team=list(self.picked), active=self.picked[:3], chat=self.choice["chat"], quiet_night=self.choice["quiet_night"], game_auto=self.choice["game_auto"], first={"day": time.strftime("%Y-%m-%d"), "auto": self.choice["auto"]}, tour_done=True, seen_version=self.remote.get("version", ""))
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=1)
        os.replace(p + ".tmp", p)

    def finish(self):
        """시작하기·건너뛰기: 다 받았으면 바로, 아니면 받는 동안 친구는 계속 걸어 다님"""
        self.save(); self.fetch_all() if not self.st["end"] else None; self.result = "wait"
        if self.st["end"]:
            self.end(); return
        self.clear(); self.dots.hide(); self.tl.setText("거의 다 왔어요"); self.sb.setText("다 받으면 이 창은 알아서 닫히고 친구들이 놀기 시작해요. 화면 아래 친구를 만지면서 기다려도 돼요."); self.box.addStretch(1); self.skip.hide(); self.bk.hide(); self.nx.hide()

    def end(self):
        self.result = "ok"; self.t.stop()
        for w in self.walkers.values():
            w.t.stop(); w.close()
        self.hide()
        if self.loop:
            self.loop.quit()

    def closeEvent(self, e):
        if self.result != "ok":
            self.result = "quit"; self.t.stop()
            for w in self.walkers.values():
                w.t.stop(); w.close()
            if self.loop:
                self.loop.quit()
        super().closeEvent(e)

    # ── 인터넷이 없을 때 ──
    def offline(self):
        self.clear(); self.dots.hide(); self.tl.setText("아리사가 먼저 왔어요"); self.sb.setText("지금은 인터넷에 이어지지 않아서 다른 친구를 못 불러요. 이어지면 바로 고를 수 있어요. 10초마다 알아서 다시 해 볼게요."); self.skip.hide(); self.bk.hide(); self.nx.hide(); d = os.path.join(up.BASE, "first", "arisa")
        if os.path.exists(os.path.join(d, "0.png")) and "arisa" not in self.walkers:
            self.walkers["arisa"] = Walker("arisa", d); self.walkers["arisa"].show()
        b = QPushButton("지금 다시 해 보기"); b.clicked.connect(self.again); self.box.addWidget(b, 0, Qt.AlignLeft); self.box.addStretch(1); self.at = QTimer(self, timeout=self.again); self.at.start(10000)

    def again(self):
        if getattr(self, "_try", False):
            return
        self._try = True

        def work():
            try:
                r = up.upd_fetch_manifest()
            except Exception:
                r = None
            self._got = r; self._try = False
        threading.Thread(target=work, daemon=True).start(); QTimer.singleShot(4000, self.online)

    def online(self):
        r = getattr(self, "_got", None)
        if r and r.get("files") and not self.remote:
            self.at.stop(); self.remote = r; self.dots.show(); self.nx.show()
            for w in self.walkers.values():
                w.close()
            self.walkers = {}; self.start()

    def run(self):
        self.show(); self.raise_(); self.activateWindow(); self.loop = QEventLoop(); self.loop.exec_(); return self.result == "ok"


def first_run():
    """깔린 친구가 하나도 없을 때만. 끝까지 안 하고 닫으면 프로그램을 끔"""
    if not os.path.exists(up.upd_path("update.json")) or up.upd_installed():
        return
    qa = QApplication.instance() or QApplication(sys.argv); qa.setQuitOnLastWindowClosed(False)
    try:
        remote = up.upd_fetch_manifest()
    except Exception:
        remote = None
    w = FirstRun(remote if remote and remote.get("files") else None)
    if not w.run():
        sys.exit(0)
