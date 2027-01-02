"""글자 크기 한 단계로 · 밤 색 · 흐린 글자 (기획안 11탄)"""
import datetime as dt
import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QApplication, QLabel

from minibuddies.ui import theme as th

qa = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parents[1]


def lum(c):
    v = [x / 255 for x in (c.red(), c.green(), c.blue())]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def contrast(a, b):
    x, y = sorted((lum(QColor(a)), lum(QColor(b))), reverse=True)
    return (x + .05) / (y + .05)


@pytest.fixture(autouse=True)
def back():
    yield
    th.apply(1, False)


PAIRS = [("#7d6573", "#ffffff"), ("#7d6573", "#fff0f7"), ("#856174", "#ffffff"), ("#ffffff", "#cf3f76"), ("#c23f72", "#ffffff"), ("#a83b65", "#fbe3ee"), ("#4a3a44", "#ffffff"), ("#4a3a44", "#fffafc")]


@pytest.mark.parametrize("night", [False, True])
def test_readable(night):
    th.apply(1, night)
    for f, b in PAIRS:
        assert contrast(th.fg(f), th.bg(b)) >= 4.5, (f, b, th.fg(f).name(), th.bg(b).name())


def test_no_dim_colours_left():
    old = ("#8a7080", "#a0708a", "#b08a9c", "#d0588a", "#b0476f", "#888877")
    bad = [f"{p.name} {c}" for p in (ROOT / "minibuddies").rglob("*.py") if "editor" not in p.parts for c in old if c in p.read_text(encoding="utf-8").lower()]
    assert not bad, bad


def test_convert():
    th.apply(3, False); assert th.convert("font-size:10pt;color:#4a3a44") == "font-size:13.93pt;color:#4a3a44" and th.px(100) == 139
    th.apply(0, True); assert th.px(100) == 100
    s = th.convert("QFrame#card{background:#ffffff;border:1px solid #f3c6d8;} a{color:white;background:rgba(255,255,255,120)}")
    assert "QFrame#card{background:#352836" in s and "color:white" not in s.split("a{")[0] and "#f3c6d8" not in s


def test_open_windows_follow_and_keep_text():
    th.install(); w = QLabel("<span style='color:#4a3a44'>안녕</span>"); w.setStyleSheet("background:#ffffff;font-size:10pt;")
    th.apply(3, True); assert "#352836" in w.styleSheet() and "13.93pt" in w.styleSheet() and "#4a3a44" not in w.text() and "안녕" in w.text()
    th.apply(1, False); assert w.styleSheet() == "background:#ffffff;font-size:10pt;" and "#4a3a44" in w.text()


def test_when():
    at = lambda h: dt.datetime(2027, 1, 2, h)
    assert [th.want_dark({}, at(h)) for h in (21, 22, 3, 7)] == [False, True, True, False]
    assert not th.want_dark({"theme": "light"}, at(23)) and th.want_dark({"theme": "dark"}, at(12))


def test_first_size_from_bubble():
    assert [th.level_of({"bubble_px": b}) for b in (12, 14, 17, 20, 24)] == [0, 1, 2, 3, 3] and th.level_of({}) == 1 and th.level_of({"text_size": 2, "bubble_px": 24}) == 2
    assert [th.bubble_px(i) for i in range(4)] == [15, 18, 21, 24]
