"""Non-destructive per-clip motion stack. All positions are in the rig's 256px cell."""

from copy import deepcopy

from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel,
    QListWidget, QPushButton, QVBoxLayout,
)

from minibuddies.authoring.rig_motion import FIELDS, validate_motion
from minibuddies.authoring.rig_pixel import PALETTES
from minibuddies.ui.editor.rig_gait import GaitDialog, advice, walks
from minibuddies.ui.editor.widgets import options, show_error, spin


KINDS = {"ik": "손발 목표 지점 (IK)", "walk": "걷기 · 발 접지", "layer": "동작 겹치기",
         "wave": "주기 운동", "spring": "관성 · 흔들림", "ink": "픽셀 선"}
LABELS = {"tip_x": "끝점 X", "tip_y": "끝점 Y", "sole": "발목 높이 (0은 해제)", "x": "중심 X", "y": "중심 Y",
          "stride": "한 주기 이동 거리", "lift": "발 높이", "phase": "시작 시점 (%)",
          "cycles": "반복 횟수", "weight": "반영 비율 (%)", "strength": "관성 (%)",
          "limit": "최대 회전 (°)", "damping": "감쇠 (%)", "angle": "회전 폭 (°)", "width": "선 굵기 (칸)"}
HINTS = {
    "ik": "어깨와 팔꿈치처럼 서로 연결된 두 뼈를 고르세요. 끝점은 두 번째 뼈 기준의 좌표예요. "
          "목표 뼈를 선택하면 그 뼈의 키프레임을 따라갑니다.",
    "walk": "다리와 무릎을 선택하세요. 끝점은 무릎 기준 발바닥 위치예요. 신발 파츠가 따로 있으면 "
            "발목 뼈를 선택하고 발목 높이를 입력하세요. 두 다리를 추가한 뒤 자동 보행을 켤 수 있어요.",
    "layer": "선택한 뼈에 다른 동작의 원본 키프레임을 겹쳐요. 다른 동작의 추가 움직임은 가져오지 않아요.",
    "wave": "현재 키프레임에 위치와 각도의 변화를 더해요. 호흡이나 팔 흔들기에 사용하세요.",
    "spring": "몸통이나 머리의 가로 이동과 회전에 따라 옷자락이나 머리카락이 뒤늦게 흔들려요.",
    "ink": "픽셀 격자에서 두 뼈 사이에 윤곽과 하이라이트가 있는 선을 그려요. 같은 뼈를 고르면 점이 돼요.",
}


def buttons(dialog, layout):
    box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    box.accepted.connect(dialog.accept)
    box.rejected.connect(dialog.reject)
    layout.addWidget(box)


class ControlDialog(QDialog):
    def __init__(self, parent, kind, data):
        super().__init__(parent)
        panel = self.panel = parent.panel
        self.kind = kind
        self.setWindowTitle(KINDS[kind])
        form = QFormLayout(self)
        hint = QLabel(HINTS[kind])
        hint.setMinimumWidth(380)
        hint.setWordWrap(True)
        hint.setMinimumHeight(hint.heightForWidth(380) + 6)
        form.addRow(hint)
        self.picks = {}
        self.fields = {}
        bones = [(bone["name"], bone["id"]) for bone in panel.bones]

        def pick(label, name, choices, default=None):
            field = options(choices, data.get(name, default))
            self.picks[name] = field
            form.addRow(label, field)
            return field

        top = pick("시작 뼈" if kind in ("ik", "walk", "ink") else "움직일 뼈", "bone",
                   bones, (panel.bone() or {}).get("id"))
        if kind in ("ik", "walk"):
            joint = pick("연결 관절", "joint", [])
            pick("굽힘 방향", "bend", [("시계 방향", 1), ("반시계 방향", -1)])
            if kind == "ik":
                pick("따라갈 목표", "target", [("직접 좌표 지정", None), *bones])
            else:
                shoe = pick("발목 뼈", "shoe", [])
        elif kind == "spring":
            pick("움직임을 전달할 뼈", "driver", bones, (panel.bone() or {}).get("parent"))
        elif kind == "layer":
            pick("가져올 동작", "source", [(c["name"], c["id"]) for c in panel.clips if c is not panel.clip()])
            self.children = QCheckBox("하위 뼈 포함")
            self.children.setChecked(data.get("children", True))
            form.addRow(self.children)
        elif kind == "ink":
            pick("끝 뼈", "joint", bones)
            pick("색상", "palette", [(row[0], i) for i, row in enumerate(PALETTES)])
        for field, (lo, hi, default) in FIELDS[kind].items():
            label = LABELS[field]
            if field in ("x", "y"):
                label = ("이동 폭 " if kind == "wave" else "목표 " if kind == "ik" else "접지 중심 ") + field.upper()
            box = spin(lo, hi, data.get(field, default))
            self.fields[field] = box
            form.addRow(label, box)
        if kind in ("ik", "walk"):
            def refresh():
                joint.clear()
                for b in panel.bones:
                    if b.get("parent") == top.currentData():
                        joint.addItem(b["name"], b["id"])
                if joint.findData(data.get("joint")) >= 0:
                    joint.setCurrentIndex(joint.findData(data["joint"]))
            if kind == "walk":
                def refresh_shoes():
                    shoe.clear()
                    shoe.addItem("별도 신발 없음", None)
                    for b in panel.bones:
                        if joint.currentData() and b.get("parent") == joint.currentData():
                            shoe.addItem(b["name"], b["id"])
                    shoe.setCurrentIndex(max(0, shoe.findData(data.get("shoe"))))
                joint.currentIndexChanged.connect(refresh_shoes)
                refresh_shoes()
            refresh()
            top.currentIndexChanged.connect(refresh)
            at = QPushButton("현재 끝점 위치를 좌표로 사용")
            at.clicked.connect(self.capture)
            form.addRow(at)
            if not data:
                b = panel.canvas.renderer.bones.get(joint.currentData())
                if b:
                    self.fields["tip_x"].setValue(b["x"])
                    self.fields["tip_y"].setValue(b["y"])
                    self.capture()
            if kind == "ik":
                def enable():
                    for field in ("x", "y"):
                        self.fields[field].setEnabled(self.picks["target"].currentData() is None)
                self.picks["target"].currentIndexChanged.connect(enable)
                enable()
            else:
                def linked_tip():
                    ankle = panel.canvas.renderer.bones.get(shoe.currentData())
                    for field in ("tip_x", "tip_y"):
                        self.fields[field].setEnabled(ankle is None)
                    if ankle:
                        self.fields["tip_x"].setValue(ankle["x"])
                        self.fields["tip_y"].setValue(ankle["y"] + self.fields["sole"].value())
                shoe.currentIndexChanged.connect(linked_tip)
                self.fields["sole"].valueChanged.connect(linked_tip)
                linked_tip()
        buttons(self, form)

    def capture(self):
        key = self.picks["joint"].currentData()
        if key:
            transform = self.panel.canvas.renderer.transforms(self.panel.clip(), self.panel.slider.value())[key]
            p = transform.map(QPointF(self.fields["tip_x"].value(), self.fields["tip_y"].value()))
            self.fields["x"].setValue(round(p.x()))
            self.fields["y"].setValue(round(p.y()))

    def accept(self):
        self.data = {"kind": self.kind, **{k: v.value() for k, v in self.fields.items()},
                     **{k: v.currentData() for k, v in self.picks.items()}}
        if self.kind == "walk" and self.data["shoe"] is None:
            del self.data["shoe"]
        if self.kind == "layer":
            self.data["children"] = self.children.isChecked()
        try:
            self.parent().check([self.data], single=True)
        except ValueError as error:
            show_error(self, error)
            return
        super().accept()


class MotionDialog(QDialog):
    def __init__(self, panel):
        super().__init__(panel)
        self.panel = panel
        clip = panel.clip()
        self.setWindowTitle("움직임 · " + clip["name"])
        self.stack = deepcopy(clip.get("motion", []))
        self.gait = deepcopy(clip.get("gait"))
        layout = QVBoxLayout(self)
        self.pixel = options([("기본 파츠", 0), ("픽셀 32 × 32", 32), ("픽셀 64 × 64", 64),
                              ("픽셀 128 × 128", 128)], clip.get("pixel", 0))
        layout.addWidget(self.pixel)
        self.list = QListWidget()
        self.list.setMinimumWidth(355)
        self.list.setMinimumHeight(self.fontMetrics().height() * 9)
        self.list.itemDoubleClicked.connect(lambda *_: self.edit())
        layout.addWidget(self.list)
        row = QHBoxLayout()
        self.kind = options([(label, key) for key, label in KINDS.items()])
        row.addWidget(self.kind)
        for title, slot in (("추가", lambda: self.edit(True)), ("편집", lambda: self.edit()),
                            ("삭제", self.remove), ("↑", lambda: self.move(-1)), ("↓", lambda: self.move(1))):
            btn = QPushButton(title)
            btn.setAutoDefault(False)
            if title in ("↑", "↓"):
                btn.setFixedWidth(32)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        layout.addLayout(row)
        self.gait_button = QPushButton()
        self.gait_button.setAutoDefault(False)
        self.gait_button.clicked.connect(self.edit_gait)
        self.gait_hint = QLabel()
        self.gait_hint.setWordWrap(True)
        self.gait_hint.setMinimumHeight(self.fontMetrics().height() * 3)
        gait_row = QHBoxLayout()
        gait_row.addWidget(self.gait_button)
        gait_row.addWidget(self.gait_hint, 1)
        layout.addLayout(gait_row)
        self.loop = QCheckBox("반복 동작의 시작과 끝에서 관성 이어가기")
        self.loop.setChecked(clip.get("loop_motion", False))
        self.walk = QCheckBox("바탕화면에서 걸을 때 이 동작 사용")
        self.walk.setChecked(clip.get("walk_cycle", False))
        self.speed = spin(10, 200, clip.get("walk_speed", 100), " %")
        self.speed.setPrefix("걷기 속도  ")
        self.speed.setEnabled(self.walk.isChecked())
        self.walk.toggled.connect(self.speed.setEnabled)
        layout.addWidget(self.loop)
        layout.addWidget(self.walk)
        layout.addWidget(self.speed)
        layout.addWidget(QLabel("키프레임과 겹치기·주기 운동 → 손발 목표 → 관성 → 픽셀 선"))
        buttons(self, layout)
        self.refresh(0)

    def refresh(self, row):
        self.list.clear()
        names = {b["id"]: b["name"] for b in self.panel.bones}
        for c in self.stack:
            self.list.addItem(f"{KINDS[c['kind']]}  ·  {names[c['bone']]}")
        self.list.setCurrentRow(min(row, len(self.stack) - 1))
        self.gait_button.setEnabled(len(walks(self.stack)) == 2)
        self.gait_button.setText("자동 보행 켜짐…" if self.gait else "자동 보행…")
        self.gait_hint.setText(advice(self.stack, self.gait))

    def edit_gait(self):
        dialog = GaitDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self.refresh(self.list.currentRow())
        dialog.deleteLater()

    def move(self, offset):
        i = self.list.currentRow()
        if i >= 0 and 0 <= i + offset < len(self.stack):
            self.stack.insert(i + offset, self.stack.pop(i))
            self.refresh(i + offset)

    def remove(self):
        i = self.list.currentRow()
        if i >= 0:
            self.stack.pop(i)
            if len(walks(self.stack)) != 2:
                self.gait = None
            self.refresh(i)

    def edit(self, add=False):
        i = len(self.stack) if add else self.list.currentRow()
        if i < 0:
            return
        data = {} if add else self.stack[i]
        dialog = ControlDialog(self, data.get("kind", self.kind.currentData()), data)
        if dialog.exec_() == QDialog.Accepted:
            self.stack[i:i + 1] = [dialog.data]
            if self.gait and dialog.data["kind"] == "walk":
                legs = walks(self.stack)
                if len(legs) == 2:
                    if data.get("bone") != dialog.data["bone"]:
                        self.gait.get("arms", {}).pop(data.get("bone"), None)
                    for leg in legs:
                        leg["stride"] = dialog.data["stride"]
                else:
                    self.gait = None
            self.refresh(i)
        dialog.deleteLater()

    def check(self, stack, single=False):
        renderer = self.panel.canvas.renderer
        clip = self.panel.clip()
        values = dict(motion=stack, pixel=self.pixel.currentData(), loop_motion=self.loop.isChecked(),
                      walk_cycle=self.walk.isChecked() and not single, walk_speed=self.speed.value())
        if values["walk_cycle"] and any(c.get("walk_cycle") for c in self.panel.clips if c is not clip):
            raise ValueError("다른 동작에서 기본 걷기 설정을 먼저 해제하세요.")
        draft = {**clip, **values}
        draft.pop("gait", None)
        if not single and self.gait:
            draft["gait"] = self.gait
        validate_motion(draft, renderer.bones, renderer.clips)
        if not single:
            values["gait"] = self.gait
        return values

    def accept(self):
        try:
            values = self.check(self.stack)
        except ValueError as error:
            show_error(self, error)
            return
        clip = self.panel.clip()
        for key, value in values.items():
            if value and not (key == "walk_speed" and not values["walk_cycle"]):
                clip[key] = value
            else:
                clip.pop(key, None)
        super().accept()
