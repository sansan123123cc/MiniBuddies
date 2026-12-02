"""창작마당 — 다른 사람이 올린 팩을 둘러보고 설치하거나, 내가 만든 팩을 올려 공유한다."""

import hashlib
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
    QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QSizePolicy, QVBoxLayout,
)

from minibuddies.authoring.archive import inspect_archive, load_archive
from minibuddies.authoring.installed import install_into, installed_packs, uninstall_from
from minibuddies.authoring.pack_groups import group_of, label as group_label, set_group
from minibuddies.ui.pack_group import GroupChooser
from minibuddies.ui.pack_dialogs import PACK_ERRORS, PACK_FILTER, PACK_KINDS, archive_preview
from minibuddies.ui.window_order import run_native_dialog

MARKET_URL = "https://minibuddies-market.jhr911.workers.dev"
MAX_UPLOAD = 20 * 1024 * 1024
MAX_DOWNLOAD = 24 * 1024 * 1024
KIND_FILTER = [("", "전체"), ("character", "캐릭터"), ("skin", "스킨 팩"), ("plugin", "플러그인")]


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
        self.refresh_button = QPushButton("새로고침")
        self.refresh_button.setAutoDefault(False)
        self.refresh_button.clicked.connect(lambda: self.load())
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.kind)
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
        self.upload_button = QPushButton("내 팩 올리기…")
        self.upload_button.clicked.connect(self.upload_pack)
        buttons = QHBoxLayout()
        for button in (self.install_button, self.report_button, self.remove_button):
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
            self.show_status(f"팩 {len(self.packs)}개를 불러왔어요." if self.packs else "")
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
        self.list.clear()
        for pack in self.packs:
            if kind and pack.get("kind") != kind:
                continue
            if words and words not in f"{pack.get('name', '')} {pack.get('author', '')} {pack['id']}".casefold():
                continue
            tags = [PACK_KINDS.get(pack.get("kind"), pack.get("kind", "")), pack.get("author") or "만든 사람 없음",
                    f"받기 {pack.get('downloads', 0)}"]
            if pack["id"] in have:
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
    def install_selected(self):
        pack = self.current()
        if not pack or self.busy:
            return
        self.show_status(f"‘{pack.get('name')}’ 팩을 받는 중…")
        self.run("download", self.download, pack)

    @staticmethod
    def download(pack):
        data = market_request(f"/pack/{pack['id']}", timeout=90)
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
            chooser = GroupChooser(self.app, info["id"]) if info["kind"] == "character" else None
            if not archive_preview(self, info, cover, accept_text="새 버전으로 바꾸기" if update else "이 PC에 설치",
                                   chooser=chooser):
                self.show_status("")
                return
            project = load_archive(path)
            if update:
                uninstall_from(self.app, project.id)
            install_into(self.app, project)
            if chooser is not None:
                set_group(self.app, project.id, chooser.value())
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
            path, _ = run_native_dialog(QFileDialog.getOpenFileName, self, "창작마당에 올릴 팩", "", PACK_FILTER)
            if not path:
                return
            if os.path.getsize(path) > MAX_UPLOAD:
                raise ValueError("팩이 너무 커요. 20MB 이하로 줄여 주세요.")
            info, cover = inspect_archive(path)
            load_archive(path)                     # 설치할 때와 같은 검사를 미리 해 봄
            if not archive_preview(self, info, cover, accept_text="창작마당에 올리기"):
                return
            if not self.ask("창작마당에 올리기",
                            "올리면 누구나 이 팩을 받아 쓸 수 있어요.\n"
                            "남이 그린 그림이나 캐릭터를 허락 없이 올리지 말아 주세요.\n"
                            "같은 팩 ID로 다시 올리면 새 버전으로 바뀌어요. (이 PC에서만)", "올리기"):
                return
            with open(path, "rb") as source:
                data = source.read()
        except PACK_ERRORS as failure:
            self.show_status(str(failure))
            return
        key = self.key()
        self.show_status(f"‘{info['name']}’ 팩을 올리는 중…")
        self.run("upload", lambda: json.loads(market_request(
            "/upload", data, {"x-owner-key": key, "Content-Type": "application/octet-stream"}, timeout=120).decode("utf-8")))

    def after_upload(self, _tag, result, error):
        if error:
            self.show_status(error)
            return
        self.show_status("새 버전으로 올렸어요!" if result.get("updated") else "창작마당에 올렸어요! 이제 누구나 받을 수 있어요.")
        self.load(quiet=True)
