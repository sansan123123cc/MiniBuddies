"""Rig role calibration, expression swaps and held objects."""

from copy import deepcopy
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QListWidget,
    QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)

from minibuddies.authoring.rig import part_image, read_part
from minibuddies.behaviors.catalog import EXPRESSIONS, HANDS, LIMBS, PROPS, ROLES
from minibuddies.behaviors.face_region import subrect
from minibuddies.behaviors.profile import PROFILE, validate_profile
from minibuddies.behaviors.skeleton import ink, suggest_tips
from minibuddies.behaviors.views import picture
from minibuddies.ui.editor.rig_layers import button, finish
from minibuddies.ui.editor.widgets import options, show_error, spin
from minibuddies.ui.window_order import run_native_dialog


def scroll_form():
    page = QScrollArea()
    page.setWidgetResizable(True)
    area = QWidget()
    page.setWidget(area)
    return page, QFormLayout(area)


def note(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextFormat(Qt.PlainText)
    return label


class BoneView(QWidget):
    """Display the rest skeleton while assigning roles, with the selected bone highlighted."""
    def __init__(self, renderer):
        super().__init__()
        self.renderer = renderer
        self.current = None
        self.setMinimumSize(210, 240)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#30293e"))
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        size = min(self.width(), self.height())
        p.translate((self.width() - size) / 2., (self.height() - size) / 2.)
        p.scale(size / 256, size / 256)
        p.setOpacity(.72)
        transforms = self.renderer.paint(p, self.renderer.poses(None, 0))
        p.setOpacity(1)
        p.setPen(QPen(QColor("#6bffdd"), 1.2))
        positions = {k: tf.map(QPointF()) for k, tf in transforms.items()}
        for k, pos in positions.items():
            parent = self.renderer.bones[k].get("parent")
            if parent:
                p.drawLine(pos, positions[parent])
            p.drawEllipse(pos, 2., 2.)
        if self.current in positions:
            p.setPen(QPen(QColor("#281d3d"), 1.5))
            p.setBrush(QColor("#ffca66"))
            p.drawEllipse(positions[self.current], 5., 5.)
        p.end()


class RoleDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("기본 동작 · 뼈 역할과 관절")
        self.resize(720, 620)
        self.profile = deepcopy(parent.profile)
        self.rig, self.images = parent.source, parent.images
        self.view_name = parent.view.currentData()
        sk = parent.model.skeleton_for(parent.key)
        self.renderer = sk.renderer
        self.view = BoneView(self.renderer)
        layout = QVBoxLayout(self)
        layout.addWidget(note("원본 그림에서 화면을 보는 사람에게 더 가까운 쪽을 ‘가까운’으로 골라 주세요. "
                              "진행 방향을 바꿔도 앞뒤 순서는 유지돼요. 쓰지 않는 곳은 비워 두세요."))
        body = QHBoxLayout()
        layout.addLayout(body, 1)
        body.addWidget(self.view, 1)
        tabs = QTabWidget()
        body.addWidget(tabs, 1)
        roles_page, form = scroll_form()
        tabs.addTab(roles_page, "뼈 역할")
        self.picks = {}
        for k, title in ROLES.items():
            items = [("연결 안 함", "")] + [(b["name"], b["id"]) for b in self.rig["bones"]]
            box = options(items, self.profile["roles"].get(k, ""))
            box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(10)
            box.highlighted[int].connect(lambda i, box=box: self.highlight(box.itemData(i)))
            box.currentIndexChanged.connect(lambda i, box=box: self.highlight(box.itemData(i)))
            self.picks[k] = box
            form.addRow(title, box)
        tips_page, tips = scroll_form()
        tabs.addTab(tips_page, "손·발과 입 위치")
        tips.addRow(note("팔꿈치에서 손바닥, 무릎에서 발바닥까지의 로컬 좌표예요. 손목·발목 뼈가 있으면 "
                          "그 위치를 써요. 한 장인 다리의 발목 높이는 무릎 휘기가 있어야 적용돼요."))
        tips.addRow(button("연결한 뼈로 끝점 다시 계산", self.estimate))
        self.fields = {}
        for k in LIMBS:
            opts = self.profile.get("tips", {}).get(k, {})
            title = "가까운 " if not k.startswith("far_") else "먼 "
            tips.addRow(QLabel(title + ("손" if k.endswith("arm") else "발")))
            fields = self.fields[k] = {}
            for axis in ("x", "y"):
                fields[axis] = spin(-1024, 1024, opts.get(axis, 0), " px")
                tips.addRow("끝점 " + axis.upper(), fields[axis])
            if k.endswith("leg"):
                fields["sole"] = spin(0, 1024, opts.get("sole", 0), " px")
                tips.addRow("발목 높이", fields["sole"])
            fields["bend"] = options([("시계 방향", 1), ("반시계 방향", -1)],
                                     opts.get("bend", -1 if k.endswith("arm") else 1))
            tips.addRow("굽힘", fields["bend"])
        tips.addRow(note("머리의 기준점에서 잰 입 위치예요. 먹기·마시기·노래하기에서 손이 이곳을 따라가요."))
        self.mouth = {}
        for axis in ("x", "y"):
            value = getattr(sk.mouth, axis)()
            self.mouth[axis] = spin(-1024, 1024, round(value), " px")
            tips.addRow("입 " + axis.upper(), self.mouth[axis])
        finish(layout, self)

    def highlight(self, key):
        self.view.current = key
        self.view.update()

    def roles(self):
        return {k: box.currentData() for k, box in self.picks.items() if box.currentData()}

    def estimate(self):
        estimates = suggest_tips(self.rig, self.images, self.roles())
        for k, fields in self.fields.items():
            for f, widget in fields.items():
                if f == "bend":
                    widget.setCurrentIndex(max(0, widget.findData(estimates.get(k, {}).get(f, -1 if k.endswith("arm") else 1))))
                else:
                    widget.setValue(estimates.get(k, {}).get(f, 0))

    def accept(self):
        roles, tips = self.roles(), {}
        for k, fields in self.fields.items():
            joint, end = LIMBS[k]
            if k not in roles or joint not in roles:
                continue
            if end not in roles and not any(fields[a].value() for a in ("x", "y")):
                continue
            tips[k] = {f: widget.currentData() if f == "bend" else widget.value() for f, widget in fields.items()}
        self.profile.update(roles=roles, tips=tips)
        target = (self.profile.setdefault("views", {}).setdefault(self.view_name, {})
                  if self.view_name else self.profile)
        target["mouth"] = {a: s.value() for a, s in self.mouth.items()}
        try:
            base = self.parent().model.renderer
            validate_profile(self.profile, base.bones, base.clips, lambda _: None)
        except ValueError as error:
            show_error(self, error)
            return
        super().accept()


class PartView(QWidget):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self.setMinimumSize(224, 224)
        self.target = None

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor("#30293e"))
        d = self.dialog
        item = d.art.get(d.name)
        self.target = None
        if not item:
            p.setPen(QColor("#f3e5f3"))
            p.drawText(self.rect(), Qt.AlignCenter, "PNG를 연결하세요")
        else:
            rect = d.image_bounds
            scale = min((self.width() - 30) / rect.width(), (self.height() - 30) / rect.height())
            w, h = rect.width() * scale, rect.height() * scale
            target = QRectF((self.width()-w)/2, (self.height()-h)/2, w, h)
            p.drawImage(target, d.image, rect)
            if item.get("region") and d.name in EXPRESSIONS:
                self.target = target
                p.setPen(QPen(QColor("#65ffe1"), 2, Qt.DashLine))
                p.drawRect(subrect(target, item["region"]))
            elif d.name not in HANDS:
                self.target = target
                x, y = target.left() + w * item.get("x", 50)/100, target.top() + h * item.get("y", 50)/100
                p.setPen(QPen(QColor("#281d3d"), 2))
                p.setBrush(QColor("#6bffdd"))
                p.drawEllipse(QPointF(x, y), 5., 5.)
        p.end()

    def mousePressEvent(self, event):
        if self.target and self.target.contains(QPointF(event.pos())):
            if self.dialog.partial.isChecked():
                self.origin = event.localPos()
                return
            for axis, pos, start, size in (("x", event.x(), self.target.left(), self.target.width()),
                                           ("y", event.y(), self.target.top(), self.target.height())):
                self.dialog.fields[axis].setValue(round((pos-start)*100/size))

    def mouseMoveEvent(self, event):
        if getattr(self, "origin", None) is None or not self.target:
            return
        box = QRectF(self.origin, event.localPos()).normalized().intersected(self.target)
        xy = [round((pos-start)*100/size) for x, y in ((box.left(), box.top()), (box.right(), box.bottom()))
              for pos, start, size in ((x, self.target.left(), self.target.width()),
                                       (y, self.target.top(), self.target.height()))]
        if xy[0] < xy[2] and xy[1] < xy[3]:
            self.dialog.art[self.dialog.name]["region"] = xy
            self.update()

    def mouseReleaseEvent(self, event):
        self.origin = None


class ArtDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.resize(650, 554)
        self.setWindowTitle("기본 동작 · 표정과 소품")
        view = parent.view.currentData()
        profile = deepcopy(parent.profile)
        self.rig = {**parent.source, PROFILE: profile}
        source = profile.setdefault("views", {}).setdefault(view, {}) if view else profile
        self.art = source.setdefault("art", {})
        self.parts, self.images, self.rects = parent.parts.copy(), parent.images.copy(), parent.rects.copy()
        self.names = EXPRESSIONS if view else {**EXPRESSIONS, **PROPS, **HANDS}
        if view:
            self.setWindowTitle("표정 · " + parent.view.currentText())
        self.name = next(iter(self.names))
        self.items = QListWidget()
        self.items.addItems(list(self.names.values()))
        self.items.setMaximumWidth(200)
        self.items.currentRowChanged.connect(self.select)
        self.preview = PartView(self)
        self.hint = note("")
        self.hint.setMinimumWidth(245)
        layout = QVBoxLayout(self)
        body = QHBoxLayout()
        body.addWidget(self.items)
        right = QVBoxLayout()
        right.addWidget(self.preview, 1)
        right.addWidget(self.hint)
        buttons = QHBoxLayout()
        buttons.addWidget(button("PNG 연결…", self.choose))
        self.sheet_button = button("시트에서 선택…", self.sheet)
        buttons.addWidget(self.sheet_button)
        buttons.addWidget(button("연결 해제", self.detach))
        right.addLayout(buttons)
        self.inspector = QWidget()
        form = QFormLayout(self.inspector)
        form.setContentsMargins(0, 0, 0, 0)
        self.fields = {}
        for title, key, lo, hi, suffix in (("기준점 X", "x", -100, 200, "%"), ("기준점 Y", "y", -100, 200, "%"),
                                            ("크기", "size", 1, 240, ""), ("회전", "angle", -360, 360, "°")):
            self.fields[key] = spin(lo, hi, 0, suffix)
            form.addRow(title, self.fields[key])
            self.fields[key].valueChanged.connect(self.update_art)
        self.front = QCheckBox("손 앞에 그리기")
        self.front.toggled.connect(self.update_art)
        form.addRow(self.front)
        self.partial = QCheckBox("선택한 영역만 바꾸기 (그림 위에서 끌기)")
        self.partial.toggled.connect(self.update_art)
        form.addRow(self.partial)
        right.addWidget(self.inspector)
        body.addLayout(right, 1)
        layout.addLayout(body, 1)
        finish(layout, self)
        self.items.setCurrentRow(0)

    def select(self, index):
        if index < 0:
            return
        self.loading = True
        self.name = list(self.names)[index]
        for i, (key, label) in enumerate(self.names.items()):
            self.items.item(i).setText(("● " if key in self.art else "   ") + label)
        item = self.art.get(self.name, {})
        self.sheet_button.setEnabled(self.name not in HANDS)
        if item:
            self.image = picture(self.images, item)
            self.image_bounds = ink(self.image)
        is_prop = self.name in PROPS
        self.hint.setText("같은 기준점을 가진 손목 또는 팔 전체 그림을 넣어 주세요." if self.name in HANDS else
                          "그림에서 손으로 잡을 곳을 누르세요. 크기는 긴 변 기준이에요." if is_prop else
                          "그림에서 기준점을 누르거나 영역을 지정해 눈·입만 바꿀 수 있어요.")
        self.inspector.setVisible(self.name not in HANDS)
        self.inspector.setEnabled(bool(item))
        self.partial.setVisible(self.name in EXPRESSIONS)
        self.partial.setChecked("region" in item)
        self.front.setVisible(is_prop)
        self.front.setChecked(bool(item.get("front", False)))
        self.fields["size"].setSuffix(" px" if is_prop else "%")
        for key, widget in self.fields.items():
            default = 50 if key in ("x", "y") else (36 if is_prop else 100) if key == "size" else 0
            widget.setValue(item.get(key, default))
        self.loading = False
        self.preview.update()

    def update_art(self):
        if self.loading or self.name not in self.art:
            return
        item = self.art[self.name]
        item.update({k: w.value() for k, w in self.fields.items()})
        item["front"] = self.front.isChecked()
        if self.name in EXPRESSIONS and self.partial.isChecked():
            item.setdefault("region", [20, 34, 80, 80])
        else:
            item.pop("region", None)
        self.preview.update()

    def choose(self):
        self.choose_part(False)

    def sheet(self):
        self.choose_part(True)

    def choose_part(self, sheet):
        path, _ = run_native_dialog(QFileDialog.getOpenFileName, self, "표정·소품 PNG", "", "PNG (*.png)")
        if not path:
            return
        try:
            part, data = read_part(path, rig=self.rig, replacing=self.art.get(self.name))
            image = part_image(data)
            item = {**self.art.get(self.name, {}), "part": part}
            item.pop("tile", None)
            if sheet:
                from minibuddies.ui.editor.behavior_sheet import SheetDialog
                sheet_dialog = SheetDialog(self, image)
                if sheet_dialog.exec_() != QDialog.Accepted:
                    sheet_dialog.deleteLater()
                    return
                item["tile"] = sheet_dialog.selection()
                sheet_dialog.deleteLater()
            self.images[part] = image
            self.parts[part] = data
            self.rects[part] = ink(image)
            self.art[self.name] = item
            self.select(self.items.currentRow())
        except (OSError, ValueError) as error:
            show_error(self, error)

    def detach(self):
        self.art.pop(self.name, None)
        self.select(self.items.currentRow())
