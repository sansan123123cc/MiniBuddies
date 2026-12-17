"""Assign PNG sprites to built-in character frame slots."""

from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFileDialog, QFormLayout, QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget

from minibuddies.authoring.project import FRAME_LIMIT, read_image
from minibuddies.ui.editor.widgets import SpritePreview, image_file, show_error, spin
from minibuddies.ui.window_order import run_native_dialog

FRAME_NAMES = {0: "기본 자세", 1: "걷기", 2: "걷기", 3: "걷기", 4: "구르기", 5: "떨어지기", 6: "착지", 7: "잠자기",
               8: "달리기", 9: "달리기", 10: "점프", 11: "환호", 12: "손 흔들기", 13: "매달리기", 14: "올라가기",
               15: "먹기", 16: "울기", 17: "살짝 보기", 18: "걸터앉기", 19: "하품",
               20: "우산", 21: "우산", 22: "줄 타기", 23: "벽 오르기", 24: "벽 오르기", 25: "벽 미끄러지기",
               26: "넘어지기", 27: "춤추기", 28: "춤추기", 29: "삐치기", 30: "놀라기", 31: "기뻐하기",
               32: "기어가기", 33: "기어가기", 34: "뒹굴기", 35: "뒹굴기", 36: "풍선 타기", 37: "밀기",
               38: "책 읽기", 39: "노래하기", 40: "뽀뽀", 41: "낮잠", 42: "땅굴 파기", 43: "음료 마시기",
               44: "맞기", 45: "튕겨 나가기", 46: "부딪히기", 47: "어지러워하기", 48: "기절", 49: "화내기",
               50: "문지르기", 51: "받기", 60: "기차놀이", 61: "기차놀이", 62: "받치기", 63: "어깨 위 만세",
               64: "손잡기", 65: "단체사진", 66: "수다", 67: "웃음", 68: "사격 준비", 69: "조준", 70: "사격",
               71: "사격", 72: "장전", 73: "엄폐", 74: "버스트", 75: "사격 마무리",
               **{n: "부드러운 걷기" for n in range(300, 308)}, **{n: "부드러운 달리기" for n in range(308, 312)}}
RECOMMENDED_FRAMES = frozenset((1, 2, 3, 5, 6, 7, 10))


def read_numbered_images(files):
    if len(files) > FRAME_LIMIT:
        raise ValueError(f"프레임은 최대 {FRAME_LIMIT}장까지 넣을 수 있어요.")
    result = {}
    for file in files:
        path = Path(file)
        if not path.stem.isascii() or not path.stem.isdecimal() or len(path.stem) > 4:
            raise ValueError(f"일괄 추가 파일은 0.png처럼 번호로 이름을 붙이세요. {path.name}")
        number = int(path.stem)
        if number in result:
            raise ValueError(f"{number}번 프레임이 중복됐어요.")
        result[number] = read_image(path)
    return result


class CharacterFrames(QWidget):
    def __init__(self, editor, get_frames=None):
        super().__init__()
        self.editor = editor
        self.uses_rig = get_frames is None
        self.get_frames = get_frames or (lambda: editor.project.frames)
        self.list = QListWidget()
        self.preview = SpritePreview(184)
        self.number = spin(0, 9999, 0)
        self.summary = QLabel()
        self.summary.setTextFormat(Qt.PlainText)
        tools = QHBoxLayout()
        for label, handler in (("PNG 넣기…", self.add_image), ("PNG 일괄 추가…", self.add_many), ("선택 삭제", self.remove)):
            button = QPushButton(label)
            button.clicked.connect(handler)
            tools.addWidget(button)
        tools.addStretch(1)
        side = QVBoxLayout()
        side.addWidget(self.preview)
        side.addStretch()
        form = QFormLayout()
        form.addRow("프레임 번호", self.number)
        body = QHBoxLayout()
        body.addWidget(self.list, 1)
        body.addLayout(side)
        layout = QVBoxLayout(self)
        base = ("기본 자세 0번 또는 리깅 기본 자세" if self.uses_rig else "기본 자세 0번")
        guide = QLabel(f"필수 · {base} (투명 배경 256×256 PNG)\n"
                       "권장 · 걷기 1–3번, 낙하 5번, 착지 6번, 잠자기 7번, 점프 10번\n"
                       "기본 동작에서 빠진 프레임은 등록된 포즈로 대체돼요.")
        guide.setWordWrap(True)
        layout.addWidget(guide)
        layout.addLayout(form)
        layout.addLayout(tools)
        layout.addLayout(body, 1)
        layout.addWidget(self.summary)
        self.list.currentRowChanged.connect(self.select)

    def refresh(self, selected=None):
        self.numbers = sorted(self.get_frames())
        self.list.clear()
        for number in self.numbers:
            self.list.addItem(f"{number} · {FRAME_NAMES[number]}" if number in FRAME_NAMES else str(number))
        self.list.setCurrentRow(self.numbers.index(selected) if selected in self.numbers else 0)
        if not self.numbers:
            self.preview.display(self.editor.rig.rest_sprite() if self.uses_rig and self.editor.project.rig else None)
        self.update_summary()

    def update_summary(self):
        frames = self.get_frames()
        if 0 in frames:
            required = "0번 등록 완료"
        elif self.uses_rig and any(bone.get("part") for bone in self.editor.project.rig.get("bones", ())):
            required = "0번은 리깅 기본 자세 사용"
        else:
            required = "필수 0번 필요"
        recommended = len(RECOMMENDED_FRAMES.intersection(frames))
        self.summary.setText(f"등록 {len(frames)}장 · {required} · 권장 {recommended}/{len(RECOMMENDED_FRAMES)}장")

    def select(self, row):
        if row >= 0:
            number = self.numbers[row]
            self.number.setValue(number)
            self.preview.display(self.get_frames()[number])

    def add_image(self):
        number = self.number.value()
        data = image_file(self)
        if data is not None:
            self.store({number: data}, number)

    def add_many(self):
        files, _ = run_native_dialog(QFileDialog.getOpenFileNames, self, "번호가 붙은 PNG 프레임 가져오기", "", "PNG (*.png)")
        if not files:
            return
        try:
            new = read_numbered_images(files)
        except (OSError, ValueError) as error:
            show_error(self, error)
            return
        self.store(new, min(new))

    def store(self, new, selected):
        frames = self.get_frames()
        if len(set(frames) | set(new)) > FRAME_LIMIT:
            show_error(self, "프레임은 최대 256장까지 넣을 수 있어요.")
            return
        frames.update(new)
        self.editor.changed()
        self.refresh(selected)

    def remove(self):
        row = self.list.currentRow()
        if row >= 0:
            number = self.numbers[row]
            if self.uses_rig:
                for clip in self.editor.project.rig.get("clips", ()):
                    if any(item["frame"] == number for item in clip.get("drawings", ())):
                        show_error(self, f"{clip['name']}의 원화로 쓰는 그림이에요. 리깅 탭에서 먼저 원화를 해제하세요.")
                        return
            del self.get_frames()[number]
            self.editor.changed()
            self.refresh()
