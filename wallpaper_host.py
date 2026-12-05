"""꼬마 친구들 배경화면 재생기 — 펫이 따로 띄우는 프로세스.

모니터마다 작은 브라우저 창(pywebview, 윈도우는 Edge WebView2)을 바탕화면 아이콘 뒤에 붙여서
동영상 · 그림 · GIF · 웹 배경을 틀어요. 월페이퍼 엔진이 없어도 돼요.
펫이 표준 입력으로 한 줄에 JSON 하나씩 명령을 보냄:
  {"cmd": "set", "mon": "\\\\.\\DISPLAY1" | "*span*", "item": {...}, "fit": "cover", "volume": 0, "speed": 1, "props": {...}}
  {"cmd": "pause", "mon": ..., "on": true} · {"cmd": "volume", "mon": ..., "value": 30} · {"cmd": "off", "mon": ...}
  {"cmd": "mouse", "on": true} · {"cmd": "quit"}
"""

import json
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from minibuddies.wallpaper import desktop_win as dw  # noqa: E402

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wallpaper_host.log")   # 펫 폴더 (문제 찾을 때 보기 쉽게)


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%H:%M:%S ") + str(msg) + "\n")
    except Exception:
        pass


def say(obj):
    try:
        sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n"); sys.stdout.flush()
    except Exception:
        pass


def file_url(p):
    return Path(p).resolve().as_uri()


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
   if(l&&l.applyGeneralProperties)l.applyGeneralProperties({fps:60});}catch(e){console.log(e)}};
 window.__mbPause=function(on){try{var l=window.wallpaperPropertyListener;if(l&&l.setPaused)l.setPaused(on);}catch(e){}
   document.querySelectorAll('video,audio').forEach(function(v){on?v.pause():v.play().catch(function(){})})};
 window.__mbVolume=function(v){document.querySelectorAll('video,audio').forEach(function(m){m.volume=v/100;m.muted=v<=0})};
 window.__mbMouse=function(type,x,y,btn){var r=window.devicePixelRatio||1;x=x/r;y=y/r;
   var el=document.elementFromPoint(x,y)||document.body;var o={clientX:x,clientY:y,screenX:x,screenY:y,bubbles:true,cancelable:true,button:btn||0,buttons:type=='mousedown'?1:0,view:window};
   try{el.dispatchEvent(new MouseEvent(type,o));if(type=='mousedown'||type=='mouseup'||type=='mousemove')el.dispatchEvent(new PointerEvent(type.replace('mouse','pointer'),o));}catch(e){}};
 setInterval(function(){if(!window.__mbAudio.length)return;var a=new Array(128).fill(0);window.__mbAudio.forEach(function(cb){try{cb(a)}catch(e){}})},33);
})();
"""


def media_page(item, fit, volume, speed):
    """동영상·그림·GIF 를 꽉 채워 보여 주는 작은 페이지 (임시 파일)"""
    t = item.get("type")
    src = file_url(item["path"]) if item.get("path") else (file_url(item["preview"]) if item.get("preview") else "")
    fitcss = {"cover": "cover", "contain": "contain", "fill": "fill", "center": "none"}.get(fit, "cover")
    if t == "video":
        body = (f'<video id="v" src="{src}" autoplay loop playsinline {"muted" if volume <= 0 else ""}></video>'
                f'<script>var v=document.getElementById("v");v.volume={max(0, min(100, volume)) / 100};v.playbackRate={speed};'
                'v.play().catch(function(){v.muted=true;v.play()});</script>')
    else:
        body = f'<img src="{src}">'
    html = ("<!DOCTYPE html><html><head><meta charset='utf-8'><style>html,body{margin:0;height:100%;background:#000;overflow:hidden}"
            f"video,img{{width:100%;height:100%;object-fit:{fitcss};display:block}}</style></head><body>{body}</body></html>")
    d = os.path.join(os.environ.get("TEMP") or "/tmp", "minibuddies_wall")
    os.makedirs(d, exist_ok=True)
    p = os.path.join(d, f"page_{abs(hash((item.get('id'), fit, volume, speed))) % 10**9}.html")
    open(p, "w", encoding="utf-8").write(html)
    return file_url(p)


class Host:
    def __init__(self, webview):
        self.wv = webview
        self.wins = {}           # 모니터 이름 → {"w": window, "item": ..., "rect": ...}
        self.mouse = False
        self.lock = threading.Lock()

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

    def window(self, mon, rect):
        slot = self.wins.get(mon)
        if slot and slot["w"] is not None:
            return slot
        l, t, r, b = rect
        w = self.wv.create_window(f"minibuddies-wall {mon}", html="<body style='background:#000'></body>", x=l, y=t,
                                  width=r - l, height=b - t, frameless=True, easy_drag=False, focus=False,
                                  background_color="#000000")
        slot = {"w": w, "item": None, "rect": rect, "hwnd": None, "ready": threading.Event()}
        self.wins[mon] = slot

        def shown():
            for _ in range(50):
                h = self.hwnd_of(w, mon)
                if h:
                    slot["hwnd"] = h
                    ok = dw.attach(h, rect)
                    log(f"attach {mon} hwnd={h} ok={ok} want={rect} got={dw.window_rect(h)} parent={dw.window_rect(dw.user32.GetParent(h)) if dw.WIN else None}")
                    break
                time.sleep(0.1)
            slot["ready"].set()
        w.events.shown += lambda: threading.Thread(target=shown, daemon=True).start()
        w.events.loaded += lambda: self.after_load(mon)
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

    def after_load(self, mon):
        slot = self.wins.get(mon)
        if not slot or not slot.get("item"):
            return
        it = slot["item"]
        def diag():
            time.sleep(3)
            try:
                info = slot["w"].evaluate_js("JSON.stringify({w:innerWidth,h:innerHeight,dpr:devicePixelRatio,"
                                             "v:(function(v){return v?{rs:v.readyState,p:v.paused,e:v.error&&v.error.code,t:v.currentTime,vw:v.videoWidth,vh:v.videoHeight}:null})(document.querySelector('video'))})")
                log(f"page {mon} {it.get('type')} {it.get('title')} {info} rect={dw.window_rect(slot.get('hwnd'))}")
            except Exception as e:
                log(f"diag {e}")
        threading.Thread(target=diag, daemon=True).start()
        if it.get("type") == "web":
            try:
                slot["w"].evaluate_js(WE_SHIM)
                props = {k: {"value": v} for k, v in (slot.get("props") or {}).items()}
                if props:
                    slot["w"].evaluate_js("window.__mbProps(%s)" % json.dumps(props))
                slot["w"].evaluate_js("window.__mbVolume(%d)" % int(slot.get("volume", 0)))
            except Exception as e:
                log(f"after_load {e}")

    def set(self, c):
        mon, item = c["mon"], c["item"]
        log(f"set {mon} {item.get('type')} {item.get('title')} monitors={dw.monitors()} origin={dw.virtual_origin()}")
        rect = self.rect_of(mon)
        if not rect:
            return say({"ok": False, "mon": mon, "why": "모니터 없음"})
        if mon == "*span*":                     # 이어서 한 장: 모니터마다 창은 닫고 큰 창 하나
            for k in [k for k in self.wins if k != "*span*"]:
                self.off(k)
        else:
            self.off("*span*")
        slot = self.window(mon, rect)
        slot["ready"].wait(6)
        slot.update(item=item, props=c.get("props") or {}, volume=int(c.get("volume", 0)))
        t = item.get("type")
        try:
            if t == "web" and item.get("path"):
                slot["w"].load_url(file_url(item["path"]))
            elif t in ("video", "image", "gif"):
                slot["w"].load_url(media_page(item, c.get("fit", "cover"), int(c.get("volume", 0)), float(c.get("speed", 1))))
            else:                               # 장면·앱: 미리보기 그림으로 대신
                prev = dict(item, type="gif" if item.get("preview", "").lower().endswith(".gif") else "image",
                            path=item.get("preview") or "")
                slot["w"].load_url(media_page(prev, c.get("fit", "cover"), 0, 1))
            if slot.get("hwnd"):
                dw.attach(slot["hwnd"], rect)
            say({"ok": True, "mon": mon, "id": item.get("id")})
        except Exception as e:
            log(f"set {e}")
            say({"ok": False, "mon": mon, "why": str(e)})

    def off(self, mon):
        slot = self.wins.pop(mon, None)
        if slot and slot["w"] is not None:
            try:
                slot["w"].destroy()
            except Exception:
                pass
        if not self.wins:
            dw.refresh_desktop()

    def js(self, mon, code):
        for k, slot in list(self.wins.items()):
            if mon in (None, k) and slot["w"] is not None:
                try:
                    slot["w"].evaluate_js(code)
                except Exception:
                    pass

    def pause(self, mon, on):
        self.js(mon, "(window.__mbPause||function(o){document.querySelectorAll('video').forEach(function(v){o?v.pause():v.play()})})(%s)"
                % ("true" if on else "false"))

    def volume(self, mon, v):
        self.js(mon, "(window.__mbVolume||function(v){document.querySelectorAll('video').forEach(function(m){m.volume=v/100;m.muted=v<=0})})(%d)" % int(v))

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
                if not (l <= pt.x < r and t <= pt.y < b) or not slot.get("item") or slot["item"].get("type") != "web":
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
                        slot["w"].evaluate_js("window.__mbMouse&&window.__mbMouse('%s',%d,%d,0)" % (ty, xx, yy))
                    except Exception:
                        pass
                last, down = (x, y), pressed

    def read_loop(self):
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                c = json.loads(line)
            except Exception:
                continue
            cmd = c.get("cmd")
            try:
                if cmd == "set":
                    self.set(c)
                elif cmd == "pause":
                    self.pause(c.get("mon"), bool(c.get("on")))
                elif cmd == "volume":
                    self.volume(c.get("mon"), c.get("value", 0))
                elif cmd == "off":
                    self.off(c.get("mon"))
                elif cmd == "mouse":
                    self.mouse = bool(c.get("on"))
                elif cmd == "quit":
                    break
            except Exception as e:
                log(f"{cmd}: {e}")
        for k in list(self.wins):
            self.off(k)
        os._exit(0)

    def loop(self):
        threading.Thread(target=self.mouse_loop, daemon=True).start()
        say({"ready": True})
        self.read_loop()


def main():
    dw.dpi_aware()
    # 웹 배경이 자기 폴더 파일을 읽고, 동영상이 소리와 함께 바로 재생되게
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS",
                          "--allow-file-access-from-files --autoplay-policy=no-user-gesture-required --disable-features=msSmartScreenProtection")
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
