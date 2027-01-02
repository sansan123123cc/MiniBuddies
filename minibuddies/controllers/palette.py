"""찾을 수 있는 것 모으기 (기획안 3탄 ① → 8탄에서 물어보기 칸과 하나로: onebox.py)

목록 = 우클릭 메뉴(그때 만든 메뉴를 훑음, 앞 친구 기준) + 친구(부르기/물어보기) + 설정(settings_talk 목록)
     + 배경화면(찾을 때만). 이름·경로·비슷한 말, 초성으로 찾음.
"""

from PyQt5.QtGui import QCursor
from PyQt5.QtWidgets import QApplication

CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
SKIP = ("종료",)

def cho(s):
    return "".join(CHO[(ord(ch) - 0xAC00) // 588] if "가" <= ch <= "힣" else ch for ch in s)


def match(item, q):
    if not q:
        return True
    hay = (item["label"] + " " + item["path"] + " " + item.get("words", "")).lower()
    ql = q.lower()
    if all(w in hay for w in ql.split()):
        return True
    return bool(q) and all("ㄱ" <= ch <= "ㅎ" for ch in q.replace(" ", "")) and q.replace(" ", "") in cho(item["label"]).replace(" ", "")


class Items:
    """찾을 수 있는 것 모두 (한 칸 onebox.OneBox 에 섞어 씀)"""

    # ── 목록 모으기 ──
    def collect(self):
        a = self.app
        out = []
        cur = QCursor.pos()
        bs = [b for b in a.buddies if b.state not in ("balloon", "dig")]
        who = min(bs, key=lambda x: (x.geometry().center() - cur).manhattanLength()) if bs else None
        if who is not None:
            try:
                self._menu = a.menu(cur, who, build_only=True)        # 실행할 때까지 붙잡아 둠

                def walk(mn, pre):
                    for ac in mn.actions():
                        if ac.isSeparator() or not ac.text() or not ac.isEnabled():
                            continue
                        t = ac.text().replace("&", "").strip()
                        if ac.menu():
                            walk(ac.menu(), pre + [t]); continue
                        if t in SKIP or t.startswith("★"):
                            continue
                        if "멤버 부르기" in pre and ac.isChecked():      # 이미 나와 있는 친구 — 누르면 부르는 게 아니라 보내 버림
                            continue
                        play = bool(pre) and (pre[0].startswith("다 같이") or pre[0].endswith(" 놀기"))   # 놀이는 많아서 글자를 쳤을 때만
                        import re
                        hk = re.search(r"\s+((?:(?:Ctrl|Alt|Shift|Win)\+)+\S+)$", t)   # 메뉴 글자 끝 단축키는 경로 쪽으로
                        if hk:
                            t = t[:hk.start()].rstrip()
                        if "위젯 더하기" in pre:
                            t += " 위젯 더하기"
                        out.append({"group": "친구" if "멤버 부르기" in pre else "할 일", "label": t, "path": " › ".join(["우클릭"] + pre) + (f" · {hk.group(1)}" if hk else ""), "run": ac.trigger, "only_q": play})
                walk(self._menu, [])
            except Exception as e:
                a.ask_log(f"palette menu error: {e}")
        here = {b.char: b for b in a.buddies}
        team = [c for c in (a.team or []) if c in a.chars] or list(here)
        for c in team:
            lab = a.chars[c]["label"]
            if c in here:
                out.append({"group": "친구", "label": f"{lab}에게 물어보기", "path": "따닥 · 우클릭 › 물어보기", "run": lambda b=here[c]: a.ask_claude(b), "char": c})
                out.append({"group": "친구", "label": f"{lab} 이름표 · 도감", "path": "우클릭 › 도구 › 친구 도감", "run": lambda c=c: a.open_dex(c), "char": c})
            else:
                out.append({"group": "친구", "label": f"{lab} 부르기", "path": "우클릭 › 다 같이 · 부르기", "run": lambda c=c: a.add(None, "drop", c), "char": c})
        now = a.team_now() if hasattr(a, "team_now") else None
        for t in (a.teams_list() if hasattr(a, "teams_list") else []):     # 팀 바꾸기 (4탄)
            out.append({"group": "친구", "label": f"팀: {t['name']}" + (" (지금)" if t["name"] == now else ""), "path": "환경설정 › 친구 › 팀",
                        "words": "팀 바꾸기 " + " ".join(a.chars[c]["label"] for c in t["chars"] if c in a.chars),
                        "run": lambda n=t["name"]: a.team_apply(n)})
        try:
            from minibuddies.controllers.settings_talk import SETTINGS
            for s in SETTINGS:
                out.append({"group": "설정", "label": s[1], "path": "환경설정" + (f" › {s[6]}" if s[6] else ""), "words": s[2], "set": s,
                            "run": lambda n=s[1]: a.open_settings_search(n)})
        except Exception:
            pass
        out.append({"group": "설정", "label": "단축키", "path": "환경설정 › 단축키", "words": "키 단축키", "run": lambda: a.open_settings("단축키")})
        try:
            if a.wcfg().get("on") or True:
                mons = a.wall_monitors()
                sc = QApplication.screenAt(cur)
                mon = next((m[0] for m in mons if sc is not None and m[0] == sc.name()), mons[0][0] if mons else None)
                for it in a.wall_scan():
                    if it.get("type") == "application" or not mon:
                        continue
                    out.append({"group": "배경화면", "label": it.get("title", ""), "path": "배경화면 › 목록", "words": "배경",
                                "run": lambda iid=it["id"], m=mon: a.wall_undoable(lambda: a.wall_set(m, iid)), "only_q": True})
        except Exception:
            pass
        mine = {i["label"] for i in out if i["group"] == "친구"}      # 같은 일이 메뉴와 친구 쪽에 둘 다 있으면 친구 쪽 하나만
        return [i for i in out if i["group"] != "할 일" or i["label"].rstrip("…") not in mine]

    def key(self, it):
        return it["group"] + "|" + it["label"]
