"""펫 일기 (기획안 2탄 ④): 매일 23:00, 호감도 제일 높은 친구가 오늘 기록으로 일기 한 장.

- 그때 꺼져 있었으면 다음에 켤 때 어제 일기(그날 기록이 있을 때만)
- 기본은 정해진 문장(호감도 단계마다 말투), 설정 diary_claude 면 Claude 가 캐릭터 말투로(실패하면 정해진 문장)
- 저장 %APPDATA%\\DesktopPet\\diary\\YYYY-MM-DD.json (최근 60일), 진단 묶음에 안 넣음
- 쓰고 나면 알림함 '일기' + 말풍선 "오늘 일기 썼어!"
"""

import datetime
import json
import os
import threading

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QTextBrowser,
    QVBoxLayout,
)
from minibuddies.ui import theme as th

from minibuddies.runtime import MCP_HOME

KEEP = 60
HOUR = 23


def diary_dir():
    return os.path.join(MCP_HOME, "diary")


def fmt_min(m):
    m = int(m or 0)
    return f"{m // 60}시간 {m % 60}분" if m >= 60 else f"{m}분"


def template_text(lv, st, name):
    """정해진 문장: 단계(0~4)마다 말투, 기록에 있는 것만 씀"""
    mins, fn, fm = st.get("min", 0), st.get("focus_n", 0), st.get("focus_min", 0)
    pats, asks, gm = st.get("pats", 0), st.get("asks", 0), st.get("game_min", 0)
    first = (["오늘은 처음 보는 사람이랑 하루를 보냈다.", "오늘도 같이 하루를 보냈다.", "오늘은 같이 있는 시간이 꽤 길었다.",
              "오늘도 단짝이랑 하루 종일 붙어 있었다!", "오늘도 제일 좋아하는 사람이랑 하루 종일 같이 있었다!"][lv]
             + (f" ({fmt_min(mins)})" if mins else ""))
    lines = [first]
    if fn:
        lines.append([f"집중 모드 {fn}번. 집중할 때는 조용히 있어 줬다. 방해 안 했지?",
                      f"집중 모드 {fn}번, {fm}분! 옆에서 조용히 기다렸다.",
                      f"집중 모드 {fn}번 끝! 조용히 책 읽으면서 기다렸다.",
                      f"집중 모드 {fn}번이나 해냈다. 옆에서 응원한 보람이 있어~",
                      f"집중 모드 {fn}번, {fm}분이나 끝까지 해냈다. 진짜 대단해!"][lv])
    if pats:
        lines.append(["쓰다듬어 줬다. 조금 놀랐다.", f"쓰다듬어 준 게 {pats}번. 기분 좋았다~", f"쓰다듬어 줘서({pats}번) 행복했다.",
                      f"오늘 쓰다듬기 {pats}번! 더 해 줘도 돼~", f"쓰다듬기 {pats}번… 매일 이랬으면 좋겠다♥"][lv])
    if asks:
        lines.append(f"물어본 게 {asks}개. " + ["잘 대답했을까?", "도움이 됐으면 좋겠다.", "같이 고민해서 재밌었다.", "뭐든 물어봐!", "언제든 물어봐, 다 알려 줄게!"][lv])
    if gm >= 10:
        lines.append(f"게임하는 동안({fmt_min(gm)}) 숨어서 기다렸다. " + ["…", "재밌었어?", "이겼어?", "다음엔 나도 끼워 줘!", "이겼지? 그치?"][lv])
    lines.append(["조금씩 친해지면 좋겠다.", "내일도 잘 부탁해~", "내일도 같이 놀자!", "내일도 같이 있자. 약속!", "내일도, 모레도 같이 있자♥"][lv])
    return "\n".join(lines)


class DiaryController:
    def diary_start(self):
        QTimer.singleShot(70000, self.diary_catch_up)

    def diary_path(self, day):
        return os.path.join(diary_dir(), f"{day}.json")

    def diary_tick(self):
        """1분마다(friends_minute): 23시 넘었고 오늘 일기가 없으면 씀"""
        if not self.cfg.get("diary_on", True) or getattr(self, "game_on", False):
            return
        now = datetime.datetime.now()
        if now.hour >= HOUR and not os.path.exists(self.diary_path(now.date().isoformat())):
            self.diary_write(now.date())

    def diary_catch_up(self):
        """켤 때: 어제 일기를 못 썼고 어제 기록이 있으면 씀"""
        if not self.cfg.get("diary_on", True):
            return
        y = datetime.date.today() - datetime.timedelta(days=1)
        st = (self.cfg.get("day_stats") or {}).get(y.isoformat())
        if st and st.get("min", 0) >= 10 and not os.path.exists(self.diary_path(y.isoformat())):
            self.diary_write(y)

    def diary_writer(self):
        lst = self.friends_list() if getattr(self, "friends_list", None) else list(self.chars)
        lst = [c for c in lst if c in self.chars] or [b.char for b in self.buddies]
        return max(lst, key=lambda c: self.aff(c)) if lst else None

    def diary_write(self, day, done=None):
        key = day.isoformat()
        st = (self.cfg.get("day_stats") or {}).get(key) or {}
        c = self.diary_writer()
        if not c:
            return
        lv = self.aff_level(self.aff(c)); name = self.nick(c) if getattr(self, "nick", None) else self.chars[c]["label"]
        base = template_text(lv, st, name)
        self._diary_busy = True

        def save(text, by):
            try:
                os.makedirs(diary_dir(), exist_ok=True)
                with open(self.diary_path(key), "w", encoding="utf-8") as f:
                    json.dump({"date": key, "char": c, "name": name, "text": text, "by": by, "stats": st}, f, ensure_ascii=False)
                fs = sorted(x for x in os.listdir(diary_dir()) if x.endswith(".json"))
                for old in fs[:-KEEP]:
                    os.remove(os.path.join(diary_dir(), old))
            except Exception as e:
                self.ask_log(f"diary save error: {e}")
                return
            self._diary_busy = False
            self.ask_log(f"diary: {key} by {c} ({by})")
            bs = [b for b in self.buddies if b.char == c] or self.buddies
            msg = f"{'오늘' if key == datetime.date.today().isoformat() else '어제'} 일기 썼어! (우클릭 › 도구 › 펫 일기)"
            if bs:
                self.force_say(bs[0], msg, 10, raw=True)
            if getattr(self, "inbox_add", None):
                self.inbox_add("diary", bs[0] if bs else c, f"[일기] {name}: " + text.split("\n")[0])
            if done:
                done()

        if not self.cfg.get("diary_claude", False) or not self.claude_cli():
            save(base, "template"); return

        prompt = (self.char_prompt(c, "") .split("그리고 대답을 마치기 전에")[0]
                  + f"\n\n너는 {name}(이)야. 오늘 사용자와 보낸 하루를 네 말투로 일기 3~5줄로 써 줘. 아래 기록에 있는 것만 쓰고 지어내지 마. "
                  f"호감도 단계는 '{['처음 만난 사이', '친구', '친한 친구', '단짝', '최애'][lv]}'야. 일기 글만 답해.\n기록: "
                  + json.dumps({"같이 있던 시간(분)": st.get("min", 0), "집중 모드 횟수": st.get("focus_n", 0), "집중 분": st.get("focus_min", 0),
                                "쓰다듬기": st.get("pats", 0), "물어보기": st.get("asks", 0), "게임 모드(분)": st.get("game_min", 0)}, ensure_ascii=False)
                  + f"\n참고(정해진 문장): {base}")

        self.claude_say(prompt, lambda t: save(t or base, "claude" if t else "template"))

    def claude_say(self, prompt, done):
        """Claude 에게 짧은 글 부탁 (뒤에서). done(글 또는 "")"""
        exe = self.claude_cli()

        def run():
            import subprocess
            text = ""
            try:
                r = subprocess.run([exe, "-p", prompt, "--output-format", "json"], capture_output=True, timeout=120,
                                   cwd=MCP_HOME, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                j = json.loads(r.stdout.decode("utf-8", "replace") or "{}")
                out = (j.get("result") or "").strip()
                if out and not j.get("is_error"):
                    text = out[:800]
            except Exception as e:
                self.ask_log(f"diary claude error: {e}")
            self.uiq.put(lambda: done(text))
        threading.Thread(target=run, daemon=True).start()

    def diary_list(self):
        try:
            fs = sorted((x for x in os.listdir(diary_dir()) if x.endswith(".json")), reverse=True)
        except OSError:
            return []
        out = []
        for f in fs:
            try:
                with open(os.path.join(diary_dir(), f), encoding="utf-8") as fh:
                    out.append(json.load(fh))
            except Exception:
                pass
        return out

    def open_diary(self):
        w = getattr(self, "diary_win", None)
        try:
            if w is not None and w.isVisible():
                w.raise_(); w.activateWindow(); return
        except RuntimeError:
            pass
        self.diary_win = DiaryWindow(self)
        self.diary_win.show(); self.diary_win.raise_(); self.diary_win.activateWindow()
        self.ask_log("diary: open")


class DiaryWindow(QDialog):
    def __init__(self, app):
        super().__init__(None, Qt.Window)
        from minibuddies.ui.dialogs.settings.dialog import settings_qss
        self.app = app
        self.setWindowTitle("펫 일기"); self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(settings_qss() + """
            QListWidget{background:#fffafc;border:1px solid #f3c6d8;border-radius:12px;}
            QListWidget::item{padding:6px;border-radius:9px;color:#9a4d6e;}
            QListWidget::item:selected{background:#cf3f76;color:white;font-weight:bold;}
            QTextBrowser{background:white;border:1px solid #f3c6d8;border-radius:12px;padding:10px 14px;}""")
        self.resize(*th.size(900, 600))
        v = QVBoxLayout(self)
        body = QHBoxLayout(); v.addLayout(body, 1)
        self.days = QListWidget(); self.days.setFixedWidth(th.px(200)); self.days.currentRowChanged.connect(self.show_day)
        body.addWidget(self.days)
        right = QVBoxLayout(); body.addLayout(right, 1)
        self.page = QTextBrowser(); right.addWidget(self.page, 1)
        acts = QHBoxLayout()
        self.read = QPushButton("말풍선으로 읽어 줘"); self.read.clicked.connect(self.read_aloud); acts.addWidget(self.read)
        cp = QPushButton("복사"); cp.clicked.connect(self.copy); acts.addWidget(cp)
        acts.addStretch(1)
        self.now = QPushButton("오늘 일기 지금 쓰기"); self.now.clicked.connect(self.write_now); acts.addWidget(self.now)
        right.addLayout(acts)
        opt = QHBoxLayout()
        on = QCheckBox(f"매일 {HOUR}:00에 쓰기 (그때 꺼져 있으면 다음에 켤 때)"); on.setChecked(bool(app.cfg.get("diary_on", True)))
        on.toggled.connect(lambda x: (app.cfg.__setitem__("diary_on", x), app.save_cfg())); opt.addWidget(on)
        opt.addWidget(QLabel("· 쓰는 친구: 호감도 제일 높은 친구"))
        cl = QCheckBox("Claude로 더 자연스럽게 쓰기 (끄면 정해진 문장)"); cl.setChecked(bool(app.cfg.get("diary_claude", False)))
        cl.toggled.connect(lambda x: (app.cfg.__setitem__("diary_claude", x), app.save_cfg())); opt.addWidget(cl)
        opt.addStretch(1); v.addLayout(opt)
        self.items = []
        self.fill()

    def fill(self):
        from minibuddies.ui.dialogs.settings.chargrid import thumb
        self.items = self.app.diary_list()
        self.days.blockSignals(True); self.days.clear()
        for d in self.items:
            try:
                dt = datetime.date.fromisoformat(d.get("date", ""))
                lab = f"{dt.month}월 {dt.day}일 ({'월화수목금토일'[dt.weekday()]})"
            except ValueError:
                lab = d.get("date", "")
            it = QListWidgetItem(lab)
            pm = thumb(self.app, d.get("char")) if d.get("char") in self.app.chars else None
            if pm is not None and not pm.isNull():
                from PyQt5.QtGui import QIcon
                it.setIcon(QIcon(pm.scaledToHeight(30, Qt.SmoothTransformation)))
            self.days.addItem(it)
        self.days.blockSignals(False)
        if self.items:
            self.days.setCurrentRow(0); self.show_day(0)
        else:
            self.page.setHtml("<p style='color:#7d6573'>아직 일기가 없어요. 오늘 밤 23시에 친구가 첫 일기를 써요.<br>"
                              "기다리기 싫으면 [오늘 일기 지금 쓰기]를 눌러 보세요.</p>")
        self.read.setEnabled(bool(self.items))

    def show_day(self, i):
        if not (0 <= i < len(self.items)):
            return
        d = self.items[i]; st = d.get("stats") or {}
        chips = []
        if st.get("min"):
            chips.append(f"같이 있던 시간 {fmt_min(st['min'])}")
        if st.get("focus_n"):
            chips.append(f"집중 {st['focus_n']}번 · {st.get('focus_min', 0)}분")
        if st.get("pats"):
            chips.append(f"쓰다듬기 {st['pats']}번")
        if st.get("asks"):
            chips.append(f"물어보기 {st['asks']}번")
        if st.get("game_min"):
            chips.append(f"게임 모드 {fmt_min(st['game_min'])}")
        chip_html = " ".join(f"<span style='background:#fbe3ee;color:#a83b65'>&nbsp;{c}&nbsp;</span>" for c in chips)
        body = "<br>".join(_esc(x) for x in d.get("text", "").split("\n"))
        try:
            dt = datetime.date.fromisoformat(d.get("date", "")); title = f"{dt.month}월 {dt.day}일"
        except ValueError:
            title = d.get("date", "")
        self.page.setHtml(f"<h3 style='color:#c23f72'>{title} · {_esc(d.get('name', ''))}의 일기</h3><p>{chip_html}</p>"
                          f"<p style='font-size:11.5pt;line-height:180%'>{body}</p>"
                          + ("<p style='color:#c9a9b8;font-size:8.5pt'>Claude로 썼어요</p>" if d.get("by") == "claude" else ""))

    def cur(self):
        i = self.days.currentRow()
        return self.items[i] if 0 <= i < len(self.items) else None

    def read_aloud(self):
        d = self.cur()
        if not d:
            return
        a = self.app
        bs = [b for b in a.buddies if b.char == d.get("char")] or [b for b in a.buddies if b.surface] or a.buddies
        if not bs:
            return
        b = bs[0]
        for i, line in enumerate(x for x in d.get("text", "").split("\n") if x.strip()):
            QTimer.singleShot(i * 4200, lambda line=line: b in a.buddies and a.force_say(b, line, 4, raw=True))
        a.ask_log("diary: read aloud")

    def copy(self):
        d = self.cur()
        if d:
            QApplication.clipboard().setText(d.get("text", ""))

    def write_now(self):
        self.now.setEnabled(False); self.now.setText("쓰는 중…")
        self.app.diary_write(datetime.date.today(), done=lambda: self._after())

    def _after(self):
        try:
            self.now.setEnabled(True); self.now.setText("오늘 일기 지금 쓰기"); self.fill()
        except RuntimeError:
            pass


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
