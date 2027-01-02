"""관심사 브리핑: 하루 한 번 찾아 두고, 사용자가 앉으면 카드로 보여 줌 (기획안 6탄 ②⑤).

- 언제 찾나: 늘 앉는 시각 한 시간 전(cfg.sits 로 배움, 사흘 치 미만이면 brief_time) · brief_when = "fix" 면 brief_time
- 언제 보여 주나: 찾아 둔 게 있고 사람이 있을 때(자리 비웠으면 돌아올 때). 게임·회의·집중·물어보는 중이면 끝난 뒤
  cfg.brief_card = {"day", "st": "ready"(아직 안 보여 줌)|"open"|"later"(편지로 접음)|"done", "at"}
- Claude 한도를 다 썼으면 풀리는 시각까지 안 해 보고(cfg.limit), 풀리면 밀린 것까지 바로
자료 모양·파일은 briefdata.py, 카드는 ui/dialogs/briefcard.py
"""

import datetime
import json
import os
import re
import threading
import time

from PyQt5.QtCore import QTimer

from minibuddies.catalog import CHAR_BIO
from minibuddies.controllers.assistant import briefdata as bd
from minibuddies.controllers.gameside import tone
from minibuddies.runtime import BASE, MCP_HOME
from minibuddies.ui.dialogs import BriefingWindow

SIT_GAP = 3 * 3600            # 이만큼 입력이 없다가 첫 입력 = 앉음
RETRY = 1800                  # 찾기에 실패하면 30분 뒤 한 번 더
LATER_DAYS = 3                # 편지로 접어 둔 것은 사흘까지
LIKE_MAX = 20


class BriefingController:
    # ── 관심사 브리핑: 키워드 5개까지, 하루 한 번 검색해서 알려 주기 ─────────────────────────────
    def brief_dir(self):
        d = os.path.join(BASE, "브리핑"); os.makedirs(d, exist_ok=True)
        return d

    def brief_keys(self):
        return [k.strip() for k in self.cfg.get("brief_keys", []) if k and k.strip()][:5]

    def brief_start(self):
        """켤 때 한 번: 카드·편지 이어 보여 주기, 앉는 시각 배우기 (1초마다)"""
        c = self.cfg.get("brief_card") or {}
        if c.get("st") == "open":                         # 카드를 띄워 둔 채 펫이 다시 켜짐 → 다시 보여 줌
            c["st"] = "ready"
        self._brief_prev_idle, self._brief_back = 0.0, (0.0, 0.0)
        self.brt = QTimer(timeout=self.brief_tick); self.brt.start(1000)

    def brief_tick(self):
        try:
            self.sit_tick()
            self.brief_envelope()
            self.brief_deliver()
            self.limit_tick()
        except Exception as e:
            if str(e) != getattr(self, "_brief_err", None):        # 같은 오류로 기록이 넘치지 않게
                self._brief_err = str(e); self.ask_log(f"brief tick: {type(e).__name__} {e}")

    # ── 앉는 시각 ──
    def sit_tick(self):
        idle, now = self.idle_seconds(), time.time()
        if idle < 5 and self._brief_prev_idle >= 60:
            self._brief_back = (now, self._brief_prev_idle)          # (방금 돌아옴, 얼마나 비웠는지)
            if self._brief_prev_idle >= 1800 and getattr(self, "_brief_busy", False):
                QTimer.singleShot(4000, self.brief_finding)          # 찾는 중에 앉음
        self._brief_prev_idle = idle
        if idle < 60:
            last = self.cfg.get("sit_last")
            if last and now - last >= SIT_GAP:
                self.cfg["sits"] = [s for s in self.cfg.get("sits") or [] if now - s < bd.SIT_DAYS * 86400][-60:] + [now]
                self.ask_log("sit: 앉음")
            self.cfg["sit_last"] = now

    def brief_finding(self):
        b = self.brief_pet()
        if b and getattr(self, "_brief_busy", False) and not self.brief_hold():
            b.say(tone(b.char, "오늘 소식 찾는 중이야~ 다 되면 보여 줄게!", "오늘 소식 찾는 중이에요~ 다 되면 보여 드릴게요!"), 200, force=True)

    def brief_minute(self, now=None):
        """찾기 시작할 시각 (자정부터 센 분)"""
        if self.cfg.get("brief_when", "auto") == "auto":
            m = bd.sit_minute(self.cfg.get("sits"), now or datetime.datetime.now())
            if m is not None:
                return (m - 60) % 1440
        try:
            hh, mm = [int(x) for x in str(self.cfg.get("brief_time", "09:00")).split(":")[:2]]
        except Exception:
            hh, mm = 9, 0
        return hh * 60 + mm

    def brief_due(self, now):
        if not self.cfg.get("brief_on", False) or not self.brief_keys() or getattr(self, "_brief_busy", False):
            return False
        lim = self.cfg.get("limit") or {}
        if lim.get("until", 0) > time.time():             # 한도가 풀릴 때까지는 헛일 안 함
            return False
        if lim.get("brief"):                              # 한도 때문에 못 한 게 있음 → 풀렸으니 지금
            return True
        today = now.strftime("%Y-%m-%d")
        r = self.cfg.get("brief_retry") or {}
        if r.get("day") == today and r.get("at"):
            return time.time() >= r["at"]
        if self.cfg.get("brief_last") == today:
            return False
        return now.hour * 60 + now.minute >= self.brief_minute(now)

    # ── 찾기 ──
    def brief_prompt(self, keys, who, now):
        lab = self.chars[who]["label"]
        style = (CHAR_BIO.get(f"{who}@{self.outfit.get(who)}") or CHAR_BIO.get(who) or "")[:400]
        today = now.strftime("%Y-%m-%d")
        past = self.brief_history(today)
        ds = bd.days(self.brief_dir())
        gap = (now.date() - datetime.date.fromisoformat(ds[0])).days if ds else 1
        span = f"최근 {max(2, min(7, gap + 1))}일" if gap > 1 else "최근 1~2일"
        more, less = self.cfg.get("brief_more") or [], self.cfg.get("brief_less") or []
        like = ""
        if more:
            like += "사용자가 '이런 거 더'라고 한 소식(비슷한 걸 더 찾아 줘): " + " / ".join(more[-LIKE_MAX:]) + "\n"
        if less:
            like += "사용자가 '그만'이라고 한 소식(비슷한 건 빼 줘): " + " / ".join(less[-LIKE_MAX:]) + "\n"
        return (f"오늘은 {now:%Y년 %m월 %d일}이야. 아래 관심사 각각에 대해 인터넷 검색(WebSearch, 필요하면 WebFetch)으로 {span} 사이의 새 소식·화제를 찾아 줘. "
                "지어내지 말고, 검색으로 확인한 것만.\n"
                "관심사:\n" + "\n".join(f"{i + 1}. {k}" for i, k in enumerate(keys)) + "\n\n"
                + (("아래는 최근 며칠 동안 이미 전한 브리핑이야. 여기 나온 소식과 같은 내용(같은 사건·발표·기사를 다른 매체가 다시 쓴 것 포함)은 전부 빼고, "
                    "처음 나온 소식만 골라 줘. 같은 사건이라도 새 진전(결과 발표·수치 변화·공식 입장 등)이 있으면 그 진전만 follow 를 true 로 해서 써 줘. "
                    "검색할 때도 아래와 겹치지 않는 다른 각도로 찾아봐.\n"
                    "──── 이미 전한 브리핑 ────\n" + past + "\n──── 여기까지 ────\n\n") if past else "")
                + (like + "\n" if like else "")
                + "결과는 아래 두 부분으로, 다른 말 없이 정확히 이 형식으로 써 줘.\n"
                "===SHORT===\n"
                f"(바탕화면 캐릭터 '{lab}'가 전할 한 줄 브리핑. 새로 찾은 소식만으로, {lab} 말투로 2문장, 120자 이내, 마크다운·이모지 없이. 전부 새 소식이 없으면 그렇다고 짧게. 캐릭터 설정: {style})\n"
                "===ITEMS===\n"
                "(소식 하나에 한 줄씩 JSON 으로. 관심사마다 중요한 것부터 1~4개. 예:)\n"
                '{"topic":1,"title":"게임 3.5 업데이트가 1월 13일에 나와요","line":"새 캐릭터 두 명이 먼저 나와요","detail":"…","date":"2027-01-13","until":false,"code":"","url":"https://…","official":true,"follow":false}\n'
                "- topic: 위 관심사 번호\n"
                "- title: 무슨 일인지 바로 보이는 제목. 28자 이내, 해요체. 날짜나 '내일까지' 같은 말은 넣지 마 (date 로 따로 보여 줌)\n"
                "- line: 덧붙일 한 줄. 50자 이내, 해요체\n"
                "- detail: 자세한 내용 2~3문장. 확인 안 된 점이 있으면 그것도\n"
                "- date: 사용자가 챙겨야 할 날짜만 YYYY-MM-DD 로 (쿠폰·이벤트 마감, 업데이트·픽업 시작, 출시일). 기사가 나온 날이나 지난 날이면 빈 글자\n"
                "- until: date 가 마감(그날까지)이면 true, 시작하는 날이면 false\n"
                "- code: 쿠폰·리딤 코드가 있으면 그대로, 없으면 빈 글자\n"
                "- url: 확인한 글 주소 하나\n"
                "- official: 회사·정부 발표나 언론 보도면 true, 팬 사이트·커뮤니티·소문이면 false\n"
                "- follow: 이미 전한 소식의 새 진전이면 true\n"
                '새 소식이 없는 관심사는 {"topic":3,"none":true} 한 줄만.\n'
                "쿠폰·이벤트처럼 날짜가 있는 것은 나온 지 며칠 됐어도 아직 안 끝났고 전에 안 전했으면 넣어 줘.")

    def brief_run(self, prompt, cb, what, timeout=900):
        """뒤에서 claude -p 한 번 (검색만 허용) → 화면 스레드에서 cb(글, 에러). Claude Code 가 없으면 False"""
        import subprocess
        exe = self.claude_cli()
        if not exe:
            return False
        long_ = len(prompt) > 6000                 # 명령줄 길이 한도(특히 claude.cmd 8191자) → 길면 표준입력으로 넘김
        args = [exe, "-p"] + ([] if long_ else [prompt]) + ["--output-format", "json", "--allowedTools", "WebSearch,WebFetch"]
        stdin_data = prompt.encode("utf-8") if long_ else None
        work = os.path.join(MCP_HOME, "brief"); os.makedirs(work, exist_ok=True)

        def worker():
            out, err = "", ""
            try:
                r = subprocess.run(args, capture_output=True, cwd=work, timeout=timeout, input=stdin_data,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                txt = r.stdout.decode("utf-8", "replace").strip()
                try:
                    j = json.loads(txt); out = (j.get("result") or "").strip()
                    if j.get("is_error"):                   # 에러 글을 브리핑으로 저장하지 않게
                        err, out = out or "error", ""
                except Exception:
                    out = txt
                if r.returncode != 0 and not out:
                    err = err or r.stderr.decode("utf-8", "replace").strip()[-200:] or f"exit {r.returncode}"
            except subprocess.TimeoutExpired:
                err = "시간 초과"
            except Exception as e:
                err = str(e)
            self.claude_history("관심사 브리핑", what[0], what[1], out, err)
            self.uiq.put(lambda: cb(out, err))
        threading.Thread(target=worker, daemon=True).start()
        return True

    def start_briefing(self, force=False):
        keys = self.brief_keys()
        sp = self.brief_pet() or (self.buddies or [None])[0]
        if not keys:
            if sp:
                self.force_say(sp, "브리핑 받을 관심사 키워드를 먼저 정해 줘~ (환경설정 › AI 대화 › 관심사 브리핑)", 8)
            return
        if not self.claude_cli():
            if sp:
                self.force_say(sp, "브리핑은 Claude Code가 깔려 있어야 할 수 있어요…", 8)
            return
        if getattr(self, "_brief_busy", False):
            return
        now = datetime.datetime.now(); today = now.strftime("%Y-%m-%d")
        r = self.cfg.get("brief_retry") or {}
        again = not force and r.get("day") == today                # 오늘 두 번째 자동 시도
        self._brief_busy = True
        self.cfg["brief_last"] = today; self.cfg.pop("brief_retry", None); self.save_cfg()
        if sp and force:
            sp.say("관심사 소식 찾아볼게~ 조금만 기다려!", 150)
        who = sp.char if sp else (self.roster or [self.mode])[0]
        self.ask_log("briefing start: " + ", ".join(keys))
        self.brief_run(self.brief_prompt(keys, who, now), lambda out, err: self.brief_done(out, err, keys, today, force, again),
                       (self.chars[who]["label"], "키워드: " + ", ".join(keys)))

    def brief_history(self, today, days=3, limit=2000):
        """최근 며칠 치 브리핑 내용 (오늘 이미 받은 것도 포함 — 다시 받을 때 겹치지 않게)"""
        try:
            fs = sorted(f for f in os.listdir(self.brief_dir()) if re.match(r"\d{4}-\d{2}-\d{2}\.txt$", f))
        except Exception:
            return ""
        older = [f for f in fs if f[:10] < today][-days:]
        pick = older + [f for f in fs if f[:10] == today]
        parts = []
        for f in pick:
            try:
                t = open(os.path.join(self.brief_dir(), f), encoding="utf-8-sig").read()
            except Exception:
                continue
            body = t.split("\n\n", 1)[-1].strip()
            body = re.sub(r"\(출처:[^)]*\)", "", body)            # 링크는 빼서 짧게
            parts.append(f"[{f[:10]}]\n" + body[:limit])
        return "\n\n".join(parts)

    def brief_done(self, out, err, keys, today, force=False, again=False):
        self._brief_busy = False
        if err and not out:
            self.ask_log("briefing error: " + err)
            self.brief_failed(err, today, force, again)
            return
        now = datetime.datetime.now()
        rec = dict(bd.parse(out, keys, now.date()), v=1, day=today, at=time.time(), keys=keys, seen=False)
        if rec["items"] or rec["quiet"]:
            full = bd.to_text(rec)
        else:                                              # 칸을 안 나눠 줌 → 예전처럼 글로
            m = re.search(r"===(?:ITEMS|FULL)===\s*(.*)", out, re.S)
            full = (m.group(1) if m else out).strip(); rec["text"] = full
            self.ask_log("briefing: 칸으로 안 나뉨 → 글로 저장")
        rec["short"] = rec["short"] or "오늘의 관심사 브리핑이 도착했어!"
        path = os.path.join(self.brief_dir(), f"{today}.txt")
        try:
            if os.path.exists(path):                       # 같은 날 다시 받으면 덮어쓰지 않고 아래에 이어 붙이기
                with open(path, "a", encoding="utf-8") as f:
                    f.write(f"\n\n──── 더 찾은 브리핑 {now:%H:%M} ────\n{full}\n")
            else:
                with open(path, "w", encoding="utf-8-sig") as f:
                    f.write(f"관심사 브리핑 — {today}\n키워드: {', '.join(keys)}\n\n{full}\n")
            bd.save(self.brief_dir(), bd.merge(bd.load(self.brief_dir(), today), rec))
        except Exception as e:
            self.ask_log(f"briefing save error: {e}")
        self.ask_log(f"briefing done: {len(rec['items'])}개")
        if (self.cfg.get("limit") or {}).get("until", 0) <= time.time():
            self.cfg.pop("limit", None)
        self.cfg["brief_card"] = {"day": today, "st": "ready", "at": time.time()}
        self.save_cfg()
        sp = self.brief_pet()
        self.inbox_add("brief", sp, rec["short"])          # 카드가 따로 기억하므로 '본 것'으로 (다시 켜질 때 말풍선이 또 뜨지 않게)
        w = getattr(self, "brief_win", None)
        if w is not None and w.isVisible():                # 보기 창이 열려 있으면 새 브리핑으로 바로 갱신
            self.cfg["brief_card"]["st"] = "done"
            w.reload(select=today)
        else:
            self.brief_deliver(now_=force)

    def brief_failed(self, err, today, force, again):
        lim = self.limit_note(err, brief=not force)
        if lim:
            if force:
                self.limit_say()
            return
        from minibuddies.controllers.assistant.providers import claude_err_msg
        msg = claude_err_msg(err, "브리핑")
        if msg.startswith("Claude 로그인이 끊겼"):
            self.care_notice("claude"); return
        if not force and not again:                        # 잠깐 안 된 것일 수 있으니 30분 뒤 한 번 더, 말은 안 함
            self.cfg["brief_retry"] = {"day": today, "at": time.time() + RETRY}; self.save_cfg()
            return
        sp = self.brief_pet()
        if sp:
            if msg.startswith("앗"):
                msg += " 메뉴에서 '지금 브리핑 받기'로 다시 해 줘!"
            self.force_say(sp, msg, 15, raw=True)

    # ── Claude 한도 ──
    def limit_note(self, err, brief=False):
        """한도를 다 썼다는 글이면 기억하고 True"""
        got = bd.limit_of(err, datetime.datetime.now())
        if not got:
            return False
        t, what = got
        old = self.cfg.get("limit") or {}
        until = t.timestamp() + 90 if t and t.timestamp() > time.time() else time.time() + 3 * 3600      # 언제 풀리는지 모르면 3시간 뒤
        same = abs(old.get("until", 0) - until) < 3600                                                    # 같은 한도를 또 만남
        self.cfg["limit"] = {"until": until, "what": what, "sure": bool(t), "brief": bool(brief or old.get("brief")), "said": bool(same and old.get("said")), "at": time.time()}
        self.save_cfg()
        self.ask_log(f"limit: {what or '?'} ~{datetime.datetime.fromtimestamp(until):%m-%d %H:%M}")
        return True

    def limit_when(self):
        """'토요일 오후 3시' (모르면 빈 글자)"""
        lim = self.cfg.get("limit") or {}
        if not lim.get("sure"):
            return ""
        t = datetime.datetime.fromtimestamp(lim["until"] - 90); now = datetime.datetime.now()
        n = (t.date() - now.date()).days
        day = bd.when_day(t, now) if n < 2 or n > 6 else "월화수목금토일"[t.weekday()] + "요일"
        return f"{day} {bd.hour_text(t)}"

    def limit_row(self):
        """빠른 패널에 보일 줄 (한도를 다 썼을 때만)"""
        lim = self.cfg.get("limit") or {}
        if lim.get("until", 0) <= time.time():
            return None
        w = self.limit_when()
        return ("⏳", f"Claude {lim.get('what') or ''} 한도 다 씀".replace("  ", " "), (f"{w}에 풀려요" if w else "풀리면 다시 해 볼게요")
                + (" · 브리핑은 그때 할게요" if lim.get("brief") else ""), None, None)

    def limit_say(self):
        b = self.brief_pet()
        if b is None:
            return
        lim = self.cfg["limit"]; lim["said"] = True; self.save_cfg()
        w = self.limit_when(); w = f"{w}에 풀리면" if w else "풀리면"
        self.force_say(b, tone(b.char, f"Claude {lim.get('what') or ''} 한도를 다 썼어… {w} 밀린 브리핑 찾아 둘게!",
                               f"Claude {lim.get('what') or ''} 한도를 다 썼어요… {w} 밀린 브리핑 찾아 둘게요!").replace("  ", " "), 15, raw=True)

    def limit_tick(self):
        """한도를 다 쓴 걸 사람이 있을 때 한 번만 말함"""
        lim = self.cfg.get("limit") or {}
        if lim.get("brief") and not lim.get("said") and lim.get("until", 0) > time.time() and self.idle_seconds() < 20 and not self.brief_hold():
            self.limit_say()

    # ── 보여 주기 ──
    def brief_pet(self):
        """말할 친구: 보이는 친구 중 땅에 있는 친구"""
        see = [b for b in self.buddies if b.isVisible() and b.state not in ("balloon", "dig")]
        return next((b for b in see if b.surface and b.drag is None), see[0] if see else None)

    def brief_hold(self):
        """지금은 카드를 띄우지 말 것 (끝나면 띄움)"""
        return bool(self.game_busy() or self.quiet_now == "meet" or getattr(self, "focus_phase", None) == "work"
                    or getattr(self, "ask_box", None) is not None or any(getattr(self, "_ask_busy", {}).values())
                    or self.group or self.scene or getattr(self, "meet_hidden", False))

    def brief_card_open(self):
        w = getattr(self, "brief_card_win", None)
        try:
            return w is not None and w.isVisible()
        except RuntimeError:
            return False

    def brief_deliver(self, now_=False):
        """찾아 둔 게 있고 사람이 있으면 카드. 띄웠으면 True"""
        c = self.cfg.get("brief_card") or {}
        if c.get("st") != "ready" or self.brief_card_open() or self.brief_hold():
            return False
        if not now_ and (self.idle_seconds() > 8 or time.time() - self._brief_back[0] < 1.5):     # 돌아와서 마우스를 막 움직인 순간은 지나고
            return False
        b = self.brief_pet()
        if b is None or b.drag is not None or (b.bubble and b.bubble.sticky):
            return False
        if not b.surface:
            self.ground(b)                                # 매달리거나 떨어지는 중이면 땅에 세우고
        away = self._brief_back[1] if time.time() - self._brief_back[0] < 600 else 0
        return self.brief_show(b, back=away >= 1800)

    def brief_show(self, b=None, back=False):
        """카드 띄우기 (편지를 눌렀을 때도)"""
        from minibuddies.ui.dialogs.briefcard import BriefCard
        c = self.cfg.get("brief_card") or {}
        b = b or self.brief_pet()
        rec = bd.load(self.brief_dir(), c.get("day") or "")
        if b is None or rec is None:
            if rec is None and c:
                c["st"] = "done"
            return False
        c["st"] = "open"; self.cfg["brief_card"] = c; self.save_cfg()
        self.brief_envelope(hide=True)
        self.brief_card_win = BriefCard(self, b, rec, back)
        b.pin = True; b.goal = None; b.vx = 0                                # 카드가 떠 있는 동안 그 자리에서 (rest 가 책 읽게 함)
        b.set("wave", 120)
        self.ask_log("brief card: open")
        return True

    def brief_closed(self, how, b):
        """카드가 닫힘: how = done(✕·다 읽기) | later"""
        b.pin = False
        self.brief_card_win = None
        c = self.cfg.get("brief_card") or {}
        c["st"] = how; self.cfg["brief_card"] = c; self.save_cfg()
        self.ask_log("brief card: " + how)
        self.brief_envelope()

    def brief_envelope(self, hide=False):
        """'나중에' 접어 둔 편지: 펫 옆에"""
        c = self.cfg.get("brief_card") or {}
        w = getattr(self, "brief_env", None)
        old = time.time() - c.get("at", 0) > LATER_DAYS * 86400
        if hide or c.get("st") != "later" or old:
            if old and c.get("st") == "later":
                c["st"] = "done"
            if w is not None:
                self.brief_env = None
                try:
                    w.close()
                except RuntimeError:
                    pass
            return
        b = self.brief_pet()
        if w is None and b is not None:
            from minibuddies.ui.dialogs.briefcard import Envelope
            rec = bd.load(self.brief_dir(), c.get("day") or "")
            if rec is None:
                c["st"] = "done"; return
            self.brief_env = Envelope(self, b, len(rec["items"]))
        elif w is not None and b is not None and (w.b not in self.buddies or not w.b.isVisible()):
            w.b = b

    # ── 카드·창의 단추들 ──
    def brief_state(self, rec, key, nid, value):
        """소식 하나에 눌러 둔 것 저장 (bell·more·like)"""
        d = rec.setdefault(key, {})
        d.pop(nid, None) if value is None else d.__setitem__(nid, value)
        try:
            bd.save(self.brief_dir(), rec)
        except OSError as e:
            self.ask_log(f"briefing save error: {e}")

    def brief_bell(self, rec, x):
        """'알려 줘' 켜고 끄기 → 예약 시각 글 (껐으면 빈 글자)"""
        now = datetime.datetime.now()
        old = (rec.get("bell") or {}).get(x["id"])
        if old:
            self.cfg["reminders"] = [r for r in self.cfg.get("reminders", []) if abs(r.get("at", 0) - old) > 1]
            self.save_cfg(); self.brief_state(rec, "bell", x["id"], None)
            return ""
        t = bd.remind_at(x, now, bd.sit_minute(self.cfg.get("sits"), now)).replace(second=0, microsecond=0)
        self.add_reminder(bd.remind_text(x, t), at=t.strftime("%Y-%m-%d %H:%M"))
        self.brief_state(rec, "bell", x["id"], t.timestamp())
        self.ask_log("brief: 알려 줘")
        return bd.at_text(t, now, short=True)

    def brief_like(self, rec, x, v):
        """이런 거 더 / 그만 — 다음에 찾을 때 같이 보냄"""
        now = (rec.get("like") or {}).get(x["id"])
        for k in ("brief_more", "brief_less"):
            self.cfg[k] = [t for t in self.cfg.get(k) or [] if t != x["title"]]
        v = None if v == now else v
        if v:
            k = "brief_" + v
            self.cfg[k] = (self.cfg[k] + [x["title"]])[-LIKE_MAX:]
        self.save_cfg(); self.brief_state(rec, "like", x["id"], v)
        return v

    def brief_dig(self, rec, x, cb):
        """'더 찾아보기': 그 소식만 이어서 물어봄 → cb(글, 됐는지). 바로 못 하면 False"""
        who = (self.brief_pet() or self.buddies[0]).char if self.buddies else (self.roster or [self.mode])[0]
        prompt = (f"오늘은 {datetime.datetime.now():%Y년 %m월 %d일}이야. 아래 소식을 인터넷 검색(WebSearch, 필요하면 WebFetch)으로 더 알아봐 줘.\n"
                  f"제목: {x['title']}\n내용: {x['detail'] or x['line']}\n주소: {x['url'] or '없음'}\n\n"
                  "위에 없는 내용만 3~5문장으로, 해요체로 써 줘. 확인 안 된 건 안 됐다고 하고, 지어내지 마. 마크다운·목록·주소 없이 글만. "
                  "더 나온 게 없으면 '더 나온 소식은 없어요'라고만.")

        def done(out, err):
            if out and not err:
                text = re.sub(r"[*`#]", "", out).strip()[:1500]
                self.brief_state(rec, "more", x["id"], text)
                cb(text, True)
            else:
                self.limit_note(err)
                from minibuddies.controllers.assistant.providers import claude_err_msg
                cb(claude_err_msg(err, "찾기"), False)
        self.ask_log("brief: 더 찾아보기")
        return self.brief_run(prompt, done, (self.chars[who]["label"], "더 찾아보기: " + x["title"]), timeout=300)

    def open_briefing(self, day=None):
        ds = bd.days(self.brief_dir())
        if not ds:
            sp = self.brief_pet()
            if sp:
                sp.say("아직 받은 브리핑이 없어~ '지금 브리핑 받기'를 눌러 봐!", 120)
            return
        if getattr(self, "inbox_seen", None):
            self.inbox_seen(kind="brief")
        if self.brief_card_open():
            self.brief_card_win.finish("done")
        c = self.cfg.get("brief_card") or {}
        if c.get("st") in ("ready", "later") and (day or ds[0]) == c.get("day"):       # 창으로 봤으니 카드·편지는 치움
            c["st"] = "done"; self.save_cfg(); self.brief_envelope()
        w = getattr(self, "brief_win", None)
        if w is None:
            w = self.brief_win = BriefingWindow(self)
        w.reload(select=day or ds[0])
        w.show(); w.raise_(); w.activateWindow()
        self.ask_log("briefing: open")
