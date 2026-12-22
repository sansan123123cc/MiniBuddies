"""Part groups and independently keyed stacking order for the rig inspector."""

from copy import deepcopy

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from minibuddies.authoring.rig import MAX_SAMPLES, RigRenderer, sample_times
from minibuddies.authoring.rig_layers import (
    blocks, drawing_order, flatten, layer_at, refresh_orders, set_layer_key, validate_groups,
)
from minibuddies.ui.editor.widgets import show_error


def button(text, slot):
    result = QPushButton(text)
    result.setAutoDefault(False)
    result.clicked.connect(slot)
    return result


def finish(layout, dialog):
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText("적용")
    buttons.button(QDialogButtonBox.Cancel).setText("취소")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)


def reorder(bones, key, offset, *, whole=False):
    """Move one sibling inside its group, or move the whole block."""
    rows = blocks(bones)
    i = next(i for i, row in enumerate(rows) if key in row)
    items, index = (rows, i) if whole else (rows[i], rows[i].index(key))
    if not whole and len(items) == 1:
        items, index = rows, i
    target = index + offset
    if not 0 <= target < len(items):
        return bones
    items.insert(target, items.pop(index))
    return {k: bones[k] for k in flatten(rows)}


class GroupMembers(QDialog):
    def __init__(self, parent, selected, group=None):
        super().__init__(parent)
        self.setWindowTitle("그룹 편집" if group else "새 파츠 그룹")
        self.group = group
        self.name = QLineEdit(group or "")
        self.name.setMaxLength(40)
        self.name.setPlaceholderText("그룹 이름 (예: 몸통, 오른팔)")
        self.parts = QListWidget()
        self.parts.setMinimumSize(300, 235)
        for key, bone in parent.bones.items():
            if bone.get("group") not in (None, group):
                continue
            item = QListWidgetItem(bone["name"], self.parts)
            item.setData(Qt.UserRole, key)
            checked = bone.get("group") == group if group else key == selected
            item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        layout = QVBoxLayout(self)
        layout.addWidget(self.name)
        layout.addWidget(QLabel("함께 그릴 파츠를 선택하세요. 다른 그룹의 파츠는 제외돼요."))
        layout.addWidget(self.parts)
        finish(layout, self)

    def accept(self):
        name = self.name.text().strip()
        if not name or not name.isprintable():
            show_error(self, "그룹 이름을 입력하세요.")
            return
        if any(b.get("group") == name and name != self.group for b in self.parent().bones.values()):
            show_error(self, "이미 사용 중인 그룹 이름이에요.")
            return
        members = [self.parts.item(i) for i in range(self.parts.count())]
        self.ids = [item.data(Qt.UserRole) for item in members if item.checkState() == Qt.Checked]
        if not self.ids:
            show_error(self, "그룹에 넣을 파츠를 선택하세요.")
            return
        super().accept()


class LayerDialog(QDialog):
    """Stage changes locally until OK. A keyed move can never split a group."""

    def __init__(self, panel, clip=None):
        super().__init__(panel)
        self.panel = panel
        self.clip = clip
        self.tick = panel.slider.value()
        self.bones = {b["id"]: deepcopy(b) for b in panel.bones}
        self.keyed = clip is not None
        self.setWindowTitle(f"레이어 순서 · {self.tick}틱" if self.keyed else "파츠 그룹 · 기본 순서")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["아래일수록 앞쪽"])
        self.tree.setMinimumSize(302, 374)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.currentItemChanged.connect(self.select)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(256, 256)
        self.preview.setStyleSheet("background: #393143; border-radius: 6px")
        self.target = QComboBox()
        self.target.setMinimumContentsLength(12)
        self.target.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.back = button("바로 뒤로", lambda: self.place(False))
        self.front = button("바로 앞으로", lambda: self.place(True))
        self.up = button("↑ 뒤로", lambda: self.step(-1))
        self.down = button("↓ 앞으로", lambda: self.step(1))
        layout = QVBoxLayout(self)
        text = ("다음 순서 키까지 적용해요. 그룹 이름을 선택하면 통째로, 파츠를 선택하면 그룹 안에서 움직여요."
                if self.keyed else "기본 순서는 모든 동작에 적용돼요. 그룹 안의 파츠를 선택하면 내부 순서를 바꿀 수 있어요.")
        hint = QLabel(text)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        body = QHBoxLayout()
        left = QVBoxLayout()
        left.addWidget(self.tree)
        moves = QHBoxLayout()
        moves.addWidget(self.up)
        moves.addWidget(self.down)
        left.addLayout(moves)
        if not self.keyed:
            self.add = button("새 그룹…", lambda: self.edit_group(False))
            self.edit = button("그룹 편집…", lambda: self.edit_group(True))
            self.split = button("그룹 해제", self.ungroup)
            groups = QHBoxLayout()
            for control in (self.add, self.edit, self.split):
                groups.addWidget(control)
            left.addLayout(groups)
        body.addLayout(left, 1)
        right = QVBoxLayout()
        right.addWidget(self.preview, 0, Qt.AlignCenter)
        right.addWidget(QLabel("그룹 전체 또는 단일 파츠를 옮길 기준"))
        right.addWidget(self.target)
        relative = QHBoxLayout()
        relative.addWidget(self.back)
        relative.addWidget(self.front)
        right.addLayout(relative)
        body.addLayout(right)
        layout.addLayout(body, 1)
        if self.keyed and clip.get("drawings"):
            note = QLabel("파츠 미리보기예요. 통원화와 원화를 변형하는 구간에는 파츠 순서가 보이지 않아요.")
            note.setWordWrap(True)
            layout.addWidget(note)
        finish(layout, self)
        selected = (panel.bone() or {}).get("id")
        if self.keyed:
            previous = layer_at(clip, self.tick)
            poses = panel.canvas.renderer.poses(clip, self.tick)
            initial = drawing_order(self.bones, poses, previous["order"] if previous else ())
            self.arrange(blocks(self.bones, initial))
        self.refresh(selected, whole=self.keyed)

    def arrange(self, rows):
        self.bones = {k: self.bones[k] for k in flatten(rows)}

    def title(self, row):
        bone = self.bones[row[0]]
        return f"▣  {bone['group']}  ({len(row)})" if bone.get("group") else bone["name"]

    def refresh(self, selected, whole=False):
        self.tree.blockSignals(True)
        self.tree.clear()
        chosen = None
        for row in blocks(self.bones):
            root = QTreeWidgetItem(self.tree, [self.title(row)])
            root.setData(0, Qt.UserRole, row[0])
            if selected in row:
                chosen = root
            if self.bones[row[0]].get("group"):
                for key in row:
                    item = QTreeWidgetItem(root, [self.bones[key]["name"]])
                    item.setData(0, Qt.UserRole, key)
                    if key == selected and not whole:
                        chosen = item
                root.setExpanded(True)
        self.tree.setCurrentItem(chosen or self.tree.topLevelItem(0))
        self.tree.scrollToItem(self.tree.currentItem(), QAbstractItemView.PositionAtCenter)
        self.tree.blockSignals(False)
        self.select()
        self.render_preview()

    def current(self):
        return self.tree.currentItem().data(0, Qt.UserRole)

    def select(self, *_):
        item = self.tree.currentItem()
        if item is None:
            return
        key = self.current()
        group = self.bones[key].get("group")
        if not self.keyed:
            self.edit.setEnabled(bool(group))
            self.split.setEnabled(bool(group))
        previous = self.target.currentData()
        self.target.clear()
        rows = blocks(self.bones)
        for row in rows:
            if key not in row:
                self.target.addItem(self.title(row), row[0])
        target = self.target.findData(previous)
        if target < 0:
            target = next((i for i in range(self.target.count())
                           if self.bones[self.target.itemData(i)].get("group")), 0)
        self.target.setCurrentIndex(target)
        self.front.setEnabled(bool(self.target.count()))
        self.back.setEnabled(bool(self.target.count()))
        child = item.parent() is not None
        self.up.setText("↑ 그룹 안 뒤로" if child else "↑ 뒤로")
        self.down.setText("↓ 그룹 안 앞으로" if child else "↓ 앞으로")
        if child:
            index = item.parent().indexOfChild(item)
            count = item.parent().childCount()
        else:
            index = next(i for i, row in enumerate(rows) if key in row)
            count = len(rows)
        self.up.setEnabled(index > 0)
        self.down.setEnabled(index + 1 < count)

    def step(self, offset):
        key = self.current()
        whole = self.tree.currentItem().parent() is None
        self.bones = reorder(self.bones, key, offset, whole=whole)
        self.refresh(key, whole)

    def place(self, front):
        key, target = self.current(), self.target.currentData()
        if not target:
            return
        rows = blocks(self.bones)
        row = next(row for row in rows if key in row)
        rows.remove(row)
        index = next(i for i, row in enumerate(rows) if target in row)
        rows.insert(index + int(front), row)
        self.arrange(rows)
        self.refresh(key, whole=True)

    def assign_group(self, name, members, previous=None):
        for key, bone in self.bones.items():
            if key in members:
                bone["group"] = name
            elif previous and bone.get("group") == previous:
                del bone["group"]
        self.arrange(blocks(self.bones))
        self.refresh(members[0] if members else self.current(), whole=True)

    def edit_group(self, editing):
        key = self.current()
        dialog = GroupMembers(self, key, self.bones[key].get("group") if editing else None)
        if dialog.exec_() == QDialog.Accepted:
            self.assign_group(dialog.name.text().strip(), dialog.ids, dialog.group)
        dialog.deleteLater()

    def ungroup(self):
        self.assign_group(None, [], self.bones[self.current()]["group"])

    def render_preview(self):
        panel = self.panel
        renderer = RigRenderer(list(self.bones.values()), panel.images, panel.frames, panel.clips,
                               panel.rig.get("controls"))
        if self.keyed:
            clip = dict(self.clip, drawings=[], layer_keys=[{"at": 0, "order": list(self.bones)}])
            image = renderer.frame(clip, self.tick)
        else:
            image = renderer.frame(None, 0)
        self.preview.setPixmap(QPixmap.fromImage(image))

    def accept(self):
        panel = self.panel
        if self.keyed:
            if not save_order(panel, list(self.bones)):
                return
        else:
            try:
                validate_groups(self.bones)
            except ValueError as error:
                show_error(self, error)
                return
            panel.bones[:] = self.bones.values()
            refresh_orders(panel.rig)
            panel.changed()
            panel.refresh_bones(self.current())
        super().accept()


def save_order(panel, order):
    clip = panel.clip()
    change = dict(clip)
    set_layer_key(change, panel.slider.value(), order)
    try:
        if len(change.get("layer_keys", ())) > MAX_SAMPLES:
            raise ValueError(f"순서 키는 동작마다 최대 {MAX_SAMPLES}개예요.")
        sample_times(change)
    except ValueError as error:
        show_error(panel, error)
        return False
    set_layer_key(clip, panel.slider.value(), order)
    panel.changed()
    panel.refresh_fields()
    return True


class LayerBar(QWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.keys = QComboBox()
        self.keys.setMinimumContentsLength(10)
        self.keys.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.keys.activated.connect(self.jump)
        self.set_key = button("순서 지정…", self.assign)
        self.reset = button("기본 순서로", lambda: save_order(panel, []))
        self.reset.setToolTip("이 시점부터 기본 순서로 돌아가는 키를 추가해요.")
        self.remove = button("순서 키 삭제", lambda: save_order(panel, None))
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        for control in (QLabel("레이어"), self.keys, self.set_key, self.reset, self.remove):
            row.addWidget(control, 1 if control is self.keys else 0)

    def refresh(self, clip, tick, rebuild):
        self.setVisible(self.panel.animating() and clip is not None and bool(self.panel.bones))
        if rebuild:
            self.keys.clear()
            for key in clip.get("layer_keys", ()) if clip else ():
                text = "지정 순서" if key["order"] else "기본 순서"
                self.keys.addItem(f"{key['at']}틱 · {text}", key["at"])
        active = layer_at(clip, tick)
        self.keys.setPlaceholderText("기본 순서")
        self.keys.setCurrentIndex(self.keys.findData(active["at"]) if active else -1)
        self.remove.setEnabled(bool(active and active["at"] == tick))

    def jump(self, index):
        self.panel.stop()
        self.panel.slider.setValue(self.keys.itemData(index))

    def assign(self):
        self.panel.stop()
        dialog = LayerDialog(self.panel, self.panel.clip())
        dialog.exec_()
        dialog.deleteLater()
