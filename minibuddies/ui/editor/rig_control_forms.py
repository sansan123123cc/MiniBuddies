"""Small editors for the live rig inspector. Values are committed by the owner."""
from uuid import uuid4

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QPushButton, QVBoxLayout, QWidget,
)

from minibuddies.authoring.rig_controls import MAX_VALUE, SOURCES
from minibuddies.authoring.rig_physics import AXES, FIELDS
from minibuddies.ui.editor.widgets import options, show_error, spin


def button(name, fn):
    b = QPushButton(name)
    b.clicked.connect(fn)
    b.setAutoDefault(False)
    return b


def row(*widgets):
    layout = QHBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    for w in widgets:
        layout.addWidget(w)
    return layout


def hint(text):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setWordWrap(True)
    return label


class ParameterDialog(QDialog):
    def __init__(self, parent, data=None):
        super().__init__(parent)
        self.setWindowTitle("파라미터 설정" if data else "파라미터 추가")
        self.setMinimumWidth(375)
        self.data = data or {}
        form = QFormLayout(self)
        self.name = QLineEdit(self.data.get("name", ""))
        self.name.setMaxLength(80)
        self.name.setPlaceholderText("예) 볼 부풀리기")
        self.source = options([(s, k) for k, s in SOURCES.items()], self.data.get("input", "manual"))
        form.addRow("이름", self.name)
        form.addRow("입력", self.source)
        fields = (("min", "최솟값", -100), ("default", "기본값", 0), ("max", "최댓값", 100))
        self.numbers = {}
        for key, label, default in fields:
            self.numbers[key] = spin(-MAX_VALUE, MAX_VALUE, self.data.get(key, default))
            form.addRow(label, self.numbers[key])
        self.period = spin(2, 36000, self.data.get("period", 180), " 틱")
        self.phase = spin(0, 100, self.data.get("phase", 0), " %")
        form.addRow("한 주기", self.period)
        form.addRow("시작 시점", self.phase)
        self.description = hint("")
        form.addRow(self.description)
        self.source.currentIndexChanged.connect(self.update_source)
        self.update_source()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def update_source(self):
        name = self.source.currentData()
        self.period.setEnabled(name in ("wave", "blink", "breath"))
        self.phase.setEnabled(self.period.isEnabled())
        self.description.setText({
            "manual": "여러 뼈를 연결한 뒤 동작 트랙에 값을 기록해 함께 움직여 보세요.",
            "wave": "최솟값과 최댓값 사이에서 반복해요. 약 60틱이 1초예요.",
            "blink": "기본값은 뜬 눈, 최댓값은 감은 눈으로 만들어 주세요.",
            "breath": "기본값에서 최댓값까지 천천히 오르내려요. 약 60틱이 1초예요.",
            "phase": "한 동작의 진행률에 따라 최솟값에서 최댓값까지 움직여요.",
        }.get(name, "입력이 강할수록 기본값에서 최댓값으로 움직여요."))
        if not self.data and self.sender():
            self.numbers["min"].setValue(-100 if name in ("manual", "wave", "wind") else 0)

    def accept(self):
        source = self.source.currentData()
        values = {k: box.value() for k, box in self.numbers.items()}
        if values["min"] >= values["max"] or not values["min"] <= values["default"] <= values["max"]:
            show_error(self, "최댓값은 최솟값보다 커야 하고, 기본값은 두 값 사이에 있어야 해요.")
            return
        self.result_data = dict(id=self.data.get("id") or uuid4().hex, input=source,
                                name=self.name.text().strip() or SOURCES[source], **values)
        if self.period.isEnabled():
            self.result_data.update(period=self.period.value(), phase=self.phase.value())
        super().accept()


class Masks(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        layout = QVBoxLayout(self)
        layout.addWidget(hint("마스크 파츠의 불투명한 부분에만 대상이 보여요. 눈동자를 흰자 안에 가둘 때 사용해요."))
        form = QFormLayout()
        self.source = options([(b["name"], b["id"]) for b in page.panel.bones if b.get("part")])
        self.invert = QCheckBox("반대로 적용 (바깥쪽에 표시)")
        self.hide = QCheckBox("마스크 그림 자체는 숨기기")
        form.addRow("마스크 파츠", self.source)
        form.addRow(self.invert)
        form.addRow(self.hide)
        layout.addLayout(form)
        layout.addLayout(row(button("대상에 적용", self.apply), button("연결 해제", self.remove)))
        self.list = QListWidget()
        self.list.itemClicked.connect(self.select)
        layout.addWidget(self.list)

    def select(self, item):
        self.page.select_part(item.data(Qt.UserRole))

    def refresh(self):
        self.list.clear()
        self.invert.setChecked(False)
        self.hide.setChecked(False)
        self.source.setCurrentIndex(next((i for i in range(self.source.count())
                                          if self.source.itemData(i) != self.page.bone()), -1))
        for m in self.page.data.get("masks", []):
            name = self.page.names[m["bone"]] + "  ←  " + self.page.names[m["source"]]
            self.list.addItem(name + ("  · 반전" if m.get("invert") else ""))
            self.list.item(self.list.count()-1).setData(Qt.UserRole, m["bone"])
            if m["bone"] == self.page.bone():
                self.list.setCurrentRow(self.list.count()-1)
                self.source.setCurrentIndex(self.source.findData(m["source"]))
                self.invert.setChecked(m.get("invert", False))
                self.hide.setChecked(m.get("hide", False))

    def replace(self, value):
        key = self.page.bone()
        items = [m for m in self.page.data.get("masks", []) if m["bone"] != key]
        if value:
            items.append(value)
        self.page.replace_field("masks", items)

    def apply(self):
        self.replace(dict(bone=self.page.bone(), source=self.source.currentData(),
                          invert=self.invert.isChecked(), hide=self.hide.isChecked()))

    def remove(self):
        self.replace(None)


class Springs(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.loading = False
        layout = QVBoxLayout(self)
        layout.addWidget(hint("기준 뼈의 움직임을 따라 대상 파츠가 흔들려요. 여러 축을 따로 추가할 수 있어요."))
        self.driver = options([(name, key) for key, name in page.names.items()])
        self.axis = options([(label, key) for key, label in AXES.items()])
        layout.addLayout(row(QLabel("기준 뼈"), self.driver, self.axis))
        self.axis.currentIndexChanged.connect(self.fields)
        self.inputs = {}
        form = QFormLayout()
        for name, (label, low, high, value) in FIELDS.items():
            box = spin(low, high, value, "" if name == "limit" else " %")
            box.setToolTip({"return": "원래 자세로 돌아가려는 힘", "damping": "클수록 빨리 멈춰요.",
                            "wind": "바람의 영향을 받을 방향과 세기", "follow": "기준 뼈의 같은 축에 물리를 적용하면 뒤따라 흔들려요."}.get(name, label))
            self.inputs[name] = box
            form.addRow(label, box)
        layout.addLayout(form)
        layout.addLayout(row(button("이 축에 적용", self.apply), button("이 축 빼기", self.remove)))
        self.list = QListWidget()
        self.list.setMinimumHeight(85)
        self.list.setMaximumHeight(130)
        self.list.itemClicked.connect(self.select)
        layout.addWidget(self.list)

    def select(self, item):
        key, axis = item.data(Qt.UserRole)
        self.page.select_part(key)
        self.axis.setCurrentIndex(self.axis.findData(axis))
        self.fields()

    def fields(self, *_):
        key, axis = self.page.bone(), self.axis.currentData()
        parent = next((b.get("parent") for b in self.page.panel.bones if b["id"] == key), None)
        item = next((s for s in self.page.data.get("physics", []) if (s["bone"], s["axis"]) == (key, axis)), {})
        self.driver.setCurrentIndex(self.driver.findData(item.get("driver", parent or key)))
        for f, box in self.inputs.items():
            box.setValue(item.get(f, FIELDS[f][3]))
        self.inputs["limit"].setSuffix("°" if axis == "angle" else " px")

    def refresh(self):
        self.list.clear()
        self.fields()
        for s in self.page.data.get("physics", []):
            self.list.addItem(f'{self.page.names[s["bone"]]} · {AXES[s["axis"]]}  ←  {self.page.names[s["driver"]]}')
            self.list.item(self.list.count()-1).setData(Qt.UserRole, (s["bone"], s["axis"]))

    def replace(self, add):
        key, axis = self.page.bone(), self.axis.currentData()
        items = [s for s in self.page.data.get("physics", []) if (s["bone"], s["axis"]) != (key, axis)]
        if add:
            items.append(dict(bone=key, axis=axis, driver=self.driver.currentData(),
                              **{k: box.value() for k, box in self.inputs.items()}))
        self.page.replace_field("physics", items)

    def apply(self):
        self.replace(True)

    def remove(self):
        self.replace(False)
