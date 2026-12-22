"""Select a continuous path of child joints on one transparent part."""

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import (
    QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from minibuddies.authoring.rig import MAX_BEND_RADIUS
from minibuddies.authoring.rig_chain import bend_steps, validate_bend
from minibuddies.ui.editor.widgets import options, show_error, spin


class RigBendDialog(QDialog):
    def __init__(self, parent, bone, bones):
        super().__init__(parent)
        self.setWindowTitle("파츠 휘기 설정")
        self.setMinimumWidth(430)
        self.bone = bone
        self.bones = {b["id"]: b for b in bones}
        self.by_parent = {}
        for child in bones:
            self.by_parent.setdefault(child.get("parent"), []).append((child["name"], child["id"]))
        self.rows = []
        layout = QVBoxLayout(self)
        note = QLabel("파츠의 시작점에서 끝으로 이어지는 뼈를 차례로 고르세요. "
                      "범위가 클수록 관절 양쪽으로 넓게 휘어요.")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.area = QScrollArea()
        self.scroll = QTimer(self, singleShot=True)
        self.scroll.timeout.connect(lambda: self.area.ensureWidgetVisible(self.rows[-1][0]))
        self.area.setWidgetResizable(True)
        contents = QWidget()
        self.lines = QVBoxLayout(contents)
        self.lines.addStretch()
        self.area.setWidget(contents)
        layout.addWidget(self.area, 1)
        controls = QHBoxLayout()
        self.more = QPushButton("다음 관절 추가")
        self.less = QPushButton("마지막 관절 빼기")
        self.more.clicked.connect(self.append_next)
        self.less.clicked.connect(self.remove_last)
        for button in (self.more, self.less):
            button.setAutoDefault(False)
            controls.addWidget(button)
        layout.addLayout(controls)
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        for step in bend_steps(bone.get("bend") or {}):
            self.add_row(step.get("joint"), step.get("radius", 16))
        _, self.joint, self.radius = self.rows[0]
        self.update_fields()
        self.resize(480, 400)

    def last(self):
        return self.rows[-1][1].currentData() if self.rows else self.bone["id"]

    def add_row(self, selected, value):
        index = len(self.rows)
        line = QWidget()
        row = QHBoxLayout(line)
        row.setContentsMargins(0, 0, 0, 0)
        choices = self.by_parent.get(self.last(), [])
        if not index:
            choices = [("없음", None), *choices]
        joint = options(choices, selected)
        radius = spin(1, MAX_BEND_RADIUS, value, " px")
        joint.setAccessibleName(f"휘기 관절 {index + 1}")
        radius.setAccessibleName(f"관절 {index + 1} 양쪽 범위")
        row.addWidget(QLabel(f"관절 {index + 1}"))
        row.addWidget(joint, 1)
        row.addWidget(QLabel("범위"))
        row.addWidget(radius)
        self.lines.insertWidget(index, line)
        self.rows.append((line, joint, radius))
        joint.currentIndexChanged.connect(lambda _: self.trim(index + 1))

    def update_fields(self):
        selected = self.last()
        self.radius.setEnabled(self.joint.currentData() is not None)
        self.more.setEnabled(bool(selected and self.by_parent.get(selected)))
        self.less.setEnabled(len(self.rows) > 1)
        if not selected:
            self.hint.setText("첫 관절을 ‘없음’으로 두면 이 파츠의 휘기가 해제돼요.")
        elif self.more.isEnabled():
            self.hint.setText("앞쪽 관절을 바꾸면 그 뒤의 연결은 다시 골라야 해요.")
        else:
            self.hint.setText("더 이어서 휘려면 마지막 관절에 하위 뼈를 먼저 추가하세요.")

    def append_next(self):
        joint = self.last()
        choices = self.by_parent.get(joint)
        if not joint or not choices:
            return
        self.add_row(choices[0][1], self.rows[-1][2].value())
        self.update_fields()
        self.scroll.start(0)

    def trim(self, count):
        while len(self.rows) > count:
            widget, _, _ = self.rows.pop()
            self.lines.removeWidget(widget)
            widget.deleteLater()
        self.update_fields()

    def remove_last(self):
        self.trim(max(1, len(self.rows) - 1))

    def accept(self):
        steps = [{"joint": box.currentData(), "radius": radius.value()}
                 for _, box, radius in self.rows if box.currentData()]
        self.result_bend = steps[0] if steps else None
        if len(steps) > 1:
            self.result_bend["chain"] = steps[1:]
            try:
                validate_bend({**self.bone, "bend": self.result_bend}, self.bones, MAX_BEND_RADIUS)
            except ValueError as error:
                show_error(self, error)
                return
        super().accept()
