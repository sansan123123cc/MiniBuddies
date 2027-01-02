"""앱 비밀번호를 윈도우가 잠가 주는 방법(DPAPI)으로. 이 PC 의 이 윈도우 계정에서만 풀림. settings.json·백업·진단 묶음에는 안 들어감"""

import ctypes
import os

from minibuddies.runtime import MCP_HOME

SALT = b"minibuddies mail v1"


def folder():
    return os.path.join(MCP_HOME, "mail")


def path(acct):
    return os.path.join(folder(), f"key_{acct}.bin")


class _Blob(ctypes.Structure):
    _fields_ = [("n", ctypes.c_uint32), ("p", ctypes.POINTER(ctypes.c_char))]


def _blob(b):
    buf = ctypes.create_string_buffer(b, len(b)); x = _Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))); x.keep = buf
    return x


def _dpapi(name, data):
    if os.name != "nt":
        raise OSError("비밀번호를 잠가 두는 기능은 윈도우에만 있어요")
    a, s, out = _blob(data), _blob(SALT), _Blob(); c, k = ctypes.windll.crypt32, ctypes.windll.kernel32
    if not getattr(c, name)(ctypes.byref(a), None, ctypes.byref(s), None, None, 1, ctypes.byref(out)):           # 1 = 창을 안 띄움
        raise OSError(f"{name} {k.GetLastError()}")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        k.LocalFree.argtypes = [ctypes.c_void_p]; k.LocalFree(ctypes.cast(out.p, ctypes.c_void_p))


def lock(data):
    return _dpapi("CryptProtectData", data)


def unlock(data):
    return _dpapi("CryptUnprotectData", data)


def put(acct, pw):
    os.makedirs(folder(), exist_ok=True); p = path(acct); tmp = p + ".tmp"
    with open(tmp, "wb") as f:
        f.write(lock(pw.encode("utf-8")))
    os.replace(tmp, p)


def get(acct):
    """없거나 안 풀리면(다른 PC 에서 옮겨 온 파일 등) 빈 글자"""
    try:
        with open(path(acct), "rb") as f:
            return unlock(f.read()).decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def drop(acct):
    try:
        os.remove(path(acct))
    except OSError:
        pass
