"""입력기가 글쇠마다 끊겨도 글이 제대로 들어오나"""
import re
from pathlib import Path

import pytest
from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtGui import QInputMethodEvent, QKeyEvent
from PyQt5.QtWidgets import QApplication, QLineEdit, QPlainTextEdit, QTextEdit

import appkit  # noqa: F401 (QApplication)
from minibuddies.ui.hangul import CC, VV, Hangul, fix, join, keys

TEXT = (Path(__file__).resolve().parents[1] / "CLAUDE.md").read_text(encoding="utf-8")


def im(w, pre="", commit=""):
    e = QInputMethodEvent(pre, [])
    if commit:
        e.setCommitString(commit)
    QApplication.sendEvent(w, e)


def key(w, text="", k=0):
    QApplication.sendEvent(w, QKeyEvent(QEvent.KeyPress, k, Qt.NoModifier, text))


@pytest.fixture(params=[QLineEdit, QPlainTextEdit, QTextEdit])
def box(request):
    w = request.param(); said = []; h = Hangul(said.append); h.moved(None, w); w.h, w.said = h, said; w.get = w.text if isinstance(w, QLineEdit) else w.toPlainText
    yield w
    w.removeEventFilter(h); h.later.stop(); w.deleteLater()


def test_every_word_survives():
    ws = set(re.findall("[가-힣]+", TEXT)); assert len(ws) > 1500 and all(join(keys(w)) == w for w in ws)
    line = "값이 닭을 앉아 왜 의사 괜찮은 뷁 읽고 없었어 까까 빵"; assert join(keys(line)) == line


def test_only_consonants_or_only_vowels_stay():
    for t in ("ㄷㄹㅅ", "ㅋㅋㅋ", "ㅠㅠ", "ㅇㅇ", "아ㅠㅠ", "hi ㅎ2", ""):
        assert join(keys(t)) == t and fix(t) == t
    assert fix("나 ㅇㅛㅈㅡㅁ ㄷㄹㅅ 하ㄴ글") == "나 요즘 ㄷㄹㅅ 한글"


def test_cut_at_every_key(box):
    """글쇠마다 조합이 끊겨 자모가 하나씩 확정됨 (사용자 화면의 그 모양)"""
    want = "요즘 볼만한 단편 애니 값이 괜찮은 거 찾아 줘 ㅋㅋㅋ"
    for c in keys(want):
        if c == " ":
            key(box, " ", Qt.Key_Space)
        else:
            im(box, c); im(box, "", c)
    assert box.get() == want; box.h.say(); assert box.said and "한글 끊김" in box.said[0]


def test_cut_now_and_then(box):
    """가끔만 끊김: 글자 중간에서 끊기면 나머지가 이어서 들어옴"""
    for pre, done in (("ㅎ", ""), ("하", ""), ("", "하"), ("ㄴ", ""), ("", "ㄴ"), ("ㄱ", ""), ("그", ""), ("글", ""), ("", "글"), ("ㅇ", ""), ("이", ""), ("", "이")):
        im(box, pre, done)
    assert box.get() == "한글이"


def test_as_keys(box):
    for c in keys("안녕하세요"):
        key(box, c)
    assert box.get() == "안녕하세요"


def test_healthy_typing_is_not_touched(box):
    """멀쩡한 입력기: 글자마다 확정. 거름망이 한 번도 안 나서야 함"""
    for w in ("가", "각", "아", "요", "ㅋ", "ㅋ", "갑", "시"):
        im(box, w); im(box, "", w)
    assert box.get() == "가각아욬ㅋ갑시" and sum(box.h.cut.values()) == 1          # '요' 뒤의 ㅋ 은 입력기도 욬 으로 만듦


def test_not_across_places(box):
    """커서를 옮겼거나 다른 글자가 끼면 안 이음"""
    im(box, "", "ㄱ"); key(box, "", Qt.Key_Left); key(box, "", Qt.Key_Right); im(box, "", "ㅏ"); assert box.get() == "ㄱㅏ"
    box.clear(); im(box, "", "ㄱ"); key(box, "a", Qt.Key_A); im(box, "", "ㅏ"); assert box.get() == "ㄱaㅏ"
    box.clear(); im(box, "", "ㄱ"); box.h.t -= 60; im(box, "", "ㅏ"); assert box.get() == "ㄱㅏ"
    box.clear(); im(box, "", "😀"); im(box, "", "ㄱ"); im(box, "", "ㅏ"); assert box.get() == "😀가"          # 그림 글자 뒤에서도 자리가 맞음


def test_focus_taken_and_given_back(box):
    """앞 창을 뺏겼다가 돌아와도 이어 붙임 (윈도우에서 끊기는 흔한 까닭)"""
    other = QPlainTextEdit
    for c in keys("요즘"):
        im(box, c); box.h.moved(box, None); im(box, "", c); box.h.moved(None, box)
    assert box.get() == "요즘" and "커서 나감" in box.h.cut
    w = other(); box.h.moved(box, w); im(w, "", "ㅏ"); assert w.toPlainText() == "ㅏ" and box.h.obj is w; w.removeEventFilter(box.h)


def test_password_box_is_left_alone():
    w = QLineEdit(); w.setEchoMode(QLineEdit.Password); h = Hangul(); h.moved(None, w); im(w, "", "ㄱ"); im(w, "", "ㅏ"); assert w.text() == "ㄱㅏ" and not h.run; w.removeEventFilter(h)
