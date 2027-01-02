"""MiniBuddies composition, application lifecycle and settings."""

import json
import os
import queue
import random
import sys
import time
from pathlib import Path
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import QApplication
from minibuddies.authoring.installed import load_content, mount_skins
from minibuddies.catalog import (
    OUTFIT_NAME,
    SCENES,
    SCENES_ABYSS,
    SCENES_GEN1,
    SCENES_UNIVERSE,
    SHAKE,
    SQUADS,
    START_COUNT,
    TICK,
    persona_of,
)
from minibuddies.controllers.activity import ActivityController
from minibuddies.controllers.attend import AttendController
from minibuddies.controllers.mail import MailController
from minibuddies.controllers.errands import ErrandController
from minibuddies.controllers.boots import BootsController
from minibuddies.controllers.assistant import AssistantController
from minibuddies.controllers.bridge import CommandBridge
from minibuddies.controllers.care import CareController
from minibuddies.controllers.distribution import DistributionController
from minibuddies.controllers.askbox import AskBoxController
from minibuddies.controllers.diary import DiaryController
from minibuddies.controllers.focus import FocusController
from minibuddies.controllers.friends import FriendsController
from minibuddies.controllers.namecard import NameCardController
from minibuddies.controllers.gamemode import GameModeController
from minibuddies.controllers.gestures import GestureController
from minibuddies.controllers.groups import GroupController
from minibuddies.controllers.hotkeys import HotkeyController
from minibuddies.controllers.undo import UndoController
from minibuddies.controllers.quickdo import QuickDoController
from minibuddies.controllers.quiet import QuietController
from minibuddies.controllers.teams import TeamsController
from minibuddies.controllers.light import LightController
from minibuddies.controllers.inbox import InboxController
from minibuddies.controllers.quickpanel import QuickPanelController
from minibuddies.controllers.integrations import ExternalAppsController
from minibuddies.controllers.music import MusicController
from minibuddies.controllers.outfits import OutfitController
from minibuddies.controllers.night import NightController
from minibuddies.controllers.places import PlacesController
from minibuddies.controllers.roster import RosterController
from minibuddies.controllers.settings_talk import SettingsTalk
from minibuddies.controllers.sprites import SpriteCache
from minibuddies.controllers.usage import UsageController
from minibuddies.controllers.wallpaper import WallpaperController
from minibuddies.ui.dialogs.home import HomeController
from minibuddies.controllers.widgetsets import WidgetSets
from minibuddies.controllers.daily import DailyController
from minibuddies.controllers.feedback import FeedbackController
from minibuddies.controllers.bond import BondController
from minibuddies.controllers.wardrobe import WardrobeController
from minibuddies.controllers.watch import WatchController
from minibuddies.controllers.widgets import WidgetController
from minibuddies.controllers.windows import WindowController
from minibuddies.controllers.zones import ZoneController
from minibuddies.desktop import CHAR_SCREEN, SCREEN
from minibuddies.features import install_builtin
from minibuddies.pets import Buddy
from minibuddies.plugins import PluginLibrary
from minibuddies.runtime import BASE, CHARS_DIR, ENTRY_SCRIPT, _crash_write
from minibuddies.ui.menus import AppMenus
from minibuddies.ui.ringmenu import RingController
from minibuddies.ui.theme import ThemeController
from minibuddies.whatsnew import WhatsNewController
from minibuddies.catalog.additional_outfits import apply_char_alias
apply_char_alias()


class App(
    AppMenus,
    MailController,
    ErrandController,
    AssistantController,
    CommandBridge,
    DistributionController,
    UsageController,
    WallpaperController,
    WidgetController,
    WindowController,
    MusicController,
    ActivityController,
    OutfitController,
    GroupController,
    RosterController,
    SpriteCache,
    ExternalAppsController,
    GameModeController,
    WhatsNewController,
    CareController,
    SettingsTalk,
    PlacesController,
    FocusController,
    InboxController,
    QuickPanelController,
    FriendsController,
    NameCardController,
    AskBoxController,
    DiaryController,
    HotkeyController,
    UndoController,
    QuietController,
    TeamsController,
    LightController,
    BootsController,
    QuickDoController,
    AttendController,
    ThemeController,
    RingController,
    GestureController,
    ZoneController,
    WatchController,
    NightController,
    WardrobeController,
    BondController,
    HomeController,
    WidgetSets,
    DailyController,
    FeedbackController,
):
    def _cfg_auto_restore(self):
        """settings.json 이 깨졌을 때: 깨진 건 .bad 로 두고 가장 최근 백업을 읽음. 없으면 {}"""
        self.cfg_auto_restored = None
        d = os.path.join(os.path.dirname(self.cfg_path), "settings_backup")
        try:
            os.replace(self.cfg_path, self.cfg_path + ".bad")
        except OSError:
            pass
        try:
            fs = sorted((os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json")), key=os.path.getmtime, reverse=True)
        except OSError:
            fs = []
        for p in fs:
            try:
                with open(p, encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    self.cfg_auto_restored = os.path.basename(p)
                    return data
            except Exception:
                continue
        return {}

    def __init__(self):
        self.boot_t0, self.boot_fresh, self.boot_secs = time.perf_counter(), 0, None
        self.qapp = QApplication.instance() or QApplication(sys.argv)   # 처음 고르기 창이 먼저 만들었으면 그걸 씀
        try:                                   # 창 아이콘 (엘리시아)
            from PyQt5.QtGui import QIcon
            ip = os.path.join(BASE, "icon.ico")
            if os.path.exists(ip):
                self.qapp.setWindowIcon(QIcon(ip))
        except Exception:
            pass
        self.qapp.setQuitOnLastWindowClosed(False)
        from minibuddies.ui.hangul import Hangul
        self.hangul = Hangul(lambda t: self.ask_log(t))         # 한글이 자모로 쪼개져 들어오면 다시 붙임
        self.qapp.aboutToQuit.connect(lambda: self.hotkeys_unregister())   # 맨 먼저: 다시 켜질 때 새 펫이 단축키를 바로 잡게
        self.qapp.aboutToQuit.connect(lambda: self.close_player())
        self.qapp.aboutToQuit.connect(lambda: self.usage_stop())          # 펫을 끄면 Claude 사용량 위젯도 같이 끔
        QTimer.singleShot(1500, self.setup_tray)          # 작업표시줄 알림 영역 아이콘
        QTimer.singleShot(2200, self.passthru_start)       # 터치 OFF · 투명도 · 떠 있는 버튼
        self.qapp.aboutToQuit.connect(lambda: self.ask_log("quit: 프로그램 종료"))     # 펫을 끄면 숨김 플레이어(노래)도 같이 끔
        # 같은 펫 프로그램이 두 번 켜지지 않게 (두 번째로 켠 건 바로 꺼지고, 먼저 켠 애들이 '뿅' 하고 다시 등장)
        from PyQt5.QtNetwork import QLocalServer, QLocalSocket
        self.lock_name = "desktop_pet_" + "".join(ch for ch in os.path.basename(BASE) if ch.isalnum() or ch in "_-")
        sock = QLocalSocket()
        sock.connectToServer(self.lock_name)
        if sock.waitForConnected(400):
            sock.write(b"show"); sock.flush(); sock.waitForBytesWritten(400)
            sys.exit(0)
        QLocalServer.removeServer(self.lock_name)
        self.lock = QLocalServer()
        self.lock.listen(self.lock_name)
        self.lock.newConnection.connect(self.on_lock_conn)
        if self.upd_boot_install():                     # 저번에 받아만 둔 새 버전: 펫이 나오기 전에 바꾸고 새로 켬
            sys.exit(0)
        self.chars = {}
        if os.path.isdir(CHARS_DIR):
            from minibuddies.charindex import read_chars
            found, self.boot_fresh = read_chars(CHARS_DIR)      # 한 파일로 모아 둔 목록 + 바뀐 폴더만 다시 읽기
            for name, d, rec in found:
                meta = {int(k): v for k, v in rec["frames"].items()}
                self.chars[name] = {"dir": d, "meta": meta, "label": rec["label"], "rope": rec["rope"],
                                    "persona": persona_of(name, d), "scale": rec["scale"],     # scale: LD 의상처럼 크게 그릴 그림
                                    "cycles": {k: v for k, v in rec["cycles"].items() if all(f in meta for f in v)}, **rec["extra"]}
        # 의상 폴더(이름@의상)는 한 캐릭터로 묶음
        self.outfits = {}
        for name in list(self.chars):
            if "@" in name:
                base, of = name.split("@", 1)
                self.outfits.setdefault(base, {})[of] = self.chars.pop(name)
        self.content_root = Path(BASE) / "user-packs"
        custom, authored_skins = load_content(self.content_root, set(self.chars) | set(self.outfits), _crash_write)
        self.chars.update(custom)
        for base, skins in authored_skins.items():
            mount_skins(self.chars, self.outfits, base, skins)
        for base in self.outfits:                # 맨 폴더(이름만)는 '기본 의상'으로 묶음
            if self.chars.get(base) and "basic" not in self.outfits[base]:
                self.outfits[base]["basic"] = self.chars[base]
        for base, ofs in self.outfits.items():
            order = [o for o in OUTFIT_NAME if o in ofs] + sorted(o for o in ofs if o not in OUTFIT_NAME)
            self.outfits[base] = {o: ofs[o] for o in order}
            self.chars[base] = None                      # 설정을 읽은 뒤 채움
        self.outfit = {}
        # 한 번에 한 캐릭터만 (실행할 때 이름을 넘기면 그 캐릭터: buddies.py monkey)
        arg = sys.argv[1] if len(sys.argv) > 1 else ""
        try:                                   # roster.txt 가 있으면 그 명단이 우선 (업데이트로 새 캐릭터가 들어오면 여기만 바뀜)
            with open(os.path.join(BASE, "roster.txt"), encoding="utf-8") as roster:
                rt = roster.read().strip()
            if rt:
                arg = rt
        except Exception:
            pass
        # "bingha+rin" 처럼 + 로 이으면 그 캐릭터들이 한 화면에서 같이 놀아요 (합본)
        # 끝에 ! 가 붙으면 캐릭터마다 딱 한 명씩만 (예: "rin+riko+shibuki+nana!")
        self.one_each = arg.endswith("!")
        arg = arg.rstrip("!")
        self.team = [n for n in arg.split("+") if n in self.chars] if ("+" in arg or self.one_each) else []
        if len(self.team) < 2 and not (self.one_each and self.team):
            self.team = []
        if custom:
            if not self.team:
                self.team = [arg if arg in self.chars else next((c for c in ("elysia", "bingha") if c in self.chars), next(iter(self.chars)))]
            self.one_each = True
            self.team = list(dict.fromkeys([*self.team, *custom]))
        self.roster = self.team[:]                 # 이 패키지에 들어 있는 전원
        # 그룹별 합동 장면: chars/_scenes_<그룹> (합본) 또는 chars/_scenes (그룹 하나짜리 패키지)
        self.scene_sets = {}
        for sq, mem in SQUADS.items():
            if not all(c in self.roster for c in mem):
                continue
            cands = [os.path.join(CHARS_DIR, "_scenes_" + sq)]
            if set(self.roster) <= set(mem):
                cands.append(os.path.join(CHARS_DIR, "_scenes"))
            for sd in cands:
                try:
                    meta = {int(k): v for k, v in json.load(open(os.path.join(sd, "meta.json"))).items()}
                except Exception:
                    continue
                self.scene_sets[sq] = {"dir": sd, "meta": meta,
                                       "scenes": {"abyss": SCENES_ABYSS, "universe": SCENES_UNIVERSE,
                                                  "gen1": SCENES_GEN1}.get(sq, SCENES)}
                break
        self.scene = None
        self.mode = self.team[0] if self.team else (arg if arg in self.chars else next((c for c in ("elysia", "bingha") if c in self.chars), next(iter(self.chars))))
        from collections import OrderedDict
        self._pix = OrderedDict()          # 원본 그림 (최근에 쓴 것만 기억 — 메모리 폭주 방지)
        self._spix = OrderedDict()         # 크기에 맞춰 줄인 그림
        # 설정 저장 파일 (크기 등) — 다음에 켜도 그대로
        self.cfg_path = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0] if sys.argv[0].endswith(".py") else ENTRY_SCRIPT)), "settings.json")
        try:
            with open(self.cfg_path, encoding="utf-8") as settings:
                self.cfg = json.load(settings)
            if not isinstance(self.cfg, dict):
                raise ValueError("settings.json 모양이 아님")
        except FileNotFoundError:
            self.cfg = {}
        except Exception:
            self.cfg = self._cfg_auto_restore()                # 깨졌으면 가장 최근 백업으로 (4탄 스스로 고치기)
        self.cfg_keys_at_start = len(self.cfg) if isinstance(self.cfg, dict) else 0   # 처음 깐 사람인지 볼 때 (기본값 채우기 전)
        self.used_before = os.path.exists(os.path.join(BASE, "ask.log"))             # 예전에 한 번이라도 켰으면 기록이 있음
        self._safe(self.boots_start, "꺼짐 기록")
        self.plugins = PluginLibrary(os.path.join(BASE, "plugins"), _crash_write, self.content_root,
                                     installed_characters=custom)
        self.size = int(self.cfg.get("size", 100))
        SCREEN["name"] = self.cfg.get("screen")
        CHAR_SCREEN.clear(); CHAR_SCREEN.update(self.cfg.get("char_screen", {}))
        SHAKE["k"] = float(self.cfg.get("shake", 0.4))
        self.theme_boot()                                    # 글자 크기 · 밤 색 (창을 하나라도 만들기 전에)
        for base, ofs in self.outfits.items():
            cur = self.cfg.get("outfit", {}).get(base)
            self.apply_outfit(base, cur if cur in ofs else next(iter(ofs)))
        # 합본: 지난번에 골라 둔 멤버(그룹만/인물별)로 시작
        if self.one_each and self.roster:
            act = [c for c in self.cfg.get("active", []) if c in self.roster]
            if not act and "active" not in self.cfg:
                first = next((c for c in ("elysia", "bingha") if c in self.roster), None)
                act = [first] if first else []        # 처음 켤 때는 엘리시아만 (나머지는 환경설정 → 캐릭터에서)
            self.team = act or self.roster[:]
            seen = self.cfg.get("seen_roster")
            self.new_friends = [c for c in self.roster if seen is not None and c not in seen]
            if seen is None or self.new_friends:
                self.cfg["seen_roster"] = self.roster[:]
        self.update_squad()
        self.climb_windows = bool(self.cfg.get("climb", True))
        self.on_top = bool(self.cfg.get("on_top", True))
        self.settings_dlg = None
        self.buddies, self.windows = [], []
        self.hit_cool = {}
        if getattr(self, "new_friends", None):
            QTimer.singleShot(9000, self.announce_new_friends)
        self._safe(self.zones_start, "다니는 곳")
        self.scan()
        self.places_start()                           # 지난번 자리 (켜고 처음 등장할 때만)
        n0 = len(self.live_team()) if (self.one_each and self.team) else min(START_COUNT, self.cap())
        for i in range(n0):
            QTimer.singleShot(i * 600, self.add)
        QTimer.singleShot(1, lambda: self._safe(self.boot_mark, "켜는 시간"))
        self.group = None
        self.pending = set()
        self.substeps = max(1, min(3, int(self.cfg.get("fps", 1))))   # 1=60fps(기본) 2=30fps 3=20fps
        # 정밀 타이머 + 고정 간격 누적: 윈도우 기본 타이머(15.6ms 단위)는 16ms 를 15.6/31.2ms 로 들쭉날쭉 깨워서
        # 움직임이 덜컥거림 → 실제 흐른 시간만큼만 계산을 돌려 속도가 항상 일정하게
        self._clock = time.perf_counter(); self._lag = 0.0
        self.t = QTimer(timeout=self.frame_tick); self.t.setTimerType(Qt.PreciseTimer); self.t.start(TICK * self.substeps)
        self.wd = QTimer(timeout=self.watchdog); self.wd.start(10000)
        self.rt = QTimer(timeout=self.rotate_live); self.rt.start(8 * 60 * 1000)   # 고른 친구가 최대 인원보다 많으면 8분마다 교대
        self.alarm_done = {}                       # 오늘 이미 울린 알림
        self.ck = QTimer(timeout=self.clock); self.ck.start(15000)
        # 4인 모드: 내버려 둬도 1~3분마다 넷이 모여 단체 놀이·합동 장면을 함
        self.gt = QTimer(timeout=self.auto_group); self.gt.setSingleShot(True)
        if self.one_each and len(self.team) >= 3:
            self.gt.start(random.randint(40000, 70000))
        self.w = QTimer(timeout=self.scan); self.w.start(400)
        self.topt = QTimer(timeout=self.keep_on_top); self.topt.start(1000)
        self.idlt = QTimer(timeout=self.idle_tick); self.idlt.start(1000)
        self.curt = QTimer(timeout=self.cursor_tick); self.curt.start(250)     # 커서 놀이 + 호감도 저장
        self.mint = QTimer(timeout=self.minute_tick); self.mint.start(30000)   # 기념일·예약 알림·컴퓨터 상태
        QTimer.singleShot(9000, lambda: self.cfg.get("usage_widget") and self.open_usage(auto=True))   # 켜 두었던 사용량 위젯 다시 띄우기
        QTimer.singleShot(12000, lambda: self.cfg.get("pole_corner") and self.pole_corner_set(True))   # 구석 폴댄스 켜 두었으면 이어서
        self.kanit = QTimer(timeout=self.kani_tick); self.kanit.start(3000)   # 카니는 모몽가 곁으로
        QTimer.singleShot(15000, self.minute_tick)
        QTimer.singleShot(5000, self.rename_shortcuts)   # 다른 '맨 위' 창에 밀려도 다시 위로
        self.r = QTimer(timeout=self.surprise); self.r.start(40000)
        self.d = QTimer(timeout=self.duo_tick); self.d.start(1500)
        # 가끔 알아서 옷 갈아입기 (설정에서 끌 수 있음)
        self.oc = QTimer(timeout=self.auto_outfit); self.oc.start(60000)
        self.outfit_t = 0
        # Claude 연결(MCP)
        self.cmdq = queue.Queue()
        self.uiq = queue.Queue()
        self.mcp_srv, self.mcp_file = None, None
        self.cq = QTimer(timeout=self.pump_cmds); self.cq.start(80)
        if self.cfg.get("mcp", True):
            self.start_bridge()
        self.qapp.aboutToQuit.connect(self.stop_bridge)
        # 자동 업데이트: 켜고 1분 뒤, 그 뒤로 3시간마다 확인
        self.upd_busy = False
        self.upd_restarting = False
        self.upd_msg = ""
        self._safe(self.upd_ready_start, "받아 둔 업데이트")
        QTimer.singleShot(60000, self.update_tick)
        QTimer.singleShot(20000, lambda: self.cfg_backup("day"))   # 설정 하루 백업 (되돌리기용)
        QTimer.singleShot(50000, lambda: self._safe(self.feedback_check, "의견"))
        QTimer.singleShot(4000, lambda: self._safe(self.first_boot, "처음 안내"))
        QTimer.singleShot(3000, lambda: self._safe(self.home_again, "꼬마 집"))
        QTimer.singleShot(8000, self.whatsnew_tick)
        self._safe(self.gest_start, "손짓")
        self._safe(self.watch_start, "지켜보기")
        self._safe(self.errand_start, "맡긴 일")
        self._safe(self.night_start, "밤 마무리")
        self.game_auto_start()                              # 전체화면 게임·동영상이면 알아서 게임 모드
        self.friends_start()                                # 친구 기록(같이 있던 시간 등) 1분마다
        self._safe(self.bond_start, "우정")
        self.diary_start()                                  # 어제 일기 못 썼으면 씀 (23시 일기는 1분마다 확인)
        self.quiet_start()                                  # 수다스러운 정도·밤·회의 중 조용히 (4탄)
        self._safe(self.brief_start, "브리핑")               # 앉으면 브리핑 카드 · 앉는 시각 배우기 (6탄)
        QTimer.singleShot(6000, self.care_startup)            # 설정 파일이 깨져서 백업으로 되돌렸으면 알려 줌
        QTimer.singleShot(3500, self.hello_after)             # '껐다 켜'라고 시켜서 다시 켜졌으면 한마디 (6탄 ④)
        QTimer.singleShot(40000, self.inbox_unread_tick)      # 지난번에 안 본 알림 다시 ('바뀐 것' 말풍선 25초가 끝난 뒤)
        QTimer.singleShot(45000, self._thumbs_warm)           # 환경설정 캐릭터 썸네일 미리 만들기          # 업데이트하고 처음 켜졌으면 '바뀐 것' 말풍선
        self.ut = QTimer(timeout=self.update_tick); self.ut.start(3 * 3600 * 1000)
        # 창작마당에서 받은 팩: 켜고 2분 뒤, 그 뒤로 3시간마다 새 판 확인 (설정에서 끌 수 있음)
        self.market_busy = False
        QTimer.singleShot(120000, self.market_tick)
        QTimer.singleShot(4000, self.market_pending_tick)     # 캐릭터 고르기에서 고른 창작마당 캐릭터 받기
        # 배경화면 (켜 둔 사람만): 켜고 5초 뒤 틀기 + 2초마다 전체화면 확인
        QTimer.singleShot(2500, lambda: self._safe(self.wall_boot, "배경화면"))
        QTimer.singleShot(1500, lambda: self._safe(self.widgets_boot, "위젯"))
        self.qapp.aboutToQuit.connect(lambda: self.wall_stop())
        self.mt = QTimer(timeout=self.market_tick); self.mt.start(3 * 3600 * 1000)

    def _safe(self, fn, what):
        try:
            fn()
        except Exception as error:
            _crash_write(f"[{what}] {error}\n")

    def market_pending_tick(self):
        try:
            from minibuddies.ui.dialogs.settings.market import install_pending
            install_pending(self)
        except Exception as error:
            self.market_busy = False
            _crash_write(f"[창작마당 받기] {error}\n")

    def market_tick(self):
        try:
            from minibuddies.ui.dialogs.settings.market import auto_update
            auto_update(self)
        except Exception as error:                 # 창작마당 확인이 펫을 멈추게 하지 않게
            self.market_busy = False
            _crash_write(f"[창작마당 업데이트] {error}\n")

    def save_cfg(self):
        from tempfile import NamedTemporaryFile

        temp_path = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.path.dirname(self.cfg_path),
                                    prefix="settings-", suffix=".tmp", delete=False) as settings:
                temp_path = settings.name
                json.dump(self.cfg, settings, ensure_ascii=False)
            os.replace(temp_path, self.cfg_path)
            return True
        except (OSError, TypeError, ValueError) as error:
            _crash_write(f"[settings.json] {error}\n")
            return False
        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass

    def frame_tick(self):
        now = time.perf_counter()
        self._lag += min(0.25, max(0.0, now - self._clock)) * 1000
        self._clock = now
        steps = int((self._lag + 2) // TICK)        # 2ms 여유: 살짝 일찍 깨어나도 한 칸은 진행
        steps = min(steps, self.substeps * 4)        # 오래 멈췄다 깨어나도 한꺼번에 몰아 계산하지 않게
        self._lag = max(-TICK / 2, min(self._lag - steps * TICK, TICK * 2))
        if steps:
            self.tick(steps)

    def tick(self, steps=None):
        self._tk = getattr(self, "_tk", 0) + 1
        if self._tk % 30 == 0:
            self.plugins.tick_periodic(self)
        if self._tk % 90 == 0:
            try:
                self.sweep_strays()
            except Exception:
                pass
        for _ in range(self.substeps if steps is None else steps):   # 가볍게 모드: 계산은 그대로, 그리기만 덜 자주
            for b in list(self.buddies):
                b.step()
            self.collide()
            if self.group:
                self.group_step()
            if self.scene and not self.scene.step():
                self.scene_end()
        for b in list(self.buddies):
            if b.drag is None:
                b.flush()
        # 친구끼리 마주치면 인사
        for i, a in enumerate(self.buddies):
            for b in self.buddies[i + 1:]:
                if a.surface and a.surface == b.surface and abs(a.cx - b.cx) < a.S * 0.7:
                    if a.state == "walk" and b.state == "walk" and not a.cool and not b.cool \
                            and a.goal is None and b.goal is None:
                        a.greet(1 if b.cx > a.cx else -1)
                        b.greet(1 if a.cx > b.cx else -1)

    def _thumbs_warm(self):
        try:
            from minibuddies.ui.dialogs.settings.chargrid import thumbs_warm
            n = thumbs_warm(self)
            if n:
                self.ask_log(f"thumbs warm: {n}")
        except Exception as e:
            self.ask_log(f"thumbs warm error: {e}")

    def watchdog(self):
        """한 명씩 모드 안전장치: 어떤 이유로든 사라진 친구가 있으면 잠시 뒤 돌아오게"""
        if not (self.one_each and self.team) or self.scene:
            return
        for c in self.live_team():
            if c not in self.pending and not any(b.char == c for b in self.buddies):
                self.pending.add(c)
                QTimer.singleShot(random.randint(4000, 8000), lambda c=c: self.return_home(c))

    def run(self):
        code = self.qapp.exec_()                              # 끄면서 할 일(aboutToQuit: 저장·배경·노래·사용량 창)은 여기서 이미 끝남
        for f in (sys.stdout, sys.stderr):
            try:
                f and f.flush()
            except Exception:
                pass
        os._exit(code)                                        # 파이썬이 Qt 창 수백 개를 치우다 튕기던 것(access violation) → 치우지 않고 바로 끝냄


install_builtin(App, Buddy)
