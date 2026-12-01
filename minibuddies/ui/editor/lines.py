"""대사 탭: 캐릭터(또는 스킨)가 상황마다 할 말을 여러 줄씩 넣어 두면 그중 하나가 무작위로 나온다."""

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from minibuddies.authoring.lines import LINE_FIELDS, LINE_LIMIT, LIST_LIMIT, default_lines

# 스킨(모습)마다 따로 바꿀 수 있는 칸 — 나머지는 캐릭터 단위
SKIN_FIELDS = {"entrance", "idle", "pat", "poke", "annoy", "up", "welcome", "outfit", "ask", "think",
               "weather_rain", "weather_snow", "weather_hot", "weather_cold",
               "pepero_give", "pepero_thanks", "pepero_game", "pepero_user"}


class LinesPanel(QWidget):
    def __init__(self, on_change=None, skin=False):
        super().__init__()
        self.on_change = on_change or (lambda: None)
        self.skin = skin
        self.data = {}
        self.current = None
        self.loading = False
        self.speech = QComboBox()
        self.speech.addItem("존댓말", "polite")
        self.speech.addItem("반말", "casual")
        self.call = QLineEdit()
        self.call.setMaxLength(20)
        self.call.setPlaceholderText("예: 함장, 지휘관 (비우면 환경설정의 이름이나 '주인')")
        self.birthday = QLineEdit()
        self.birthday.setMaxLength(5)
        self.birthday.setPlaceholderText("예: 03-14")
        self.bio = QPlainTextEdit()
        self.bio.setPlaceholderText("AI에게 물어볼 때 쓰는 캐릭터 소개와 말투 (예: 밝고 수다스러운 엘프. 반말, 문장 끝에 ♪를 붙임)")
        self.bio.setMaximumHeight(70)
        form = QFormLayout()
        if not skin:
            form.addRow("말투", self.speech)
            form.addRow("나를 부르는 호칭", self.call)
            form.addRow("생일", self.birthday)
        form.addRow("캐릭터 소개 (AI용)", self.bio)

        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setMinimumWidth(220)
        self.items = {}
        groups = {}
        for key, (group, name, _) in LINE_FIELDS.items():
            if skin and key not in SKIN_FIELDS:
                continue
            if group not in groups:
                groups[group] = QTreeWidgetItem([group])
                groups[group].setFlags(Qt.ItemIsEnabled)
                self.tree.addTopLevelItem(groups[group])
            item = QTreeWidgetItem([name])
            item.setData(0, Qt.UserRole, key)
            groups[group].addChild(item)
            self.items[key] = item
        self.tree.expandAll()
        self.tree.currentItemChanged.connect(self.select)

        self.title = QLabel()
        self.title.setStyleSheet("font-weight:bold;font-size:11pt;")
        self.about = QLabel()
        self.about.setWordWrap(True)
        self.about.setStyleSheet("color:#7a5a6a;")
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("한 줄에 대사 하나씩 적어 주세요. 여러 줄을 넣으면 그중 하나가 무작위로 나와요.\n비워 두면 앱의 기본 대사를 써요.")
        self.editor.textChanged.connect(self.edited)
        self.count = QLabel()
        self.frames_label = QLabel("말할 때 쓸 프레임 번호")
        self.frames = QLineEdit()
        self.frames.setPlaceholderText("예: 52, 53 (비우면 기본 자세 0번)")
        self.frames.textChanged.connect(self.frames_edited)
        self.defaults = QPushButton("기본 대사 불러오기")
        self.defaults.setToolTip("앱이 원래 쓰는 대사를 불러와서 고쳐 쓸 수 있어요")
        self.defaults.clicked.connect(self.load_defaults)
        self.clear = QPushButton("비우기")
        self.clear.clicked.connect(lambda: self.editor.setPlainText(""))
        tools = QHBoxLayout()
        tools.addWidget(self.defaults)
        tools.addWidget(self.clear)
        tools.addStretch()
        tools.addWidget(self.count)
        frame_row = QHBoxLayout()
        frame_row.addWidget(self.frames_label)
        frame_row.addWidget(self.frames, 1)
        right = QWidget()
        side = QVBoxLayout(right)
        side.setContentsMargins(0, 0, 0, 0)
        side.addWidget(self.title)
        side.addWidget(self.about)
        side.addWidget(self.editor, 1)
        side.addLayout(frame_row)
        side.addLayout(tools)
        split = QSplitter()
        split.addWidget(self.tree)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        layout = QVBoxLayout(self)
        note = QLabel("상황마다 할 말을 여러 줄 넣어 두면 그중 하나가 무작위로 나와요. 대사는 .mbpack 에 같이 저장돼요."
                      + (" 이 스킨을 입었을 때만 바뀌는 대사예요." if skin else ""))
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addLayout(form)
        layout.addWidget(split, 1)
        for widget in (self.call, self.birthday):
            widget.textChanged.connect(self.changed)
        self.bio.textChanged.connect(self.changed)
        self.speech.currentIndexChanged.connect(self.changed)
        for button in (self.defaults, self.clear):
            button.setAutoDefault(False)
        self.set_lines({})

    # ── 불러오기 / 꺼내기 ──
    def set_lines(self, lines):
        self.loading = True
        self.data = {key: list(value) for key, value in (lines or {}).items() if key in LINE_FIELDS}
        self.speech.setCurrentIndex(1 if (lines or {}).get("speech") == "casual" else 0)
        self.call.setText((lines or {}).get("call", ""))
        self.birthday.setText((lines or {}).get("birthday", ""))
        self.bio.setPlainText((lines or {}).get("bio", ""))
        self.idle_frames = list((lines or {}).get("idle_frames", []))
        self.frames.setText(", ".join(map(str, self.idle_frames)))
        for key in self.items:
            self.refresh_item(key)
        self.loading = False
        first = self.items.get("entrance") or next(iter(self.items.values()))
        self.tree.setCurrentItem(first)
        self.select(first)

    def lines(self):
        """에디터에 적힌 그대로 (검사는 내보내기·설치할 때)"""
        result = {"version": 1, **{key: list(value) for key, value in self.data.items() if value}}
        if not self.skin:
            if self.speech.currentData() == "casual":
                result["speech"] = "casual"
            for key, widget in (("call", self.call), ("birthday", self.birthday)):
                if widget.text().strip():
                    result[key] = widget.text().strip()
        if self.bio.toPlainText().strip():
            result["bio"] = self.bio.toPlainText().strip()
        if self.idle_frames and self.data.get("idle"):
            result["idle_frames"] = self.idle_frames
        return result if len(result) > 1 else {}

    # ── 편집 ──
    def refresh_item(self, key):
        item = self.items[key]
        name = LINE_FIELDS[key][1]
        count = len(self.data.get(key, []))
        item.setText(0, f"{name}  ({count})" if count else name)
        font = item.font(0)
        font.setBold(bool(count))
        item.setFont(0, font)

    def select(self, item, _previous=None):
        key = item.data(0, Qt.UserRole) if item else None
        if key is None:
            return
        self.current = key
        _, name, about = LINE_FIELDS[key]
        self.title.setText(name)
        self.about.setText(about)
        self.loading = True
        self.editor.setPlainText("\n".join(self.data.get(key, [])))
        self.loading = False
        self.frames_label.setVisible(key == "idle")
        self.frames.setVisible(key == "idle")
        self.update_count()

    def edited(self):
        if self.loading or self.current is None:
            return
        rows = [row.strip() for row in self.editor.toPlainText().split("\n") if row.strip()]
        self.data[self.current] = rows
        self.refresh_item(self.current)
        self.update_count()
        self.changed()

    def update_count(self):
        rows = self.data.get(self.current, [])
        long = sum(1 for row in rows if len(row) > LINE_LIMIT)
        text = f"{len(rows)}/{LIST_LIMIT}줄"
        if long:
            text += f" · {LINE_LIMIT}자 넘는 줄 {long}개"
        self.count.setText(text)
        self.count.setStyleSheet("color:#c0392b;" if long or len(rows) > LIST_LIMIT else "color:#7a5a6a;")

    def frames_edited(self, text):
        numbers = []
        for part in text.replace("，", ",").split(","):
            part = part.strip()
            if part.isdigit():
                numbers.append(int(part))
        self.idle_frames = numbers[:8]
        self.changed()

    def load_defaults(self):
        rows = default_lines(self.current, self.speech.currentData() == "casual")
        current = [row for row in self.editor.toPlainText().split("\n") if row.strip()]
        merged = current + [row for row in rows if row not in current]
        self.editor.setPlainText("\n".join(merged))

    def changed(self):
        if not self.loading:
            self.on_change()


class SkinLinesDialog(QDialog):
    def __init__(self, parent, title, lines):
        super().__init__(parent)
        self.setWindowTitle(f"스킨 대사 — {title}")
        self.resize(760, 560)
        self.panel = LinesPanel(skin=True)
        self.panel.set_lines(lines)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("확인")
        buttons.button(QDialogButtonBox.Cancel).setText("취소")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.panel, 1)
        layout.addWidget(buttons)
