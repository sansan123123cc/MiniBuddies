"""시험용 메일 서버 (진짜 소켓, 글 주고받기는 IMAP 그대로). 쓰기 명령이 하나라도 오면 self.bad 에 남음"""
import imaplib
import re
import socketserver
import threading


class Fake:
    def __init__(self, boxes, pw="apppassword", refuse=None):
        """boxes = {이름: (표시, [(uid, 바이트, 온 때, 표시들)])}"""
        self.boxes, self.pw, self.refuse, self.bad, self.log, self.added = boxes, pw, refuse, [], [], []; fake = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                w = lambda s: self.wfile.write(s if isinstance(s, bytes) else s.encode() + b"\r\n"); w("* OK fake"); cur = None
                while True:
                    ln = self.rfile.readline()
                    if not ln:
                        return
                    tag, rest = ln.decode().strip().split(" ", 1); up = rest.upper(); fake.log.append(rest if not up.startswith("LOGIN") else "LOGIN")
                    if up.startswith("CAPABILITY"):
                        w("* CAPABILITY IMAP4REV1"); w(f"{tag} OK done")
                    elif up.startswith("LOGIN"):
                        good = rest.split()[-1].strip('"') == fake.pw and not fake.refuse
                        w(f"{tag} OK in" if good else f"{tag} NO {fake.refuse or '[AUTHENTICATIONFAILED] Invalid credentials'}")
                    elif up.startswith("LIST"):
                        for n, (fl, _m) in fake.boxes.items():
                            w(f'* LIST ({fl}) "/" "{n}"')
                        w(f"{tag} OK done")
                    elif up.startswith("EXAMINE"):
                        cur = rest.split(" ", 1)[1].strip('"'); ms = fake.boxes[cur][1]; w(f"* {len(ms)} EXISTS"); w("* OK [UIDVALIDITY 7] ok"); w(f"{tag} OK [READ-ONLY] done")
                    elif up.startswith("UID SEARCH") and " HEADER MESSAGE-ID " in up:
                        k = rest.split()[-1].strip('"').encode(); w("* SEARCH " + " ".join(str(x[0]) for x in fake.boxes[cur][1] if k in x[1])); w(f"{tag} OK done")
                    elif up.startswith("APPEND"):
                        n = int(re.search(r"\{(\d+)\}$", rest).group(1)); w("+ go"); b = self.rfile.read(n); self.rfile.readline(); box = re.match(r'APPEND "([^"]+)"', rest).group(1); fake.boxes[box][1].append((900 + len(fake.boxes[box][1]), b, "02-Jan-2027 09:00:00 +0900", ["\\Seen"])); fake.added.append((box, b)); w(f"{tag} OK done")
                    elif up.startswith("UID SEARCH"):
                        m = re.search(r"UID (\d+):\*", up[10:]); u = [x[0] for x in fake.boxes[cur][1]]
                        if m:
                            u = [x for x in u if x >= int(m.group(1))] or u[-1:]                  # 진짜 서버도 새 게 없으면 마지막 것을 줌
                        w("* SEARCH " + " ".join(map(str, u))); w(f"{tag} OK done")
                    elif up.startswith("UID FETCH"):
                        ids = [int(x) for x in rest.split()[2].split(",")]
                        for i, (u, raw, t, fl) in enumerate(fake.boxes[cur][1]):
                            if u in ids:
                                if "BODY" in up:
                                    assert "BODY.PEEK" in up; n = re.search(r"<0\.(\d+)>", up); b = raw[:int(n.group(1))] if n else raw.split(b"\r\n\r\n")[0] + b"\r\n\r\n"
                                    w(f'* {i + 1} FETCH (UID {u} INTERNALDATE "{t}" BODY[] {{{len(b)}}}'); w(b); w(f" FLAGS ({' '.join(fl)}))")
                                else:
                                    w(f"* {i + 1} FETCH (UID {u} FLAGS ({' '.join(fl)}))")
                        w(f"{tag} OK done")
                    elif up.startswith("LOGOUT"):
                        w("* BYE"); w(f"{tag} OK bye"); return
                    else:
                        fake.bad.append(rest); w(f"{tag} NO")
        self.s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H); self.s.daemon_threads = True; threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.make = lambda host: imaplib.IMAP4("127.0.0.1", self.s.server_address[1])

    def stop(self):
        self.s.shutdown(); self.s.server_close()


class Post:
    """시험용 보내기 서버. how: ok · pw · to(받는 주소 거절) · no(글 거절) · cut(글을 받다가 끊음)"""
    def __init__(self, how="ok"):
        self.how, self.got = how, []; fake = self

        class H(socketserver.StreamRequestHandler):
            def handle(self):
                w = lambda s: self.wfile.write(s.encode() + b"\r\n"); w("220 fake"); to = []
                while True:
                    ln = self.rfile.readline().decode("utf-8", "replace").strip()
                    if not ln:
                        return
                    up = ln.upper()
                    if up.startswith("EHLO"):
                        w("250-fake"); w("250-8BITMIME"); w("250 AUTH PLAIN")
                    elif up.startswith("AUTH"):
                        w("535 no" if fake.how == "pw" else "235 ok")
                    elif up.startswith("RCPT"):
                        to.append(re.search(r"<(.*?)>", ln).group(1)); w("550 no such" if fake.how == "to" else "250 ok")
                    elif up == "DATA":
                        w("354 go"); b = b""
                        while not b.endswith(b"\r\n.\r\n"):
                            b += self.rfile.readline()
                        if fake.how == "cut":
                            return
                        if fake.how == "no":
                            w("554 spam"); continue
                        fake.got.append((to, b[:-3])); to = []; w("250 ok")
                    elif up == "QUIT":
                        w("221 bye"); return
                    else:
                        w("250 ok")
        import smtplib
        self.s = socketserver.ThreadingTCPServer(("127.0.0.1", 0), H); self.s.daemon_threads = True; threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.make = lambda host: smtplib.SMTP("127.0.0.1", self.s.server_address[1], timeout=5)

    def stop(self):
        self.s.shutdown(); self.s.server_close()


def mail(frm, subj, body, mid="", html=False, to="me@naver.example", **heads):
    from email.header import Header
    from email.mime.text import MIMEText
    from email.utils import formataddr
    m = MIMEText(body, "html" if html else "plain", "utf-8"); n, a = re.match(r"(.*?)\s*<(.*)>", frm).groups(); m["From"] = formataddr((str(Header(n, "utf-8")), a)); m["To"] = to; m["Subject"] = Header(subj, "utf-8"); m["Message-ID"] = mid or f"<{abs(hash((frm, subj)))}@x>"; m["Date"] = "Sat, 02 Jan 2027 09:00:00 +0900"
    for k, v in heads.items():
        m[k.replace("_", "-")] = v
    return m.as_bytes().replace(b"\n", b"\r\n")
