"""제작 팩 캐릭터를 넣을 그룹 고르기 (설치할 때 · 설치한 팩 '그룹 바꾸기…')."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from minibuddies.authoring.pack_groups import LOOSE, NAME_LIMIT, choices, clean_name, group_of, set_group

NEW = "__new__"
DEFAULT_NEW = "창작마당"


class GroupChooser(QWidget):
    """[넣을 그룹 ▾] + (새 그룹이면) [그룹 이름]"""

    def __init__(self, app, char=None, parent=None):
        super().__init__(parent)
        self.combo = QComboBox()
        self.combo.addItem("새 그룹 만들기", NEW)
        for text, value in choices(app):
            self.combo.addItem(text, value)
        self.combo.addItem(LOOSE, "")
        self.name = QLineEdit(DEFAULT_NEW)
        self.name.setMaxLength(NAME_LIMIT)
        self.name.setPlaceholderText("새 그룹 이름")
        current = group_of(app, char) if char else None
        if current is None and char and char in app.chars:
            current = ""                              # 이미 깔린 캐릭터인데 그룹이 없으면 '그 밖의 친구들'
        if current is None:                           # 처음 받는 캐릭터: 같은 이름 새 그룹이 있으면 거기, 아니면 새 '창작마당'
            current = next((v for _t, v in choices(app) if v == "new:" + DEFAULT_NEW), NEW)
        index = self.combo.findData(current)
        self.combo.setCurrentIndex(index if index >= 0 else 0)
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("넣을 그룹", self.combo)
        form.addRow("새 그룹 이름", self.name)
        self.form = form
        self.combo.currentIndexChanged.connect(self.sync)
        self.sync()

    def sync(self, *_):
        new = self.combo.currentData() == NEW
        self.name.setVisible(new)
        self.form.labelForField(self.name).setVisible(new)

    def value(self):
        data = self.combo.currentData()
        if data == NEW:
            name = clean_name(self.name.text()) or DEFAULT_NEW
            return "new:" + name
        return data or None


def ask_group(parent, app, char, title):
    """설치한 캐릭터의 그룹을 고르게 하고 바로 저장. 고르면 True"""
    dialog = QDialog(parent)
    dialog.setWindowTitle("그룹 고르기")
    head = QLabel(f"‘{title}’을(를) 부를 친구 목록의 어느 그룹에 넣을까요?")
    head.setTextFormat(Qt.PlainText)
    head.setWordWrap(True)
    chooser = GroupChooser(app, char, dialog)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText("이 그룹에 넣기")
    buttons.button(QDialogButtonBox.Cancel).setText("취소")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout = QVBoxLayout(dialog)
    layout.addWidget(head)
    layout.addWidget(chooser)
    layout.addWidget(QLabel("부를 친구 목록과 우클릭 '멤버 부르기'에서 이 그룹에 보여요."))
    layout.addWidget(buttons)
    dialog.resize(380, 150)
    if dialog.exec_() != QDialog.Accepted:
        return False
    set_group(app, char, chooser.value())
    return True
