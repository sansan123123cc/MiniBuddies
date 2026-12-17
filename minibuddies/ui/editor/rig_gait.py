"""Pair two existing leg chains and preview their contact timing before committing."""

from copy import deepcopy

from PyQt5.QtCore import QElapsedTimer, QPointF, Qt, QTimer
from PyQt5.QtGui import QColor, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QPushButton, QSlider, QVBoxLayout, QWidget,
)

from minibuddies.authoring.rig_gait import FIELDS, defaults, spacing
from minibuddies.authoring.rig_motion import validate_motion
from minibuddies.catalog import TICK
from minibuddies.ui.editor.widgets import options, show_error, spin


LABELS = {
    "support": ("한 발의 접지 시간", " %"), "width": ("양발 중심 간격 상한", " %"),
    "knee": ("디딜 때 무릎 굽힘", " °"), "drop": ("체중을 받을 때 낮추기", " px"),
    "sway": ("좌우 체중 이동", " px"), "roll": ("발끝으로 밀기", " °"),
    "length": ("밑창 길이", " px"), "swing": ("팔 흔들기", " °"),
}
CONTACTS = {"heel": "뒤꿈치", "flat": "발바닥", "toe": "발끝", "swing": "공중"}


def walks(stack):
    return [c for c in stack if c["kind"] == "walk"]


def advice(stack, gait):
    legs = walks(stack)
    if len(legs) > 2:
        return "자동 보행은 두 다리용이에요. 발 접지가 세 개 이상이면 각 발의 설정을 따로 사용해요."
    if len(legs) != 2:
        return "양쪽 다리에 ‘걷기 · 발 접지’를 하나씩 추가하면 자동 보행을 쓸 수 있어요."
    a, b = legs
    if gait:
        return "두 발의 접지와 체중 이동을 함께 계산해요. 두 번째 발은 반 주기 뒤에 출발해요."
    if a["stride"] != b["stride"] or abs(a["phase"] - b["phase"]) != 50:
        return "보폭이나 두 발의 시작 시점이 달라요. 자동 보행에서 함께 맞출 수 있어요."
    if abs(a["x"] - b["x"]) >= a["stride"] / 2:
        return "지금 간격으로는 두 발이 번갈아 앞서지 못해요. 자동 보행으로 간격을 좁혀 보세요."
    return "자동 보행에서 발을 구르는 각도와 체중 이동을 조절할 수 있어요."


class GaitDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("두 발 자동 보행")
        self.panel = parent.panel
        self.renderer = self.panel.canvas.renderer
        self.original = self.panel.clip()
        self.stack = deepcopy(parent.stack)
        self.legs = walks(self.stack)
        config = parent.gait or defaults()
        self.enabled = QCheckBox("두 발을 한 쌍으로 움직이기")
        self.enabled.setChecked(True)
        self.controls = QWidget()
        form = QFormLayout(self.controls)
        form.setContentsMargins(0, 0, 0, 0)
        self.stride = spin(2, 256, self.legs[0]["stride"], " px")
        form.addRow("한 주기 이동 거리", self.stride)
        self.fields = {}
        for key, (lo, hi, _) in FIELDS.items():
            label, suffix = LABELS[key]
            field = spin(lo, hi, config[key], suffix)
            form.addRow(label, field)
            self.fields[key] = field
        self.fields["length"].setSpecialValueText("발목 높이로 계산")
        for key in ("roll", "length"):
            self.fields[key].setEnabled(any(leg.get("sole") for leg in self.legs))
        self.fields["width"].setToolTip("한 주기 이동 거리에 대한 비율이에요. 0%는 양발이 같은 선을 따라 걸어요.")
        self.fields["support"].setToolTip("주기 중 한 발이 바닥에 닿아 있는 비율이에요. 높이면 두 발이 함께 닿는 시간이 길어져요.")
        self.fields["roll"].setToolTip("발목 높이가 있는 다리의 뒤꿈치와 발끝을 번갈아 축으로 삼아요.")
        self.arms = {}
        choices = [("키프레임만 사용", None)] + [(b["name"], k) for k, b in self.renderer.bones.items()]
        for i, leg in enumerate(self.legs):
            key = leg["bone"]
            box = options(choices, config.get("arms", {}).get(key))
            box.setMinimumContentsLength(12)
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setToolTip(self.renderer.bones[key]["name"] + "와 같은 쪽 팔을 선택하세요. 기존 각도에 더해요.")
            form.addRow(f"{i+1}번 다리와 같은 쪽 팔", box)
            self.arms[key] = box
        self.preview = QLabel()
        self.preview.setFixedSize(256, 256)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self.original["ticks"] - 1)
        self.slider.setValue(self.panel.slider.value())
        self.play = QPushButton("재생")
        self.play.setAutoDefault(False)
        self.play.clicked.connect(self.toggle)
        self.timer = QTimer(self, interval=TICK)
        self.clock = QElapsedTimer()
        self.timer.timeout.connect(self.advance)
        self.slider.sliderPressed.connect(self.stop)
        self.details = QLabel()
        self.details.setTextFormat(Qt.PlainText)
        self.details.setWordWrap(True)
        self.details.setFixedWidth(270)
        self.details.setMinimumHeight(self.fontMetrics().height() * 5)
        timeline = QHBoxLayout()
        timeline.addWidget(self.play)
        timeline.addWidget(self.slider, 1)
        right = QVBoxLayout()
        right.addWidget(self.preview, 0, Qt.AlignHCenter)
        right.addLayout(timeline)
        right.addWidget(self.details, 1)
        body = QHBoxLayout()
        body.addWidget(self.controls)
        body.addSpacing(10)
        body.addLayout(right)
        layout = QVBoxLayout(self)
        layout.addWidget(self.enabled)
        layout.addLayout(body)
        hint = QLabel("첫 다리의 시작 시점을 기준으로 두 번째 발은 반 주기 뒤에 디뎌요. "
                      "양발 중심 간격은 한 주기 이동 거리의 비율로 제한해요. "
                      "발목 높이가 0인 다리는 발바닥을 굴리지 않아요.")
        hint.setWordWrap(True)
        hint.setMinimumHeight(hint.heightForWidth(510))
        layout.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.enabled.toggled.connect(self.controls.setEnabled)
        self.enabled.toggled.connect(self.refresh)
        self.slider.valueChanged.connect(self.refresh)
        for field in (self.stride, *self.fields.values()):
            field.valueChanged.connect(self.refresh)
        for arm in self.arms.values():
            arm.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def values(self):
        if not self.enabled.isChecked():
            return deepcopy(self.parent().stack), None
        stack = deepcopy(self.stack)
        for leg in walks(stack):
            leg["stride"] = self.stride.value()
        gait = {k: v.value() for k, v in self.fields.items()}
        arms = {key: box.currentData() for key, box in self.arms.items() if box.currentData()}
        if arms:
            gait["arms"] = arms
        return stack, gait

    def draft(self):
        stack, gait = self.values()
        clip = dict(self.original, motion=stack, pixel=self.parent().pixel.currentData(),
                    loop_motion=self.parent().loop.isChecked(), walk_cycle=False)
        clip.pop("gait", None)
        if gait:
            clip["gait"] = gait
        validate_motion(clip, self.renderer.bones, self.renderer.clips)
        return clip

    def refresh(self, *_):
        tick = self.slider.value()
        self.fields["swing"].setEnabled(any(box.currentData() for box in self.arms.values()))
        try:
            clip = self.draft()
            image = self.renderer.frame(clip, tick)
            poses = self.renderer.poses(clip, tick)
        except ValueError as error:
            self.details.setText(str(error))
            self.preview.clear()
            self.stop()
            return
        canvas = QPixmap(256, 256)
        canvas.fill(QColor("#322c40"))
        painter = QPainter(canvas)
        painter.drawImage(0, 0, image)
        text = [f"{tick}틱"]
        if clip.get("gait"):
            a, b = walks(clip["motion"])
            gap = spacing(a, b, clip["gait"]) * (1 if b["x"] > a["x"] else -1)
            half = a["stride"] / 2
            text[0] += f"  ·  두 걸음  {half+gap:g} / {half-gap:g} px"
            missed = False
            for i, leg in enumerate((a, b)):
                name = self.renderer.bones[leg["bone"]]["name"]
                status = poses[leg["joint"]].get("contact")
                if not status:
                    text.append(f"{i+1}. {name}  ·  뼈의 크기와 위치를 확인하세요.")
                    continue
                contact, x, y, unreachable = status
                text.append(f"{i+1}. {name}  ·  {CONTACTS[contact]}")
                if contact != "swing":
                    painter.setPen(QPen(QColor("#fbd185" if i else "#93ebd6"), 2))
                    painter.drawLine(QPointF(x - 5, y), QPointF(x + 5, y))
                    missed |= unreachable
            if missed:
                text.append("발이 닿지 않아요. 보폭이나 접지 중심을 조절하세요.")
        else:
            text.append("기존 발 접지 설정을 사용해요.")
        painter.end()
        self.preview.setPixmap(canvas)
        self.details.setText("\n".join(text))

    def toggle(self):
        if self.timer.isActive():
            self.stop()
        else:
            self.start_tick = self.slider.value()
            self.clock.start()
            self.timer.start()
            self.play.setText("멈춤")

    def advance(self):
        self.slider.setValue((self.start_tick + self.clock.elapsed() // TICK) % self.original["ticks"])

    def stop(self):
        self.timer.stop()
        self.play.setText("재생")

    def done(self, result):
        self.stop()
        super().done(result)

    def accept(self):
        try:
            self.draft()
        except ValueError as error:
            show_error(self, error)
            return
        self.parent().stack, self.parent().gait = self.values()
        super().accept()
