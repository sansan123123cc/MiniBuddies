"""모든 시험에: 진짜 App 을 켠 지 8초 뒤 뜨는 '바뀐 것' 창을 막음 (시험이 느린 날 그 창이 남아 뒤의 시험이 걸렸음)"""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from minibuddies.app import App


def _nop(*_):
    return None


App.whatsnew_tick = _nop
