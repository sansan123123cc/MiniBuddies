"""Parallel pose, speech, and effect tracks for one actor."""

from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import (
    QColorDialog, QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QLineEdit, QListWidget, QPushButton,
    QVBoxLayout, QWidget,
)

from minibuddies.catalog import TICK
from minibuddies.plugins.scenes import MAX_TIMELINE_TICKS, SPEECH_TICKS, read_effect
from minibuddies.ui.editor.steps import Timeline
from minibuddies.ui.editor.widgets import options, show_error, spin
from minibuddies.ui.window_order import run_native_dialog


PRESETS = (
    ("회전 구슬", "seal"), ("빛줄기", "spark"), ("갈라지는 빛", "moon"),
    ("요정 탄막", "fairy"), ("얼어붙는 탄", "freeze"), ("흩날리는 꽃잎", "petal"),
    ("마름모 탄", "books"), ("원형 탄막", "sun"), ("시간 정지 탄", "clock"),
    ("부채꼴 탄막", "scarlet"), ("빛의 궤적", "slash"),
)


class SpeechDialog(QDialog):
    def __init__(self, parent, cue):
        super().__init__(parent)
        self.setWindowTitle("말풍선 클립 편집")
        self.text = QLineEdit(cue.get("text", ""))
        self.text.setMaxLength(160)
        self.at = spin(0, MAX_TIMELINE_TICKS - 1, cue.get("at", 0), " 틱")
        self.ticks = spin(1, MAX_TIMELINE_TICKS - self.at.value(), cue.get("ticks", SPEECH_TICKS), " 틱")
        self.at.valueChanged.connect(lambda at: self.ticks.setMaximum(MAX_TIMELINE_TICKS - at))
        form = QFormLayout(self)
        form.addRow("대사", self.text)
        form.addRow("시작 시점", self.at)
        form.addRow("표시 시간", self.ticks)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        self.resize(400, self.sizeHint().height())

    def accept(self):
        if not self.text.text().strip():
            show_error(self, "대사를 입력하세요.")
            return
        self.result_cue = {"at": self.at.value(), "ticks": self.ticks.value(), "text": self.text.text()}
        super().accept()


class EffectCueDialog(QDialog):
    def __init__(self, parent, editor, cue, actor, targets):
        super().__init__(parent)
        self.setWindowTitle("효과 클립 편집")
        self.actor, self.targets = actor, targets
        self.designs = editor.project.rules.get("effects", {})
        custom = [(f"{item['name']} ({key})", key) for key, item in self.designs.items()]
        effect = cue.get("effect", {})
        self.at = spin(0, MAX_TIMELINE_TICKS - 1, cue.get("at", 0), " 틱")
        self.effect_ticks = spin(1, MAX_TIMELINE_TICKS - self.at.value(), effect.get("ticks", 78), " 틱")
        self.at.valueChanged.connect(lambda at: self.effect_ticks.setMaximum(MAX_TIMELINE_TICKS - at))
        self.preset = options([("효과 선택", None), *PRESETS, *custom], effect.get("preset"))
        self.colors = QLineEdit(", ".join(effect.get("colors", ["#ff7990", "#fff1cf"])))
        color_button = QPushButton("색상 추가…")
        color_button.setAutoDefault(False)
        color_button.clicked.connect(self.add_color)
        palette = QHBoxLayout()
        palette.addWidget(self.colors)
        palette.addWidget(color_button)
        form = QFormLayout(self)
        form.addRow("시작 시점", self.at)
        form.addRow("효과", self.preset)
        if targets is not None:
            self.target = options([(editor.character_label(key), key) for key in targets if key != actor], effect.get("target"))
            form.addRow("효과 대상", self.target)
        form.addRow("색상 (#RRGGBB)", palette)
        form.addRow("효과 길이", self.effect_ticks)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def add_color(self):
        color = run_native_dialog(QColorDialog.getColor, QColor("#ff7990"), self, "효과 색상")
        if color.isValid():
            colors = [part.strip() for part in self.colors.text().split(",") if part.strip()]
            self.colors.setText(", ".join([*colors[:5], color.name()]))

    def accept(self):
        effect = {"preset": self.preset.currentData(), "ticks": self.effect_ticks.value(),
                  "colors": [part.strip() for part in self.colors.text().split(",")]}
        if self.targets is not None:
            effect["target"] = self.target.currentData()
        try:
            read_effect(effect, self.actor, self.targets, self.designs)
        except ValueError as error:
            show_error(self, error)
            return
        self.result_cue = {"at": self.at.value(), "effect": effect}
        super().accept()


class TrackOverview(QWidget):
    selected = pyqtSignal(int, int)
    lanes = (("포즈·이동", "#b65885"), ("말풍선", "#685bab"), ("효과", "#237d79"))

    def __init__(self):
        super().__init__()
        self.clips = ([], [], [])
        self.selection = (-1, -1)
        self.setFixedHeight(94)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(self.palette().windowText().color())
        width = max(1, self.width() - 106)
        duration = max((end for lane in self.clips for _, end in lane), default=0)
        for marker in range(5):
            tick = round(duration * marker / 4)
            x = 86 + width * marker / 4
            seconds = tick * TICK / 1000
            label = f"{seconds:.0f}초" if seconds >= 60 else f"{seconds:g}초"
            if marker == 4:
                painter.drawText(QRectF(x - 100, 0, 100, 19), Qt.AlignRight | Qt.AlignVCenter, label)
            else:
                painter.drawText(QRectF(x - 50, 0, 100, 19), Qt.AlignCenter, label)
        for lane, (name, color) in enumerate(self.lanes):
            top = 23 + lane * 23
            painter.setPen(self.palette().windowText().color())
            painter.drawText(QRectF(0, top, 80, 19), Qt.AlignVCenter, name)
            painter.setPen(Qt.NoPen)
            painter.setBrush(self.palette().alternateBase())
            painter.drawRoundedRect(QRectF(86, top, width, 19), 3, 3)
            for row, (start, end) in enumerate(self.clips[lane]):
                x = 86 + width * start / duration
                length = max(2, width * (end - start) / duration)
                fill = QColor(color)
                fill.setAlpha(255 if self.selection == (lane, row) else 140)
                painter.setBrush(fill)
                painter.setPen(QColor("#ffffff") if self.selection == (lane, row) else Qt.NoPen)
                painter.drawRoundedRect(QRectF(x, top + 2, length, 15), 3, 3)
        painter.end()

    def mousePressEvent(self, event):
        lane = (event.y() - 23) // 23
        if not 0 <= lane < len(self.clips) or event.x() < 86:
            return
        duration = max((end for clips in self.clips for _, end in clips), default=0)
        tick = duration * (event.x() - 86) / max(1, self.width() - 106)
        for row, (start, end) in reversed(list(enumerate(self.clips[lane]))):
            if start <= tick < end:
                self.selected.emit(lane, row)
                break


class CueList(QGroupBox):
    changed = pyqtSignal()

    def __init__(self, editor, group, kind):
        super().__init__("말풍선" if kind == "speech" else "효과")
        self.editor, self.group, self.kind = editor, group, kind
        self.cues, self.actor, self.targets = [], "", []
        self.list = QListWidget()
        self.list.setMaximumHeight(132)
        self.list.itemDoubleClicked.connect(self.edit)
        controls = QHBoxLayout()
        for label, callback in (("추가…", self.add), ("편집…", self.edit), ("삭제", self.remove)):
            button = QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(callback)
            controls.addWidget(button)
        controls.addStretch()
        layout = QVBoxLayout(self)
        layout.addLayout(controls)
        layout.addWidget(self.list)

    def load(self, cues, actor, targets):
        self.cues, self.actor, self.targets = cues, actor, targets
        self.refresh(0)

    def intervals(self):
        return [(cue["at"], cue["at"] + (cue if self.kind == "speech" else cue["effect"]).get("ticks", 78))
                for cue in self.cues]

    def refresh(self, row):
        self.list.clear()
        labels = {key: label for label, key in PRESETS}
        labels.update({key: item["name"] for key, item in self.editor.project.rules.get("effects", {}).items()})
        for cue, (start, end) in zip(self.cues, self.intervals()):
            label = cue["text"] if self.kind == "speech" else labels.get(cue["effect"]["preset"], cue["effect"]["preset"])
            self.list.addItem(f"{start}–{end} 틱 · {label}")
        self.list.setCurrentRow(min(row, len(self.cues) - 1))

    def add(self):
        if self.kind == "effect" and len(self.cues) >= 24:
            show_error(self, "캐릭터별 효과는 24개까지 배치할 수 있어요.")
            return
        self.open_cue(len(self.cues), {})

    def edit(self):
        row = self.list.currentRow()
        if row >= 0:
            self.open_cue(row, self.cues[row])

    def open_cue(self, row, cue):
        if self.kind == "speech":
            dialog = SpeechDialog(self, cue)
        else:
            dialog = EffectCueDialog(self, self.editor, cue, self.actor, self.targets if self.group else None)
        if dialog.exec_() == QDialog.Accepted:
            result = dialog.result_cue
            self.cues[row:row + 1] = [result]
            self.cues.sort(key=lambda item: item["at"])
            self.refresh(next(i for i, item in enumerate(self.cues) if item is result))
            self.changed.emit()
        dialog.deleteLater()

    def remove(self):
        row = self.list.currentRow()
        if row >= 0:
            self.cues.pop(row)
            self.refresh(row)
            self.changed.emit()


class ParallelTracks(QWidget):
    changed = pyqtSignal()

    def __init__(self, editor, *, group):
        super().__init__()
        self.group = group
        self.pose = Timeline(editor, group=group)
        self.speech = CueList(editor, group, "speech")
        self.effect = CueList(editor, group, "effect")
        self.overview = TrackOverview()
        self.overview.selected.connect(self.select)
        pose_box = QGroupBox("포즈·이동")
        pose_layout = QVBoxLayout(pose_box)
        pose_layout.addWidget(self.pose)
        effects = QHBoxLayout()
        effects.addWidget(self.speech)
        effects.addWidget(self.effect)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.overview)
        layout.addWidget(pose_box, 1)
        layout.addLayout(effects, 1)
        self.tracks = (self.pose, self.speech, self.effect)
        for lane, track in enumerate(self.tracks):
            track.changed.connect(self.refresh)
            track.changed.connect(self.changed)
            track.list.currentRowChanged.connect(lambda row, lane=lane: self.highlight(lane, row))

    def load(self, data, key, actor, targets):
        self.pose.load(data.setdefault(key, []), actor, targets)
        self.speech.load(data.setdefault("speech_track", []), actor, targets)
        self.effect.load(data.setdefault("effect_track", []), actor, targets)
        self.setEnabled(not self.group or bool(actor))
        self.refresh()

    def refresh(self):
        poses = []
        at = 0
        for step in self.pose.steps:
            poses.append((at, at + step["ticks"]))
            at += step["ticks"]
        self.overview.clips = (poses, self.speech.intervals(), self.effect.intervals())
        self.overview.update()

    def select(self, lane, row):
        self.tracks[lane].list.setCurrentRow(row)
        self.tracks[lane].list.setFocus()
        self.highlight(lane, row)

    def highlight(self, lane, row):
        self.overview.selection = (lane, row)
        self.overview.update()
