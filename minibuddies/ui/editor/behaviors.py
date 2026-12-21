"""Create and preview opt-in bindings between game states and rigged actions."""

from copy import deepcopy
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QSlider, QTabWidget, QVBoxLayout, QWidget,
)

from minibuddies.authoring.rig import validate_rig
from minibuddies.behaviors.catalog import ACTIONS, CLOCKS, EXPRESSIONS, PROPS, ROLES, definition
from minibuddies.behaviors.engine import Program
from minibuddies.behaviors.paint import Visual
from minibuddies.behaviors.profile import FIELDS, PROFILE, interval, settings, tuning
from minibuddies.behaviors.skeleton import connect_all, ink, missing_roles, suggested
from minibuddies.catalog import TICK
from minibuddies.plugins.packs import sprite_bounds
from minibuddies.ui.editor.behavior_keys import CorrectionPanel
from minibuddies.ui.editor.behavior_parts import ArtDialog, RoleDialog, note, scroll_form
from minibuddies.ui.editor.behavior_preview import BehaviorStage, Simulation, TRANSITIONS
from minibuddies.ui.editor.rig_layers import button
from minibuddies.ui.editor.widgets import options, show_error, spin


AUTO = "@auto"  # User clip IDs are alphanumeric and may include the actual word 'auto'.


def compact(box):
    box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    box.setMinimumContentsLength(9)
    return box


class BehaviorDialog(QDialog):
    def __init__(self, panel):
        super().__init__(panel)
        self.setWindowTitle("기본 동작 연결")
        self.resize(1060, 720)
        self.source = panel.rig
        self.parts = panel.parts.copy()
        self.images = panel.images.copy()
        self.frames = panel.frames
        self.rects = {name: ink(im) for name, im in self.images.items()}
        self.profile = deepcopy(self.source.get(PROFILE)) or suggested(self.source, self.images)
        self.profile.setdefault("roles", {})
        self.profile.setdefault("art", {})
        self.profile.setdefault("tips", {})
        self.loading = True
        self.key = "idle"
        self.saved_options = {}
        self.model = self.sim = None
        self.timer = QTimer(self, interval=TICK, timerType=Qt.PreciseTimer)
        self.timer.timeout.connect(self.advance)
        self.fallback = self._fallback(panel)
        self.floor = self.fallback.bounds["bottom"] * 256 if self.fallback else None
        self.setup()
        self.loading = False
        self.populate()
        self.refresh()

    def _fallback(self, panel):
        from PyQt5.QtGui import QImage
        data = self.frames.get(0) or panel.rest_sprite()
        if data:
            image = QImage.fromData(data)
            b = sprite_bounds(image)
            if b:
                return Visual(image, b)
        return None

    def setup(self):
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(button("뼈 역할·손발…", self.roles))
        top.addWidget(button("표정·소품…", self.art))
        top.addWidget(button("한 번에 연결", self.generate_all))
        top.addWidget(button("그림 번호 연결…", self.frame_slot))
        top.addStretch()
        self.count = QLabel()
        top.addWidget(self.count)
        layout.addLayout(top)
        layout.addWidget(note("자동 동작은 바탕화면에서 뼈대로 그려요. 놀기 메뉴와 PNG 장수를 사용하지 않아요. "
                              "연결하지 않은 동작은 기존 그림을 사용해요."))
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        sidebar = QWidget()
        sidebar.setMaximumWidth(220)
        left = QVBoxLayout(sidebar)
        left.setContentsMargins(0, 0, 0, 0)
        self.category = options([("모든 동작", "")] + [(s, s) for s in dict.fromkeys(a.category for a in ACTIONS.values())])
        self.search = QLineEdit()
        self.search.setPlaceholderText("동작 찾기")
        self.search.setClearButtonEnabled(True)
        self.list = QListWidget()
        self.list.setMinimumWidth(144)
        self.list.setAlternatingRowColors(True)
        left.addWidget(self.category)
        left.addWidget(self.search)
        left.addWidget(self.list, 1)
        self.category.currentIndexChanged.connect(self.filter)
        self.search.textChanged.connect(self.filter)
        self.list.currentItemChanged.connect(self.changed_slot)
        body.addWidget(sidebar, 1)
        view = QVBoxLayout()
        self.demo = options([("선택한 동작", "")] + [(v[0], k) for k, v in TRANSITIONS.items()] +
                            [("두 친구 손잡기", "pair")])
        self.demo.currentIndexChanged.connect(self.demo_changed)
        self.stage = BehaviorStage()
        self.stage.setToolTip("발이 바닥에 닿는 지점은 뼈대 표시를 켜면 보여요.")
        view.addWidget(self.demo)
        view.addWidget(self.stage, 1)
        self.status = note("")
        self.status.setMinimumHeight(34)
        view.addWidget(self.status)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.stop)
        view.addWidget(self.slider)
        play = QHBoxLayout()
        self.play = button("재생", self.toggle)
        self.play.setObjectName("playBehavior")
        self.mirror = QCheckBox("왼쪽")
        self.bones = QCheckBox("뼈대 표시")
        self.mirror.toggled.connect(self.display_flags)
        self.bones.toggled.connect(self.display_flags)
        for control in (self.play, self.mirror, self.bones):
            play.addWidget(control)
        view.addLayout(play)
        body.addLayout(view, 3)
        self.tabs = QTabWidget()
        self.tabs.setMinimumWidth(310)
        self.tabs.setMaximumWidth(362)
        page, form = scroll_form()
        self.form = form
        self.tabs.addTab(page, "동작 설정")
        self.corrections = CorrectionPanel(self)
        self.tabs.addTab(self.corrections, "키 보정")
        self.tabs.currentChanged.connect(self.tab_changed)
        self.mode = compact(options([("기존 그림", ""), ("자동 생성", AUTO)] +
                                    [(c["name"], c["id"]) for c in self.source["clips"]]))
        self.mode.setToolTip("직접 만든 리깅 동작은 놀기 메뉴에 추가하지 않아도 연결할 수 있어요.")
        form.addRow("사용할 동작", self.mode)
        self.mode.currentIndexChanged.connect(self.pick_mode)
        views = [(c["name"], c["id"]) for c in self.source["clips"]
                 if not c.get("drawings") and not c.get("pixel")]
        self.view = compact(options([("기본 구도", "")] + views))
        self.view.setToolTip("선택한 리깅 동작의 0틱에 지정한 파츠와 뼈 위치를 자동 동작의 기본 자세로 써요.")
        self.view.currentIndexChanged.connect(self.change_view)
        form.addRow("구도 · 첫 자세", self.view)
        self.clock = compact(options([(label, key) for key, label in CLOCKS.items()]))
        self.clock.currentIndexChanged.connect(self.change_clock)
        form.addRow("재생 기준", self.clock)
        self.fields = {}
        for name, (label, lo, hi, suffix) in FIELDS.items():
            field = spin(lo, hi, lo, suffix)
            self.fields[name] = field
            form.addRow(label, field)
            field.valueChanged.connect(lambda value, k=name: self.change(k, value))
        self.face_pick = compact(options([("동작에 맞게", "")] + [(v, k) for k, v in EXPRESSIONS.items()]))
        self.prop_pick = compact(options([("동작에 맞게", "")] + [(v, k) for k, v in PROPS.items()]))
        self.face_pick.currentIndexChanged.connect(lambda: self.change("face", self.face_pick.currentData()))
        self.prop_pick.currentIndexChanged.connect(lambda: self.change("prop", self.prop_pick.currentData()))
        form.addRow("표정", self.face_pick)
        form.addRow("소품", self.prop_pick)
        self.tip = note("")
        form.addRow(self.tip)
        form.addRow(button("이 동작 설정 초기화", self.reset_action))
        body.addWidget(self.tabs, 2)
        footer = QHBoxLayout()
        self.summary = note("")
        footer.addWidget(self.summary, 1)
        actions = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        actions.button(QDialogButtonBox.Ok).setText("적용")
        actions.button(QDialogButtonBox.Cancel).setText("취소")
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        footer.addWidget(actions)
        layout.addLayout(footer)

    def display_flags(self):
        self.stage.flipped = self.mirror.isChecked()
        self.stage.bones = self.bones.isChecked()
        self.stage.update()

    def populate(self):
        self.list.blockSignals(True)
        self.list.clear()
        for key in dict.fromkeys((*ACTIONS, *self.profile["actions"])):
            item = QListWidgetItem(self.list)
            item.setData(Qt.UserRole, key)
            if key == self.key:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        self.labels()
        self.filter()

    def labels(self):
        actions = self.profile["actions"]
        for i in range(self.list.count()):
            item = self.list.item(i)
            key = item.data(Qt.UserRole)
            marker = "   " if key not in actions else "◆ " if "clip" in actions[key] else "● "
            item.setText(marker + definition(key).title)
        self.count.setText(f"연결 {len(actions)}개")
        self.summary.setText(f"● 자동 생성    ◆ 리깅 동작    ·    뼈 역할 {len(self.profile['roles'])}개"
                             f"    ·    표정과 소품 {len(self.profile['art'])}개")

    def filter(self, *_):
        category = self.category.currentData()
        query = self.search.text().strip().lower()
        first = None
        for i in range(self.list.count()):
            item = self.list.item(i)
            key = item.data(Qt.UserRole)
            d = definition(key)
            hidden = bool(category and d.category != category) or query not in (d.title + key).lower()
            item.setHidden(hidden)
            if not hidden and first is None:
                first = item
        if first is not None and (not self.list.currentItem() or self.list.currentItem().isHidden()):
            self.list.setCurrentItem(first)

    def changed_slot(self, item, *_):
        if item is None or self.loading:
            return
        self.key = item.data(Qt.UserRole)
        self.demo.blockSignals(True)
        self.demo.setCurrentIndex(0)
        self.demo.blockSignals(False)
        self.refresh()

    def generate_all(self):
        self.stop()
        if not self.profile["roles"]:
            show_error(self, "먼저 뼈 역할을 하나 이상 연결해 주세요.")
            return
        connect_all(self.profile)
        self.refresh()
        self.summary.setText("연결 가능한 기본 동작을 추가했어요. 기존 연결과 보정 키는 유지했어요.")

    def frame_slot(self):
        self.stop()
        number, ok = QInputDialog.getInt(self, "그림 번호 연결", "특수 동작에서 바꿀 그림 번호", 52, 0, 9999)
        if ok:
            if not self.source["clips"]:
                show_error(self, "그림 번호에 연결할 리깅 동작을 먼저 만들어 주세요.")
                return
            self.key = f"frame:{number}"
            self.profile["actions"].setdefault(self.key, {"clip": self.source["clips"][0]["id"]})
            self.loading = True
            self.search.clear()
            self.category.setCurrentIndex(0)
            self.loading = False
            self.populate()
            self.refresh()

    def roles(self):
        self.stop()
        dialog = RoleDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self.profile = dialog.profile
            self.refresh()
        dialog.deleteLater()

    def art(self):
        self.stop()
        dialog = ArtDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            self.view_settings()["art"] = dialog.art
            self.parts, self.images, self.rects = dialog.parts, dialog.images, dialog.rects
            self.refresh()
        dialog.deleteLater()

    def view_settings(self):
        selected = self.profile["actions"].get(self.key, {}).get("view")
        if selected:
            return self.profile.setdefault("views", {}).setdefault(selected, {})
        return self.profile

    def change_view(self, *_):
        if not self.loading:
            self.change("view", self.view.currentData())
            self.refresh()

    def mode_key(self):
        cfg = self.profile["actions"].get(self.key)
        return cfg.get("clip", AUTO) if cfg is not None else ""

    def pick_mode(self, *_):
        if self.loading:
            return
        actions = self.profile["actions"]
        key = self.key
        mode = self.mode.currentData()
        if mode == AUTO and (key not in ACTIONS or not self.profile["roles"]):
            show_error(self, "자동 생성은 뼈 역할이 지정된 기본 동작에만 쓸 수 있어요.")
            self.refresh()
            return
        if key in actions:
            previous = self.mode_key()
            self.saved_options[key, previous] = actions.pop(key)
        if mode:
            default = {} if mode == AUTO else {"clip": mode}
            actions[key] = self.saved_options.get((key, mode), default)
        self.refresh()

    def reset_action(self):
        mode = self.mode_key()
        if mode:
            self.profile["actions"][self.key] = {} if mode == AUTO else {"clip": mode}
            self.refresh()

    def change_clock(self, *_):
        if not self.loading:
            self.change("clock", self.clock.currentData())
            self.refresh()

    def change(self, name, value):
        if self.loading or not self.mode_key():
            return
        self.stop()
        cfg = self.profile["actions"][self.key]
        if value == "":
            cfg.pop(name, None)
        else:
            cfg[name] = value
        self.rebuild()

    def visible(self, field, show):
        field.setVisible(show)
        self.form.labelForField(field).setVisible(show)

    def refresh(self):
        self.stop()
        self.loading = True
        self.labels()
        mode = self.mode_key()
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        self.mode.model().item(1).setEnabled(self.key in ACTIONS and bool(self.profile["roles"]))
        self.rebuild(reset=True)
        cfg = self.model.config.get(self.key, settings(self.key))
        self.view.setCurrentIndex(max(0, self.view.findData(cfg.get("view", ""))))
        self.visible(self.view, mode == AUTO)
        self.clock.setCurrentIndex(self.clock.findData(cfg["clock"]))
        physical = definition(self.key).clock
        for i in range(self.clock.count()):
            clock = self.clock.itemData(i)
            self.clock.model().item(i).setEnabled(clock in ("loop", "once", physical, cfg["clock"]))
        self.visible(self.clock, bool(mode))
        names = tuning(self.key, cfg)
        for k, field in self.fields.items():
            field.setRange(*interval(self.key, k))
            field.setValue(cfg[k])
            self.visible(field, bool(mode) and k in names)
        for k, pick in (("face", self.face_pick), ("prop", self.prop_pick)):
            pick.setCurrentIndex(max(0, pick.findData(cfg.get(k, ""))))
            self.visible(pick, mode == AUTO)
            for i in range(1, pick.count()):
                pick.model().item(i).setEnabled(pick.itemData(i) in self.model.skeleton_for(self.key).art)
        self.tabs.setTabEnabled(1, mode == AUTO and bool(self.source["bones"]))
        self.corrections.refresh()
        if mode == AUTO:
            missing = missing_roles(self.key, self.profile["roles"])
            prop = ACTIONS[self.key].prop
            if missing:
                message = "뼈 역할에서 연결할 곳 · " + ", ".join(ROLES[k] for k in missing)
            elif prop and prop not in self.model.skeleton_for(self.key).art:
                message = "표정·소품에서 " + PROPS[prop] + " 그림을 넣어 주세요."
            else:
                message = ("이 구도의 표정과 입 위치를 따로 맞출 수 있어요." if cfg.get("view") else
                           "구도를 바꾸려면 리깅 동작의 첫 자세에 파츠와 위치를 지정하세요.")
        elif mode:
            message = "리깅 탭에서 이 동작의 키프레임과 파츠 순서를 수정할 수 있어요."
        else:
            message = "자동 생성을 고르거나 직접 만든 동작을 연결하세요."
        self.tip.setText(message)
        if cfg.get("view"):
            self.summary.setText(f"{self.view.currentText()} 구도  ·  이 구도에서 쓸 표정과 입 위치를 편집해요.")
        self.loading = False

    def tab_changed(self, *_):
        if not self.loading:
            self.stop()
            if self.tabs.currentIndex() == 1:
                self.demo.setCurrentIndex(0)
                self.corrections.refresh()
            self.seek(self.slider.value())

    def demo_changed(self, *_):
        if not self.loading:
            self.stop()
            if self.demo.currentData():
                self.tabs.setCurrentIndex(0)
            self.rebuild(reset=True)

    def rebuild(self, reset=False):
        self.model = Program({**self.source, PROFILE: self.profile}, self.images, self.frames, self.floor, self.rects)
        mode = self.demo.currentData()
        self.tabs.setEnabled(not mode)
        self.mirror.setEnabled(mode != "pair")
        key = "hands" if mode == "pair" else self.key
        self.sim = Simulation(self.model, key, mode, self.frames)
        self.slider.blockSignals(True)
        self.slider.setRange(0, self.sim.duration - 1)
        if reset:
            self.slider.setValue(0)
        self.slider.blockSignals(False)
        keep_percent = not reset and self.tabs.currentIndex() == 1
        self.seek(self.slider.value(), self.corrections.at.value() if keep_percent else None)

    def seek(self, tick, percent=None):
        if self.sim is None:
            return
        try:
            if self.tabs.currentIndex() == 1 and percent is None:
                percent = round(100 * tick / max(1, self.slider.maximum()))
            label = self.sim.display(self.stage, tick, self.fallback, percent)
            self.status.setText(f"{label}    {tick + 1} / {self.sim.duration} 틱")
        except (ValueError, KeyError, ArithmeticError, TypeError) as error:
            self.stop()
            self.stage.display(None, message=str(error))
        if percent is not None:
            self.corrections.set_time(percent)

    def advance(self):
        self.slider.setValue((self.slider.value() + 1) % self.sim.duration)

    def toggle(self):
        if self.timer.isActive():
            self.stop()
        else:
            self.timer.start()
            self.play.setText("정지")

    def stop(self):
        self.timer.stop()
        self.play.setText("재생")

    def accept(self):
        rig = {**self.source, PROFILE: self.profile}
        try:
            used = validate_rig(rig, self.parts, self.frames)
        except ValueError as error:
            show_error(self, error)
            return
        self.source[PROFILE] = self.profile
        self.parent().parts.update({name: self.parts[name] for name in used})
        self.parent().images.update(used)
        super().accept()

    def done(self, result):
        self.stop()
        super().done(result)
