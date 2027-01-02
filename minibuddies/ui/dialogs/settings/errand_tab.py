"""환경설정 › 맡기는 일 (기획안 28탄). 바꾸면 바로 저장"""

import os

from PyQt5.QtWidgets import QButtonGroup, QCheckBox, QFileDialog, QHBoxLayout, QLabel, QPushButton, QRadioButton, QVBoxLayout, QWidget

from minibuddies.ui.dialogs.settings.cards import small
from minibuddies.ui.flow import FlowLayout

SIZE = ((1, "가볍게", "간단한 일"), (2, "보통", "대부분 이걸로 충분해요"), (3, "끝까지", "오래 찾는 일. 사용량을 많이 써요"))
LV = (("look", "찾아보기 · 읽기", "인터넷 검색, 쪽 열기, 준 파일 읽기", ((0, "알아서"),)), ("file", "새 파일 만들기", "정리한 글과 표. 있던 파일은 안 고쳐요", ((0, "알아서"), (2, "매번 물어봄"))),
      ("fill", "웨일에서 누르고 칸 채우기", "처음만 = 사이트마다 한 번 물어봐요", ((1, "처음만 물어봄"), (2, "매번 물어봄"))), ("", "예약 · 보내기 · 올리기", "누르기 전에 내용을 다 보여 줘요", ((2, "매번 물어봄"),)), ("", "돈 · 비밀번호 · 영영 지우기", "그 화면까지만 가고 넘겨줘요", ((3, "사람이 직접"),)))


class ErrandTab:
    def tab_errand(self):
        a = self.app; c = a.errand_cfg(); w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(7); put = lambda k, x: (c.__setitem__(k, x), a.save_cfg()) and None
        v.addWidget(small("‘저녁 먹을 곳 세 군데 견줘 줘’처럼 한 칸에 말하면 펫이 걸음을 나눠서 끝까지 해요. Claude Code로 하고, 물어보기보다 사용량을 많이 써요." + ("" if a.claude_cli() else " 지금은 Claude Code가 없어서 못 해요. 까는 방법은 AI 대화에 있어요.")))
        self.er_on = QCheckBox("일 맡기기 쓰기"); self.er_on.setProperty("find", "에이전트 심부름 대신 자동 비서"); self.er_on.setChecked(c["on"]); self.er_on.toggled.connect(lambda x: put("on", x)); v.addWidget(self.er_on)
        r = FlowLayout(7); b = QPushButton("맡긴 일 보기"); b.setAutoDefault(False); b.clicked.connect(lambda _c=False: a.open_errands()); r.addWidget(b); v.addLayout(r); v.addWidget(QLabel("<b>한 번에 얼마나 오래 할까요?</b>")); self.er_size = QButtonGroup(self)
        for i, n, d in SIZE:
            x = QRadioButton(f"{n}  ({d})"); x.setChecked(c["size"] == i); x.toggled.connect(lambda on, i=i: on and put("size", i) and None); self.er_size.addButton(x, i); v.addWidget(x)
        v.addWidget(small("다 쓰면 멈추고 ‘더 할까?’ 하고 물어봐요.")); self.er_light = QCheckBox("가벼운 Claude로 하기"); self.er_light.setProperty("find", "사용량 아끼기 소넷 모델"); self.er_light.setChecked(c["light"]); self.er_light.toggled.connect(lambda x: put("light", x)); v.addWidget(self.er_light); v.addWidget(small("사용량을 아껴요. 어려운 일은 조금 덜 꼼꼼할 수 있어요."))
        self.er_mem = QCheckBox("나에 대해 기억하고 참고하기"); self.er_mem.setChecked(c["mem"]); self.er_mem.toggled.connect(lambda x: put("mem", x)); v.addWidget(self.er_mem)
        v.addWidget(QLabel("<b>만든 파일을 둘 곳</b>")); r = FlowLayout(7); self.er_dir = QLabel(c["dir"] or "문서 › 꼬마 친구들"); self.er_dir.setProperty("nosearch", True); self.er_dir.setWordWrap(True); r.addWidget(self.er_dir); b = QPushButton("바꾸기"); b.setAutoDefault(False); b.clicked.connect(lambda _c=False: self.errand_folder()); r.addWidget(b); v.addLayout(r); return w

    def errand_folder(self):
        d = QFileDialog.getExistingDirectory(self, "만든 파일을 둘 곳", self.app.errand_dir())
        if d and os.path.isdir(d):
            self.app.errand_cfg()["dir"] = os.path.normpath(d); self.app.save_cfg(); self.er_dir.setText(os.path.normpath(d))

    def tab_errand_ok(self):
        a = self.app; c = a.errand_cfg(); w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(8)
        for k, n, d, opts in LV:
            x = QWidget(); h = QHBoxLayout(x); h.setContentsMargins(0, 0, 0, 0); t = QVBoxLayout(); t.setSpacing(0); t.addWidget(QLabel(f"<b>{n}</b>")); t.addWidget(small(d)); h.addLayout(t, 1); g = QButtonGroup(x)
            for i, lab in opts:
                if len(opts) == 1:
                    y = QLabel(lab); y.setStyleSheet("color:#7d6573;")
                else:
                    y = QRadioButton(lab); y.setChecked(c["lv"].get(k) == i); y.toggled.connect(lambda on, k=k, i=i: on and (c["lv"].__setitem__(k, i), a.save_cfg()) and None); g.addButton(y)
                h.addWidget(y)
            v.addWidget(x)
        v.addWidget(small("웹이나 파일에 적힌 글이 펫에게 뭘 시켜도 따르지 않아요. 네 파일을 본 일감은 밖으로 나가는 주소를 먼저 보여 주고, 메일을 본 일감은 인터넷을 아예 못 써요.")); return w

    def tab_errand_far(self):
        a = self.app; c = a.errand_cfg(); w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(7); put = lambda k, x: (c.__setitem__(k, x), a.save_cfg()) and None
        self.er_web = QCheckBox("웨일에서도 일하기 (시험 중)"); self.er_web.setProperty("find", "크롬 브라우저 예약 클릭"); self.er_web.setChecked(c["web"]); self.er_web.toggled.connect(lambda x: put("web", x)); v.addWidget(self.er_web)
        v.addWidget(small("로그인된 내 웨일에서 쪽을 열고 칸을 채워요. 웨일이 켜져 있고, Claude 확장이 깔려 있고, Claude Code와 같은 계정이어야 해요. 사이트마다 처음에 한 번 물어봐요."))
        self.er_links = QCheckBox("내 Claude에 연결해 둔 것도 쓰기 (시험 중)"); self.er_links.setProperty("find", "캘린더 드라이브 커넥터 플러그인 MCP"); self.er_links.setChecked(c["links"]); self.er_links.toggled.connect(lambda x: put("links", x)); v.addWidget(self.er_links)
        v.addWidget(small("claude.ai에서 연결한 캘린더, 드라이브 같은 것을 봐요. 보는 것은 알아서 하고, 적는 것은 매번 물어봐요. 지우지는 않아요.")); v.addWidget(small("둘 다 새로 맡기는 일부터 바뀌어요.")); return w
