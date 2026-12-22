"""Shape keys and animation tracks are different axes, sharing one parameter."""
from math import cos, hypot, pi

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QCheckBox, QDoubleSpinBox, QFormLayout, QLabel, QListWidget, QListWidgetItem,
    QMessageBox, QVBoxLayout, QWidget,
)

from minibuddies.authoring.rig_controls import CHANNELS, interpolate_field, sample_keys
from minibuddies.authoring.rig_mesh import MAX_DIVISIONS, mixed_points
from minibuddies.ui.editor.rig_control_forms import button, hint, row
from minibuddies.ui.editor.widgets import spin


def upsert(track, key):
    track[:] = [k for k in track if k["at"] != key["at"]]
    track.append(key)
    track.sort(key=lambda k: k["at"])


def markers(box, keys, at, label):
    box.clear()
    for key in keys:
        item = QListWidgetItem(label(key))
        item.setData(Qt.UserRole, key["at"])
        box.addItem(item)
        if key["at"] == at:
            box.setCurrentItem(item)


class Bindings(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.syncing = False
        self.base = {}
        layout = QVBoxLayout(self)
        layout.addWidget(hint("파라미터 값을 바꾸고 파츠의 위치와 모양을 정하세요. 숫자를 바꾸거나 메시 점을 끌면 현재 값에 키가 생겨요."))
        self.fields = {}
        form = QFormLayout()
        for name, (label, low, high, default) in CHANNELS.items():
            box = QDoubleSpinBox()
            box.setDecimals(2)
            box.setRange(low, high)
            box.setValue(default)
            box.setKeyboardTracking(False)
            box.setSuffix(" px" if name in ("x", "y") else "°" if name == "angle" else " %")
            box.valueChanged.connect(self.record)
            form.addRow(label, box)
            self.fields[name] = box
        layout.addLayout(form)
        self.keys = QListWidget()
        self.keys.setMinimumHeight(86)
        self.keys.setMaximumHeight(137)
        self.keys.itemClicked.connect(lambda item: page.set_value(item.data(Qt.UserRole)))
        layout.addWidget(self.keys)
        self.remove = button("이 키 빼기", self.remove_at)
        self.unlink = button("연결 해제", self.unbind)
        layout.addLayout(row(button("키 기록", self.record), self.remove, self.unlink))
        self.summary = hint("")
        layout.addWidget(self.summary)
        self.grid_box = QWidget()
        self.grid_box.setMinimumWidth(250)
        grid = QVBoxLayout(self.grid_box)
        grid.setContentsMargins(0, 5, 0, 0)
        self.cols = spin(1, MAX_DIVISIONS, 5)
        self.rows = spin(1, MAX_DIVISIONS, 5)
        grid.addLayout(row(QLabel("가로 분할"), self.cols, QLabel("세로"), self.rows))
        self.edit = button("메시 만들기", self.set_mesh)
        self.clear = button("변형 초기화", self.reset_shape)
        self.delete = button("메시 삭제", lambda: self.set_mesh(remove=True))
        grid.addLayout(row(self.edit, self.clear, self.delete))
        grid.addWidget(hint("격자는 그림의 기본 모양에 붙어요. 휘기 관절을 같이 쓰면 메시를 먼저 적용해요."))
        self.radius = spin(0, 5, 0, " 칸")
        self.radius.setToolTip("값을 키우면 점을 끌 때 주변도 조금씩 따라옵니다.")
        self.visible_grid = QCheckBox("격자 표시")
        self.visible_grid.setChecked(True)
        self.visible_grid.toggled.connect(page.update_preview)
        grid.addLayout(row(QLabel("주변 영향"), self.radius, self.visible_grid))
        self.node = QLabel()
        grid.addWidget(self.node)
        self.restore_point = button("이 점만 초기화", self.reset_point)
        grid.addWidget(self.restore_point)
        grid.addWidget(hint("현재 값의 변형 키"))
        self.shapes = QListWidget()
        self.shapes.itemClicked.connect(lambda item: page.set_value(item.data(Qt.UserRole)))
        grid.addWidget(self.shapes)
        grid.addLayout(row(button("키 기록", self.record), button("이 키 빼기", self.remove_at)))
        layout.addStretch()
        page.stage.drag_start.connect(self.begin_drag)
        page.stage.drag.connect(self.drag)

    def binding(self, create=False):
        p = self.page
        name, bone, view = p.parameter_id(), p.bone(), p.scope.currentData()
        for item in p.data.get("bindings", ()):
            if (item["parameter"], item["bone"], item.get("view")) == (name, bone, view):
                return item
        if create and name and bone:
            entry = {"parameter": name, "bone": bone, "keys": []}
            if view is not None:
                entry["view"] = view
            p.data.setdefault("bindings", []).append(entry)
            return entry

    def shape(self):
        keys = (self.binding() or {}).get("keys", ())
        if not keys:
            return {}
        a, b, t = sample_keys(keys, self.page.value.value())
        return {i: (round(x), round(y)) for i, x, y in mixed_points(a.get("points", ()), b.get("points", ()), t)}

    def refresh(self):
        p = self.page
        self.syncing = True
        self.setEnabled(bool(p.parameter_id() and p.bone()))
        keys = (self.binding() or {}).get("keys", ())
        at = p.value.value()
        for f, box in self.fields.items():
            default = CHANNELS[f][3]
            value = interpolate_field(*sample_keys(keys, at), f, default) if keys else default
            box.setValue(value)
        self.syncing = False
        image = p.selected_has_part()
        self.grid_box.setEnabled(bool(image and p.parameter_id()))
        mesh = p.mesh()
        self.cols.setValue(mesh.get("cols", 5))
        self.rows.setValue(mesh.get("rows", 5))
        self.edit.setText("분할 변경" if mesh else "메시 만들기")
        self.delete.setEnabled(bool(mesh))
        self.clear.setEnabled(bool(mesh and self.shape()))
        self.labels()

    def labels(self):
        keys = (self.binding() or {}).get("keys", ())
        at = self.page.value.value()
        def label(k):
            count = len(k.get("points", ()))
            parts = [f"{k['at']}"]
            parts.extend(f"{info[0]} {k[f]:g}" for f, info in CHANNELS.items() if f in k)
            if count:
                parts.append(f"메시 {count}점")
            return "  ·  ".join(parts) if len(parts) > 1 else parts[0] + "  ·  기본 모양"
        markers(self.keys, keys, at, label)
        markers(self.shapes, keys, at, label)
        self.node_label()
        self.remove.setEnabled(any(k["at"] == at for k in keys))
        self.unlink.setEnabled(bool(keys))
        self.summary.setText("기본값과 다른 값에 키를 만들면 두 모양 사이가 이어져요." if len(keys) < 2 else
                             f"키 {len(keys)}개  ·  이 파츠에 연결됨")

    def record(self, *_, points=None):
        p = self.page
        if self.syncing or p.loading or not self.isEnabled():
            return
        p.stop()
        at = p.value.value()
        param = p.parameter()
        entry = self.binding(True)
        if not entry:
            return
        if not entry["keys"] and at != param["default"]:
            entry["keys"].append({"at": param["default"]})
        key = dict(at=at)
        for field, box in self.fields.items():
            v = box.value()
            if v != CHANNELS[field][3]:
                key[field] = int(v) if v.is_integer() else v
        # Mesh-only drags on an existing key leave the driver transforms alone.
        if points is None or not any(k["at"] == at for k in entry["keys"]):
            p.model.clear_cache()
        points = self.shape() if points is None else points
        if points:
            key["points"] = [[i, *v] for i, v in sorted(points.items())]
        upsert(entry["keys"], key)
        self.clear.setEnabled(bool(points))
        self.labels()
        p.override_current()
        p.update_preview()

    def remove_at(self):
        entry = self.binding()
        if entry:
            self.page.model.clear_cache()
            entry["keys"] = [k for k in entry["keys"] if k["at"] != self.page.value.value()]
            if not entry["keys"]:
                self.unbind()
            else:
                self.refresh()
                self.page.update_preview()

    def unbind(self):
        entry = self.binding()
        if entry:
            self.page.model.clear_cache()
            self.page.data["bindings"].remove(entry)
            self.refresh()
            self.page.update_preview()

    def set_mesh(self, checked=False, *, remove=False):
        p = self.page
        name = p.bone()
        if not p.selected_has_part():
            return
        current = p.mesh()
        if not remove and current and (current["cols"], current["rows"]) == (self.cols.value(), self.rows.value()):
            return
        keys = [k for b in p.data.get("bindings", ()) if b["bone"] == name for k in b["keys"] if "points" in k]
        if keys and QMessageBox.question(self, "파츠 메시 변경", "이 파츠에 기록된 메시 점이 지워져요. 계속할까요?",
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        for key in keys:
            key.pop("points")
        meshes = p.data.setdefault("meshes", {})
        if remove:
            meshes.pop(name, None)
        else:
            meshes[name] = dict(cols=self.cols.value(), rows=self.rows.value())
            p.focus.setChecked(True)
        p.stop()
        self.refresh()
        p.update_preview()

    def reset_shape(self):
        self.record(points={})

    def node_label(self):
        pt = self.page.stage.point
        selected = pt is not None and self.page.mesh()
        if selected:
            dx, dy = self.shape().get(pt, (0, 0))
            self.node.setText(f"점 {pt+1}   ·   좌우 {dx/10:g}%   상하 {dy/10:g}%")
        else:
            self.node.setText("미리보기의 격자점을 끌어 모양을 바꾸세요.")
        self.restore_point.setEnabled(bool(selected))

    def reset_point(self):
        points = self.shape()
        points.pop(self.page.stage.point, None)
        self.record(points=points)

    def begin_drag(self, index):
        self.page.stop()
        self.base = self.shape()
        self.node_label()

    def drag(self, index, dx, dy):
        if not self.page.mesh() or not self.page.parameter_id():
            return
        points = self.base.copy()
        cols = self.page.mesh()["cols"] + 1
        radius = self.radius.value() + 1
        for i in range(cols * (self.page.mesh()["rows"] + 1)):
            dist = hypot(i % cols - index % cols, i // cols - index // cols)
            if dist >= radius:
                continue
            weight = .5 + .5 * cos(pi*dist/radius)
            x, y = points.get(i, (0, 0))
            offset = (max(-1000, min(1000, x+round(dx*weight))),
                      max(-1000, min(1000, y+round(dy*weight))))
            if offset != (0, 0):
                points[i] = offset
            else:
                points.pop(i, None)
        self.record(points=points)


class Tracks(QWidget):
    def __init__(self, page):
        super().__init__()
        self.page = page
        layout = QVBoxLayout(self)
        layout.addWidget(hint("왼쪽에서 동작과 시점을 고른 뒤 파라미터 값을 기록하세요. 해당 동작에서는 자동 입력보다 이 트랙이 우선해요."))
        self.keys = QListWidget()
        self.keys.itemClicked.connect(self.go)
        self.add = button("현재 시점에 기록", self.record)
        self.remove = button("이 시점 빼기", self.remove_at)
        self.unlink = button("트랙 삭제", self.unbind)
        layout.addWidget(self.keys)
        layout.addLayout(row(self.add, self.remove, self.unlink))
        self.sources = QListWidget()
        self.sources.itemClicked.connect(self.pick)
        layout.addWidget(QLabel("이 파라미터를 쓰는 동작"))
        layout.addWidget(self.sources)

    def go(self, item):
        self.page.stop()
        at, value = item.data(Qt.UserRole), item.data(Qt.UserRole+1)
        self.page.set_percent(at)
        self.page.set_value(value)

    def pick(self, item):
        self.page.target.setCurrentIndex(self.page.target.findData(item.data(Qt.UserRole)))

    def curve(self):
        page = self.page
        return next((c for c in page.data.get("curves", ()) if c["target"] == page.target.currentData()
                     and c["parameter"] == page.parameter_id()), None)

    def refresh(self):
        p = self.page
        self.setEnabled(bool(p.parameter_id()))
        entry = self.curve()
        keys = (entry or {}).get("keys", [])
        self.add.setEnabled(bool(p.target.currentData()))
        markers(self.keys, keys, p.percent.value(), lambda k: f"{k['at']}%    ·    값 {k['value']}")
        for i, key in enumerate(keys):
            self.keys.item(i).setData(Qt.UserRole+1, key["value"])
        self.remove.setEnabled(any(k["at"] == p.percent.value() for k in keys))
        self.unlink.setEnabled(bool(entry))
        self.sources.clear()
        for c in p.data.get("curves", ()):
            if c["parameter"] == p.parameter_id():
                self.sources.addItem(p.target.itemText(p.target.findData(c["target"])))
                self.sources.item(self.sources.count()-1).setData(Qt.UserRole, c["target"])

    def record(self):
        p = self.page
        p.stop()
        if not p.target.currentData() or not p.parameter_id():
            return
        curve = self.curve()
        if not curve:
            curve = {"target": p.target.currentData(), "parameter": p.parameter_id(), "keys": []}
            p.data.setdefault("curves", []).append(curve)
        upsert(curve["keys"], dict(at=p.percent.value(), value=p.value.value()))
        self.refresh()
        p.automatic()

    def remove_at(self):
        entry = self.curve()
        if entry:
            entry["keys"] = [k for k in entry["keys"] if k["at"] != self.page.percent.value()]
            if not entry["keys"]:
                self.unbind()
            else:
                self.refresh()
                self.page.automatic()

    def unbind(self):
        entry = self.curve()
        if entry:
            self.page.data["curves"].remove(entry)
            self.refresh()
            self.page.automatic()
