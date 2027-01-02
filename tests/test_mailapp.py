"""편지함: 붙이기 · 말하기 · 묻기 · 화면 (가짜 서버, 지어낸 글)"""
import datetime as dt
import json
import time
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from appkit import Kit, wait
from fakeimap import Fake, mail

from minibuddies.controllers import care, mail as mc
from minibuddies.mail import secret


def at(h):
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=h)).strftime("%d-%b-%Y %H:%M:%S +0000")


def naver():
    return {"INBOX": ("", [(1, mail("미나 <mina@h.example>", "시안 봐 주세요", "화요일까지 봐 줘요"), at(.2), []), (2, mail("어느 곳 <noreply@x.example>", "인증번호 안내", "482913"), at(.1), []), (3, mail("상점 <ad@s.example>", "(광고) 쿠폰", "배송비 무료"), at(.1), [])])}


def gmail():
    return {"INBOX": ("", [(1, mail("서점 <order@book.example>", "상품이 출발했습니다", "책 두 권이 내일 도착해요"), at(.3), [])])}


class MailAppTest(unittest.TestCase):
    def setUp(self):
        self.td = TemporaryDirectory(); self.ps = [patch.object(secret, "MCP_HOME", self.td.name), patch.object(secret, "lock", lambda b: b[::-1]), patch.object(secret, "unlock", lambda b: b[::-1])]; [p.start() for p in self.ps]
        self.k = Kit(300, active=["arisa"], max_on=1, size=120, quiet_night=False, quiet_meet=False); a = self.app = self.k.app; self.f = {"imap.naver.com": Fake(naver()), "imap.gmail.com": Fake(gmail())}; a.mail_make = lambda h: self.f[h].make(h); self.sent = []; self.said = []; self.btn = []
        a.bare_ready = lambda: "claude"; a.ask_bare = self.bare; a.force_say = lambda b, t, *r, **k: self.said.append((t, k.get("log"))); a.say_buttons = lambda b, bt, **k: self.btn.append(dict(bt)); a.brief_pet = lambda: a.buddies[0]; a.quiet_now = None; a.quiet_tick = lambda *x: None; a.buddies[0].bubble = None

    def tearDown(self):
        self.k.stop(); [f.stop() for f in self.f.values()]; [p.stop() for p in self.ps]; self.td.cleanup()

    def bare(self, p, light=False, timeout=0):
        self.sent.append(p); d = json.loads(p[p.rindex("\n") + 1:])
        return (json.dumps({"say": "내일 와!", "used": [0], "sum": []}) if '"used"' in p else json.dumps([{"n": x["n"], "one": "한줄 " + x["subject"][:6]} for x in d])), ""

    def until(self, f, s=6):
        t = time.time()
        while time.time() - t < s:
            self.app.pump_cmds()
            if f():
                return
            wait(15)
        self.fail("기다려도 안 됨")

    def join(self, kind="naver", addr="me", pw="apppassword", **k):
        got = []; self.app.mail_try(kind, addr, pw, got.append, **k); self.until(lambda: got); self.until(lambda: not getattr(self.app, "mail_busy", False)); return got[0]

    def test_join_and_leave(self):
        a = self.app; self.assertEqual((a.mail_todo(), a.mail_row()), ([], None)); a.mail_minute(); self.assertFalse(getattr(a, "mail_busy", False))                       # 계정이 없으면 아무 일도 안 함
        self.assertEqual(self.join(pw="x"), "pw"); self.assertEqual(self.join(addr="a b"), "addr"); self.assertEqual(a.mail_accts(), []); self.assertIsNone(self.join()); self.assertEqual(self.join(), "same"); self.assertIsNone(self.join("gmail", "w@g.example", "appp assw ord"))
        self.assertEqual([(x["name"], x["addr"]) for x in a.mail_accts()], [("네이버", "me@naver.com"), ("지메일", "w@g.example")]); self.assertNotIn("apppassword", (self.k.root / "settings.json").read_text()); self.assertEqual(self.said, [])       # 처음부터 있던 메일은 말 안 함
        self.assertIn("mail", care.HABITS); i = a.mail_accts()[0]["id"]; a.mail_remove(i); self.assertEqual(secret.get(i), ""); self.assertEqual([m["subj"] for m in a.mails.items()], ["상품이 출발했습니다"])

    def test_what_goes_to_ai(self):
        a = self.app; self.join(); p = self.sent[0]; self.assertIn("화요일까지", p); self.assertNotIn("482913", p); self.assertNotIn("인증번호", p); self.assertNotIn("쿠폰", p); self.assertEqual(a.mails.items("do")[0]["one"], "한줄 시안 봐 주"); self.assertNotIn("text", a.mails.items()[0])
        a.mail_cfg()["ai"] = 0; n = len(self.sent); self.join("gmail", "w@g.example"); a.mail_ask(a.buddies[0], "택배 언제 와?"); self.until(lambda: self.said); self.assertEqual(len(self.sent), n); self.assertIn("상품이 출발", self.said[-1][0])

    def test_says_only_what_matters(self):
        a = self.app; self.join(); box = self.f["imap.naver.com"].boxes["INBOX"][1]

        def come(u, frm, subj):
            box.append((u, mail(frm, subj, "", f"<n{u}@x>"), at(0), [])); a.mail_check(); self.until(lambda: not a.mail_busy); a.cfg["mail"].get("said", {}).update(at=0)
        come(10, "가게 <ad@s.example>", "(광고) 또 쿠폰"); self.assertEqual(self.said, []); come(11, "지호 <j@h.example>", "내일 시간 되세요?"); self.assertIn("지호 님이", self.said[0][0]); self.assertEqual(self.said[0][1], "mail"); self.assertIn("편지함 열기", self.btn[0])
        a.focus_phase = "work"; come(12, "지호 <j@h.example>", "급해요?"); self.assertEqual(len(self.said), 1); a.focus_phase = None; a.mail_tell(); self.assertEqual(len(self.said), 2); come(13, "b <b@h.example>", "하나요?"); come(14, "c <c@h.example>", "둘인가요?"); self.assertEqual(len(self.said), 3)       # 하루 세 번까지
        self.f["imap.naver.com"].pw = "바뀜"; a.cfg["mail"]["said"] = {}
        for _ in range(2):
            a.mail_check(); self.until(lambda: not a.mail_busy)
        self.assertEqual(sum("끊겼" in t for t, _l in self.said), 1); self.assertIn("다시 붙이기", next(b for b in self.btn if "다시 붙이기" in b)); self.assertTrue(a.mails.items("do"))                       # 못 읽어도 있던 건 그대로

    def test_ask(self):
        a = self.app; b = a.buddies[0]; self.join(); self.join("gmail", "w@g.example"); sure = lambda q: [x["id"] for x in a.quick_match(q, b) if x["sure"]]
        self.assertEqual(sure("택배 언제 와?"), ["mail"]); a.mail_ask(b, "택배 언제 와?"); self.until(lambda: self.said); self.assertEqual(self.said[-1][0], "내일 와!"); self.assertIn("책 두 권이 내일", self.sent[-1]); self.assertIn("읽은 메일 보기 (1통)", self.btn[-1])          # 물어본 것만 본문까지
        n = len(self.sent); a.mail_ask(b, "메일 뭐 왔어?"); self.until(lambda: len(self.said) > 1); self.assertEqual(len(self.sent), n); self.assertIn("챙길 건 1개", self.said[-1][0]); self.assertNotIn("인증번호", self.said[-1][0])

    def test_claude_only_when_allowed(self):
        a = self.app; self.join(); self.assertFalse(a.mail_for_claude({})["ok"]); a.mail_cfg()["claude"] = True; r = a.mail_for_claude({}); t = json.dumps(r, ensure_ascii=False); self.assertEqual([m["from"] for m in r["mails"]], ["상점", "미나"]); self.assertNotIn("me@naver", t); self.assertNotIn("화요일까지", t)
        src = open(mc.__file__.replace("mail.py", "assistant/conversation.py"), encoding="utf-8").read(); self.assertIn('"--disallowedTools", "mcp__desktop-pet__pet_mail"', src)

    def test_page(self):
        a = self.app; a.open_mail(); w = a.mail_win; self.assertTrue(w.hello.isVisible()); self.join(); self.join("gmail", "w@g.example"); self.assertFalse(w.hello.isVisible()); a.home_win.resize(1000, 680); wait(50); self.assertEqual([w.pb[k].n.text() for k in ("do", "money", "read", "ad")], ["1", "1", "1", "1"])
        self.until(lambda: any(w.body.values())); m = w.cur; self.assertIn("화요일까지", w.body[m["id"]][0]); a.mail_done(m); self.assertEqual(w.lst.count(), 0); w.pile("ad"); x = w.cur; a.mail_move(x, "read"); self.assertEqual(a.mails.rules, {"ad@s.example": "read"}); self.assertEqual(w.pb["ad"].n.text(), "0")
        w.off = {a.mail_accts()[0]["id"]}; w.pile("money"); self.assertEqual(w.lst.count(), 1); a.home_win.resize(380, 680); wait(50); w.to_list(); self.assertTrue(w.left.isVisible() and not w.paper.isVisible()); w.open(w.items()[0]); self.assertTrue(w.paper.isVisible() and not w.left.isVisible()); w.only([m["id"]]); self.assertEqual(w.lst.count(), 1); wait(100); a.home_win.close()

    def test_add_window_closes(self):
        from PyQt5.QtCore import Qt
        from PyQt5.QtTest import QTest
        a = self.app
        for i, how in ((0, "x"), (2, "x"), (1, "esc"), (3, "x")):                   # 안 붙이고 닫아도 바로 닫히고, 붙었다고 안 함
            a.mail_add("naver"); w = a.mail_add_win; w.step(i); said = []; w.say = lambda t, ok=False: said.append(t); w.close() if how == "x" else QTest.keyClick(w, Qt.Key_Escape); self.assertFalse(w.isVisible(), (i, how)); self.assertEqual(said, []); wait(30)
        self.assertEqual(a.mail_accts(), [])

    def test_add_window(self):
        a = self.app; a.mail_add("gmail"); w = a.mail_add_win; w.step(2); w.addr.setText("w@g.example"); w.pw.setText("no"); w.join(); self.until(lambda: w.go.isEnabled()); self.assertTrue(w.msg.isVisible()); w.pw.setText("apppassword"); w.join(); self.until(lambda: a.mail_accts()); self.assertEqual(w.pw.text(), ""); w.close(); self.until(lambda: not a.mail_busy); wait(50)


if __name__ == "__main__":
    unittest.main()
