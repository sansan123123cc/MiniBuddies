"""창작마당 — 다른 사람이 올린 팩을 둘러보고 설치하거나, 내가 만든 팩을 올려 공유한다."""

import hashlib
from io import BytesIO
import json
import os
import secrets
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from PyQt5.QtCore import QObject, QSize, Qt, pyqtSignal
from PyQt5.QtGui import QIcon, QPixmap
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QSizePolicy, QVBoxLayout,
)

from minibuddies.authoring.archive import inspect_archive, load_archive
from minibuddies.authoring.installed import install_into, installed_packs, replace_pack
from minibuddies.authoring.market_sync import AUTO, auto_enabled, local_stamp, pending, remember
from minibuddies.authoring.pack_groups import group_of, label as group_label, set_group
from minibuddies.ui.pack_group import GroupChooser
from minibuddies.ui.pack_dialogs import (
    PACK_ERRORS, PACK_FILTER, PACK_KINDS, archive_preview, batch_preview, inspect_pack_files,
)
from minibuddies.ui.window_order import run_native_dialog

MARKET_URL = "https://minibuddies-market.jhr911.workers.dev"
MAX_UPLOAD = 20 * 1024 * 1024
MAX_DOWNLOAD = 24 * 1024 * 1024
KIND_FILTER = [("", "전체"), ("character", "캐릭터"), ("skin", "스킨 팩"), ("plugin", "플러그인")]
PERIODS = [("7", "최근 7일"), ("1", "오늘"), ("30", "최근 30일"), ("all", "전체 기간")]
SORTS = [("new", "새로 올라온 순"), ("down", "받기 많은 순"), ("view", "조회 많은 순")]
_viewed = set()                                   # 이번에 켠 동안 조회를 센 팩 (같은 팩을 여러 번 눌러도 한 번만)


def pack_stats(pack, period):
    """(조회, 받기) — 서버가 기간별 숫자를 안 주면(예전 서버) 받기 전체만"""
    stats = pack.get("stats")
    if isinstance(stats, dict) and isinstance(stats.get(period), list) and len(stats[period]) == 2:
        return int(stats[period][0] or 0), int(stats[period][1] or 0)
    return 0, int(pack.get("downloads") or 0) if period == "all" else 0


class MarketError(Exception):
    pass


def market_request(path, data=None, headers=None, timeout=30, limit=MAX_DOWNLOAD):
    request = urllib.request.Request(
        MARKET_URL + path, data=data, method="POST" if data is not None else "GET",
        headers={"User-Agent": "MiniBuddies", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(limit + 1)
    except urllib.error.HTTPError as error:
        try:
            message = json.loads(error.read(4096).decode("utf-8"))["error"]
        except (ValueError, KeyError, TypeError, OSError):
            message = f"창작마당 서버가 응답하지 않았어요. ({error.code})"
        raise MarketError(str(message)[:200]) from None
    except (urllib.error.URLError, OSError, ValueError):
        raise MarketError("창작마당에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.") from None
    if len(body) > limit:
        raise MarketError("받은 파일이 너무 커요.")
    return body


def owner_key(base):
    """이 PC에서 올린 팩을 다시 올리거나 내릴 때 쓰는 열쇠 (처음 쓸 때 만들어 둠)."""
    path = Path(base) / "market-key.txt"
    try:
        key = path.read_text(encoding="utf-8").strip()
        if 16 <= len(key) <= 128:
            return key
    except OSError:
        pass
    key = secrets.token_hex(24)
    path.write_text(key, encoding="utf-8")
    return key


def owner_tag(key):
    return hashlib.sha256(("mb-owner:" + key).encode("utf-8")).hexdigest()[:16]


def apply_updates(app, downloaded):
    """받아 둔 새 판 파일들로 팩 바꾸기 (화면 스레드에서) → (바꾼 이름들, 못 바꾼 이름들)"""
    done, failed = [], []
    for pack, path in downloaded:
        try:
            info, _cover = inspect_archive(path)
            if info["id"] != pack["id"]:
                raise ValueError("받은 팩의 ID가 목록과 달라요.")
            replace_pack(app, load_archive(path))
            remember(app, pack)
            done.append(pack.get("name", pack["id"]))
        except PACK_ERRORS:
            failed.append(pack.get("name", pack["id"]))
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
    if done:
        app.save_cfg()
    return done, failed


def auto_update(app):
    """켜고 조금 뒤·몇 시간마다: 받은 팩에 새 판이 있으면 알아서 바꾸고 말풍선으로 알려 줌"""
    if not auto_enabled(app.cfg) or getattr(app, "market_busy", False):
        return
    app.market_busy = True
    try:
        mine = owner_tag(owner_key(Path(app.content_root).parent))
    except OSError:
        mine = None

    def work():
        try:
            from minibuddies.authoring.market_sync import parse_list
            packs = pending(app, parse_list(market_request("/list", limit=4 * 1024 * 1024)), mine)
            got = [MarketPanel.download(pack, True) for pack in packs]
        except (MarketError, ValueError):
            got = []
        app.uiq.put(lambda: finish(got))

    def finish(got):
        app.market_busy = False
        if not got:
            return
        done, _failed = apply_updates(app, got)
        if done and app.buddies:
            import random
            app.force_say(random.choice(app.buddies), "창작마당 팩을 새 판으로 바꿨어! (" + ", ".join(done[:3])
                          + (f" 외 {len(done) - 3}개" if len(done) > 3 else "") + ")", 8)

    threading.Thread(target=work, daemon=True).start()


def install_pending(app):
    """'캐릭터 고르기'에서 고른 창작마당 캐릭터(update.json 의 market_add)를 받아서 설치"""
    from minibuddies.updates import upd_load, upd_path, upd_save_cfg
    if not os.path.exists(upd_path("update.json")) or getattr(app, "market_busy", False):
        return
    wanted = [k for k in upd_load("update.json").get("market_add") or [] if isinstance(k, str)]
    if not wanted:
        return
    app.market_busy = True

    def work():
        got, gone = [], []
        try:
            from minibuddies.authoring.market_sync import parse_list
            packs = {p["id"]: p for p in parse_list(market_request("/list", limit=4 * 1024 * 1024))}
            gone = [k for k in wanted if k not in packs]                 # 그사이 내려간 팩은 포기
            for key in wanted:
                if key in packs:
                    try:
                        got.append(MarketPanel.download(packs[key]))
                    except MarketError:
                        pass
        except (MarketError, ValueError):
            pass
        app.uiq.put(lambda: finish(got, gone))

    def finish(got, gone):
        app.market_busy = False
        done = []
        for pack, path in got:
            try:
                info, _cover = inspect_archive(path)
                if info["id"] != pack["id"] or info["kind"] != "character":
                    raise ValueError("받은 팩이 목록과 달라요.")
                if pack["id"] not in app.chars:
                    install_into(app, load_archive(path))
                if group_of(app, pack["id"]) is None:
                    set_group(app, pack["id"], "new:창작마당")
                remember(app, pack)
                done.append(pack)
            except PACK_ERRORS:
                pass
            finally:
                try:
                    os.remove(path)
                except OSError:
                    pass
        finished = {p["id"] for p in done} | set(gone)
        uc = upd_load("update.json")
        left = [k for k in uc.get("market_add") or [] if k not in finished]
        if left:
            uc["market_add"] = left
        else:
            uc.pop("market_add", None)
        upd_save_cfg(uc)
        app.save_cfg()
        if done and app.buddies:
            import random
            names = ", ".join(p.get("name", p["id"]) for p in done[:3]) + (f" 외 {len(done) - 3}명" if len(done) > 3 else "")
            app.force_say(random.choice(app.buddies), f"창작마당 친구 {names} 데려왔어! 환경설정 '부를 친구'에서 불러 줘~", 9)

    threading.Thread(target=work, daemon=True).start()


def apply_picker_choice(app, add, remove):
    """'캐릭터 고르기' 창의 창작마당 선택: 뺀 팩은 바로 지우고, 고른 팩은 받을 목록에 적어 둠 → 받은 팩 ID 목록"""
    from minibuddies.authoring.installed import uninstall_from
    from minibuddies.updates import upd_load, upd_save_cfg
    removed = []
    for key in remove:
        try:
            uninstall_from(app, key)
            removed.append(key)
        except (OSError, ValueError, RuntimeError):
            pass
    if add:
        uc = upd_load("update.json")
        uc["market_add"] = sorted({*(uc.get("market_add") or []), *(p["id"] for p in add)})
        upd_save_cfg(uc)
    return removed


class _Relay(QObject):
    """작업 스레드 결과를 화면 스레드로 넘김."""
    done = pyqtSignal(object, object, object)


class MarketPanel(QGroupBox):
    installed = pyqtSignal()

    def __init__(self, app, parent=None):
        super().__init__("창작마당", parent)
        self.app = app
        self.base = Path(app.content_root).parent
        self.packs = []
        self.icons = {}
        self.loaded = False
        self.busy = False
        self.relay = _Relay(self)
        self.relay.done.connect(self.finished)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        intro = QLabel("다른 사람이 만든 팩을 받아 쓰거나, 에디터에서 내보낸 내 팩(.mbpack)을 올려 함께 나눠요. "
                       "올리면 바로 목록에 올라가요.")
        intro.setWordWrap(True)
        self.search = QLineEdit()
        self.search.setPlaceholderText("이름·만든 사람 검색")
        self.search.textChanged.connect(self.fill)
        self.kind = QComboBox()
        for key, label in KIND_FILTER:
            self.kind.addItem(label, key)
        self.kind.currentIndexChanged.connect(self.fill)
        self.period = QComboBox()                 # 조회·받기 숫자를 볼 기간
        for key, label in PERIODS:
            self.period.addItem(label, key)
        self.period.setToolTip("목록에 보이는 조회·받기 숫자의 기간")
        self.period.currentIndexChanged.connect(self.fill)
        self.sort = QComboBox()
        for key, label in SORTS:
            self.sort.addItem(label, key)
        self.sort.currentIndexChanged.connect(self.fill)
        self.refresh_button = QPushButton("새로고침")
        self.refresh_button.setAutoDefault(False)
        self.refresh_button.clicked.connect(lambda: self.load())
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.kind)
        top.addWidget(self.period)
        top.addWidget(self.sort)
        top.addWidget(self.refresh_button)

        self.list = QListWidget()
        self.list.setIconSize(QSize(56, 56))
        self.list.setMinimumHeight(200)
        self.list.setMaximumHeight(320)
        self.list.setAlternatingRowColors(True)
        self.list.setStyleSheet(
            "QListWidget{background:white;alternate-background-color:#fff8fb;border:1px solid #f0c3d6;border-radius:8px;}"
            "QListWidget::item{padding:4px 6px;}"
            "QListWidget::item:selected{background:#ffd6ea;color:#7a2350;}")
        self.list.currentItemChanged.connect(self.selection_changed)
        self.list.itemDoubleClicked.connect(lambda _item: self.install_selected())
        self.list.itemClicked.connect(self.count_view)
        self.detail = QLabel()
        self.detail.setWordWrap(True)
        self.detail.setTextFormat(Qt.PlainText)
        self.detail.setStyleSheet("color:#6b4a5a;")
        self.empty = QLabel("아직 올라온 팩이 없어요. 첫 번째로 올려 보세요!")
        self.empty.hide()

        self.install_button = QPushButton("받아서 설치")
        self.install_button.clicked.connect(self.install_selected)
        self.report_button = QPushButton("신고…")
        self.report_button.clicked.connect(self.report_selected)
        self.remove_button = QPushButton("내 팩 내리기…")
        self.remove_button.clicked.connect(self.remove_selected)
        self.update_all_button = QPushButton("모두 업데이트")
        self.update_all_button.clicked.connect(self.update_all)
        self.auto_update = QCheckBox("받은 팩 새 판 나오면 알아서 업데이트")
        self.auto_update.setChecked(auto_enabled(app.cfg))
        self.auto_update.toggled.connect(self.set_auto_update)
        self.upload_button = QPushButton("내 팩 올리기…")
        self.upload_button.clicked.connect(self.upload_pack)
        buttons = QHBoxLayout()
        for button in (self.install_button, self.update_all_button, self.report_button, self.remove_button):
            button.setAutoDefault(False)
            buttons.addWidget(button)
        buttons.addStretch(1)
        self.upload_button.setAutoDefault(False)
        buttons.addWidget(self.upload_button)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(top)
        layout.addWidget(self.list)
        layout.addWidget(self.empty)
        layout.addWidget(self.detail)
        layout.addLayout(buttons)
        layout.addWidget(self.auto_update)
        layout.addWidget(self.status)
        self.selection_changed()

    # ── 공통 ──
    def show_status(self, text):
        self.status.setText(text)

    def key(self):
        if not getattr(self, "_key", None):
            try:
                self._key = owner_key(self.base)
            except OSError:                      # 프로그램 폴더에 못 쓰면 이번 실행 동안만 쓰는 열쇠
                self._key = secrets.token_hex(24)
        return self._key

    def run(self, tag, work, *args):
        """시간이 걸리는 네트워크 일은 작업 스레드에서 — 끝나면 finished(tag, 결과, 오류)."""
        if tag != "icon":
            self.busy = True
            self.selection_changed()

        def task():
            try:
                result, error = work(*args), None
            except MarketError as failure:
                result, error = None, str(failure)
            except Exception as failure:          # 예상 못 한 오류도 화면에 알려 줌
                result, error = None, f"알 수 없는 오류예요. {failure}"
            try:
                self.relay.done.emit(tag, result, error)
            except RuntimeError:                  # 그사이 설정 창이 닫혔으면 조용히 끝냄
                pass

        threading.Thread(target=task, daemon=True).start()

    def finished(self, tag, result, error):
        if tag != "icon":
            self.busy = False
        handler = getattr(self, "after_" + tag.split(":")[0], None)
        if handler:
            handler(tag, result, error)
        self.selection_changed()

    def current(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def installed_ids(self):
        try:
            return {info["id"] for info in installed_packs(self.app.content_root)}
        except (OSError, ValueError, RuntimeError):
            return set()

    def selection_changed(self, *_):
        pack = self.current()
        mine = bool(pack) and pack.get("by") == owner_tag(self.key())
        self.install_button.setEnabled(bool(pack) and not self.busy)
        updates = self.updates()
        self.install_button.setText("업데이트" if pack and pack["id"] in {p["id"] for p in updates} else "받아서 설치")
        self.update_all_button.setText(f"모두 업데이트 ({len(updates)})")
        self.update_all_button.setVisible(bool(updates))
        self.update_all_button.setEnabled(bool(updates) and not self.busy)
        self.report_button.setEnabled(bool(pack) and not self.busy and not mine)
        self.remove_button.setVisible(mine)
        self.remove_button.setEnabled(mine and not self.busy)
        self.upload_button.setEnabled(not self.busy)
        self.refresh_button.setEnabled(not self.busy)
        if pack:
            lines = [pack.get("description") or "설명 없음"]
            extra = [f"팩 ID {pack['id']}", f"{pack.get('size', 0) / 1024 / 1024:.1f}MB"]
            if pack.get("kind") == "skin" and pack.get("target"):
                extra.append(f"대상 {pack['target']}")
            if pack.get("version", 1) > 1:
                extra.append(f"{pack['version']}번째 판")
            lines.append(" · ".join(extra))
            counts = [f"{label} 조회 {pack_stats(pack, key)[0]} · 받기 {pack_stats(pack, key)[1]}"
                      for key, label in (("1", "오늘"), ("7", "7일"), ("30", "30일"), ("all", "전체"))]
            lines.append("  |  ".join(counts))
            self.detail.setText("\n".join(lines))
        else:
            self.detail.setText("")

    # ── 목록 ──
    def ensure_loaded(self):
        if not self.loaded and not self.busy:
            self.load()

    def load(self, quiet=False):
        if not quiet:
            self.show_status("창작마당 목록을 불러오는 중…")
        self.run("list:quiet" if quiet else "list", lambda: json.loads(market_request("/list", limit=4 * 1024 * 1024).decode("utf-8")))

    def after_list(self, tag, result, error):
        quiet = tag.endswith(":quiet")
        if error:
            if not quiet:
                self.show_status(error)
            return
        self.loaded = True
        self.packs = [pack for pack in (result or {}).get("packs", []) if isinstance(pack, dict) and pack.get("id")]
        self.fill()
        if not quiet:
            n = len(self.updates())
            self.show_status((f"팩 {len(self.packs)}개를 불러왔어요." if self.packs else "")
                             + (f" 새 판이 나온 받은 팩이 {n}개 있어요." if n else ""))
        wanted = [pack for pack in self.packs[:120]
                  if pack.get("hasPreview") and self.icons.get(pack["id"], (None,))[0] != pack.get("updated")]
        if wanted:
            self.run("icon", self.fetch_icons, wanted)

    def fetch_icons(self, packs):
        found = {}
        for pack in packs:
            try:
                found[pack["id"]] = (pack.get("updated"), market_request(f"/preview/{pack['id']}", timeout=15, limit=1024 * 1024))
            except MarketError:
                continue
        return found

    def after_icon(self, _tag, result, _error):
        for key, (stamp, data) in (result or {}).items():
            pixmap = QPixmap()
            if pixmap.loadFromData(data):
                self.icons[key] = (stamp, QIcon(pixmap.scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
        self.fill()

    def fill(self, *_):
        chosen = self.current()
        chosen = chosen["id"] if chosen else None
        words = self.search.text().strip().casefold()
        kind = self.kind.currentData()
        mine = owner_tag(self.key())
        have = self.installed_ids()
        updates = {p["id"] for p in self.updates()}
        period = self.period.currentData()
        order = self.sort.currentData()
        packs = list(self.packs)
        if order == "down":
            packs.sort(key=lambda p: pack_stats(p, period)[1], reverse=True)
        elif order == "view":
            packs.sort(key=lambda p: pack_stats(p, period)[0], reverse=True)
        self.list.clear()
        for pack in packs:
            if kind and pack.get("kind") != kind:
                continue
            if words and words not in f"{pack.get('name', '')} {pack.get('author', '')} {pack['id']}".casefold():
                continue
            views, downs = pack_stats(pack, period)
            tags = [PACK_KINDS.get(pack.get("kind"), pack.get("kind", "")), pack.get("author") or "만든 사람 없음",
                    f"조회 {views} · 받기 {downs}"]
            if pack["id"] in updates:
                tags.append("업데이트 있음")
            elif pack["id"] in have:
                tags.append("설치됨")
            if pack.get("by") == mine:
                tags.append("내 팩")
            item = QListWidgetItem(f"{pack.get('name', pack['id'])}\n" + " · ".join(tags))
            item.setData(Qt.UserRole, pack)
            if pack["id"] in self.icons:
                item.setIcon(self.icons[pack["id"]][1])
            self.list.addItem(item)
            if pack["id"] == chosen:
                self.list.setCurrentItem(item)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self.empty.setVisible(self.loaded and not self.packs)
        self.selection_changed()

    # ── 받아서 설치 ──
    def updates(self):
        return pending(self.app, self.packs, owner_tag(self.key())) if self.packs else []

    def count_view(self, item):
        """목록에서 팩을 눌러 보면 조회 1 (내 팩·이미 센 팩은 빼고)"""
        pack = item.data(Qt.UserRole) if item else None
        if not pack or pack["id"] in _viewed or pack.get("by") == owner_tag(self.key()):
            return
        _viewed.add(pack["id"])
        threading.Thread(target=lambda: self._ping(pack["id"]), daemon=True).start()

    @staticmethod
    def _ping(pack_id):
        try:
            market_request(f"/view/{pack_id}", b"", timeout=10, limit=4096)
        except MarketError:
            pass

    def set_auto_update(self, on):
        self.app.cfg[AUTO] = bool(on)
        self.app.save_cfg()

    def install_selected(self):
        pack = self.current()
        if not pack or self.busy:
            return
        self.show_status(f"‘{pack.get('name')}’ 팩을 받는 중…")
        self.run("download", self.download, pack)

    def update_all(self):
        packs = self.updates()
        if not packs or self.busy:
            return
        self.show_status(f"받은 팩 {len(packs)}개를 새 판으로 받는 중…")
        self.run("updates", lambda: [self.download(pack, True) for pack in packs])

    def after_updates(self, _tag, result, error):
        if error:
            self.show_status(error)
            return
        done, failed = apply_updates(self.app, result or [])
        self.installed.emit()
        self.fill()
        self.show_status((f"{len(done)}개 팩을 새 판으로 바꿨어요. " if done else "")
                         + (f"바꾸지 못한 팩: {', '.join(failed)}" if failed else ""))

    @staticmethod
    def download(pack, update=False):
        data = market_request(f"/pack/{pack['id']}" + ("?update=1" if update else ""), timeout=90)
        handle, path = tempfile.mkstemp(prefix="mb-market-", suffix=".mbpack")
        with os.fdopen(handle, "wb") as out:
            out.write(data)
        return pack, path

    def after_download(self, _tag, result, error):
        if error:
            self.show_status(error)
            return
        pack, path = result
        try:
            self.install_file(pack, path)
        finally:
            try:
                os.remove(path)
            except OSError:
                pass

    def install_file(self, pack, path):
        try:
            info, cover = inspect_archive(path)
            if info["id"] != pack["id"]:
                raise ValueError("받은 팩의 ID가 목록과 달라요.")
            update = info["id"] in self.installed_ids()
            chooser = GroupChooser(self.app, info["id"]) if info["kind"] == "character" and not update else None
            if not archive_preview(self, info, cover, accept_text="새 버전으로 바꾸기" if update else "이 PC에 설치",
                                   chooser=chooser):
                self.show_status("")
                return
            project = load_archive(path)
            if update:
                replace_pack(self.app, project)
            else:
                install_into(self.app, project)
            if chooser is not None:
                set_group(self.app, project.id, chooser.value())
            remember(self.app, pack)
            self.app.save_cfg()
        except PACK_ERRORS as failure:
            self.show_status(str(failure))
            return
        self.installed.emit()
        self.fill()
        where = f" ‘{group_label(group_of(self.app, project.id))}’ 그룹에 넣었어요. 환경설정을 다시 열면 부를 친구 목록에 보여요." \
            if project.kind == "character" else ""
        self.show_status(f"‘{project.name}’ 팩을 " + ("새 버전으로 바꿨어요." if update else "설치했어요.") + where)

    # ── 신고 / 내리기 ──
    def ask(self, title, text, yes):
        box = QMessageBox(QMessageBox.Question, title, "", parent=self)
        box.setTextFormat(Qt.PlainText)
        box.setText(text)
        accept = box.addButton(yes, QMessageBox.AcceptRole)
        cancel = box.addButton("취소", QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec_()
        return box.clickedButton() is accept

    def report_selected(self):
        pack = self.current()
        if not pack or not self.ask("팩 신고", f"‘{pack.get('name')}’ 팩을 신고할까요?\n"
                                    "남의 그림을 허락 없이 썼거나 부적절한 팩이면 신고해 주세요. "
                                    "신고가 여러 번 쌓이면 목록에서 내려가요.", "신고"):
            return
        key = self.key()
        self.run("report", lambda: market_request(f"/report/{pack['id']}", b"", {"x-owner-key": key}))

    def after_report(self, _tag, _result, error):
        self.show_status(error or "신고했어요. 고마워요.")
        if not error:
            self.load(quiet=True)

    def remove_selected(self):
        pack = self.current()
        if not pack or not self.ask("내 팩 내리기", f"‘{pack.get('name')}’ 팩을 창작마당에서 내릴까요?\n"
                                    "이미 받은 사람의 PC에 설치된 팩은 그대로 남아요.", "내리기"):
            return
        key = self.key()
        self.run("remove", lambda: market_request(f"/remove/{pack['id']}", b"", {"x-owner-key": key}))

    def after_remove(self, _tag, _result, error):
        self.show_status(error or "창작마당에서 내렸어요.")
        if not error:
            self.load(quiet=True)

    # ── 올리기 ──
    def upload_pack(self):
        if self.busy:
            return
        try:
            paths, _ = run_native_dialog(QFileDialog.getOpenFileNames, self, "창작마당에 올릴 팩", "", PACK_FILTER)
        except PACK_ERRORS as failure:
            self.show_status(str(failure))
            return
        if not paths:
            return
        packs, failures = inspect_pack_files(paths, max_bytes=MAX_UPLOAD)
        selected = []
        if len(packs) == 1:
            pack = packs[0]
            if archive_preview(self, pack.info, pack.cover, accept_text="창작마당에 올리기"):
                selected = [pack]
        elif packs:
            selected = [pack for pack, _ in batch_preview(self, packs, "선택한 팩 올리기")]
        if not selected:
            if failures:
                self.show_status("\n".join(failures))
            return
        if not self.ask("창작마당에 올리기",
                        f"선택한 팩 {len(selected)}개를 올리면 누구나 받아 쓸 수 있어요.\n"
                        "남이 그린 그림이나 캐릭터를 허락 없이 올리지 말아 주세요.\n"
                        "같은 팩 ID로 다시 올리면 새 버전으로 바뀌어요. (이 PC에서만)", "올리기"):
            return
        key = self.key()
        self.show_status(f"팩 {len(selected)}개를 올리는 중…")
        self.run("upload", self.upload_files, selected, key, failures)

    @staticmethod
    def upload_files(packs, key, failures):
        added, updated = [], []
        failures = list(failures)
        headers = {"x-owner-key": key, "Content-Type": "application/octet-stream"}
        for pack in packs:
            try:
                with pack.path.open("rb") as source:
                    data = source.read(MAX_UPLOAD + 1)
                if len(data) > MAX_UPLOAD:
                    raise ValueError("팩 파일은 20MB 이하여야 해요.")
                if inspect_archive(BytesIO(data)) != (pack.info, pack.cover):
                    raise ValueError("미리보기 이후 팩 파일이 바뀌었어요. 다시 선택해 주세요.")
                load_archive(BytesIO(data))
                result = json.loads(market_request("/upload", data, headers, timeout=120).decode("utf-8"))
                if not isinstance(result, dict) or not result.get("ok"):
                    raise MarketError("창작마당에서 팩 등록을 확인하지 못했어요.")
            except (MarketError, *PACK_ERRORS) as failure:
                failures.append(f"{pack.path.name} · {failure}")
                continue
            if result.get("updated"):
                updated.append(pack.path.name)
            else:
                added.append(pack.path.name)
        return added, updated, failures

    def after_upload(self, _tag, result, error):
        if error:
            self.show_status(error)
            return
        added, updated, failures = result
        messages = []
        if added:
            messages.extend([f"{len(added)}개 팩을 창작마당에 올렸어요.", ", ".join(added)])
        if updated:
            messages.extend([f"{len(updated)}개 팩을 새 버전으로 올렸어요.", ", ".join(updated)])
        if failures:
            messages.extend([f"{len(failures)}개 파일을 올리지 못했어요.", *failures])
        self.show_status("\n".join(messages))
        if added or updated:
            self.load(quiet=True)
