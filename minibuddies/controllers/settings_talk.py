"""펫한테 말로 설정 찾기·바꾸기 — Claude(물어보기)가 pet_settings 도구로 부름.

바꿀 수 있는 건 아래 SETTINGS 에 적은 '보기·편의' 설정뿐. AI 권한(컴퓨터 조작·웹·폴더·키)·연결·자동 실행·업데이트 토큰은
일부러 뺌 — 대화로 권한이 넓어지지 않게. 그런 건 find/open 으로 설정 창의 그 칸만 열어 줌.
"""

import re

from PyQt5.QtCore import QTimer


def _b(v):
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    if s in ("1", "true", "on", "yes", "켜", "켜기", "켬", "예", "응", "ㅇㅇ"):
        return True
    if s in ("0", "false", "off", "no", "꺼", "끄기", "끔", "아니", "아니오"):
        return False
    raise ValueError("켜기(true) 또는 끄기(false)로 주세요")


def _int(lo, hi):
    def f(v):
        n = int(float(str(v).replace("px", "").replace("분", "").replace("fps", "").strip()))
        if not lo <= n <= hi:
            raise ValueError(f"{lo}~{hi} 사이로 주세요")
        return n
    return f


def _choice(*opts):
    def f(v):
        s = str(v).strip()
        for val, names in opts:
            if s == str(val) or s in names:
                return val
        raise ValueError("고를 수 있는 값: " + ", ".join(f"{v}({'/'.join(n)})" for v, n in opts))
    f.opts = opts
    return f


def value_of(app, s):
    """지금 값을 사람 말로 (켬 · 끔 · 밤에만 · 09:00)"""
    v = s[3](app)
    if isinstance(v, bool):
        return "켬" if v else "끔"
    return next((n[0] for o, n in getattr(s[4], "opts", ()) if o == v), str(v))


def _hhmm(v):
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(v).strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        raise ValueError("HH:MM 으로 주세요 (예: 09:00)")
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _wall_set(key):
    def f(app, v):
        app.wcfg()[key] = v; app.save_cfg(); app.wall_state = None
    return f


def _cfg_set(key):
    def f(app, v):
        app.cfg[key] = v; app.save_cfg()
    return f


def _set_on_top(app, v):
    app.set_on_top(v); app.save_cfg()


def _set_climb(app, v):
    app.climb_windows = app.cfg["climb"] = v; app.save_cfg()


def _set_substeps(app, v):
    from minibuddies.catalog import TICK
    app.substeps = app.cfg["fps"] = v; app.t.setInterval(TICK * v); app.save_cfg()


# key, 이름, 찾는 말, 값 읽기, 값 검사, 바꾸기, 설정 창 탭, 설명
SETTINGS = [
    ("size", "친구 크기", "크기 크게 작게 사이즈", lambda a: a.size, _int(64, 800), lambda a, v: a.set_size(v), "친구", "픽셀(64~800)"),
    ("bubbles", "말풍선 보이기", "말풍선 대사 수다 조용", lambda a: a.cfg.get("bubbles", True), _b, _cfg_set("bubbles"), "화면", "켜기/끄기"),
    ("text_size", "글자 크기", "글자 글씨 폰트 말풍선 글자 크기 크게 작게", lambda a: a.cfg.get("text_size", 1),
     _choice((0, ("작게",)), (1, ("보통",)), (2, ("크게",)), (3, ("아주 크게", "제일 크게"))), lambda a, v: a.set_text_size(v), "화면", "0=작게, 1=보통, 2=크게, 3=아주 크게 (말풍선과 창 글자)"),
    ("theme", "창 색", "밤 어둡게 어두운 밝게 다크 모드 테마 눈부셔", lambda a: a.cfg.get("theme", "night"),
     _choice(("night", ("밤에만", "밤")), ("light", ("밝게", "밝은")), ("dark", ("어둡게", "어두운", "다크"))), lambda a, v: a.set_theme(v), "화면", "night=밤에만 어둡게, light=늘 밝게, dark=늘 어둡게"),
    ("menu_style", "오른쪽 클릭 메뉴", "우클릭 메뉴 동그란 메뉴 예전 메뉴 줄 메뉴", lambda a: a.cfg.get("menu_style", "ring"),
     _choice(("ring", ("동그란", "동그란 단추")), ("list", ("예전", "줄", "긴 줄"))), _cfg_set("menu_style"), "화면", "ring=펫을 둘러싼 동그란 단추, list=예전 줄 메뉴"),
    ("type_way", "글 쓸 때 비키기", "글 쓸 때 비켜 가려 방해 타이핑 키보드", lambda a: a.cfg.get("type_way", "side"),
     _choice(("side", ("옆으로", "비켜")), ("fade", ("비치게", "투명")), ("off", ("그대로", "끄기", "꺼"))), _cfg_set("type_way"), "움직임·놀이", "side=옆으로 비키기, fade=비치게, off=그대로"),
    ("on_top", "항상 맨 위", "맨위 위에 가려짐 앞에", lambda a: bool(a.on_top), _b, _set_on_top, "화면", "켜기/끄기"),
    ("climb", "창 위에 올라가서 놀기", "창 위 올라가기 기어오르기", lambda a: bool(a.climb_windows), _b, _set_climb, "화면", "켜기/끄기"),
    ("move_fps", "펫 움직임의 부드러움", "부드럽게 버벅 렉 가볍게 펫 움직임 프레임",
     lambda a: a.substeps, _choice((1, ("60", "부드럽게")), (2, ("30", "보통")), (3, ("20", "가볍게"))), _set_substeps, "화면",
     "1=초당 60번, 2=30번, 3=20번"),
    ("shake", "장면이 나올 때 화면 흔들림", "흔들림 흔들 진동", lambda a: a.cfg.get("shake"), lambda v: float(v), lambda a, v: a.set_shake(v), "화면", "0(없음)~1(보통)"),
    ("auto_group", "알아서 같이 놀기", "단체 놀이 같이 놀기 그룹", lambda a: a.cfg.get("auto_group", True), _b, _cfg_set("auto_group"), "움직임·놀이", "켜기/끄기"),
    ("cursor_avoid", "마우스 피하기", "커서 마우스 피하기 도망", lambda a: a.cfg.get("cursor_avoid", False), _b, _cfg_set("cursor_avoid"), "움직임·놀이", "켜기/끄기"),
    ("weather", "날씨 따라 놀기", "날씨 비 눈", lambda a: a.cfg.get("weather", True), _b, _cfg_set("weather"), "움직임·놀이", "켜기/끄기"),
    ("sleep_mode", "수면 모드", "수면 자기 잠 구석", lambda a: a.cfg.get("sleep_mode", False), _b, lambda a, v: a.set_sleep(v), "움직임·놀이", "켜기/끄기"),
    ("rest_mode", "제자리 모드", "제자리 가만히 한자리 책 게임", lambda a: a.cfg.get("rest_mode", False), _b, lambda a, v: a.set_rest(v), "움직임·놀이", "켜기/끄기"),
    ("game_mode", "게임 모드", "게임 숨기기 숨어 방해", lambda a: bool(getattr(a, "game_on", False)), _b,
     lambda a, v: QTimer.singleShot(1500, lambda: a.game_mode(v)), "", "켜면 펫·위젯 숨고 배경 멈춤 (Ctrl+Alt+G로 돌아옴)"),
    ("game_auto", "전체화면이면 알아서 게임 모드", "게임 자동 전체화면 동영상", lambda a: a.cfg.get("game_auto", True), _b, _cfg_set("game_auto"), "화면", "켜기/끄기"),
    ("game_scope", "게임할 때 숨길 곳", "게임 모니터 숨기기 옆에서 전부 전체화면", lambda a: a.cfg.get("game_scope", "one"),
     _choice(("one", ("게임하는 모니터만", "한 모니터", "모니터만")), ("all", ("전부", "모두", "다"))), _cfg_set("game_scope"), "화면", "one=게임하는 모니터만, all=전부"),
    ("remember_pos", "지난번 자리에서 시작", "자리 위치 기억 그자리", lambda a: a.cfg.get("remember_pos", True), _b, _cfg_set("remember_pos"), "화면", "켜기/끄기"),
    ("focus", "집중 모드", "집중 공부 뽀모도로 타이머 일",
     lambda a: a.focus_label() or "꺼짐", _int(0, 180),
     lambda a, v: a.focus_start(v, 5 if v <= 30 else 10) if v else a.focus_stop(), "", "집중할 분 (25·50·90, 0=끝내기)"),
    ("focus_len", "집중 모드 기본 시간", "집중 기본 시간 뽀모도로", lambda a: a.cfg.get("focus_len", 25), _choice((25, ("25",)), (50, ("50",)), (90, ("90",))), _cfg_set("focus_len"), "자주 쓰는 것", "25/50/90분"),
    ("name_card", "이름표 카드 띄우기", "이름표 카드 마우스 올리면 누르면 호감도", lambda a: a.name_card_how(),
     _choice(("click", ("누르면", "한 번 누르면", "켜기", "켬", "True", "true")), ("hover", ("올려 두면", "마우스 올리면")), ("off", ("안 띄우기", "끄기", "끔", "False", "false"))),
     lambda a, v: (a.name_card_set(v), a.save_cfg()), "화면", "누르면/올려 두면/안 띄우기"),
    ("diary_on", "펫 일기 쓰기", "일기 매일 밤", lambda a: a.cfg.get("diary_on", True), _b, _cfg_set("diary_on"), "", "켜기/끄기"),
    ("diary_claude", "일기를 Claude로", "일기 Claude 자연스럽게", lambda a: a.cfg.get("diary_claude", False), _b, _cfg_set("diary_claude"), "", "켜기/끄기"),
    ("chat", "수다스러운 정도", "수다스러운 정도 말 많이 말수 수다 혼잣말 조용히", lambda a: a.chat_level(), _choice((0, ("조용히", "0")), (1, ("가끔", "1")), (2, ("보통", "2")), (3, ("수다쟁이", "수다", "3"))), _cfg_set("chat"), "움직임·놀이", "조용히/가끔/보통/수다쟁이"),
    ("quiet_night", "밤에는 조용히", "밤 조용히 방해 금지 시간", lambda a: a.cfg.get("quiet_night", True), _b, _cfg_set("quiet_night"), "움직임·놀이", "켜기/끄기"),
    ("quiet_meet", "회의 중이면 조용히", "회의 마이크 카메라 방해 금지", lambda a: a.cfg.get("quiet_meet", True), _b, _cfg_set("quiet_meet"), "움직임·놀이", "켜기/끄기"),
    ("widget_snap", "위젯 자석 정렬", "위젯 자석 정렬 붙기 가이드", lambda a: a.cfg.get("widget_snap", True), _b, _cfg_set("widget_snap"), "위젯", "켜기/끄기"),
    ("wall_fps", "배경화면 부드러움", "배경 fps 프레임 부드럽게 그래픽 gpu 무거",
     lambda a: a.wcfg().get("fps", 30), _choice((15, ("15",)), (24, ("24",)), (30, ("30",)), (60, ("60",)), (0, ("0", "제한없음", "제한 없음"))),
     lambda a, v: a.wall_set_fps(v), "배경화면", "15/24/30/60, 0=제한 없음"),
    ("wall_pause_covered", "가려지면 배경 멈추기", "배경 멈추기 최대화 가려", lambda a: a.wcfg().get("pause_covered", True), _b, _wall_set("pause_covered"), "배경화면", "켜기/끄기"),
    ("wall_pause_fullscreen", "전체화면이면 배경 멈추기", "배경 전체화면 게임 멈추기", lambda a: a.wcfg().get("pause_fullscreen", True), _b, _wall_set("pause_fullscreen"), "배경화면", "켜기/끄기"),
    ("wall_pause_battery", "배터리면 배경 멈추기", "배경 배터리 노트북", lambda a: a.wcfg().get("pause_battery", True), _b, _wall_set("pause_battery"), "배경화면", "켜기/끄기"),
    ("wall_rotate", "배경 자동 바꾸기", "배경 자동 바꾸기 돌아가며", lambda a: a.wcfg().get("rotate", False), _b, _wall_set("rotate"), "배경화면", "켜기/끄기"),
    ("wall_rotate_min", "배경 바꾸는 간격", "배경 간격 몇분마다", lambda a: a.wcfg().get("rotate_min", 60), _int(5, 1440), _wall_set("rotate_min"), "배경화면", "분(5~1440)"),
    ("music_dance", "노래 나오면 춤추기", "노래 음악 춤", lambda a: a.cfg.get("music_dance", True), _b, _cfg_set("music_dance"), "알림·노래", "켜기/끄기"),
    ("brief_on", "매일 브리핑 받기", "브리핑 뉴스 소식 매일", lambda a: a.cfg.get("brief_on", False), _b, _cfg_set("brief_on"), "AI 대화", "켜기/끄기"),
    ("brief_when", "브리핑 찾는 때", "브리핑 언제 시간 앉는 맞춰", lambda a: a.cfg.get("brief_when", "auto"),
     _choice(("auto", ("앉는 시간", "앉는 시간에 맞춰", "자동")), ("fix", ("직접", "정한 시각", "고정"))), _cfg_set("brief_when"), "AI 대화", "auto=앉는 시간에 맞춰, fix=브리핑 시각에"),
    ("quick_do", "시키는 말은 바로 하기", "바로 시키기 명령 물어보기 빠르게", lambda a: a.cfg.get("quick_do", True), _b, _cfg_set("quick_do"), "AI 대화", "켜기/끄기"),
    ("upd_when", "업데이트 켜는 때", "업데이트 다시 켜짐 자리 비움 바로", lambda a: a.cfg.get("upd_when", "away"),
     _choice(("away", ("자리 비웠을 때", "자리비움", "나중에")), ("now", ("바로", "즉시"))), _cfg_set("upd_when"), "업데이트", "away=자리 비웠을 때, now=받자마자"),
    ("brief_time", "브리핑 시각", "브리핑 시간 몇시", lambda a: a.cfg.get("brief_time", "09:00"), _hhmm, _cfg_set("brief_time"), "AI 대화", "HH:MM (brief_when이 fix 일 때)"),
    ("idle_welcome", "자리 비웠다 오면 반기기", "반기기 자리 비움 돌아오면", lambda a: a.cfg.get("idle_welcome", True), _b, _cfg_set("idle_welcome"), "AI 대화", "켜기/끄기"),
]
BY_KEY = {s[0]: s for s in SETTINGS}


def _norm(t):
    return re.sub(r"\s+", "", str(t or "")).lower()


def find_settings(query, limit=6):
    q = [w for w in re.split(r"\s+", str(query or "").strip().lower()) if w]
    if not q:
        return list(SETTINGS)
    scored = []
    for s in SETTINGS:
        hay = _norm(s[0] + s[1] + s[2] + s[6])
        hit = sum(1 for w in q if _norm(w) in hay)
        if hit:
            scored.append((-hit, s))
    return [s for _, s in sorted(scored, key=lambda x: x[0])][:limit]


class SettingsTalk:
    def settings_cmd(self, d):
        """bridge op 'settings': action = find | set | open"""
        act = d.get("action") or "find"
        if act == "find":
            rows = find_settings(d.get("query"))
            out = []
            for s in rows:
                try:
                    cur = s[3](self)
                except Exception:
                    cur = None
                out.append({"key": s[0], "name": s[1], "now": cur, "values": s[7], "tab": s[6]})
            return {"ok": True, "settings": out,
                    "note": "목록에 없는 설정(AI 권한·연결·토큰 등)은 바꿀 수 없어요 — action=open 으로 설정 창을 열어 주세요."}
        if act == "set":
            s = BY_KEY.get(str(d.get("key") or ""))
            if not s:
                return {"ok": False, "error": "바꿀 수 없는 설정이에요. action=find로 key를 찾아 주세요."}
            try:
                v = s[4](d.get("value"))
                before = s[3](self)
                self.cfg_backup("talk")                      # 말로 바꾸기 전 설정 (되돌리기 목록에 남음)
                s[5](self, v)
            except Exception as e:
                return {"ok": False, "error": str(e)}
            self.ask_log(f"settings talk: {s[0]} {before!r} -> {v!r}")
            return {"ok": True, "key": s[0], "name": s[1], "before": before, "now": v}
        if act == "open":
            q = str(d.get("query") or "")
            QTimer.singleShot(0, lambda: self.open_settings_search(q))
            return {"ok": True, "opened": q}
        return {"ok": False, "error": "action은 find / set / open"}

    def open_settings_search(self, q):
        """환경설정 열고 검색칸에 글자 넣기 → 그 칸으로 데려감"""
        self.open_settings()
        d = getattr(self, "settings_dlg", None)
        try:
            if d is not None and q and getattr(d, "set_q", None) is not None:
                d.set_q.setText(q)
                if d.set_res.count():                        # 첫 결과로 바로 데려감
                    QTimer.singleShot(200, lambda: d.set_q.returnPressed.emit())
        except RuntimeError:
            pass
