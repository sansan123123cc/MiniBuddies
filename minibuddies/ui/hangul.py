"""한글이 자모로 쪼개져 들어올 때 다시 붙임 (ㅇㅛㅈㅡㅁ → 요즘).

윈도우 입력기는 글자를 조합하다가 무언가에 끊기면 지금까지 것을 그대로 내보냄 → 글쇠마다 끊기면 자모만 쌓임.
끊는 것을 다 찾아 막는 것과 별개로, 들어온 자모를 두벌식 규칙대로 다시 이어서 입력기가 했을 모양으로 바꿈.
글쓰는 칸에 커서가 갈 때마다 그 칸에만 거름망을 끼움(focusChanged). 멀쩡할 때는 아무것도 안 바꿈: 자모 하나짜리가 들어왔을 때만 일함
자음만 이어진 것(ㄷㄹㅅ, ㅋㅋ)과 모음만 이어진 것(ㅠㅠ)은 그대로
"""

import time

from PyQt5 import sip
from PyQt5.QtCore import QCoreApplication, QEvent, QObject, Qt, QTimer
from PyQt5.QtGui import QInputMethodEvent, QTextCursor
from PyQt5.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QTextEdit

CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
JUNG = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
JONG = ("",) + tuple("ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ")
VV = {"ㅗㅏ": "ㅘ", "ㅗㅐ": "ㅙ", "ㅗㅣ": "ㅚ", "ㅜㅓ": "ㅝ", "ㅜㅔ": "ㅞ", "ㅜㅣ": "ㅟ", "ㅡㅣ": "ㅢ"}
CC = {"ㄱㅅ": "ㄳ", "ㄴㅈ": "ㄵ", "ㄴㅎ": "ㄶ", "ㄹㄱ": "ㄺ", "ㄹㅁ": "ㄻ", "ㄹㅂ": "ㄼ", "ㄹㅅ": "ㄽ", "ㄹㅌ": "ㄾ", "ㄹㅍ": "ㄿ", "ㄹㅎ": "ㅀ", "ㅂㅅ": "ㅄ"}
UN = {v: k for k, v in {**VV, **CC}.items()}
NAV = {Qt.Key_Backspace, Qt.Key_Delete, Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Tab}


def jamo(c):
    return "ㄱ" <= c <= "ㅣ"


def keys(text):
    """글 → 누른 글쇠(자모) 차례. 한글이 아닌 것은 그대로"""
    out = []
    for c in text:
        if "가" <= c <= "힣":
            n = ord(c) - 0xAC00
            for x in (CHO[n // 588], JUNG[n % 588 // 28], JONG[n % 28]):
                out += UN.get(x, x)
        else:
            out += UN.get(c, c)
    return out


def join(ks):
    """자모 차례 → 글 (두벌식)"""
    out = []; a = b = c = ""                                  # 첫소리 · 가운뎃소리 · 끝소리

    def flush():
        nonlocal a, b, c
        out.append(chr(0xAC00 + CHO.index(a) * 588 + JUNG.index(b) * 28 + JONG.index(c)) if a and b else a + b); a = b = c = ""
    for k in ks:
        if k in CHO:
            if a and b and not c and k in JONG:
                c = k
            elif c and c + k in CC:
                c = CC[c + k]
            else:
                flush(); a = k
        elif k in JUNG:
            if c:                                             # 끝소리가 다음 글자의 첫소리로
                two = UN.get(c); nxt = two[1] if two else c; c = two[0] if two else ""; flush(); a, b = nxt, k
            elif b and a and b + k in VV:
                b = VV[b + k]
            elif a and not b:
                b = k
            else:
                flush(); b = k
        else:
            flush(); out.append(k)
    flush(); return "".join(out)


def fix(text):
    """쪼개진 글 통째로 고치기: 자음 뒤에 모음이 낱개로 있는 곳만"""
    if not any(jamo(x) and x in JUNG and (y in CHO or "가" <= y <= "힣") for y, x in zip(text, text[1:])):
        return text
    out, run = [], ""
    for c in text + "\0":
        if jamo(c) or "가" <= c <= "힣":
            run += c; continue
        out.append(join(keys(run)) if any(jamo(x) for x in run) else run); run = ""; out.append(c)
    return "".join(out)[:-1]


class Hangul(QObject):
    """글쓰는 칸 하나에 끼우는 거름망"""

    def __init__(self, log=None):
        super().__init__(); self.log = log or (lambda t: None); self.obj = None; self.run = ""; self.at = -1; self.t = 0.0; self.busy = False; self.marks = {}; self.cut = {}; self.last = 0.0; self.later = QTimer(self, singleShot=True, timeout=self.say); QApplication.instance().focusChanged.connect(self.moved)

    def mark(self, what):
        """창을 건드린 일 적어 두기 (끊겼을 때 누가 그랬는지)"""
        self.marks[what] = time.monotonic()

    def typing(self, secs=1.2):
        """방금까지 글을 쓰고 있었나"""
        return time.monotonic() - self.last < secs

    def moved(self, old, new):
        """커서가 다른 칸으로. 잠깐 나갔다 같은 칸으로 돌아오면(앞 창을 뺏겼다 찾음) 하던 것을 그대로 이어 감"""
        if old is not None and old is self.obj:
            self.mark("커서 나감")
        if new is self.obj or not isinstance(new, (QLineEdit, QPlainTextEdit, QTextEdit)):
            return
        if self.obj is not None and not sip.isdeleted(self.obj):
            self.obj.removeEventFilter(self)
        self.obj, self.run = new, ""; new.installEventFilter(self)

    def say(self):
        if self.cut:
            self.log("한글 끊김: " + ", ".join(f"{k} {n}번" for k, n in sorted(self.cut.items(), key=lambda x: -x[1]))); self.cut = {}

    def before(self, o, n):
        """커서 앞의 n 글자 · 커서 자리 (고른 글이 있으면 None)"""
        if isinstance(o, QLineEdit):
            if o.hasSelectedText() or o.echoMode() != QLineEdit.Normal:
                return None, -1
            p = o.cursorPosition(); return o.text().encode("utf-16-le")[max(0, p - n) * 2:p * 2].decode("utf-16-le", "replace"), p
        c = o.textCursor()
        if c.hasSelection():
            return None, -1
        p = c.position(); c.movePosition(QTextCursor.Left, QTextCursor.KeepAnchor, n); return c.selectedText(), p

    def came(self, o, text):
        """새로 들어온 글 → (앞에서 지울 수, 넣을 글). 그대로면 None"""
        now = time.monotonic(); lone = len(text) == 1 and jamo(text); tail, p = self.before(o, len(self.run)) if self.run else ("", self.before(o, 0)[1])
        if p < 0:
            self.run = ""; return None
        if self.run and (tail != self.run or p != self.at or now - self.t > 6):
            self.run = ""
        if not all(jamo(c) or "가" <= c <= "힣" for c in text):
            self.run = ""; return None
        old = self.run; new = join(keys(old + text)) if old and (lone or any(jamo(c) for c in old)) else old + text
        if new == old + text:
            self.run = new[-3:]; self.at = p + len(text); self.t = now; return None
        k = next((i for i, (x, y) in enumerate(zip(old, new)) if x != y), min(len(old), len(new))); self.run = new[-3:]; self.at = p - (len(old) - k) + len(new) - k; self.t = now; who = max(((t, w) for w, t in self.marks.items() if now - t < .35), default=(0, "모름"))[1]; self.cut[who] = self.cut.get(who, 0) + 1; self.later.start(4000)
        return len(old) - k, new[k:]

    def eventFilter(self, o, e):
        t = e.type()
        if t in (QEvent.FocusOut, QEvent.WindowDeactivate) and o is self.obj:
            self.mark("앞 창 뺏김")
        if t not in (QEvent.InputMethod, QEvent.KeyPress) or self.busy or o is not self.obj:
            return False
        self.last = time.monotonic()
        try:
            if t == QEvent.KeyPress:
                s = e.text()
                if len(s) == 1 and jamo(s):                                  # 입력기가 글쇠로 바로 보낸 자모
                    r = self.came(o, s); return bool(r) and self.put(o, QInputMethodEvent("", []), r)
                if s or e.key() in NAV:
                    self.run = ""
                return False
            s = e.commitString()
            if s and not e.replacementLength():
                r = self.came(o, s)
                if r:
                    return self.put(o, QInputMethodEvent(e.preeditString(), e.attributes()), r)
            elif s:
                self.run = ""
        except Exception as x:                                               # 글쓰기를 막느니 안 고치는 게 나음
            self.run = ""; self.log(f"한글: {x!r}")
        return False

    def put(self, o, e, r):
        e.setCommitString(r[1], -r[0], r[0]); self.busy = True
        try:
            QCoreApplication.sendEvent(o, e)
        finally:
            self.busy = False
        return True
