"""Independent parameter / motion editing. Cancel never edits the source pack."""
from copy import deepcopy

from PyQt5.QtCore import Qt, QTimer, QElapsedTimer
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel,
    QMessageBox, QScrollArea, QSlider, QSplitter, QTabWidget, QVBoxLayout, QWidget,
)

from minibuddies.authoring.rig import validate_rig
from minibuddies.authoring.rig_controls import SOURCES, validate_controls, values_for
from minibuddies.authoring.rig_document import serialized
from minibuddies.behaviors.catalog import definition
from minibuddies.behaviors.engine import Program
from minibuddies.behaviors.paint import Visual, render_pose
from minibuddies.behaviors.player import Player
from minibuddies.behaviors.pose import Inputs, Pose
from minibuddies.behaviors.rig_surface import gl_failure
from minibuddies.catalog import TICK
from minibuddies.plugins.packs import sprite_bounds
from minibuddies.ui.editor.rig_control_forms import Masks, ParameterDialog, Springs, button, hint, row
from minibuddies.ui.editor.rig_control_keys import Bindings, Tracks
from minibuddies.ui.editor.rig_control_stage import ControlStage
from minibuddies.ui.editor.widgets import options, show_error, spin


class RigControlsDialog(QDialog):
    def __init__(self, panel):
        super().__init__(panel)
        self.setWindowTitle("표정과 세부 리깅")
        self.resize(1070, 775)
        self.panel = panel
        self.data = deepcopy(panel.rig.get("controls")) or {"version": 1}
        self.names = {b["id"]: b["name"] for b in panel.bones}
        self.bones = {b["id"]: b for b in panel.bones}
        self.clips = {c["id"]: c for c in panel.clips}
        self.profile = panel.rig.get("behaviors") or {"actions": {}}
        self.actions = self.profile["actions"]
        self.overrides = {}
        self.loading = True
        self.elapsed = QElapsedTimer()
        self.timer = QTimer(self, interval=TICK, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.base_tick = 0
        self.preview = None
        self.setup()
        self.rebuild()
        self.loading = False
        self.reload_parameters()
        self.target_changed()

    def setup(self):
        body = QVBoxLayout(self)
        split = QSplitter(Qt.Horizontal)
        split.setChildrenCollapsible(False)
        body.addWidget(split, 1)
        scene = QWidget()
        left = QVBoxLayout(scene)
        left.setContentsMargins(0, 0, 7, 0)
        targets = [("기본 배치", "")]
        targets += [(f"기본 · {definition(k).title}", "action:"+k) for k in self.actions]
        targets += [(f"동작 · {c['name']}", "clip:"+c["id"]) for c in self.panel.clips]
        self.target = options(targets, "action:idle")
        self.target.currentIndexChanged.connect(self.target_changed)
        self.focus = QCheckBox("파츠 확대")
        self.focus.toggled.connect(self.update_preview)
        left.addLayout(row(self.target, self.focus))
        self.stage = ControlStage()
        left.addWidget(self.stage, 1)
        self.play = button("재생", self.toggle)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setAccessibleName("동작 시점")
        self.percent = spin(0, 100, 0, " %")
        self.percent.setAccessibleName("동작 진행률")
        self.slider.valueChanged.connect(self.set_percent)
        self.percent.valueChanged.connect(self.set_percent)
        left.addLayout(row(self.play, self.slider, self.percent))
        self.status = hint("")
        left.addWidget(self.status)
        self.output = options([(f"{n} px", n) for n in (256, 512, 1024)], self.data.get("resolution", 256))
        self.backend = options([("CPU", "cpu"), ("OpenGL", "opengl")], self.data.get("backend", "cpu"))
        self.output.currentIndexChanged.connect(self.quality)
        self.backend.currentIndexChanged.connect(self.quality)
        left.addLayout(row(QLabel("실시간 출력"), self.output, self.backend))
        self.storage = hint("")
        left.addWidget(self.storage)
        split.addWidget(scene)

        inspector = QWidget()
        right = QVBoxLayout(inspector)
        right.setContentsMargins(7, 0, 0, 0)
        self.pick = QComboBox()
        self.pick.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.pick.setMinimumContentsLength(8)
        self.pick.setAccessibleName("파라미터")
        self.pick.currentIndexChanged.connect(self.select_parameter)
        self.edit = button("설정…", self.edit_parameter)
        self.delete = button("삭제", self.remove_parameter)
        right.addLayout(row(self.pick, button("추가…", self.add_parameter), self.edit, self.delete))
        self.level = QSlider(Qt.Horizontal)
        self.level.setAccessibleName("파라미터 값")
        self.value = spin(-100, 100, 0)
        self.value.setAccessibleName("현재 파라미터 값")
        self.level.valueChanged.connect(self.set_value)
        self.value.valueChanged.connect(self.set_value)
        self.auto = button("자동 복귀", self.automatic)
        self.auto.setToolTip("미리보기에서 고정한 모든 파라미터를 자동 입력으로 돌려요.")
        right.addLayout(row(QLabel("값"), self.level, self.value, self.auto))
        self.description = hint("")
        right.addWidget(self.description)
        form = QFormLayout()
        selected = (self.panel.bone() or {}).get("id")
        self.part = options([(name, key) for key, name in self.names.items()], selected)
        self.part.currentIndexChanged.connect(self.selection_changed)
        form.addRow("대상 파츠·뼈", self.part)
        self.scope = options([("모든 구도", None), ("기본 구도만", "")] +
                             [(c["name"], c["id"]) for c in self.panel.clips])
        self.scope.currentIndexChanged.connect(self.selection_changed)
        self.scope.setToolTip("파츠 키를 특정 구도나 직접 만든 동작에서만 적용할 수 있어요.")
        form.addRow("키 적용 범위", self.scope)
        right.addLayout(form)
        self.tabs = QTabWidget()
        self.keys = Bindings(self)
        self.tracks = Tracks(self)
        self.masks = Masks(self)
        self.springs = Springs(self)
        for child, label in ((self.keys, "파츠 키"), (self.keys.grid_box, "메시"), (self.tracks, "동작 트랙"),
                             (self.masks, "마스크"), (self.springs, "물리")):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(child)
            self.tabs.addTab(scroll, label)
        self.tabs.currentChanged.connect(self.update_preview)
        self.tabs.setMinimumSize(384, 280)
        right.addWidget(self.tabs, 1)
        split.addWidget(inspector)
        split.setSizes([535, 465])
        split.setStretchFactor(0, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        body.addWidget(buttons)

    def bone(self):
        return self.part.currentData()

    def select_part(self, key):
        self.part.setCurrentIndex(self.part.findData(key))

    def selected_has_part(self):
        return bool(self.bones.get(self.bone(), {}).get("part"))

    def mesh(self):
        return self.data.get("meshes", {}).get(self.bone(), {})

    def parameter_id(self):
        return self.pick.currentData()

    def parameter(self):
        return next((p for p in self.data.get("parameters", ()) if p["id"] == self.parameter_id()), None)

    def rebuild(self):
        # Keep a private model. Editing a shape invalidates the preview only.
        rig = {**self.panel.rig, "controls": self.data, "behaviors": self.profile}
        self.model = Program(rig, self.panel.images, self.panel.frames)
        self.player = Player(self.model)

    def validated(self, key, items):
        try:
            validate_controls({**self.data, key: items}, self.bones, self.clips, self.actions)
            return True
        except ValueError as error:
            show_error(self, error)
            return False

    def replace_field(self, key, items):
        if self.validated(key, items):
            self.stop()
            self.data[key] = items
            self.rebuild()
            self.selection_changed()

    def add_parameter(self):
        self.change_parameter(None)

    def edit_parameter(self):
        self.change_parameter(self.parameter())

    def change_parameter(self, initial):
        self.stop()
        form = ParameterDialog(self, initial)
        try:
            if form.exec_() != QDialog.Accepted:
                return
            self.store_parameter(form.result_data)
        finally:
            form.deleteLater()

    def store_parameter(self, param):
        values = list(self.data.get("parameters", []))
        for i, p in enumerate(values):
            if p["id"] == param["id"]:
                values[i] = param
                break
        else:
            values.append(param)
        if self.validated("parameters", values):
            self.data["parameters"] = values
            self.rebuild()
            self.overrides.pop(param["id"], None)
            self.reload_parameters(param["id"])

    def remove_parameter(self):
        self.stop()
        key = self.parameter_id()
        if key is None:
            return
        if QMessageBox.question(self, "파라미터 삭제", "연결한 파츠 키와 동작 트랙도 같이 지울까요?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.overrides.pop(key, None)
        self.data["parameters"] = [p for p in self.data["parameters"] if p["id"] != key]
        for section in ("bindings", "curves"):
            self.data[section] = [item for item in self.data.get(section, ()) if item["parameter"] != key]
        self.rebuild()
        self.reload_parameters()

    def reload_parameters(self, key=None):
        self.pick.blockSignals(True)
        self.pick.clear()
        for p in self.data.get("parameters", []):
            self.pick.addItem(p["name"], p["id"])
        if key:
            self.pick.setCurrentIndex(self.pick.findData(key))
        self.pick.blockSignals(False)
        self.select_parameter()

    def select_parameter(self, *_):
        if self.loading:
            return
        self.stop()
        p = self.parameter()
        for widget in (self.edit, self.delete, self.value, self.level):
            widget.setEnabled(bool(p))
        if p:
            for widget in (self.level, self.value):
                widget.blockSignals(True)
                widget.setRange(p["min"], p["max"])
                widget.setValue(self.overrides.get(p["id"], p["default"]))
                widget.blockSignals(False)
            # Show the first actual binding instead of an empty, unrelated bone.
            binding = next((b for b in self.data.get("bindings", ()) if b["parameter"] == p["id"]), None)
            if binding:
                self.loading = True
                self.select_part(binding["bone"])
                self.scope.setCurrentIndex(max(0, self.scope.findData(binding.get("view"))))
                self.loading = False
        self.selection_changed()

    def selection_changed(self, *_):
        if self.loading:
            return
        self.stage.point = None
        self.keys.refresh()
        self.tracks.refresh()
        self.masks.refresh()
        self.springs.refresh()
        self.update_preview()

    def target_changed(self, *_):
        if self.loading:
            return
        self.stop()
        self.base_tick = 0
        self.player = Player(self.model)
        self.set_percent(0)

    def set_value(self, value):
        self.stop()
        for w in (self.level, self.value):
            w.blockSignals(True)
            w.setValue(value)
            w.blockSignals(False)
        self.override_current()
        self.keys.refresh()
        self.update_preview()

    def override_current(self):
        if self.parameter_id():
            self.overrides[self.parameter_id()] = self.value.value()

    def automatic(self):
        # Recording or deleting an action track returns to automatic playback.
        self.model.clear_cache()
        self.overrides.clear()
        self.update_preview()

    def target_info(self):
        name = self.target.currentData() or ""
        mode, _, key = name.partition(":")
        if mode == "action":
            return mode, key, self.model.config[key]["ticks"]
        if mode == "clip":
            return mode, key, self.clips[key]["ticks"]
        return "", "", 180

    def set_percent(self, value):
        self.stop()
        self.base_tick = round(value * (self.target_info()[2]-1) / 100)
        self.set_position(value)
        self.update_preview()

    def set_position(self, value):
        for w in (self.percent, self.slider):
            w.blockSignals(True)
            w.setValue(value)
            w.blockSignals(False)
        if not self.timer.isActive():
            self.tracks.refresh()

    def quality(self, *_):
        self.data.update(backend=self.backend.currentData(), resolution=self.output.currentData())
        self.update_preview()

    def toggle(self):
        if self.timer.isActive():
            self.stop()
            self.keys.refresh()
            return
        self.overrides.clear()
        self.player = Player(self.model)
        self.play.setText("정지")
        self.elapsed.restart()
        self.timer.start()
        self.advance()

    def advance(self):
        tick = self.base_tick + self.elapsed.elapsed() // TICK
        count = self.target_info()[2]
        self.set_position(round((tick % count)*100 / max(1, count-1)))
        self.update_preview(tick=tick)

    def stop(self):
        if self.timer.isActive():
            self.timer.stop()
            self.play.setText("재생")
            self.base_tick = round(self.percent.value()*(self.target_info()[2]-1)/100)
            self.tracks.refresh()

    def current_visual(self, tick):
        mode, key, count = self.target_info()
        u = self.percent.value()/100 if tick is None else (tick % count)/max(1, count-1)
        moment = self.base_tick if tick is None else tick
        params = tuple(self.overrides.items())
        inp = Inputs(tick=moment, parameters=params)
        action = clip = ""
        model = self.model
        if mode == "action":
            action = key
            clip = model.config[key].get("clip", "")
            if tick is None:
                v = model.preview(key, u, inp)
            else:
                v = self.player.advance(key, tick, inputs=inp, phase=u)
        else:
            clip = key
            data = self.clips.get(clip)
            r = model.renderer
            at = moment % count
            if data and (data.get("pixel") or data.get("drawings")):
                image = r.frame(data, at)
                v = Visual(image, sprite_bounds(image))
            else:
                parts = r.poses(data, at, overrides=params)
                v = render_pose(Pose(model.skeleton, parts))
        values = values_for(self.data, moment, u, clip=clip, action=action, inputs=inp,
                            face=v.pose.face if v.pose else "", overrides=params)
        return v, values

    def update_preview(self, *_, tick=None):
        if self.loading:
            return
        try:
            if tick is None:
                self.model.cache.clear()
            self.preview, values = self.current_visual(tick)
            p = self.parameter()
            if p and p["id"] in values:
                value = round(values[p["id"]])
                if self.value.value() != value:
                    for box in (self.level, self.value):
                        box.blockSignals(True)
                        box.setValue(value)
                        box.blockSignals(False)
                    if tick is None:
                        self.keys.refresh()
                mode = "고정" if p["id"] in self.overrides else SOURCES[p["input"]]
                self.description.setText(f"{mode}   ·   {p['min']} ~ {p['max']}   ·   기본 {p['default']}")
            else:
                self.description.setText("파라미터를 추가하거나 마스크와 물리를 설정하세요.")
            self.auto.setEnabled(bool(self.overrides))
            edit_grid = (self.tabs.currentIndex() == 1 and not self.timer.isActive() and p
                         and self.keys.visible_grid.isChecked())
            self.stage.display(self.preview, self.bone(), self.mesh() if edit_grid else None, self.focus.isChecked())
            label = "OpenGL" if self.preview.backend == "opengl" else "CPU"
            if label == "CPU" and self.backend.currentData() == "opengl" and gl_failure():
                label += " (OpenGL을 쓸 수 없어 자동 전환)"
            mode, key, duration = self.target_info()
            status = f"{self.preview.image.width()} px  ·  {label}  ·  {duration}틱"
            scope = self.scope.currentData()
            cfg = self.model.config.get(key, {}) if mode == "action" else {}
            view = cfg.get("view", cfg.get("clip", key if mode == "clip" else ""))
            if self.tabs.currentIndex() in (0, 1) and p and scope is not None and scope != view:
                status += "  ·  현재 구도에는 이 키가 적용되지 않아요."
            self.status.setText(status)
            if tick is None:
                doc = serialized({"source": {**self.panel.rig, "controls": self.data}, "auto_cover": False})
                kb = sum(len(b) for b in doc.values()) / 1024
                self.storage.setText(f"리깅 설정 {kb:.1f} KiB / 2 MiB  ·  내보내는 PNG는 256 px")
        except (ValueError, KeyError, IndexError, TypeError, ArithmeticError) as exc:
            self.stop()
            self.stage.fail(exc)

    def accept(self):
        self.stop()
        data = {k: v for k, v in self.data.items() if v not in ([], {})}
        original = self.panel.rig.get("controls", {})
        for name, default in (("backend", "cpu"), ("resolution", 256)):
            if data.get(name) == default and name not in original:
                data.pop(name)
        rig = dict(self.panel.rig)
        if set(data) == {"version"}:
            rig.pop("controls", None)
        else:
            rig["controls"] = data
        try:
            validate_rig(rig, self.panel.parts, self.panel.frames)
            serialized({"source": rig, "auto_cover": False})
        except ValueError as error:
            show_error(self, error)
            return
        if "controls" in rig:
            self.panel.rig["controls"] = rig["controls"]
        else:
            self.panel.rig.pop("controls", None)
        super().accept()

    def done(self, code):
        self.stop()
        super().done(code)
