"""제작 에디터 '도트 만들기' 탭: Gemini(나노바나나)로 도트 캐릭터·동작 프레임 만들기 (반자동).

펫이 체커보드 캔버스와 프롬프트를 만들고, 사용자가 Gemini 에 붙여 넣어 받은 그림을 다시 넣으면
칸마다 읽어서 캐릭터 프레임으로 넣어 줌. 도구 본체는 vendor/pixelbanana (MIT, pkid9212/pixelbanana-skills).
"""

import threading
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices, QImage, QMovie, QPixmap
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from minibuddies.authoring import pixel_dot as pd
from minibuddies.ui.editor.frames import FRAME_NAMES
from minibuddies.ui.editor.widgets import show_error, spin
from minibuddies.ui.window_order import run_native_dialog

STEPS = ("① [Gemini 열기]  ② [캔버스 그림 복사] → Gemini 입력칸에 Ctrl+V  "
         "③ [프롬프트 복사] → Ctrl+V → 보내기  ④ 그림이 나오면 다운로드 → 아래 [받은 그림 넣기]")


def label(text, wrap=True):
    w = QLabel(text)
    w.setWordWrap(wrap)
    w.setTextFormat(Qt.PlainText)
    return w


def button(text, handler):
    b = QPushButton(text)
    b.clicked.connect(handler)
    b.setAutoDefault(False)
    return b


class PixelPreview(QLabel):
    """도트를 흐리지 않고 정수배로 키워 보여 줌"""

    def __init__(self, w=300, h=220):
        super().__init__()
        self.setFixedSize(w, h)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background:#3a3f4f;color:#e8dbe8;border-radius:10px;")
        self.show_path(None)

    def show_path(self, path, empty="미리보기 없음"):
        img = QImage(str(path)) if path else QImage()
        if img.isNull():
            self.clear()
            self.setText(empty)
            return
        k = max(1, min((self.width() - 12) // img.width(), (self.height() - 12) // img.height()))
        if k == 1 and (img.width() > self.width() or img.height() > self.height()):
            pix = QPixmap.fromImage(img).scaled(self.width() - 12, self.height() - 12, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        else:
            pix = QPixmap.fromImage(img.scaled(img.width() * k, img.height() * k, Qt.IgnoreAspectRatio, Qt.FastTransformation))
        self.setPixmap(pix)


class DotMaker(QWidget):
    def __init__(self, editor):
        super().__init__()
        self.editor = editor
        self.job = None            # {"kind": "single"|"anim", "name", "action"}
        self.ref = None            # 동작 시트에 쓸 1배 도트 PNG
        self.proc = None
        self.queue = []
        self.result = None         # 마지막으로 읽은 결과 {"kind", "files", ...}
        self.movie = None

        # 부품
        self.deps = label("")
        self.deps_button = button("부품 설치 (numpy · pillow · scipy, 1–2분)", self.install_deps)
        deps_row = QHBoxLayout()
        deps_row.addWidget(self.deps, 1)
        deps_row.addWidget(self.deps_button)

        # ① 캐릭터 한 장
        self.subject = QLineEdit()
        self.subject.setPlaceholderText("영어로 적으면 가장 잘 돼요. 예: a cute girl mage with a pink hat and a wooden staff")
        self.size = spin(16, 128, 48, "칸")
        self.kind = QComboBox()
        for key, text in pd.KINDS.items():
            self.kind.addItem(text, key)
        self.out_px = QComboBox()
        self.out_px.addItem("2048px (Google AI 유료 계정)", 2048)
        self.out_px.addItem("1024px (무료 계정)", 1024)
        single = QGroupBox("① 캐릭터 한 장")
        form = QFormLayout(single)
        form.addRow("설명", self.subject)
        row = QHBoxLayout()
        row.addWidget(self.size)
        row.addWidget(label("모양", False))
        row.addWidget(self.kind)
        row.addWidget(label("Gemini 그림 크기", False))
        row.addWidget(self.out_px)
        row.addStretch()
        form.addRow("크기", row)
        form.addRow("", button("캔버스 만들기", self.make_single))

        # ② 동작 시트
        self.action = QComboBox()
        for key, (_, _, _, text) in pd.ACTIONS.items():
            self.action.addItem(text, key)
        self.ref_label = label("없음 (①에서 옆모습으로 만들거나 1배 도트 PNG 고르기)")
        anim = QGroupBox("② 동작 시트 (옆모습 캐릭터 기준)")
        form2 = QFormLayout(anim)
        form2.addRow("동작", self.action)
        ref_row = QHBoxLayout()
        ref_row.addWidget(self.ref_label, 1)
        ref_row.addWidget(button("1배 도트 PNG 고르기…", self.pick_ref))
        form2.addRow("기준", ref_row)
        form2.addRow("", button("캔버스 만들기", self.make_anim))

        # Gemini 에 보내기
        self.canvas_view = PixelPreview(220, 220)
        self.prompt = QPlainTextEdit()
        self.prompt.setReadOnly(True)
        self.prompt.setMaximumHeight(120)
        self.job_label = label("아직 만든 캔버스가 없어요.")
        send = QGroupBox("Gemini 에 보내기")
        sv = QVBoxLayout(send)
        sv.addWidget(label(STEPS))
        sh = QHBoxLayout()
        sh.addWidget(self.canvas_view)
        right = QVBoxLayout()
        right.addWidget(self.job_label)
        right.addWidget(self.prompt, 1)
        bt = QHBoxLayout()
        for text, handler in (("Gemini 열기", self.open_gemini), ("캔버스 그림 복사", self.copy_canvas),
                              ("프롬프트 복사", self.copy_prompt), ("캔버스 폴더 열기", self.open_folder)):
            bt.addWidget(button(text, handler))
        right.addLayout(bt)
        sh.addLayout(right, 1)
        sv.addLayout(sh)

        # 받은 그림
        self.result_view = PixelPreview(300, 220)
        self.anim_view = QLabel()
        self.anim_view.setFixedSize(220, 220)
        self.anim_view.setAlignment(Qt.AlignCenter)
        self.anim_view.setStyleSheet("background:#3a3f4f;color:#e8dbe8;border-radius:10px;")
        self.verdict = label("")
        self.target = spin(0, 9999, 0)
        self.mapping = label("")
        self.put_button = button("프레임에 넣기", self.put_frames)
        self.put_button.setEnabled(False)
        got = QGroupBox("받은 그림 넣기")
        gv = QVBoxLayout(got)
        gb = QHBoxLayout()
        gb.addWidget(button("다운로드 폴더의 최신 Gemini 그림 넣기", self.read_newest))
        gb.addWidget(button("그림 파일 고르기…", self.read_pick))
        gb.addStretch()
        gv.addLayout(gb)
        gh = QHBoxLayout()
        gh.addWidget(self.result_view)
        gh.addWidget(self.anim_view)
        side = QVBoxLayout()
        side.addWidget(self.verdict)
        tr = QHBoxLayout()
        self.target_label = label("넣을 번호", False)
        tr.addWidget(self.target_label)
        tr.addWidget(self.target)
        tr.addStretch()
        side.addLayout(tr)
        side.addWidget(self.mapping)
        side.addWidget(self.put_button)
        side.addStretch()
        gh.addLayout(side, 1)
        gv.addLayout(gh)

        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(90)
        self.log.setPlaceholderText("진행 기록")

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addWidget(label("Gemini(나노바나나)로 정확한 칸 수의 도트 그림을 만들어요. 그림은 Gemini 에서 직접 받고, "
                               "칸 맞추기·배경 빼기·색 맞추기는 펫이 해요. 칸이 어긋난 그림은 쓰지 않으니 다시 보내 주세요. "
                               "(도구 원본: pixelbanana, MIT)"))
        layout.addLayout(deps_row)
        layout.addWidget(single)
        layout.addWidget(anim)
        layout.addWidget(send)
        layout.addWidget(got)
        layout.addWidget(self.log)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.target.valueChanged.connect(self.update_mapping)
        self.refresh_deps()

    # ── 공통 ────────────────────────────────────────────
    def say(self, text):
        self.log.appendPlainText(text)

    def refresh_deps(self):
        miss = pd.missing_deps()
        self.deps.setText("부품 준비됨" if not miss else "도트 만들기에 필요한 부품이 없어요: " + ", ".join(miss))
        self.deps_button.setVisible(bool(miss))
        return not miss

    def busy(self):
        if self.proc is not None:
            show_error(self, "앞의 작업이 아직 돌고 있어요. 잠시만요.")
            return True
        return False

    def start(self, steps):
        """steps: [(cmd, extra_env, 다음 함수(ok, 출력))] 를 차례로 실행"""
        if self.busy():
            return
        self.queue = list(steps)
        self.next_step()

    def next_step(self):
        if not self.queue:
            self.proc = None
            return
        cmd, extra, done = self.queue.pop(0)
        box = {}

        def work():                       # 창 없이(CREATE_NO_WINDOW) 따로 실행 → 끝나면 아래 타이머가 이어 받음
            try:
                box["result"] = pd.run(cmd, extra, timeout=900)
            except Exception as error:     # 시간 초과·실행 실패
                box["result"] = (-1, str(error))

        self.proc = threading.Thread(target=work, daemon=True)
        self.proc.start()

        def poll():
            if "result" not in box:
                QTimer.singleShot(150, poll)
                return
            code, text = box["result"]
            self.proc = None
            if not done(code == 0, text):
                self.queue = []
            self.next_step()
        QTimer.singleShot(150, poll)

    def install_deps(self):
        self.deps_button.setEnabled(False)
        self.deps.setText("부품 설치 중… 1–2분 걸려요.")

        def done(ok, text):
            self.deps_button.setEnabled(True)
            import importlib
            importlib.invalidate_caches()
            if not self.refresh_deps():
                self.say(text[-600:])
                show_error(self, "부품 설치에 실패했어요.\n\n" + text[-400:])
            return ok
        self.start([(pd.install_command(), None, done)])

    def ready(self):
        if not self.refresh_deps():
            show_error(self, "먼저 [부품 설치] 를 눌러 주세요.")
            return False
        return True

    # ── 캔버스 ─────────────────────────────────────────
    def make_single(self):
        if not self.ready():
            return
        name = pd.new_name("dot")
        try:
            cmd = pd.prep_single(name, self.size.value(), self.subject.text(), self.kind.currentData(), self.out_px.currentData())
        except ValueError as error:
            show_error(self, error)
            return
        self.say(f"캔버스 만드는 중… ({name})")
        self.start([(cmd, None, lambda ok, text: self.prepared(ok, text, {"kind": "single", "name": name, "shape": self.kind.currentData()}))])

    def pick_ref(self):
        path, _ = run_native_dialog(QFileDialog.getOpenFileName, self, "1배 도트 PNG 고르기", "", "PNG (*.png)")
        if path:
            img = QImage(path)
            if img.isNull() or max(img.width(), img.height()) > 256:
                show_error(self, "256칸 이하의 1배 도트 PNG(투명 배경)를 골라 주세요.")
                return
            self.set_ref(Path(path))

    def set_ref(self, path):
        self.ref = Path(path)
        img = QImage(str(path))
        self.ref_label.setText(f"{self.ref.name} ({img.width()}×{img.height()}칸)")

    def make_anim(self):
        if not self.ready():
            return
        if not self.ref or not self.ref.exists():
            show_error(self, "기준 그림이 없어요. ①에서 옆모습 캐릭터를 만들거나 1배 도트 PNG 를 골라 주세요.")
            return
        action = self.action.currentData()
        name = pd.new_name(action)
        subject = self.subject.text().strip() or "the character in the top-left frame"
        try:
            cmd = pd.prep_anim(name, self.ref, action, subject, self.out_px.currentData())
        except ValueError as error:
            show_error(self, error)
            return
        self.say(f"동작 캔버스 만드는 중… ({name})")
        self.start([(cmd, None, lambda ok, text: self.prepared(ok, text, {"kind": "anim", "name": name, "action": action}))])

    def prepared(self, ok, text, job):
        if not ok:
            self.say(text[-800:])
            show_error(self, pd.verdict(text, ok))
            return False
        self.job = job
        self.canvas_view.show_path(pd.canvas(job["name"]))
        self.prompt.setPlainText(pd.prompt(job["name"]))
        what = "캐릭터 한 장" if job["kind"] == "single" else self.action.itemText(self.action.findData(job["action"]))
        self.job_label.setText(f"지금 캔버스: {what} · {job['name']}")
        self.say("캔버스 준비됨. 위 순서대로 Gemini 에 보내 주세요.")
        return True

    def need_job(self):
        if not self.job:
            show_error(self, "먼저 캔버스를 만들어 주세요.")
            return False
        return True

    def open_gemini(self):
        QDesktopServices.openUrl(QUrl(pd.GEMINI_URL))

    def copy_canvas(self):
        if self.need_job():
            img = QImage(str(pd.canvas(self.job["name"])))
            if img.isNull():
                show_error(self, "캔버스 그림을 찾지 못했어요. 다시 만들어 주세요.")
                return
            QApplication.clipboard().setImage(img)
            self.say("캔버스 그림 복사됨 → Gemini 입력칸에 Ctrl+V")

    def copy_prompt(self):
        if self.need_job():
            QApplication.clipboard().setText(pd.prompt(self.job["name"]))
            self.say("프롬프트 복사됨 → Gemini 입력칸에 Ctrl+V 하고 보내기")

    def open_folder(self):
        if self.need_job():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(pd.canvas(self.job["name"]).parent)))

    # ── 받은 그림 ──────────────────────────────────────
    def read_newest(self):
        f = pd.newest_gemini_download()
        if not f:
            show_error(self, "다운로드 폴더에 Gemini 그림(Gemini_Generated_Image_…)이 없어요. [그림 파일 고르기…] 로 골라 주세요.")
            return
        self.read_image(f)

    def read_pick(self):
        start = str(Path.home() / "Downloads")
        path, _ = run_native_dialog(QFileDialog.getOpenFileName, self, "Gemini 에서 받은 그림 고르기", start,
                                    "그림 (*.png *.jpg *.jpeg *.webp)")
        if path:
            self.read_image(Path(path))

    def read_image(self, image):
        if not self.ready() or not self.need_job():
            return
        job = dict(self.job)
        name = job["name"]
        self.say(f"받은 그림 읽는 중… ({image.name})")
        imp, extra = pd.import_command(name, image)
        reader = pd.read_single(name) if job["kind"] == "single" else pd.read_anim(name)
        self.start([(imp, extra, lambda ok, text: ok or self.failed(text, ok)),
                    (reader, None, lambda ok, text: self.got(ok, text, job))])

    def failed(self, text, ok):
        self.say(text[-800:])
        msg = pd.verdict(text, ok)
        self.verdict.setText(msg)
        show_error(self, msg)
        return False

    def got(self, ok, text, job):
        self.say(text[-600:])
        if not ok:
            self.result = None
            self.put_button.setEnabled(False)
            self.result_view.show_path(None, "못 쓰는 그림")
            return self.failed(text, ok)
        name = job["name"]
        if job["kind"] == "single":
            f = pd.single_result(name)
            if not f:
                return self.failed("결과 파일을 찾지 못했어요.", False)
            self.result = {"kind": "single", "files": [f]}
            self.result_view.show_path(f)
            self.set_anim(None)
            img = QImage(str(f))
            self.verdict.setText(f"칸에 맞게 읽었어요: {img.width()}×{img.height()}칸. 옆모습이면 ②동작 시트의 기준으로도 써요.")
            if job.get("shape") == "character":
                self.set_ref(f)
            self.target.setValue(0)
        else:
            files = pd.anim_frames(name)
            if not files:
                return self.failed("프레임을 찾지 못했어요.", False)
            self.result = {"kind": "anim", "files": files, "action": job["action"]}
            sheet = files[0].parent / f"{name}_sheet.png"
            self.result_view.show_path(sheet if sheet.exists() else files[0])
            self.set_anim(pd.anim_gif(name))
            self.verdict.setText(f"칸에 맞게 읽었어요: {len(files)}장.")
        self.target_label.setVisible(self.result["kind"] == "single")
        self.target.setVisible(self.result["kind"] == "single")
        self.update_mapping()
        self.put_button.setEnabled(True)
        return True

    def set_anim(self, gif):
        if self.movie:
            self.movie.stop()
        self.movie = None
        self.anim_view.clear()
        if gif:
            self.movie = QMovie(str(gif))
            first = QImage(str(gif))
            if not first.isNull():
                k = max(1, min(200 // first.width(), 200 // first.height()))
                self.movie.setScaledSize(first.size() * k)
            self.anim_view.setMovie(self.movie)
            self.movie.start()
        else:
            self.anim_view.setText("움직임 미리보기")

    # ── 프레임에 넣기 ──────────────────────────────────
    def plan(self):
        if not self.result:
            return []
        if self.result["kind"] == "single":
            return [(0, self.target.value())]
        return pd.anim_mapping(self.result["action"], len(self.result["files"]))

    def update_mapping(self):
        plan = self.plan()
        if not plan:
            self.mapping.setText("")
            return
        names = ", ".join(f"{n}" + (f"({FRAME_NAMES[n]})" if n in FRAME_NAMES else "") for _, n in plan)
        self.mapping.setText("넣을 곳: " + names)

    def put_frames(self):
        plan = self.plan()
        if not plan:
            return
        try:
            data, k = pd.to_cells(self.result["files"])
        except ValueError as error:
            show_error(self, error)
            return
        frames = self.editor.project.frames
        taken = sorted({n for _, n in plan if n in frames})
        if taken:
            ask = QMessageBox.question(self, "도트 만들기", f"이미 있는 프레임을 바꿔요: {', '.join(map(str, taken))}\n계속할까요?")
            if ask != QMessageBox.Yes:
                return
        new = {n: data[i] for i, n in plan}
        self.editor.frames.store(new, min(new))
        self.say(f"프레임 {len(new)}장 넣음 ({k}배 확대, 256×256). '캐릭터 프레임' 탭에서 확인하세요.")
