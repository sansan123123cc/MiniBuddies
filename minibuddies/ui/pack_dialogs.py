"""Shared previews for opening, installing, and uploading packs."""

from dataclasses import dataclass
from pathlib import Path
from zipfile import BadZipFile

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPlainTextEdit,
    QStackedWidget, QVBoxLayout, QWidget,
)

from minibuddies.authoring.archive import inspect_archive
from minibuddies.ui.editor.widgets import SpritePreview
from minibuddies.ui.pack_group import GroupChooser


PACK_FILTER = "MiniBuddies 팩 (*.mbpack *.zip)"
PACK_ERRORS = (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, BadZipFile)
PACK_KINDS = {"character": "캐릭터", "plugin": "플러그인", "skin": "스킨 팩"}


@dataclass(frozen=True)
class PackFile:
    path: Path
    info: dict
    cover: bytes | None


def inspect_pack_files(paths, *, max_bytes=None):
    packs, failures, ids = [], [], set()
    for name in paths:
        path = Path(name)
        try:
            if max_bytes is not None and path.stat().st_size > max_bytes:
                raise ValueError(f"팩 파일은 {max_bytes // (1024 * 1024)}MB 이하여야 해요.")
            info, cover = inspect_archive(path)
            if info["id"] in ids:
                raise ValueError(f"선택한 파일에 같은 팩 ID가 이미 있어요. {info['id']}")
        except PACK_ERRORS as error:
            failures.append(f"{path.name} · {error}")
            continue
        packs.append(PackFile(path, info, cover))
        ids.add(info["id"])
    return packs, failures


class PackDetails(QWidget):
    def __init__(self):
        super().__init__()
        self.sprite = SpritePreview(180)
        self.title = QLabel()
        self.title.setTextFormat(Qt.PlainText)
        self.title.setWordWrap(True)
        self.title.setStyleSheet("font-size:16pt;font-weight:bold;")
        self.details = QLabel()
        self.details.setTextFormat(Qt.PlainText)
        self.details.setWordWrap(True)
        self.counts = QLabel()
        self.counts.setWordWrap(True)
        self.description = QPlainTextEdit()
        self.description.setReadOnly(True)
        self.description.setPlaceholderText("설명 없음")
        fields = QVBoxLayout()
        for widget in (self.title, self.details, self.counts, self.description):
            fields.addWidget(widget)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.sprite)
        layout.addLayout(fields, 1)

    def display(self, info, cover):
        self.sprite.display(cover)
        self.title.setText(info["name"])
        target = f"대상 {info['target']}" if info["kind"] == "skin" else ""
        self.details.setText(" · ".join(
            value for value in (PACK_KINDS[info["kind"]], info["id"], info.get("author"), target) if value))
        self.counts.setText(
            f"개별 동작 {info['actions']} · 상호작용 {info['interactions']} · 기본 프레임 {info['frames']}"
            + (f" · 스킨 {len(info['skins'])}개" if info.get("skins") else "")
            + (f" · 효과 {info['effects']}개" if info.get("effects") else ""))
        self.description.setPlainText(info.get("description", ""))


def archive_preview(parent, info, cover, *, accept_text="에디터에서 열기", chooser=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle("MiniBuddies 팩 미리보기")
    details = PackDetails()
    details.display(info, cover)
    buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Cancel).setText("취소")
    buttons.addButton(accept_text, QDialogButtonBox.AcceptRole)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addWidget(details)
    if chooser is not None:                      # 캐릭터 팩: 부를 친구 목록에서 넣을 그룹
        chooser.setParent(dialog)
        layout.addWidget(chooser)
    layout.addWidget(buttons)
    dialog.resize(510, 250 if chooser is None else 300)
    accepted = dialog.exec_() == QDialog.Accepted
    if chooser is not None:
        chooser.setParent(None)                  # 창이 닫혀 지워져도 고른 그룹은 읽을 수 있게
    return accepted


def batch_preview(parent, packs, accept_text, *, app=None):
    dialog = QDialog(parent)
    dialog.setWindowTitle("MiniBuddies 팩 미리보기")
    listing = QListWidget()
    listing.setMinimumWidth(224)
    listing.setAlternatingRowColors(True)
    listing.setStyleSheet(
        "QListWidget{background:white;alternate-background-color:#fff8fb;border:1px solid #f0c3d6;border-radius:8px;}"
        "QListWidget::item{padding:5px 8px;}"
        "QListWidget::item:selected{background:#ffd6ea;color:#7a2350;}"
    )
    details = PackDetails()
    details.description.setMinimumHeight(96)
    groups = QStackedWidget()
    choosers = []
    for pack in packs:
        item = QListWidgetItem(pack.info["name"], listing)
        item.setToolTip(f"{pack.info['id']} · {pack.path.name}")
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Checked)
        chooser = GroupChooser(app, pack.info["id"]) if app is not None and pack.info["kind"] == "character" else None
        choosers.append(chooser)
        groups.addWidget(chooser or QWidget())

    def show_pack(row):
        if row >= 0:
            pack = packs[row]
            details.display(pack.info, pack.cover)
            groups.setCurrentIndex(row)
            groups.setVisible(choosers[row] is not None)

    buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Cancel).setText("취소")
    accept = buttons.addButton(accept_text, QDialogButtonBox.AcceptRole)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)

    def chosen_rows():
        return [row for row in range(listing.count()) if listing.item(row).checkState() == Qt.Checked]

    def sync_accept():
        accept.setEnabled(bool(chosen_rows()))

    listing.itemChanged.connect(sync_accept)
    listing.currentRowChanged.connect(show_pack)
    body = QHBoxLayout()
    body.addWidget(listing, 1)
    preview = QVBoxLayout()
    preview.addWidget(details, 1)
    preview.addWidget(groups)
    body.addLayout(preview, 2)
    layout = QVBoxLayout(dialog)
    layout.addLayout(body, 1)
    layout.addWidget(buttons)
    listing.setCurrentRow(0)
    sync_accept()
    dialog.resize(840, 460)
    if dialog.exec_() != QDialog.Accepted:
        return []
    return [(packs[row], choosers[row].value() if choosers[row] is not None else None) for row in chosen_rows()]
