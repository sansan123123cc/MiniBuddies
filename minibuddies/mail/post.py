"""답장 한 통 보내기. 사람이 [보내기]를 눌렀을 때만 불림 (controllers/mail.mail_send 한 곳에서만 부를 것)

받는 사람은 그 메일을 보낸 사람 하나. 여럿에게 보내기·숨은 참조·첨부·전달·새 메일은 일부러 없음
"""

import re
import smtplib
import ssl
import time
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid

from minibuddies.mail import imap

HOSTS = {"naver": "smtp.naver.com", "gmail": "smtp.gmail.com"}
ADDR = re.compile(r"[^@\s<>,;:\"()\[\]\\]+@[A-Za-z0-9\uac00-\ud7a3-]+(?:\.[A-Za-z0-9\uac00-\ud7a3-]+)+")


class SendError(Exception):
    """kind: pw 로그인 · to 받는 주소가 거절됨 · no 메일 회사가 안 받아 줌 · net 못 닿음(안 보내짐) · maybe 보내는 도중 끊김(보내졌을 수도 있음)"""
    def __init__(self, kind):
        super().__init__(kind); self.kind = kind


def one_line(s, n=200):
    return re.sub(r"[\x00-\x1f\x7f\u2028\u2029]+", " ", str(s or "")).strip()[:n]


def re_subj(s):
    s = one_line(s, 220); return s if re.match(r"(?:re|답장|회신)\s*:", s, re.I) else "Re: " + s


def quote(head, text, when):
    """아래에 붙는 원래 글"""
    t = "\n".join("> " + x for x in str(text or "").strip()[:6000].split("\n")); return f"\n\n{when}, {one_line(head.get('name') or head['to'], 60)} 님이 쓴 글:\n{t}\n" if t else "\n"


def letter(acct, me, head, subj, text, old, now):
    m = EmailMessage(); user, _at, dom = acct["addr"].partition("@"); m["From"] = Address(one_line(me, 40), user, dom); to = head["to"]
    if not ADDR.fullmatch(to):
        raise SendError("to")
    u, _at, d = to.rpartition("@"); m["To"] = Address(one_line(head.get("name"), 60) if one_line(head.get("name")) != to else "", u, d.encode("idna").decode("ascii") if not d.isascii() else d); m["Subject"] = re_subj(subj); m["Date"] = format_datetime(now.astimezone()); m["Message-ID"] = make_msgid(domain=dom)
    ids = re.findall(r"<[^<>\s]+>", f"{head.get('refs') or ''} {head.get('mid') or ''}")
    if ids:
        if head.get("mid") and ids[-1] == head["mid"]:
            m["In-Reply-To"] = ids[-1]
        m["References"] = " ".join(dict.fromkeys(ids[:1] + ids[-9:]))
    m.set_content(text.strip() + quote(head, old, _when(head["ts"])), charset="utf-8")
    return m


def _when(ts):
    t = time.localtime(ts); return f"{t.tm_year}년 {t.tm_mon}월 {t.tm_mday}일 {t.tm_hour:02d}:{t.tm_min:02d}"


def send(acct, pw, msg, make=None):
    """한 번만 보냄 (실패해도 저절로 다시 안 보냄: 두 통 가는 게 더 나쁨)"""
    host = acct.get("smtp") or HOSTS[acct["kind"]]; going = False
    try:
        s = (make or (lambda h: smtplib.SMTP_SSL(h, 465, context=ssl.create_default_context(), timeout=30)))(host)
    except (OSError, smtplib.SMTPException):
        raise SendError("net") from None
    try:
        s.login(acct["addr"], re.sub(r"\s+", "", pw)); going = True; s.send_message(msg)
    except smtplib.SMTPAuthenticationError:
        raise SendError("pw") from None
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPNotSupportedError):
        raise SendError("to") from None
    except (smtplib.SMTPSenderRefused, smtplib.SMTPDataError, smtplib.SMTPHeloError):
        raise SendError("no") from None
    except (OSError, smtplib.SMTPException):                       # 글을 넘기는 중에 끊기면 갔는지 알 수 없음
        raise SendError("maybe" if going else "net") from None
    finally:
        try:
            s.quit()
        except Exception:
            pass


def keep(acct, pw, msg, make=None, wait=4):
    """보낸메일함에 있는지 보고, 메일 회사가 안 넣어 줬으면 넣음. 실패해도 메일은 이미 갔으니 조용히"""
    try:
        time.sleep(wait)
        with imap.Box(acct, pw, make) as b:
            _see, sent = b.folders()
            if sent is None or b.open(sent) is None or b.find("HEADER", "Message-ID", msg["Message-ID"]):
                return False
            b.c.append(sent, "(\\Seen)", None, msg.as_bytes(policy=msg.policy.clone(linesep="\r\n"))); return True
    except Exception:
        return False
