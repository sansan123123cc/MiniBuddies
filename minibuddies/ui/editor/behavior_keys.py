"""Per-bone adjustments over generated motion, stored on a percentage timeline."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFormLayout, QHBoxLayout, QListWidget, QVBoxLayout, QWidget

from minibuddies.behaviors.recipes import offset_at
from minibuddies.ui.editor.behavior_parts import note
from minibuddies.ui.editor.rig_layers import button
from minibuddies.ui.editor.widgets import options, spin


class CorrectionPanel(QWidget):
    def __init__(self, dialog):
        super().__init__()
        self.dialog = dialog
        self.loading = False
        layout = QVBoxLayout(self)
        layout.addWidget(note("자동 동작 위에 뼈의 위치·각도 보정값을 더해요. 재생 시간이나 보폭이 바뀌어도 시점은 유지돼요."))
        form = QFormLayout()
        self.bone = options([(b["name"], b["id"]) for b in dialog.source["bones"]])
        self.bone.setMinimumContentsLength(8)
        self.bone.setSizeAdjustPolicy(self.bone.AdjustToMinimumContentsLengthWithIcon)
        form.addRow("뼈", self.bone)
        self.at = spin(0, 100, 0, "%")
        form.addRow("시점", self.at)
        self.fields = {}
        for key, title, suffix in (("x", "X 위치", " px"), ("y", "Y 위치", " px"),
                                   ("angle", "회전", "°"), ("scale", "크기", "%")):
            box = spin(10, 300, 100, suffix) if key == "scale" else spin(-360, 360, 0, suffix)
            self.fields[key] = box
            form.addRow(title, box)
            box.valueChanged.connect(self.save_key)
        layout.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(button("키 추가", self.save_key))
        row.addWidget(button("원래 자세", self.neutral))
        row.addWidget(button("삭제", self.remove_key))
        layout.addLayout(row)
        self.list = QListWidget()
        self.list.setMinimumHeight(70)
        layout.addWidget(self.list, 1)
        self.list.itemClicked.connect(lambda item: self.at.setValue(item.data(Qt.UserRole)))
        self.bone.currentIndexChanged.connect(self.refresh)
        self.at.valueChanged.connect(self.seek)

    def config(self):
        return self.dialog.profile["actions"].get(self.dialog.key)

    def refresh(self, *_):
        self.list.clear()
        cfg = self.config()
        if cfg is None or not self.bone.currentData():
            return
        keys = cfg.get("offsets", {}).get(self.bone.currentData(), [])
        for i, frame in enumerate(keys):
            self.list.addItem(f"{frame['at']:3}%   ({frame.get('x', 0)}, {frame.get('y', 0)})  "
                              f"{frame.get('angle', 0)}°  {frame.get('scale', 100)}%")
            self.list.item(i).setData(Qt.UserRole, frame["at"])
        self.read()

    def read(self):
        self.loading = True
        cfg = self.config() or {}
        v = offset_at(cfg.get("offsets", {}).get(self.bone.currentData(), []), self.at.value())
        for k, field in self.fields.items():
            field.setValue(round(v.get(k, 100 if k == "scale" else 0)))
        self.loading = False

    def set_time(self, percent):
        self.at.blockSignals(True)
        self.at.setValue(percent)
        self.at.blockSignals(False)
        self.read()

    def seek(self, percent):
        self.dialog.stop()
        slider = self.dialog.slider
        slider.blockSignals(True)
        slider.setValue(round(percent / 100 * slider.maximum()))
        slider.blockSignals(False)
        self.dialog.seek(slider.value(), percent)

    def neutral(self):
        self.loading = True
        for k, field in self.fields.items():
            field.setValue(100 if k == "scale" else 0)
        self.loading = False
        self.save_key()

    def update_keys(self, add):
        cfg, bone = self.config(), self.bone.currentData()
        if cfg is None or "clip" in cfg or not bone:
            return
        self.dialog.stop()
        offsets = cfg.setdefault("offsets", {})
        keys = [row for row in offsets.get(bone, []) if row["at"] != self.at.value()]
        if add:
            keys.append(dict(at=self.at.value(), **{k: w.value() for k, w in self.fields.items()}))
        if keys:
            offsets[bone] = sorted(keys, key=lambda row: row["at"])
        else:
            offsets.pop(bone, None)
        if not offsets:
            cfg.pop("offsets", None)
        self.dialog.rebuild()
        self.refresh()

    def save_key(self, *_):
        if not self.loading:
            self.update_keys(True)

    def remove_key(self):
        self.update_keys(False)
