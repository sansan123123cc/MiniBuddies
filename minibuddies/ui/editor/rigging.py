"""Character-pack skeleton, parts, and keyframe editing."""

from bisect import bisect_right
from uuid import uuid4

from PyQt5.QtCore import QElapsedTimer, Qt, QTimer
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QPushButton,
    QScrollArea, QSlider, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from minibuddies.authoring.project import FRAME_LIMIT
from minibuddies.authoring.rig_chain import truncate_bends
from minibuddies.authoring.rig_controls import references_bone, references_clip, uses_image
from minibuddies.authoring.rig_drawings import drawing_at, neighbors, tween_pair
from minibuddies.authoring.rig_layers import layer_at, refresh_orders
from minibuddies.authoring.rig_motion import subtree
from minibuddies.authoring.rig import (
    MAX_PARTS, MAX_TRACKS, MAX_PART_SIDE, MAX_SAMPLES, POSE_FIELDS, RigRenderer,
    linked_parts, part_image, pose_at, read_part, sample_times,
)
from minibuddies.catalog import TICK
from minibuddies.plugins.packs import sprite_bounds
from minibuddies.plugins.scenes import MAX_TIMELINE_TICKS
from minibuddies.ui.editor.rig_bend import RigBendDialog
from minibuddies.ui.editor.rig_canvas import RigCanvas
from minibuddies.ui.editor.rig_controls import RigControlsDialog
from minibuddies.ui.editor.rig_drawings import MODE_NAMES, DrawingBar
from minibuddies.ui.editor.rig_motion import MotionDialog
from minibuddies.ui.editor.rig_layers import LayerBar, LayerDialog, reorder
from minibuddies.ui.editor.behaviors import BehaviorDialog
from minibuddies.ui.editor.steps import EASING_OPTIONS
from minibuddies.ui.editor.widgets import options, show_error, spin
from minibuddies.ui.window_order import run_native_dialog


LABELS = {"x": "X 위치", "y": "Y 위치", "angle": "회전", "scale": "크기", "stretch": "세로 비율"}
SUFFIXES = {"x": " px", "y": " px", "angle": "°", "scale": " %", "stretch": " %"}
KEY_EASING_OPTIONS = (*EASING_OPTIONS, ("흐름 이어가기", "flow"), ("이전 자세 유지", "hold"))


def button(label, handler):
    result = QPushButton(label)
    result.setAutoDefault(False)
    result.clicked.connect(handler)
    return result


def pose_fields(form, changed):
    fields = {}
    for name, (minimum, maximum, default) in POSE_FIELDS.items():
        field = spin(minimum, maximum, default, SUFFIXES[name])
        field.valueChanged.connect(changed)
        form.addRow(LABELS[name], field)
        fields[name] = field
    return fields


class RigClipDialog(QDialog):
    def __init__(self, parent, clip):
        super().__init__(parent)
        self.original = clip
        self.setWindowTitle("리깅 동작 설정")
        self.name = QLineEdit(clip.get("name", ""))
        self.name.setMaxLength(80)
        self.name.setPlaceholderText("예: 손 흔들기")
        last_key = max((key["at"] for track in clip.get("tracks", {}).values() for key in track), default=0)
        last_key = max(last_key, max((d["at"] for d in clip.get("drawings", ())), default=0))
        last_key = max(last_key, max((d["at"] for d in clip.get("layer_keys", ())), default=0))
        self.duration = spin(last_key + 1, MAX_TIMELINE_TICKS, clip.get("ticks", 90), " 틱")
        self.samples = spin(1, MAX_SAMPLES, clip.get("samples", 48))
        self.samples.setToolTip("키프레임 사이를 나눠 재생용 PNG를 만들어요.")
        self.enabled = QCheckBox("캐릭터 놀이 메뉴에 추가")
        self.enabled.setChecked(clip.get("enabled", True))
        self.lock_ground = QCheckBox("기본 자세의 바닥 높이 고정")
        self.lock_ground.setChecked(clip.get("lock_ground", not clip))
        self.lock_ground.setToolTip("손이나 머리카락이 발보다 아래로 내려가도 발 위치를 유지해요.")
        self.adaptive = QCheckBox("움직임이 큰 구간에 프레임 더 배분")
        self.adaptive.setChecked(clip.get("adaptive", not clip))
        form = QFormLayout(self)
        form.addRow("이름", self.name)
        form.addRow(f"길이 (1틱 = {TICK}ms)", self.duration)
        form.addRow("프레임 샘플 수", self.samples)
        form.addRow(self.adaptive)
        form.addRow(self.enabled)
        form.addRow(self.lock_ground)
        self.estimate = QLabel()
        self.estimate.setWordWrap(True)
        self.estimate.setTextFormat(Qt.PlainText)
        self.estimate.setToolTip("기본 그림과 놀이 메뉴에 추가한 동작을 합산해요. 같은 자세는 저장할 때 한 장으로 합쳐요.")
        form.addRow(self.estimate)
        self.enabled.toggled.connect(self.update_estimate)
        self.samples.valueChanged.connect(self.update_estimate)
        self.duration.valueChanged.connect(self.update_estimate)
        self.update_estimate()
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def update_estimate(self):
        panel = self.parent()
        clips = [clip for clip in panel.clips if clip is not self.original and clip["enabled"]]
        if self.enabled.isChecked():
            clips.append({"tracks": {}, **self.original, "ticks": self.duration.value(), "samples": self.samples.value()})
        # Sampling order depends on the motion, but the number of time slots does not.
        try:
            total = len(set(panel.editor.project.frames) | {0}) + sum(
                drawing_at(clip, tick) is None for clip in clips for tick in sample_times(clip))
        except ValueError as error:
            self.estimate.setText(str(error))
            return
        message = f"같은 자세를 합치기 전 {total}장 / 최대 {FRAME_LIMIT}장"
        if total > FRAME_LIMIT:
            message += "\n저장할 때 한도를 넘으면 샘플 수를 줄여 주세요."
        self.estimate.setText(message)

    def accept(self):
        name = self.name.text().strip()
        if not name:
            show_error(self, "동작 이름을 입력하세요.")
            return
        self.result_clip = {"name": name, "ticks": self.duration.value(), "samples": self.samples.value(),
                            "enabled": self.enabled.isChecked(), "lock_ground": self.lock_ground.isChecked(),
                            "adaptive": self.adaptive.isChecked()}
        if self.original.get("walk_cycle") and (not self.enabled.isChecked() or min(self.duration.value(), self.samples.value()) < 2):
            show_error(self, "기본 걷기는 놀이 메뉴에 추가하고 두 장 이상으로 설정하세요.")
            return
        super().accept()


class RigPanel(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.loading = False
        self.canvas = RigCanvas()
        self.drawings = DrawingBar(self)
        self.layers = LayerBar(self)
        self.canvas.selected.connect(self.select_bone)
        self.canvas.moved.connect(self.move_bone)
        self.bone_list = QListWidget()
        self.bone_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.bone_list.setTextElideMode(Qt.ElideRight)
        self.bone_list.currentRowChanged.connect(self.refresh_fields)
        self.clip_pick = QComboBox()
        self.clip_pick.currentIndexChanged.connect(self.clip_changed)
        self.edit_clip_button = button("설정…", self.edit_clip)
        self.remove_clip_button = button("삭제", self.remove_clip)
        self.motion_button = button("움직임…", self.edit_motion)
        self.compact = QCheckBox("경량 팩")
        self.compact.setToolTip("중간 PNG를 빼고 내보내요. 경량 팩을 지원하는 버전에서 설치할 때 그림을 다시 만들어요.")
        self.compact.clicked.connect(self.compact_changed)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.stop)
        self.time = spin(0, 0, 0, " 틱")
        self.time.valueChanged.connect(self.slider.setValue)
        self.clock = QLabel()
        self.play_button = button("재생", self.toggle_play)
        self.sample_preview = QCheckBox("팩 프레임")
        self.sample_preview.setChecked(True)
        self.sample_preview.setToolTip("재생할 때 내보낼 PNG의 해상도와 프레임 간격을 사용해요.")
        self.sample_preview.toggled.connect(self.stop)
        self.samples = []
        self.pending_tweens = []
        self.elapsed = QElapsedTimer()
        self.timer = QTimer(self, interval=TICK, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)

        clips = QHBoxLayout()
        clips.addWidget(QLabel("동작"))
        clips.addWidget(self.clip_pick, 1)
        clips.addWidget(button("새 동작…", self.add_clip))
        clips.addWidget(self.edit_clip_button)
        clips.addWidget(self.motion_button)
        clips.addWidget(self.remove_clip_button)
        clips.addWidget(self.compact)

        skeleton = QWidget()
        left = QVBoxLayout(skeleton)
        left.setContentsMargins(0, 0, 0, 0)
        self.bone_heading = QLabel()
        self.part_usage = QLabel()
        self.part_usage.setToolTip("키프레임·표정·소품에 연결한 PNG를 포함해요. 같은 파일은 한 장으로 세요.")
        left.addWidget(self.bone_heading)
        left.addWidget(self.part_usage)
        left.addWidget(self.bone_list, 1)
        bone_tools = QHBoxLayout()
        bone_tools.addWidget(button("추가…", self.add_bone))
        bone_tools.addWidget(button("삭제", self.remove_bone))
        left.addLayout(bone_tools)
        layer_tools = QHBoxLayout()
        layer_tools.addWidget(button("위로", lambda: self.reorder(-1)))
        layer_tools.addWidget(button("아래로", lambda: self.reorder(1)))
        left.addLayout(layer_tools)
        self.groups_button = button("파츠 그룹·순서…", self.edit_groups)
        left.addWidget(self.groups_button)
        self.behavior_button = button("기본 동작 연결…", self.edit_behaviors)
        self.behavior_button.setToolTip("뼈 역할을 정하고 대기, 달리기, 점프와 놀이에 동작을 연결해요.")
        left.addWidget(self.behavior_button)
        self.detail_button = button("표정·세부 리깅…", self.edit_controls)
        self.detail_button.setToolTip("파라미터와 메시, 마스크, 물리 효과, 실시간 해상도를 설정해요.")
        left.addWidget(self.detail_button)

        self.inspector = QTabWidget()
        form_width = 0
        for page, name in ((self.bone_page(), "뼈·파츠"), (self.key_page(), "키프레임")):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            form_width = max(form_width, page.minimumSizeHint().width() + scroll.verticalScrollBar().sizeHint().width()
                             + 2 * scroll.frameWidth())
            self.inspector.addTab(scroll, name)
        self.inspector.currentChanged.connect(self.mode_changed)
        self.inspector.setMinimumWidth(max(244, form_width + 8))
        body = QSplitter(Qt.Horizontal)
        body.setChildrenCollapsible(False)
        body.addWidget(skeleton)
        body.addWidget(self.canvas)
        body.addWidget(self.inspector)
        body.setSizes([165, 350, self.inspector.minimumWidth()])
        body.setStretchFactor(1, 1)
        self.first_show = True

        overlay = QCheckBox("뼈대 표시")
        overlay.setChecked(True)
        overlay.toggled.connect(self.overlay_changed)
        timeline = QHBoxLayout()
        for control in (self.play_button, self.slider, self.time, self.clock, self.sample_preview, overlay):
            timeline.addWidget(control, 1 if control is self.slider else 0)
        self.guide = QLabel()
        self.guide.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addLayout(clips)
        layout.addWidget(body, 1)
        layout.addWidget(self.drawings)
        layout.addWidget(self.layers)
        layout.addLayout(timeline)
        layout.addWidget(self.guide)

    def bone_page(self):
        page = QWidget()
        form = QFormLayout(page)
        self.bone_name = QLineEdit()
        self.bone_name.setMaxLength(80)
        self.bone_name.editingFinished.connect(self.rename_bone)
        self.parent_pick = QComboBox()
        self.parent_pick.setToolTip("여러 뼈에 같은 상위 뼈를 지정할 수 있어요. PNG가 없는 뼈도 연결할 수 있어요.")
        self.parent_pick.activated.connect(self.change_parent)
        self.part_button = button("PNG 연결…", self.choose_part)
        self.detach_button = button("연결 해제", self.detach_part)
        self.bend_button = button("휘기 설정…", self.edit_bend)
        self.bend_button.setToolTip("한 PNG에 하위 뼈를 차례로 연결해 머리카락이나 꼬리를 여러 곳에서 휘게 해요.")
        self.pivots = {}
        form.addRow("이름", self.bone_name)
        form.addRow("상위 뼈", self.parent_pick)
        form.addRow("파츠", self.part_button)
        form.addRow(self.detach_button)
        form.addRow("관절 변형", self.bend_button)
        for axis in ("x", "y"):
            field = spin(-MAX_PART_SIDE, MAX_PART_SIDE, 0, " px")
            field.valueChanged.connect(self.change_pivot)
            self.pivots[axis] = field
            form.addRow(f"파츠 기준점 {axis.upper()}", field)
        self.rest_fields = pose_fields(form, self.change_pose)
        return page

    def key_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        form.setVerticalSpacing(5)
        self.key_fields = pose_fields(form, self.change_pose)
        self.key_easing = options(KEY_EASING_OPTIONS)
        self.key_easing.setToolTip("이 키프레임까지 움직일 때의 속도예요.")
        self.key_easing.activated.connect(self.change_pose)
        form.addRow("이 키까지", self.key_easing)
        self.key_layer = options([("뼈 목록 순서", 0), ("맨 앞", 1), ("맨 뒤", -1)])
        self.key_layer.setToolTip("이 키프레임부터 이 파츠가 그려지는 순서예요.")
        self.key_layer.activated.connect(self.change_pose)
        form.addRow("파츠 순서", self.key_layer)
        self.key_part = None
        self.key_part_button = button("키 PNG…", self.choose_key_part)
        self.key_part_button.setToolTip("다음 키까지 표시할 파츠 PNG를 고르세요. 기준점은 기본 파츠와 같아요.")
        self.reset_part_button = button("기본 그림", self.reset_key_part)
        drawings = QHBoxLayout()
        drawings.addWidget(self.key_part_button)
        drawings.addWidget(self.reset_part_button)
        form.addRow(drawings)
        layout.addLayout(form)
        self.key_list = QListWidget()
        self.key_list.setMinimumHeight(46)
        self.key_list.setMaximumHeight(136)
        self.key_list.itemClicked.connect(self.select_key)
        self.key_list.itemActivated.connect(self.select_key)
        layout.addWidget(self.key_list, 1)
        actions = QHBoxLayout()
        actions.addWidget(button("키 추가", self.change_pose))
        actions.addWidget(button("삭제", self.remove_key))
        layout.addLayout(actions)
        return page

    def load(self, project):
        self.stop()
        self.compact.setChecked(project.compact_rig)
        self.loading = True
        self.rig = project.rig or {"version": 1, "bones": [], "clips": []}
        self.bones = self.rig["bones"]
        self.clips = self.rig["clips"]
        self.parts = project.rig_parts
        self.frames = project.frames
        self.rest_png = None
        self.update_counts()
        self.images = {path: part_image(data) for path, data in self.parts.items()}
        self.inspector.setCurrentIndex(0)
        self.slider.setValue(0)
        self.loading = False
        self.refresh_bones()
        self.refresh_clips()

    def bone(self):
        row = self.bone_list.currentRow()
        return self.bones[row] if 0 <= row < len(self.bones) else None

    def clip(self):
        index = self.clip_pick.currentIndex()
        return self.clips[index] if 0 <= index < len(self.clips) else None

    def animating(self):
        return self.inspector.currentIndex() == 1

    def rest_sprite(self):
        if self.rest_png is None and self.images:
            try:
                self.rest_png = RigRenderer(self.bones, self.images, controls=self.rig.get("controls")).sprite()
            except ValueError:
                # The part may still be outside the canvas while its pivot is being edited.
                return None
        return self.rest_png

    def refresh_bones(self, selected=None):
        names = {bone["id"]: bone["name"] for bone in self.bones}
        self.groups_button.setEnabled(bool(names))
        self.behavior_button.setEnabled(bool(names or self.clips))
        self.detail_button.setEnabled(bool(names))
        self.bone_list.blockSignals(True)
        self.bone_list.clear()
        for bone in self.bones:
            parent = names.get(bone.get("parent"))
            label = f"{bone['name']}  ·  {parent}" if parent else bone["name"]
            if bone.get("group"):
                label = f"[{bone['group']}] {bone['name']}"
            self.bone_list.addItem(label)
            self.bone_list.item(self.bone_list.count() - 1).setToolTip(label)
        row = next((i for i, bone in enumerate(self.bones) if bone["id"] == selected), 0)
        self.bone_list.setCurrentRow(row)
        self.bone_list.blockSignals(False)
        self.canvas.renderer = RigRenderer(self.bones, self.images, self.frames, self.clips,
                                           self.rig.get("controls"))
        self.refresh_fields()

    def refresh_clips(self, selected=None):
        self.canvas.renderer.clips = {clip["id"]: clip for clip in self.clips}
        self.clip_pick.blockSignals(True)
        self.clip_pick.clear()
        for clip in self.clips:
            self.clip_pick.addItem(clip["name"], clip["id"])
        self.clip_pick.setCurrentIndex(max(0, self.clip_pick.findData(selected)))
        self.clip_pick.blockSignals(False)
        self.clip_changed()

    def refresh_fields(self, *_):
        if self.loading:
            return
        self.loading = True
        bone = self.bone()
        clip = self.clip()
        if bone is not None:
            self.bone_name.setText(bone["name"])
            descendants = self.descendants(bone["id"])
            self.parent_pick.clear()
            self.parent_pick.addItem("없음", None)
            for other in self.bones:
                if other["id"] not in descendants:
                    self.parent_pick.addItem(other["name"], other["id"])
            self.parent_pick.setCurrentIndex(max(0, self.parent_pick.findData(bone.get("parent"))))
            self.part_button.setText("PNG 바꾸기…" if bone.get("part") else "PNG 연결…")
            self.detach_button.setEnabled(bool(bone.get("part")))
            can_bend = bone.get("part") and any(other.get("parent") == bone["id"] for other in self.bones)
            self.bend_button.setEnabled(bool(can_bend))
            bend = bone.get("bend")
            count = 1 + len(bend.get("chain", [])) if bend else 0
            self.bend_button.setText(f"휘기 편집 ({count}곳)…" if count else "휘기 설정…")
            for axis, field in self.pivots.items():
                field.setValue(bone[f"pivot_{axis}"])
            for name, field in self.rest_fields.items():
                field.setValue(bone.get(name, POSE_FIELDS[name][2]))
        self.inspector.widget(0).setEnabled(bone is not None)
        self.inspector.widget(1).setEnabled(bone is not None and clip is not None)
        self.loading = False
        self.refresh_pose(rebuild_keys=True)

    def refresh_pose(self, *, rebuild_keys=False):
        if self.loading:
            return
        self.loading = True
        bone = self.bone()
        clip = self.clip()
        tick = self.slider.value()
        keys = clip["tracks"].get(bone["id"], []) if bone and clip else []
        self.layers.refresh(clip, tick, rebuild_keys)
        if bone is not None:
            current = pose_at(bone, keys, tick)
            for name, field in self.key_fields.items():
                field.setValue(round(current[name]))
            self.key_layer.setCurrentIndex(self.key_layer.findData(current["layer"]))
            active = layer_at(clip, tick)
            override = active and active["order"]
            self.key_layer.setEnabled(not override)
            self.key_layer.setItemText(1, "그룹 맨 앞" if bone.get("group") else "맨 앞")
            self.key_layer.setItemText(2, "그룹 맨 뒤" if bone.get("group") else "맨 뒤")
            self.key_layer.setToolTip("레이어 순서 키가 적용 중이에요. 아래의 순서 지정에서 바꿔 주세요."
                                      if override else "그룹에 속한 파츠는 그룹 안에서만 순서가 바뀌어요.")
            self.key_part = current["part"] if current["part"] != bone.get("part") else None
            self.key_part_button.setText("PNG 변경…" if self.key_part else "키 PNG…")
            self.reset_part_button.setEnabled(self.key_part is not None)
        if rebuild_keys:
            self.key_list.clear()
            self.key_list.addItems([f"{key['at']} 틱" for key in keys])
        row = next((i for i, key in enumerate(keys) if key["at"] == tick), -1)
        self.key_list.setCurrentRow(row)
        easing = keys[row].get("easing", "linear") if row >= 0 else "flow"
        self.key_easing.setCurrentIndex(self.key_easing.findData(easing))
        self.canvas.highlight = bone["id"] if bone else None
        self.canvas.clip = clip if self.animating() else None
        self.canvas.tick = self.samples[bisect_right(self.samples, tick) - 1] if self.samples else tick
        self.canvas.preview_frame = bool(self.samples)
        self.drawings.refresh(clip, tick, rebuild=rebuild_keys)
        if self.animating() and clip and clip.get("drawings"):
            left, right = neighbors(clip, self.canvas.tick)
            view = self.canvas.drawing_view
            number = drawing_at(clip, self.canvas.tick, originals_only=view == "drawings")
            if view == "parts":
                self.guide.setText("원화를 숨기고 파츠와 뼈 키프레임만 보여줘요.")
            elif view == "drawings":
                self.guide.setText(f"원화 {number}번 · 다음 원화까지 같은 그림을 보여줘요.")
            elif number is not None:
                self.guide.setText(f"원화 {number}번 · 뼈를 그림에 맞추면 중간 자세가 바뀌어요.")
            else:
                mode = MODE_NAMES[left.get("mode", "parts")]
                self.guide.setText(f"{left['frame']}번 → {right['frame']}번 · 중간 자세 · {mode}")
        else:
            self.guide.setText("원화를 지정하거나 뼈를 움직여 키프레임을 만드세요." if self.animating()
                               else "투명 PNG를 뼈에 연결하세요. 파츠 기준점이 해당 뼈의 관절에 놓여요.")
        self.canvas.update()
        self.loading = False

    def descendants(self, key):
        return set(subtree(self.canvas.renderer.bones, key, True))

    def update_counts(self):
        self.bone_heading.setText(f"뼈 {len(self.bones)}개 · 기본 순서")
        self.part_usage.setText(f"파츠 {len(linked_parts(self.rig))} / {MAX_PARTS}장")

    def changed(self):
        self.stop()
        self.rest_png = None
        self.update_counts()
        self.editor.project.rig = self.rig if self.bones or self.clips else {}
        self.editor.frames.update_summary()
        self.editor.changed()

    def add_bone(self):
        name, accepted = QInputDialog.getText(self, "뼈 추가", "뼈 이름", text=f"뼈 {len(self.bones) + 1}")
        if not accepted or not name.strip():
            return
        selected = self.bone()
        key = uuid4().hex
        self.bones.append({"id": key, "name": name.strip()[:80], "parent": selected["id"] if selected else None,
                           "x": 16 if selected else 128, "y": 0 if selected else 128, "angle": 0,
                           "scale": 100, "pivot_x": 0, "pivot_y": 0})
        refresh_orders(self.rig)
        self.changed()
        self.refresh_bones(key)

    def remove_bone(self):
        bone = self.bone()
        if bone is None:
            return
        key = bone["id"]
        if references_bone(self.rig.get("controls", {}), key):
            show_error(self, "표정·세부 리깅에서 이 뼈의 연결을 먼저 해제하세요.")
            return
        profile = self.rig.get("behaviors", {})
        if key in profile.get("roles", {}).values() or any(
                key in cfg.get("offsets", {}) for cfg in profile.get("actions", {}).values()):
            show_error(self, "기본 동작 연결에서 이 뼈의 역할과 보정 키를 먼저 해제하세요.")
            return
        if any(key in clip.get("gait", {}).get("arms", {}).values() for clip in self.clips):
            show_error(self, "자동 보행에서 이 팔의 연결을 먼저 해제하세요.")
            return
        if any(c.get(field) == key for clip in self.clips for c in clip.get("motion", [])
               for field in ("bone", "joint", "driver", "target", "shoe")):
            show_error(self, "움직임 설정에서 이 뼈의 연결을 먼저 해제하세요.")
            return
        if any(other.get("parent") == key for other in self.bones):
            show_error(self, "하위 뼈의 상위 뼈를 바꾼 뒤 삭제하세요.")
            return
        truncate_bends(self.bones, bone["id"])
        self.bones.remove(bone)
        refresh_orders(self.rig)
        for clip in self.clips:
            clip["tracks"].pop(key, None)
        self.changed()
        self.refresh_bones()

    def select_bone(self, key):
        self.stop()
        self.bone_list.setCurrentRow(next(i for i, bone in enumerate(self.bones) if bone["id"] == key))

    def edit_behaviors(self):
        self.stop()
        dialog = BehaviorDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self.changed()
            self.refresh_bones(self.bone()["id"] if self.bone() else None)
        dialog.deleteLater()

    def edit_controls(self):
        self.stop()
        dialog = RigControlsDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self.changed()
            self.refresh_bones(self.bone()["id"] if self.bone() else None)
        dialog.deleteLater()

    def edit_groups(self):
        self.stop()
        dialog = LayerDialog(self)
        dialog.exec_()
        dialog.deleteLater()

    def reorder(self, offset):
        bone = self.bone()
        if bone is None:
            return
        key = bone["id"]
        before = {b["id"]: b for b in self.bones}
        after = reorder(before, key, offset)
        if after is not before:
            self.bones[:] = after.values()
            refresh_orders(self.rig)
            self.changed()
            self.refresh_bones(key)

    def rename_bone(self):
        bone = self.bone()
        label = self.bone_name.text().strip()
        if bone is not None and label and label != bone["name"]:
            bone["name"] = label
            self.changed()
            self.refresh_bones(bone["id"])
        elif bone is not None:
            self.bone_name.setText(bone["name"])

    def change_parent(self, _):
        bone = self.bone()
        parent = self.parent_pick.currentData()
        if bone is not None and bone.get("parent") != parent:
            if any(c["kind"] in ("ik", "walk") and bone["id"] in (c["joint"], c.get("shoe"))
                   for clip in self.clips for c in clip.get("motion", [])):
                show_error(self, "움직임 설정에서 관절 연결을 먼저 해제하세요.")
                self.refresh_fields()
                return
            truncate_bends(self.bones, bone["id"])
            bone["parent"] = parent
            self.changed()
            self.refresh_bones(bone["id"])

    def import_part(self, replacing):
        self.stop()
        path, _ = run_native_dialog(QFileDialog.getOpenFileName, self, "파츠 PNG 고르기", "", "PNG (*.png)")
        if not path:
            return
        try:
            key, data = read_part(path, rig=self.rig, replacing=replacing)
            image = part_image(data)
        except (OSError, ValueError) as error:
            show_error(self, error)
            return
        self.parts[key], self.images[key] = data, image
        return key

    def choose_part(self):
        bone = self.bone()
        if bone is None:
            return
        key = self.import_part(bone)
        if not key:
            return
        if not bone.get("part"):
            image = self.images[key]
            bone["pivot_x"], bone["pivot_y"] = image.width() // 2, image.height() // 2
        bone["part"] = key
        self.changed()
        self.refresh_fields()

    def choose_key_part(self):
        clip, bone = self.clip(), self.bone()
        if clip is None or bone is None:
            return
        track = clip["tracks"].get(bone["id"], ())
        current = next((item for item in track if item["at"] == self.slider.value()), None)
        key = self.import_part(current)
        if key:
            self.key_part = key
            self.change_pose()

    def reset_key_part(self):
        self.key_part = None
        self.change_pose()

    def detach_part(self):
        bone = self.bone()
        if bone and uses_image(self.rig.get("controls", {}), bone["id"]):
            show_error(self, "표정·세부 리깅에서 이 파츠의 메시와 마스크를 먼저 해제하세요.")
            return
        if bone is not None and bone.pop("part", None):
            bone.pop("bend", None)
            self.changed()
            self.refresh_fields()

    def edit_bend(self):
        bone = self.bone()
        if bone is None or not bone.get("part"):
            return
        if not any(other.get("parent") == bone["id"] for other in self.bones):
            return
        self.stop()
        dialog = RigBendDialog(self, bone, self.bones)
        if dialog.exec_() == QDialog.Accepted:
            if dialog.result_bend is None:
                bone.pop("bend", None)
            else:
                bone["bend"] = dialog.result_bend
            self.changed()
            self.refresh_fields()
        dialog.deleteLater()

    def change_pivot(self, *_):
        bone = self.bone()
        if self.loading or bone is None:
            return
        for axis, field in self.pivots.items():
            bone[f"pivot_{axis}"] = field.value()
        self.changed()
        self.canvas.update()

    def change_pose(self, *_):
        bone = self.bone()
        if self.loading or bone is None:
            return
        fields = self.key_fields if self.animating() else self.rest_fields
        values = {name: field.value() for name, field in fields.items()}
        if self.animating():
            clip = self.clip()
            if clip is None:
                return
            self.stop()
            tick = self.slider.value()
            track = clip["tracks"].setdefault(bone["id"], [])
            index = next((i for i, key in enumerate(track) if key["at"] >= tick), len(track))
            end = index + 1 if index < len(track) and track[index]["at"] == tick else index
            key = {"at": tick, **values, "easing": self.key_easing.currentData(), "layer": self.key_layer.currentData()}
            if self.key_part:
                key["part"] = self.key_part
            track[index:end] = [key]
        else:
            bone.update(values)
        self.changed()
        self.refresh_pose(rebuild_keys=self.animating())

    def move_bone(self, key, point):
        if self.bone() is None or self.bone()["id"] != key:
            return
        fields = self.key_fields if self.animating() else self.rest_fields
        self.loading = True
        fields["x"].setValue(round(point.x()))
        fields["y"].setValue(round(point.y()))
        self.loading = False
        self.change_pose()

    def add_clip(self):
        if len(self.clips) >= MAX_TRACKS:
            show_error(self, f"리깅 동작은 최대 {MAX_TRACKS}개까지 추가할 수 있어요.")
            return
        self.open_clip(None)

    def edit_clip(self):
        self.open_clip(self.clip())

    def compact_changed(self, checked):
        self.editor.project.compact_rig = checked
        self.changed()

    def edit_motion(self):
        self.stop()
        if not self.bones:
            show_error(self, "먼저 움직일 뼈를 추가하세요.")
            return
        dialog = MotionDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self.inspector.setCurrentIndex(1)
            self.changed()
            self.refresh_fields()
        dialog.deleteLater()

    def open_clip(self, original):
        self.stop()
        dialog = RigClipDialog(self, original or {})
        if dialog.exec_() == QDialog.Accepted:
            values = dialog.result_clip
            if any(clip is not original and clip["name"] == values["name"] for clip in self.clips):
                show_error(self, "같은 이름의 리깅 동작이 있어요.")
            else:
                if original is None:
                    original = {"id": uuid4().hex, "tracks": {}}
                    self.clips.append(original)
                original.update(values)
                self.changed()
                self.refresh_clips(original["id"])
                self.inspector.setCurrentIndex(1)
        dialog.deleteLater()

    def remove_clip(self):
        clip = self.clip()
        if clip is not None:
            if references_clip(self.rig.get("controls", {}), clip["id"]):
                show_error(self, "표정·세부 리깅에서 이 동작의 트랙과 구도 연결을 먼저 해제하세요.")
                return
            if any(clip["id"] in (cfg.get("clip"), cfg.get("view"))
                   for cfg in self.rig.get("behaviors", {}).get("actions", {}).values()):
                show_error(self, "기본 동작 연결에서 이 동작을 먼저 해제하세요.")
                return
            if any(c.get("source") == clip["id"] for item in self.clips for c in item.get("motion", [])):
                show_error(self, "다른 동작의 움직임 설정에서 이 동작의 연결을 먼저 해제하세요.")
                return
            self.clips.remove(clip)
            self.rig.get("behaviors", {}).get("views", {}).pop(clip["id"], None)
            self.changed()
            self.refresh_clips()

    def select_key(self, item):
        clip, bone = self.clip(), self.bone()
        if clip is not None and bone is not None:
            self.stop()
            row = self.key_list.row(item)
            self.slider.setValue(clip["tracks"][bone["id"]][row]["at"])

    def remove_key(self):
        clip, bone = self.clip(), self.bone()
        if clip is None or bone is None:
            return
        keys = clip["tracks"].get(bone["id"], [])
        row = self.key_list.currentRow()
        if 0 <= row < len(keys):
            keys.pop(row)
            self.changed()
            self.refresh_fields()

    def overlay_changed(self, on):
        self.canvas.show_bones = on
        self.canvas.update()

    def mode_changed(self, _):
        if not self.loading:
            self.stop()
            self.refresh_fields()
            self.update_controls()

    def clip_changed(self, *_):
        if self.loading:
            return
        self.stop()
        self.drawings.view.setCurrentIndex(0)
        clip = self.clip()
        maximum = clip["ticks"] - 1 if clip else 0
        self.slider.setRange(0, maximum)
        self.time.setRange(0, maximum)
        self.slider.setValue(0)
        self.seek(self.slider.value())
        self.refresh_fields()
        self.update_controls()

    def update_controls(self):
        self.behavior_button.setEnabled(bool(self.bones or self.clips))
        enabled = self.clip() is not None
        for widget in (self.edit_clip_button, self.motion_button, self.remove_clip_button, self.play_button, self.slider, self.time):
            widget.setEnabled(enabled)

    def seek(self, tick):
        self.time.setValue(tick)
        self.clock.setText(f"{tick * TICK / 1000:.2f}초")
        self.refresh_pose()

    def toggle_play(self):
        if self.timer.isActive():
            self.stop()
        elif self.clip() is not None:
            self.inspector.setCurrentIndex(1)
            if self.sample_preview.isChecked():
                try:
                    self.samples = sample_times(self.clip(), self.canvas.renderer)
                except ValueError as error:
                    show_error(self, error)
                    return
                self.canvas.ground = None
                if not self.clip().get("lock_ground"):
                    data = self.editor.project.frames.get(0)
                    renderer = self.canvas.renderer
                    rest = QImage.fromData(data) if data else renderer.render(renderer.poses(None, 0))
                    bounds = sprite_bounds(rest)
                    if bounds:
                        self.canvas.ground = bounds["bottom"]
                if self.canvas.drawing_view in ("mixed", "overlay"):
                    self.pending_tweens = [t for t in reversed(self.samples) if tween_pair(self.clip(), t)]
            if self.pending_tweens:
                # Prepare one sample per event loop turn so playback never skips the first bridge.
                self.play_button.setText("준비 취소")
                self.timer.start(1)
            else:
                self.start_playback()

    def start_playback(self):
        self.start_tick = self.slider.value()
        self.elapsed.start()
        self.play_button.setText("일시정지")
        self.refresh_pose()
        self.timer.start(TICK)

    def advance(self):
        if self.pending_tweens:
            tick = self.pending_tweens.pop()
            try:
                self.canvas.prepared[tick] = self.canvas.renderer.frame(self.clip(), tick)
            except ValueError as error:
                self.stop()
                show_error(self, error)
                return
            done = len(self.canvas.prepared)
            self.guide.setText(f"양방향 리깅 보간 준비 중 · {done}/{done + len(self.pending_tweens)}")
            if not self.pending_tweens:
                self.start_playback()
            return
        self.slider.setValue((self.start_tick + self.elapsed.elapsed() // TICK) % (self.slider.maximum() + 1))

    def stop(self):
        self.timer.stop()
        self.play_button.setText("재생")
        preparing = bool(self.pending_tweens)
        self.pending_tweens.clear()
        self.canvas.prepared.clear()
        if self.samples:
            self.samples = []
            self.canvas.preview_frame = False
            self.canvas.tick = self.slider.value()
            if preparing:
                self.refresh_pose()
            else:
                self.canvas.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self.first_show:
            self.first_show = False
            # Leave room to drag joints at high display scaling, without resizing on every tab change.
            window = self.window()
            if not window.isMaximized() and window.screen():
                available = window.screen().availableGeometry()
                width = window.width() - self.canvas.width() + 380
                height = window.height() - self.canvas.height() + 470
                window.resize(max(window.width(), min(width, available.width() - 60)),
                              max(window.height(), min(height, available.height() - 80)))

    def hideEvent(self, event):
        self.stop()
        super().hideEvent(event)
