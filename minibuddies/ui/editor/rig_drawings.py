"""Link an existing character sprite to a pose on the rig timeline."""

from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
    QLabel, QPushButton, QWidget,
)

from minibuddies.authoring.project import FRAME_LIMIT
from minibuddies.authoring.rig import POSE_FIELDS, RigRenderer
from minibuddies.authoring.rig_drawings import neighbors
from minibuddies.ui.editor.frames import FRAME_NAMES
from minibuddies.ui.editor.widgets import SpritePreview, image_file, options, show_error


MODES = (("파츠 리깅", "parts"), ("원화에 뼈 적용", "skin"),
         ("양방향 리깅 보간", "tween"), ("이 그림 유지", "hold"))
MODE_NAMES = {mode: label for label, mode in MODES}
VIEWS = (("원화 + 리깅", "mixed"), ("원화만", "drawings"), ("파츠만", "parts"), ("원화 겹쳐 보기", "overlay"))


def button(text, slot):
    control = QPushButton(text)
    control.setAutoDefault(False)
    control.clicked.connect(slot)
    return control


def record_pose(panel, clip, tick):
    """Freeze the joints at this drawing without replacing existing hand-authored keys."""
    for name, pose in panel.canvas.renderer.key_poses(clip, tick).items():
        track = clip["tracks"].setdefault(name, [])
        if any(key["at"] == tick for key in track):
            continue
        key = {"at": tick, "easing": "flow", **{k: round(pose[k]) for k in POSE_FIELDS}}
        if pose["layer"]:
            key["layer"] = pose["layer"]
        if pose["part"] and pose["part"] != panel.canvas.renderer.bones[name].get("part"):
            key["part"] = pose["part"]
        track.append(key)
        track.sort(key=lambda value: value["at"])


class DrawingDialog(QDialog):
    def __init__(self, panel, current, previous):
        super().__init__(panel)
        self.setWindowTitle(f"원화 지정 · {panel.slider.value()}틱")
        self.frames = panel.editor.project.frames
        self.extra = None
        self.picture = SpritePreview(148)
        self.pick = QComboBox()
        for number in sorted(self.frames):
            self.pick.addItem(f"{number}번 · {FRAME_NAMES.get(number, '캐릭터 프레임')}", number)
        if current:
            self.pick.setCurrentIndex(self.pick.findData(current["frame"]))
        self.pick.currentIndexChanged.connect(self.preview)
        self.preview()
        self.has_parts = any(b.get("part") for b in panel.bones)
        default = "parts" if self.has_parts else "skin" if panel.bones else "hold"
        source = current or previous
        self.mode = options(MODES, source.get("mode", "parts") if source else default)
        self.record = QCheckBox("모든 뼈의 현재 자세를 이 시점에 기록")
        self.record.setChecked(not current and bool(panel.bones))
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setMinimumWidth(315)
        self.mode.currentIndexChanged.connect(self.explain)
        self.explain()
        form = QFormLayout(self)
        form.addRow(self.picture)
        form.addRow("캐릭터 프레임", self.pick)
        source_buttons = QHBoxLayout()
        source_buttons.addWidget(button("PNG 추가…", self.import_png))
        capture = button("현재 파츠 자세 저장", self.capture)
        capture.setEnabled(self.has_parts)
        source_buttons.addWidget(capture)
        form.addRow(source_buttons)
        form.addRow("다음 원화까지", self.mode)
        form.addRow(self.note)
        form.addRow(self.record)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def preview(self):
        self.picture.display(self.frames.get(self.pick.currentData(), self.extra))

    def explain(self):
        self.note.setText({
            "parts": "원화에서 각 파츠의 자세를 맞춰 주세요. 원화 사이에는 뼈를 따라 파츠가 움직여요.",
            "skin": "파츠가 없는 그림에 뼈를 맞춰 주세요. 고개를 살짝 기울이는 작은 움직임에 적합해요.",
            "tween": "두 원화의 같은 관절에 뼈를 맞춰 주세요. 양쪽 그림을 중간 자세로 움직여 이어요. "
                     "팔이 얼굴을 가리는 구간에는 중간 원화를 한 장 더 넣어 보세요.",
            "hold": "다음 원화가 나올 때까지 지금 그림을 그대로 보여줘요.",
        }[self.mode.currentData()])

    def set_extra(self, data):
        if not data:
            return
        if len(self.frames) >= FRAME_LIMIT:
            show_error(self, f"캐릭터 프레임은 최대 {FRAME_LIMIT}장이에요.")
            return
        if self.extra is None:
            number = 0 if not self.has_parts and 0 not in self.frames else next(
                n for n in range(8000, 10000) if n not in self.frames)
            self.pick.addItem(f"{number}번 · 새 원화", number)
        self.extra = data
        self.pick.setCurrentIndex(self.pick.count() - 1)
        self.preview()

    def import_png(self):
        self.set_extra(image_file(self))

    def capture(self):
        panel = self.parent()
        try:
            renderer = RigRenderer(panel.bones, panel.images, clips=panel.clips,
                                   controls=panel.rig.get("controls"))
            self.set_extra(renderer.sprite({**panel.clip(), "drawings": []}, panel.slider.value()))
        except ValueError as error:
            show_error(self, error)

    def accept(self):
        if self.pick.currentData() is None:
            show_error(self, "원화로 쓸 캐릭터 프레임이나 PNG를 고르세요.")
            return
        if self.mode.currentData() == "parts" and not self.has_parts:
            show_error(self, "뼈에 파츠를 연결하거나 원화를 움직이는 방식을 선택하세요.")
            return
        if self.mode.currentData() in ("skin", "tween") and not self.parent().bones:
            show_error(self, "그림에 맞춰 움직일 뼈를 먼저 추가하세요.")
            return
        super().accept()


class DrawingBar(QWidget):
    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.keys = QComboBox()
        self.keys.setPlaceholderText("등록된 원화 없음")
        self.keys.activated.connect(self.jump)
        self.view = options(VIEWS, "mixed")
        self.view.currentIndexChanged.connect(self.switch_view)
        self.remove_button = button("원화 해제", self.remove)
        self.remove_button.setToolTip("이 시점의 원화 연결만 풀어요. 그림과 뼈 키프레임은 남아요.")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("원화"))
        row.addWidget(self.keys, 1)
        row.addWidget(button("원화 지정…", self.assign))
        row.addWidget(self.remove_button)
        row.addWidget(self.view)

    def switch_view(self):
        self.panel.stop()
        self.panel.canvas.drawing_view = self.view.currentData()
        self.panel.refresh_pose()

    def refresh(self, clip, tick, *, rebuild=False):
        drawings = clip.get("drawings", []) if clip else []
        self.setVisible(self.panel.animating() and clip is not None)
        if rebuild:
            self.keys.clear()
            for item in drawings:
                self.keys.addItem(f"{item['at']}틱 · {item['frame']}번", item["at"])
        index = self.keys.findData(tick)
        self.keys.setCurrentIndex(index)
        self.keys.setPlaceholderText("원화 사이" if drawings else "등록된 원화 없음")
        self.remove_button.setEnabled(index >= 0)
        self.view.setEnabled(bool(drawings))
        if not drawings:
            self.view.setCurrentIndex(0)

    def jump(self, index):
        self.panel.stop()
        self.panel.slider.setValue(self.keys.itemData(index))

    def assign(self):
        panel = self.panel
        panel.stop()
        clip, tick = panel.clip(), panel.slider.value()
        if clip.get("pixel") or clip.get("walk_cycle"):
            show_error(self, "원화를 지정하려면 움직임 설정에서 픽셀 출력과 기본 걷기를 먼저 끄세요.")
            return
        left, _ = neighbors(clip, tick)
        current = left if left and left["at"] == tick else None
        dialog = DrawingDialog(panel, current, left)
        if dialog.exec_() == QDialog.Accepted:
            frame = dialog.pick.currentData()
            if frame not in dialog.frames:
                panel.editor.frames.store({frame: dialog.extra}, frame)
            if dialog.record.isChecked():
                record_pose(panel, clip, tick)
            if current is None:
                current = {"at": tick}
                clip.setdefault("drawings", []).append(current)
                clip["drawings"].sort(key=lambda item: item["at"])
            current.update(frame=frame, mode=dialog.mode.currentData())
            self.view.setCurrentIndex(0)
            panel.changed()
            panel.refresh_fields()
        dialog.deleteLater()

    def remove(self):
        panel = self.panel
        panel.stop()
        clip = panel.clip()
        index = self.keys.currentIndex()
        if index >= 0:
            clip["drawings"].pop(index)
            if not clip["drawings"]:
                del clip["drawings"]
            panel.changed()
            panel.refresh_fields()
