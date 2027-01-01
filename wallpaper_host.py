"""꼬마 친구들 배경화면 재생기 — 펫이 따로 띄우는 프로세스.

모니터마다 작은 브라우저 창(pywebview, 윈도우는 Edge WebView2)을 바탕화면 아이콘 뒤에 붙여서
동영상 · 그림 · GIF · 웹 배경을 틀어요. 월페이퍼 엔진이 없어도 돼요.
펫이 표준 입력으로 한 줄에 JSON 하나씩 명령을 보냄:
  {"cmd": "set", "mon": "\\\\.\\DISPLAY1" | "*span*", "item": {...}, "fit": "cover", "volume": 0, "speed": 1, "props": {...}}
  {"cmd": "pause", "mon": ..., "on": true} · {"cmd": "volume", "mon": ..., "value": 30} · {"cmd": "off", "mon": ...}
  {"cmd": "mouse", "on": true} · {"cmd": "quit"}
"""

import hashlib
import html
import json
import os
import queue
import sys
import threading
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from minibuddies.wallpaper import desktop_win as dw  # noqa: E402

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wallpaper_host.log")   # 펫 폴더 (문제 찾을 때 보기 쉽게)



def _sweep_others(script_name, keep=()):
    """같은 스크립트로 떠 있는 다른 파이썬(예전 펫이 남긴 것)을 자식(WebView2)째 끔 — 재시작마다 쌓이지 않게"""
    if sys.platform != "win32" and os.name != "nt":
        return 0
    import subprocess
    ps = ("Get-CimInstance Win32_Process | ForEach-Object { '{0}|{1}|{2}' -f $_.ProcessId, $_.ParentProcessId, "
          "[int](($_.Name -like 'python*') -and ($_.CommandLine -like '*%s*')) }" % script_name)
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=30,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except Exception:
        return 0
    parent, match = {}, set()
    for line in out.splitlines():
        p = line.strip().split("|")
        if len(p) == 3 and p[0].isdigit() and p[1].isdigit():
            parent[int(p[0])] = int(p[1])
            if p[2] == "1":
                match.add(int(p[0]))
    keep_ids = {int(k) for k in (keep() if callable(keep) else keep) if k} | {os.getpid()}
    safe = set()
    for k in keep_ids:                       # 지킬 것: 나·지금 것 + 그 윗대(파이썬 실행기)와 아랫대(WebView2 등)
        x, seen = k, set()
        while x and x not in seen:
            seen.add(x); safe.add(x); x = parent.get(x)
    kids = {}
    for c, p in parent.items():
        kids.setdefault(p, []).append(c)
    stack = list(keep_ids)
    while stack:
        x = stack.pop()
        for c in kids.get(x, []):
            if c not in safe:
                safe.add(c); stack.append(c)
    n = 0
    for pid in sorted(match - safe):
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=10,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            n += 1
        except Exception:
            pass
    return n



def _wait_webview_free(marker, limit=10.0):
    """예전 재생기의 WebView2(msedgewebview2)가 같은 저장 폴더를 아직 쥐고 있으면 놓을 때까지 잠깐 기다림.
    쥐고 있는 동안 새 창을 만들면 WebView2 가 한참(1분 넘게) 안 떠서 그 모니터 배경이 안 나왔음"""
    if os.name != "nt":
        return 0.0
    import subprocess
    ps = ("Get-CimInstance Win32_Process -Filter \"Name='msedgewebview2.exe'\" | "
          "Where-Object { $_.CommandLine -like '*%s*' } | Measure-Object | ForEach-Object { $_.Count }" % marker)
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=15,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        except Exception:
            return time.time() - t0
        if not out.isdigit() or int(out) == 0:
            break
        time.sleep(0.5)
    return time.time() - t0

def _pid_alive(pid):
    """그 프로그램이 아직 살아 있나 (윈도우: 핸들로 확인 · 그 밖: 신호 0)"""
    try:
        pid = int(pid)
    except Exception:
        return True
    if pid <= 0:
        return True
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x00100000 | 0x1000, False, pid)      # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            return k.WaitForSingleObject(h, 0) == 0x102          # WAIT_TIMEOUT = 아직 안 끝남
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False

def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + str(msg) + "\n")
    except Exception:
        pass


def say(obj):
    try:
        sys.stdout.write(json.dumps(obj, ensure_ascii=True) + "\n"); sys.stdout.flush()
    except Exception:
        pass


# ── 파일은 file:// 대신 이 PC 안에서만 쓰는 작은 웹 서버로 넘김 ──
# file:// 로는 이름에 일본어 괄호 같은 글자가 들어간 동영상을 브라우저가 못 여는 경우가 있었고,
# 웹 배경도 자기 폴더 파일을 자유롭게 읽어야 해서. 127.0.0.1 에만 열고, 틀기로 한 폴더만 내보냄.
class _Files:
    def __init__(self):
        self.dirs = {}           # 키 → 폴더
        self.status = {}         # 모니터 키 → (받은 시각, {rs, e, t, vw, diag})
        self.pkgs = {}           # 키 → (scene.pkg 경로, {안 파일 이름: (위치, 크기)})
        self.port = 0
        self.lock = threading.Lock()

    def start(self):
        import http.server
        import socketserver
        files = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_HEAD(self):
                self.serve(head=True)

            def do_GET(self):
                self.serve()

            def serve(self, head=False):
                import mimetypes
                if self.path.startswith("/st?"):            # 배경 페이지가 보내는 상태 (동영상 재생 중인지)
                    q = urllib.parse.parse_qs(self.path[4:])
                    try:
                        files.status[q.get("k", [""])[0]] = (time.time(), json.loads(q.get("s", ["{}"])[0]))
                    except Exception:
                        pass
                    self.send_response(204); self.end_headers()
                    return
                parts = urllib.parse.unquote(self.path.split("?", 1)[0]).lstrip("/").split("/", 2)
                if len(parts) == 3 and parts[0] == "k" and parts[1] in files.pkgs:       # 장면 배경 scene.pkg 안 파일
                    data = files.pkg_read(parts[1], parts[2])
                    if data is None:
                        return self.send_error(404)
                    self.send_response(200)
                    self.send_header("Content-Type", mimetypes.guess_type(parts[2])[0] or "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.end_headers()
                    if not head:
                        try:
                            self.wfile.write(data)
                        except (ConnectionError, OSError):
                            pass
                    return
                if len(parts) < 3 or parts[0] != "d" or parts[1] not in files.dirs:
                    return self.send_error(404)
                root = os.path.realpath(files.dirs[parts[1]])
                fp = os.path.realpath(os.path.join(root, parts[2]))
                if not (fp == root or fp.startswith(root + os.sep)) or not os.path.isfile(fp):
                    return self.send_error(404)
                size = os.path.getsize(fp)
                ctype = mimetypes.guess_type(fp)[0] or "application/octet-stream"
                start, end = 0, size - 1
                rng = self.headers.get("Range")
                if rng and rng.startswith("bytes="):
                    a, _, b = rng[6:].split(",")[0].partition("-")
                    try:
                        if a:
                            start = int(a); end = int(b) if b else size - 1
                        else:
                            start = max(0, size - int(b))
                    except ValueError:
                        pass
                    end = min(end, size - 1)
                    if start > end:
                        self.send_response(416); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers(); return
                    self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                else:
                    self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(end - start + 1))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                if head:
                    return
                try:
                    with open(fp, "rb") as f:
                        f.seek(start); left = end - start + 1
                        while left > 0:
                            buf = f.read(min(1 << 20, left))
                            if not buf:
                                break
                            self.wfile.write(buf); left -= len(buf)
                except (ConnectionError, OSError):
                    pass

        class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True
            allow_reuse_address = False
        srv = None
        for port in (47811, 47812, 47813, 0):     # 되도록 같은 주소 (웹 배경이 저장해 둔 값이 껐다 켜도 남게)
            try:
                srv = S(("127.0.0.1", port), H)
                break
            except OSError:
                continue
        self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        log(f"files http://127.0.0.1:{self.port}")

    def pkg_url(self, path):
        """scene.pkg 를 열어 목록을 읽고 → 그 안 파일을 주는 주소 앞부분"""
        import struct
        if not self.port:
            self.start()
        key = "p" + hashlib.md5(os.path.normcase(os.path.abspath(path)).encode("utf-8")).hexdigest()[:12]
        if key not in self.pkgs:
            ents = {}
            with open(path, "rb") as f:
                n = struct.unpack("<I", f.read(4))[0]; f.read(n)
                cnt = struct.unpack("<I", f.read(4))[0]
                raw = []
                for _ in range(cnt):
                    ln = struct.unpack("<I", f.read(4))[0]
                    name = f.read(ln).decode("utf-8", "replace")
                    off, size = struct.unpack("<II", f.read(8))
                    raw.append((name, off, size))
                base = f.tell()
            for name, off, size in raw:
                ents[name.replace("\\", "/")] = (base + off, size)
            with self.lock:
                self.pkgs[key] = (path, ents)
        return f"http://127.0.0.1:{self.port}/k/{key}"

    def pkg_read(self, key, inner):
        path, ents = self.pkgs[key]
        e = ents.get(inner)
        if not e:
            return None
        with open(path, "rb") as f:
            f.seek(e[0]); return f.read(e[1])

    def dir_url(self, d):
        if not self.port:
            self.start()
        d = os.path.abspath(d)
        key = hashlib.md5(os.path.normcase(d).encode("utf-8")).hexdigest()[:12]
        with self.lock:
            self.dirs[key] = d
        return f"http://127.0.0.1:{self.port}/d/{key}"

    def url(self, path):
        if not self.port:
            try:
                self.start()
            except Exception as e:
                log(f"files {e}")
                return Path(path).resolve().as_uri()
        d, name = os.path.split(os.path.abspath(path))
        key = hashlib.md5(os.path.normcase(d).encode("utf-8")).hexdigest()[:12]
        with self.lock:
            self.dirs[key] = d
        return f"http://127.0.0.1:{self.port}/d/{key}/" + urllib.parse.quote(name)


FILES = _Files()


def file_url(p):
    return FILES.url(p)


# 월페이퍼 엔진 웹 배경이 찾는 함수들을 흉내 (설정값 넘기기 · 음악 막대 · 일시정지 알림)
WE_SHIM = r"""
(function(){
 if(window.__mbShim)return; window.__mbShim=true;
 window.__mbAudio=[];
 window.wallpaperRegisterAudioListener=function(cb){window.__mbAudio.push(cb)};
 window.wallpaperRegisterMediaStatusListener=function(){};window.wallpaperRegisterMediaPropertiesListener=function(){};
 window.wallpaperRegisterMediaThumbnailListener=function(){};window.wallpaperRegisterMediaPlaybackListener=function(){};
 window.wallpaperRegisterMediaTimelineListener=function(){};
 window.__mbProps=function(p){try{var l=window.wallpaperPropertyListener;if(l&&l.applyUserProperties)l.applyUserProperties(p);
   if(l&&l.applyGeneralProperties)l.applyGeneralProperties({fps:window.__mbFps||60});}catch(e){console.log(e)}};
 var rAF=window.requestAnimationFrame.bind(window),cAF=window.cancelAnimationFrame.bind(window),q=[],ids={},seq=0,pumping=false,last=0;
 window.__mbHold=false;window.__mbFps=window.__mbFps||0;
 function pump(t){pumping=false;if(window.__mbHold)return;                       // 멈춤 동안은 그리기 반복을 붙잡아 둠
   var f=window.__mbFps;if(f>0&&t-last<1000/f-2){pumping=true;rAF(pump);return}  // 초당 그리는 횟수 제한 (모자라면 다음 화면 갱신까지 기다림)
   last=t;var cur=q;q=[];cur.forEach(function(e){delete ids[e.id];if(!e.x){try{e.cb(t)}catch(err){console.error(err)}}})}
 function kick(){if(!pumping&&q.length&&!window.__mbHold){pumping=true;rAF(pump)}}
 window.requestAnimationFrame=function(cb){var e={cb:cb,id:++seq};q.push(e);ids[e.id]=e;kick();return e.id};
 window.cancelAnimationFrame=function(id){var e=ids[id];if(e){e.x=true;delete ids[id]}};
 window.__mbSetFps=function(f){window.__mbFps=+f||0;try{var l=window.wallpaperPropertyListener;if(l&&l.applyGeneralProperties)l.applyGeneralProperties({fps:window.__mbFps||60})}catch(e){}};
 window.__mbPause=function(on){window.__mbHold=!!on;try{var l=window.wallpaperPropertyListener;if(l&&l.setPaused)l.setPaused(on);}catch(e){}
   document.querySelectorAll('video,audio').forEach(function(v){on?v.pause():v.play().catch(function(){})});
   try{document.getAnimations().forEach(function(a){on?a.pause():a.play()})}catch(e){}
   if(!on)kick()};
 window.__mbVolume=function(v){document.querySelectorAll('video,audio').forEach(function(m){m.volume=v/100;m.muted=v<=0})};
 window.__mbMouse=function(type,x,y,btn){var r=window.devicePixelRatio||1;x=x/r;y=y/r;
   var el=document.elementFromPoint(x,y)||document.body;var o={clientX:x,clientY:y,screenX:x,screenY:y,bubbles:true,cancelable:true,button:btn||0,buttons:type=='mousedown'?1:0,view:window};
   try{el.dispatchEvent(new MouseEvent(type,o));if(type=='mousedown'||type=='mouseup'||type=='mousemove')el.dispatchEvent(new PointerEvent(type.replace('mouse','pointer'),o));}catch(e){}};
 setInterval(function(){if(!window.__mbAudio.length||window.__mbHold)return;var a=new Array(128).fill(0);window.__mbAudio.forEach(function(cb){try{cb(a)}catch(e){}})},33);
})();
"""


def media_page(item, fit, volume, speed, scheme="http", key=""):
    """동영상·그림·GIF 를 꽉 채워 보여 주는 작은 페이지 (임시 파일).
    scheme: "http" = 펫 안 작은 웹 서버로 (기본), "file" = file:// 로 (http 가 안 될 때 한 번 더 시도)"""
    t = item.get("type")
    furl = file_url if scheme == "http" else (lambda x: Path(x).resolve().as_uri())
    src = html.escape(furl(item["path"]) if item.get("path") else (furl(item["preview"]) if item.get("preview") else ""), quote=True)
    fitcss = {"cover": "cover", "contain": "contain", "fill": "fill", "center": "none"}.get(fit, "cover")
    if t == "video":
        pv = html.escape(furl(item["preview"]), quote=True) if item.get("preview") else ""
        body = (f'<video id="v" src="{src}" poster="{pv}" autoplay loop playsinline {"muted" if volume <= 0 else ""}></video>'
                f'<img id="p" src="{pv}" style="display:none">'
                f'<script>var v=document.getElementById("v");v.volume={max(0, min(100, volume)) / 100};v.playbackRate={speed};'
                'v.addEventListener("error",function(){'
                # 왜 못 트는지 기록용: 파일이 받아지는지 · 이 형식을 틀 수 있다고 하는지
                'try{window.__diag="type mp4:"+v.canPlayType("video/mp4")+" h264:"+v.canPlayType(\'video/mp4; codecs="avc1.640028"\')'
                '+" hevc:"+v.canPlayType(\'video/mp4; codecs="hvc1.1.6.L150.B0"\')+" webm:"+v.canPlayType("video/webm");'
                'fetch(v.currentSrc||v.src,{headers:{Range:"bytes=0-15"}}).then(function(r){window.__diag+=" fetch "+r.status+" "+r.headers.get("content-type")})'
                '.catch(function(e){window.__diag+=" fetch-fail "+e})}catch(e){};'
                'if(document.getElementById("p").src){v.style.display="none";document.getElementById("p").style.display="block"}});'
                'v.play().catch(function(){v.muted=true;v.play().catch(function(){})});'
                # 멈추라고 한 게 아닌데 멈춰 있으면 다시 틂 (브라우저가 '안 보이는 창'이라고 멈추는 경우)
                'window.__mbHold=false;window.__mbPause=function(o){window.__mbHold=o;o?v.pause():v.play().catch(function(){})};'
                'setInterval(function(){if(!window.__mbHold&&v.paused&&v.readyState>=2&&!v.error){'
                'v.play().catch(function(){v.muted=true;v.play().catch(function(){})})}},1000);'
                # 1.5초마다 재생기에게 상태 알림 (evaluate_js 로 묻지 않음 — 그게 가끔 영영 안 돌아와서 재생기가 굳었음)
                f'setInterval(function(){{try{{(new Image()).src="http://127.0.0.1:{FILES.port}/st?k={urllib.parse.quote(key)}&s="'
                '+encodeURIComponent(JSON.stringify({rs:v.readyState,e:v.error&&v.error.code,t:v.currentTime,vw:v.videoWidth,'
                'p:v.paused,diag:window.__diag||""}))+"&r="+Math.random()}catch(e){}},1500);</script>')
    else:
        body = f'<img src="{src}">'
    doc = ("<!DOCTYPE html><html><head><meta charset='utf-8'><style>html,body{margin:0;height:100%;background:#000;overflow:hidden}"
            f"video,img{{width:100%;height:100%;object-fit:{fitcss};display:block}}</style></head><body>{body}</body></html>")
    d = os.path.join(os.environ.get("TEMP") or "/tmp", "minibuddies_wall")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f"page_{abs(hash((item.get('id'), fit, volume, speed, scheme, key))) % 10**9}.html")
    open(p, "w", encoding="utf-8").write(doc)
    return file_url(p)


def scene_page(item):
    """장면 배경 그리기 페이지 주소 (minibuddies/wallpaper/scene_player.html)"""
    player = os.path.join(os.path.dirname(os.path.abspath(__file__)), "minibuddies", "wallpaper", "scene_player.html")
    base = FILES.pkg_url(os.path.join(item["folder"], "scene.pkg"))
    fb = FILES.url(item["preview"]) if item.get("preview") else ""
    # 효과 셰이더·기본 그림: 펫 폴더 안 부품 → 없으면(아직 안 가져왔으면) 이 PC 월페이퍼 엔진 assets 폴더
    assets = ""
    own = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wallpapers", ".engine_assets")
    if os.path.isfile(os.path.join(own, "VERSION")):          # 펫 안에 가져온 부품이 있으면 그것만 씀 (엔진 없어도 됨)
        assets = FILES.dir_url(own)
    p = "" if assets else os.path.abspath(item["folder"])
    for _ in range(6 if p else 0):
        p = os.path.dirname(p)
        if os.path.basename(p).lower() == "steamapps":
            a = os.path.join(p, "common", "wallpaper_engine", "assets")
            if os.path.isdir(a):
                assets = FILES.dir_url(a)
            break
    return (FILES.url(player) + "?pkg=" + urllib.parse.quote(base, safe="") + "&assets=" + urllib.parse.quote(assets, safe="")
            + "&fb=" + urllib.parse.quote(fb, safe=""))


def js_fire(w, code):
    """기다리지 않고 페이지에 JS 보내기. 창마다 줄 하나 — 하나가 굳어도 재생기 전체는 안 굳음"""
    if hasattr(w, "run_js"):
        try:
            return w.run_js(code)
        except Exception:
            pass
    q = getattr(w, "_mb_q", None)
    if q is None:
        q = w._mb_q = queue.Queue()

        def run():
            while True:
                c = q.get()
                try:
                    w.evaluate_js(c)
                except Exception:
                    pass
        threading.Thread(target=run, daemon=True).start()
    if q.qsize() < 30:                    # 굳어 있으면 쌓지 않음
        q.put(code)


class Host:
    def __init__(self, webview):
        self.wv = webview
        self.wins = {}           # 모니터 이름 → {"w": window, "item": ..., "rect": ..., "hwnd": ...}
        self.mouse = False
        self.fps = 30            # 웹·장면 배경 초당 그리기 (펫 설정 wallpaper.fps, 0 = 제한 없음)
        self.q = queue.Queue()
        self.pending = {}        # 모니터 → 마지막 set 명령 (빨리 여러 번 눌러도 마지막 것만 틂)
        self.plock = threading.Lock()
        self.reloads = {}        # 모니터 → 소식 없어서 다시 불러온 횟수 (새로 고르면 0)

    def rect_of(self, mon):
        ms = dw.monitors()
        if mon == "*span*":
            if not ms:
                return None
            return (min(m["rect"][0] for m in ms), min(m["rect"][1] for m in ms),
                    max(m["rect"][2] for m in ms), max(m["rect"][3] for m in ms))
        for m in ms:
            if m["name"] == mon:
                return m["rect"]
        return None

    @staticmethod
    def alive(slot):
        if not slot or slot.get("w") is None:
            return False
        h = slot.get("hwnd")
        if h:
            return dw.is_window(h) if dw.WIN else True
        return time.time() - slot.get("born", 0) < 10          # 아직 뜨는 중

    def drop(self, mon):
        slot = self.wins.pop(mon, None)
        if slot and slot.get("w") is not None:
            try:
                slot["w"].destroy()
            except Exception:
                pass

    def window(self, mon, rect):
        slot = self.wins.get(mon)
        if slot and self.alive(slot) and slot["rect"] == rect:
            return slot
        if slot:
            log(f"window {mon} 다시 만듦 (죽었거나 자리 바뀜)")
            self.drop(mon)
        l, t, r, b = rect
        # 화면 밖에서 만들고 아이콘 뒤에 붙일 때(dw.attach) 제자리로 옮김 — 제자리에서 만들면 붙기 전 잠깐 검은 창이 화면 전체를 가림
        w = self.wv.create_window(f"minibuddies-wall {mon}", html="<body style='background:#000'></body>", x=-32000, y=-32000,
                                  width=r - l, height=b - t, frameless=True, easy_drag=False, focus=False,
                                  background_color="#000000")
        slot = {"w": w, "item": None, "rect": rect, "hwnd": None, "ready": threading.Event(), "born": time.time()}
        self.wins[mon] = slot

        def shown():
            # '떴다' 신호를 기다림. 예전엔 events.shown 에 함수를 달아 뒀는데, 창이 먼저 떠 버리면 그 함수가 영영 안 불려서
            # 20초 헛기다린 뒤 다시 만들었음 (켤 때마다 배경이 20~40초 늦던 원인). wait 은 이미 뜬 뒤에 불러도 바로 지나감
            try:
                w.events.shown.wait(20)
            except Exception as e:
                log(f"window {mon} shown.wait {e}")
            for _ in range(80):
                h = self.hwnd_of(w, mon)
                if h:
                    slot["hwnd"] = h
                    ok = dw.attach(h, rect)
                    log(f"attach {mon} hwnd={h} ok={ok} got={dw.window_rect(h)} {time.time() - slot['born']:.1f}초")
                    break
                time.sleep(0.1)
            slot["ready"].set()
            if self.wins.get(mon) is not slot:          # 늦게 뜬 창: 이미 버리고 새로 만든 뒤면 닫음 (안 닫으면 숨은 채로 계속 그림)
                log(f"window {mon} 늦게 뜬 창 닫음")
                try:
                    w.destroy()
                except Exception:
                    pass
        threading.Thread(target=shown, daemon=True).start()
        w.events.loaded += lambda: threading.Thread(target=self.after_load, args=(mon, w), daemon=True).start()
        return slot

    @staticmethod
    def hwnd_of(w, mon):
        try:
            h = int(w.native.Handle.ToInt64())
            if h:
                return h
        except Exception:
            pass
        if dw.WIN:
            return dw.user32.FindWindowW(None, f"minibuddies-wall {mon}") or None
        return None

    def after_load(self, mon, w):
        slot = self.wins.get(mon)
        if not slot or slot.get("w") is not w or not slot.get("item"):
            return
        it = slot["item"]
        if it.get("type") in ("web", "scene"):
            try:
                js_fire(w, "window.__mbFps=%d" % self.fps)
                js_fire(w, WE_SHIM)
                props = {k: {"value": v} for k, v in (slot.get("props") or {}).items()}
                if props:
                    js_fire(w, "window.__mbProps(%s)" % json.dumps(props))
                js_fire(w, "window.__mbVolume(%d)" % int(slot.get("volume", 0)))
            except Exception as e:
                log(f"after_load {e}")
        slot["checked"] = time.time()

    def set(self, c, retry=True):
        mon, item = c["mon"], c["item"]
        if "fps" in c:
            self.fps = max(0, int(c.get("fps") or 0))
        log(f"set {mon} {item.get('type')} {item.get('title')}")
        rect = self.rect_of(mon)
        if not rect:
            return say({"ok": False, "mon": mon, "why": "모니터 없음"})
        if mon == "*span*":                     # 이어서 한 장: 모니터마다 창은 닫고 큰 창 하나
            for k in [k for k in self.wins if k != "*span*"]:
                self.off(k, refresh=False)
        else:
            self.off("*span*", refresh=False)
        slot = self.window(mon, rect)
        if not slot["ready"].wait(20 if retry else 35):     # 펫 켜질 때는 다른 일(그림 읽기 등)로 느려서 창 뜨는 데 8초 넘게 걸리기도 함
            log(f"set {mon} 창이 안 떠서 다시")
            self.drop(mon)
            if retry:
                return self.set(c, retry=False)
            return say({"ok": False, "mon": mon, "why": "창이 안 떠요"})
        slot.update(item=item, props=c.get("props") or {}, volume=int(c.get("volume", 0)), cmd=c, bad=False,
                    checked=0, loaded_at=time.time(), scheme="http", logged=False, silent=False)
        t = item.get("type")
        try:
            if t == "web" and item.get("path"):
                url = file_url(item["path"])
            elif t in ("video", "image", "gif"):
                url = media_page(item, c.get("fit", "cover"), int(c.get("volume", 0)), float(c.get("speed", 1)), key=mon)
            elif t == "scene" and item.get("folder") and os.path.exists(os.path.join(item["folder"], "scene.pkg")):
                url = scene_page(item)                 # 장면: 펫이 scene.pkg 를 읽어 층을 겹쳐 그림
            else:                               # 앱 등: 미리보기 그림으로 대신 (원본 비율, 자르거나 늘이지 않음)
                prev = dict(item, type="gif" if item.get("preview", "").lower().endswith(".gif") else "image",
                            path=item.get("preview") or "")
                url = media_page(prev, "contain", 0, 1, key=mon)
            slot["w"].load_url(url)
            if slot.get("hwnd") and dw.parent_of(slot["hwnd"]) != dw.worker_w():
                dw.attach(slot["hwnd"], rect)
            say({"ok": True, "mon": mon, "id": item.get("id")})
        except Exception as e:
            log(f"set {mon} {e}".splitlines()[0])
            self.drop(mon)
            if retry:
                return self.set(c, retry=False)
            say({"ok": False, "mon": mon, "why": str(e).splitlines()[0]})

    def off(self, mon, refresh=True):
        with self.plock:
            self.pending.pop(mon, None)
        self.drop(mon)
        if refresh and not self.wins:
            dw.refresh_desktop()

    def js(self, mon, code):
        for k, slot in list(self.wins.items()):
            if mon in (None, k) and slot.get("w") is not None and self.alive(slot):
                try:
                    js_fire(slot["w"], code)
                except Exception:
                    pass

    def pause(self, mon, on):
        self.js(mon, "(window.__mbPause||function(o){document.querySelectorAll('video').forEach(function(v){o?v.pause():v.play()})})(%s)"
                % ("true" if on else "false"))

    def volume(self, mon, v):
        self.js(mon, "(window.__mbVolume||function(v){document.querySelectorAll('video').forEach(function(m){m.volume=v/100;m.muted=v<=0})})(%d)" % int(v))

    # ── 2초마다: 창이 죽었으면 다시 띄움 · 붙은 자리가 바뀌었으면 다시 붙임 · 동영상을 못 틀면 알림 ──
    def watch(self):
        pet = os.environ.get("MB_PET_PID", "0")
        while True:
            time.sleep(2)
            if not _pid_alive(pet):            # 펫이 꺼졌으면 나도 끔
                log("펫이 꺼져서 재생기도 끔")
                self.hard_exit(0)
                return
            try:
                self.watch_once()
            except Exception as e:             # 지켜보기가 죽으면 복구도 안 되니 절대 안 멈추게
                log(f"watch 오류 {type(e).__name__}: {e}")

    def watch_once(self):
        if True:
            for mon, slot in list(self.wins.items()):
                if not slot.get("item") or not slot["ready"].is_set():
                    continue
                if not self.alive(slot):
                    log(f"watch {mon} 창이 사라져서 다시 틂")
                    self.drop(mon)
                    self.queue_set(slot["cmd"])
                    continue
                if dw.WIN and slot.get("hwnd"):
                    ww = dw.worker_w()
                    if ww and dw.parent_of(slot["hwnd"]) != ww:
                        log(f"watch {mon} 다시 붙임")
                        dw.attach(slot["hwnd"], slot["rect"])
                    ours = {int(x["hwnd"]) for x in self.wins.values() if x.get("hwnd")}
                    if dw.above_siblings(slot["hwnd"], ours):
                        log(f"watch {mon} 다른 배경 창보다 앞으로")
                it = slot["item"]
                if it.get("type") == "video" and not slot.get("bad") and time.time() - slot.get("loaded_at", 0) > 3:
                    got, v = FILES.status.get(mon, (0, None))
                    if got < slot.get("loaded_at", 0):
                        v = None                      # 아직 새 페이지 소식 없음
                    if v is None:
                        n = self.reloads.get(mon, 0)
                        if time.time() - slot.get("loaded_at", 0) > 15 and not slot.get("silent") and n < 2:
                            slot["silent"] = True     # 15초 동안 소식이 없으면 페이지를 다시 불러 봄 (두 번까지)
                            self.reloads[mon] = n + 1
                            log(f"watch {mon} 페이지 소식 없음 → 다시 불러옴")
                            self.drop(mon)
                            self.queue_set(slot["cmd"])
                        continue
                    if v.get("e"):
                        c = slot.get("cmd") or {}
                        log(f"bad {mon} {slot.get('scheme', 'http')} {it.get('title')} {v} path={it.get('path')!r}")
                        if slot.get("scheme", "http") == "http" and it.get("path"):
                            slot["scheme"] = "file"; slot["loaded_at"] = time.time()     # 다른 방법으로 한 번 더
                            try:
                                slot["w"].load_url(media_page(it, c.get("fit", "cover"), int(c.get("volume", 0)),
                                                              float(c.get("speed", 1)), scheme="file", key=mon))
                            except Exception as e:
                                log(f"retry {e}")
                            continue
                        slot["bad"] = True
                        say({"bad": it.get("id"), "mon": mon, "code": v.get("e")})
                    elif not slot.get("logged"):
                        slot["logged"] = True
                        log(f"page {mon} {it.get('title')} {v}")

    def queue_set(self, c, user=False):
        if user:
            self.reloads.pop(c["mon"], None)
        with self.plock:
            self.pending[c["mon"]] = c
        self.q.put(("set", c["mon"]))

    # 바탕화면 클릭·마우스 움직임을 웹 배경에 넘겨주기 (펫·다른 창 위는 빼고 바탕화면 위만)
    def mouse_loop(self):
        if not dw.WIN:
            return
        import ctypes
        from ctypes import wintypes
        u = dw.user32
        u.WindowFromPoint.restype = wintypes.HWND
        last, down = None, False
        while True:
            time.sleep(1 / 30)
            if not self.mouse:
                continue
            pt = wintypes.POINT(); u.GetCursorPos(ctypes.byref(pt))
            h = u.WindowFromPoint(pt)
            cls = ctypes.create_unicode_buffer(64); u.GetClassNameW(h, cls, 64)
            if cls.value not in ("SysListView32", "WorkerW", "Progman", "SHELLDLL_DefView"):
                continue
            for mon, slot in list(self.wins.items()):
                l, t, r, b = slot["rect"]
                if not (l <= pt.x < r and t <= pt.y < b) or not slot.get("item") or slot["item"].get("type") not in ("web", "scene"):
                    continue
                x, y = pt.x - l, pt.y - t
                pressed = bool(u.GetAsyncKeyState(0x01) & 0x8000)
                calls = []
                if (x, y) != last:
                    calls.append(("mousemove", x, y))
                if pressed and not down:
                    calls.append(("mousedown", x, y))
                if not pressed and down:
                    calls += [("mouseup", x, y), ("click", x, y)]
                for ty, xx, yy in calls:
                    try:
                        js_fire(slot["w"], "window.__mbMouse&&window.__mbMouse('%s',%d,%d,0)" % (ty, xx, yy))
                    except Exception:
                        pass
                last, down = (x, y), pressed

    def read_loop(self):
        """표준 입력은 계속 읽기만 (펫이 명령 보내다 막히지 않게). 실제 일은 work 가"""
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                c = json.loads(line)
            except Exception:
                continue
            cmd = c.get("cmd")
            if cmd == "set":
                self.queue_set(c, user=True)
            elif cmd == "mouse":
                self.mouse = bool(c.get("on"))
            elif cmd == "fps":                  # 웹·장면 배경 초당 그리기 횟수 (0 = 제한 없음)
                self.fps = max(0, int(c.get("value") or 0))
                self.js(None, "window.__mbSetFps&&window.__mbSetFps(%d)" % self.fps)
            elif cmd == "quit":
                break
            elif cmd == "off":                  # 끄기는 바로 (틀기 일꾼이 막혀 있어도 꺼지게)
                threading.Thread(target=self.off, args=(c.get("mon"),), daemon=True).start()
            else:
                self.q.put((cmd, c))
        self.q.put(("quit", None))
        self.hard_exit(4)

    def hard_exit(self, after):
        """정리하다 막혀도 몇 초 뒤엔 무조건 끝냄 (펫이 꺼졌는데 배경만 남지 않게)"""
        def bye():
            time.sleep(after)
            try:
                for k in list(self.wins):
                    self.drop(k)
                dw.refresh_desktop()
            except Exception:
                pass
            os._exit(0)
        threading.Thread(target=bye, daemon=True).start()

    def work(self):
        while True:
            cmd, c = self.q.get()
            try:
                if cmd == "set":
                    with self.plock:
                        sc = self.pending.pop(c, None)
                    if sc:
                        self.set(sc)
                elif cmd == "pause":
                    self.pause(c.get("mon"), bool(c.get("on")))
                elif cmd == "volume":
                    self.volume(c.get("mon"), c.get("value", 0))
                elif cmd == "off":
                    self.off(c.get("mon"))
                elif cmd == "quit":
                    break
            except Exception as e:
                log(f"{cmd}: {str(e).splitlines()[0] if str(e) else e}")
        for k in list(self.wins):
            self.drop(k)
        dw.refresh_desktop()
        os._exit(0)

    def loop(self):
        try:
            FILES.start()
        except Exception as e:
            log(f"files {e}")
        threading.Thread(target=self.mouse_loop, daemon=True).start()
        threading.Thread(target=self.read_loop, daemon=True).start()
        threading.Thread(target=self.watch, daemon=True).start()
        say({"ready": True})
        self.work()


def main():
    # 펫과 주고받는 줄은 UTF-8. 윈도우 기본(한국어 cp949)으로 읽으면 한글·일본어 파일 이름이 깨져서 그 파일을 못 찾았음
    for st in (sys.stdin, sys.stdout):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    dw.dpi_aware()
    # 웹 배경이 자기 폴더 파일을 읽고, 동영상이 소리와 함께 바로 재생되게
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
                          "--allow-file-access-from-files --autoplay-policy=no-user-gesture-required "
                          # 바탕화면 아이콘 뒤에 붙은 창을 '가려진 창'으로 보고 동영상을 멈추는 걸 막음
                          "--disable-features=msSmartScreenProtection,CalculateNativeWinOcclusion "
                          "--disable-backgrounding-occluded-windows --disable-renderer-backgrounding "
                          "--disable-background-media-suspend --disable-background-timer-throttling "
                          "--enable-features=PlatformHEVCDecoderSupport "
                          # 메모리: 모니터마다 따로 뜨던 그리기 프로그램을 하나로 (배경은 모니터마다 그대로 다르게 틀 수 있음)
                          "--renderer-process-limit=1 --disable-extensions --disable-component-update --disable-sync "
                          "--disable-background-networking")
    _sweep_others("wallpaper_host.py")              # 예전 펫이 남긴 재생기가 있으면 정리 (끄기가 안 먹던 원인)
    waited = _wait_webview_free("wallweb")          # 다시 시작할 때: 예전 재생기의 WebView2 가 다 꺼진 뒤에 창 만들기
    if waited > 1:
        log(f"예전 재생기 WebView2 꺼지길 {waited:.1f}초 기다림")
    import webview
    h = Host(webview)
    # pywebview 는 창이 하나 있어야 시작 → 보이지 않는 작은 창
    webview.create_window("minibuddies-wall-keeper", html="", width=1, height=1, x=-32000, y=-32000, hidden=True)
    kw = dict(private_mode=False, storage_path=os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "DesktopPet", "wallweb"))
    if sys.platform == "win32":
        kw["gui"] = "edgechromium"
    webview.start(h.loop, **kw)


if __name__ == "__main__":
    main()
