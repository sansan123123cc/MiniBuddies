# 작업 이력 (Claude 공유용)

이 저장소를 여러 Claude 세션이 같이 고칩니다. 큰 수정을 하면 여기에 날짜·증상·원인·고친 곳을 짧게 남겨 주세요.
코드 수정은 GitHub 웹 에디터로 바로 커밋하고, 그림 묶음은 `incoming/` 에 zip 으로 올리면 manifest 워크플로가 풀어 줍니다.
PC 와 안드로이드 앱 둘 다 반영하는 게 원칙입니다.

## 이미지 작업 규칙 (사용자 지시, 2026-12-22)

- 캐릭터 리깅용 파츠(머리·몸통·팔·다리·뒷머리 등을 떼어 낸 그림)를 비롯한 앞으로의 이미지 작업은 Claude 가 직접 그리지 말고 ChatGPT(웨일에서)로 만들 것.
- 리깅 대상: SD 캐릭터 위주. LD·제미니판(드레스가 몸 전체를 덮는 캐릭터)은 영상 프레임 방식 유지.

## 2027-01-03 · 한글이 여전히 자모로 쪼개지던 것 (두 번째)

- v0034(아래 `DoRow`)를 받은 뒤에도 실제 PC 에서 `ㅇㅛㅈㅡㅁ`. 글쇠마다 조합이 끊김. **누가 끊는지는 아직 모름**(그때 옆 모니터에 게임이 떠 있었음, 여기엔 윈도우 한글 입력기가 없어서 재현 못 함).
- `ui/hangul.py`: 들어온 자모를 두벌식대로 다시 이음. `app.hangul` 이 `focusChanged` 때 글쓰는 칸 하나에만 거름망을 끼움(QLineEdit·QPlainTextEdit·QTextEdit 전부, 비밀번호 칸 빼고). 자모 하나짜리가 확정됐을 때만 일하고 멀쩡한 입력은 안 건드림. 자음만(ㄷㄹㅅ)·모음만(ㅠㅠ)은 그대로.
- 끊길 만한 일을 줄임: 글 쓰는 1.2초 동안 `keep_on_top` 쉼, 조합 중엔 줄을 0.26초 뒤에.
- **다음에 볼 것: ask.log 의 `한글 끊김: ○○ N번`** — 끊기기 0.35초 안에 있던 마지막 일(`hangul.mark`: 창 순서·줄 다시 그림·칸 옮김·말풍선 뜸·앞 창 뺏김·게임 모니터 쓸기·모름). 글 내용은 안 남김. 새로 의심 가는 곳이 있으면 `mark` 를 더할 것. 시험 `tests/test_hangul.py`. PC 만 해당.

## 2027-01-03 · 28탄: 일 맡기기 (1단계 + 웨일·내 연결은 시험 중)

- 기획안 https://claude.ai/artifact/LKSXYybS2mzcfYDHryMU9G. 사용자 말: "내가 쓸 용도, 최대한 해보자".
- 계산·실행 `minibuddies/errand/`(gate·store·prompt·run, Qt 안 씀), 다리 `errand_mcp.py`(Claude Code 가 일감마다 켬), 앱 `controllers/errands.py`, 화면 `ui/errandcard.py`(JobView·Dock)·`ui/dialogs/errandpage.py`(꼬마 집)·`settings/errand_tab.py`. `watch.py` 의 `self.jobs` 와 헷갈리지 말 것(여기는 `self.errands`).
- Claude Code 를 `stream-json` + `--permission-prompt-tool mcp__errand__gate` 로 켬. **모든 도구가 `gate.judge()` 한 곳을 지나감**: `--setting-sources=`(사용자가 '늘 허락' 해 둔 것이 새지 않게)와 `--tools`(기본 도구는 검색·쪽 열기·준 파일 읽기만)를 빼지 말 것. WebFetch 를 `--allowedTools` 에 넣으면 판단을 건너뜀.
- 판단: 내 컴퓨터·공유기 주소 막음 · 준 파일만 읽음 · 메일을 본 일감은 인터넷 끝 · 내 파일/연결을 본 일감은 나가는 주소를 물어봄 · 결제/지우기/비밀번호 칸은 늘 사람(`hand`) · 예약·보내기·이름 모르는 단추·엔터는 매번 물음. AI 의 말(`action_summary`)은 보여 주기만 하고, 단추 이름은 화면에서 읽은 것(`ctx.refs`)으로 봄.
- 사람 대답은 4분 기다리고(`HOLD`) 안 오면 턴을 끝냈다가 `--resume` 으로 이어 감 → 펫을 껐다 켜도 됨. 허락은 화면 단추로만(다리로는 물어보기만, 전용 문 `_Door` + 열쇠).
- 결과의 주소는 실제로 본 것(`j["urls"]`)만 남김. 파일은 새로 만들기만(txt·md·csv, `문서\꼬마 친구들`). 일감 30일 · 기억 `%APPDATA%\DesktopPet\errands\`.
- 시험: 진짜 Claude Code 2.1.358 을 가짜 API 서버에 붙여 걸음·묻기·3분 30초 기다리기·멈춤·이어서·거절까지 봄(`tests/test_errand.py` 는 가짜 실행). **진짜 모델이 일을 얼마나 잘하는지, 윈도우에서 도는지, 웨일(`--chrome`)·claude.ai 연결은 아직 못 봄** → 웨일과 연결은 기본 꺼짐. ask.log 의 `errand:` 줄부터 볼 것.
- 다음: 먼저 말 걸기(기한·값 내림), 메일 화면에서 바로 맡기기. PC 만 해당.

## 2027-01-03 · 한 칸에서 한글이 자모로 쪼개지고 창이 위아래로 튀던 것

- 원인: `DoRow` 가 아직 부모가 없는 `QLabel` 에 `setVisible(True)` 를 먼저 하고 나중에 칸에 넣음 → 글자를 칠 때마다 줄 수만큼 **아주 작은 창이 떴다 사라지며 앞 창을 뺏음** → 윈도우가 한글 조합을 끊음(자모). 시험에서 예전 줄로 되돌리면 그 창이 16개 잡힘.
- **부모가 없는 위젯에 `setVisible(True)`·`show()` 를 하지 말 것. `addWidget` 먼저.** `tests/test_onebox.py` 의 `Spy` 가 잡음(설정·꼬마 집 등 다른 곳은 훑어서 0개).
- 같이 고친 것: 창 크기를 못 박음(`fix()`, 줄 수가 바뀌면 커졌다 작아지던 것), 조합 중에는 줄·자리·크기를 안 건드리고 70ms 뒤에(`look_soon`), 펫 자신의 칸에 쓸 땐 '글 쓸 때 비키기'를 안 함(`zones.caret` 이 자기 프로그램을 뺌).
- 실제 윈도우 한글 입력기로는 사용자가 확인할 것. PC 만 해당.

## 2027-01-03 · 편지함: 답장 쓰고 보내기

- 사용자 부탁("메일 답장 보내기까지는, 다운로드는 안 붙여도"). `minibuddies/mail/post.py`(SMTP 465, 네이버·지메일), `controllers/mail.py` 의 `mail_draft`·`mail_send`·`mail_unsend`, 화면은 `mailbox.Reply`(읽는 글 아래 칸).
- **보내기는 `mail_send` 한 곳, 사람이 화면의 [보내기]를 눌렀을 때만.** 말·AI·MCP 는 초안까지만(`mail_reply_open`). 5초 기다렸다 보냄(`mail_out`, 그동안 업데이트로 안 꺼짐). 실패해도 저절로 다시 안 보냄 — 두 통 가는 게 더 나쁨. 글을 넘기다 끊기면 `maybe`(갔을 수도 있음)로 따로 말함.
- 받는 사람은 그 메일의 답장 주소 하나뿐(Reply-To, 없으면 보낸 사람). 보낸 곳과 사이트가 다르면 알려 줌. 여럿에게·숨은 참조·첨부·새 메일 쓰기는 없음. no-reply 와 인증번호 메일엔 답장 단추가 없음.
- 네이버는 보낸메일함에 있는지 보고 없을 때만 넣음(`post.keep`), 지메일은 저절로 들어감. 초안은 `box.json` 의 `drafts`, 보내면 지움.
- `MailWindow.heightForWidth` 는 0: 꼬마 집 스크롤이 줄 바꾼 글 높이를 다 더해 답장 칸이 화면 아래로 밀리던 것.
- 가짜 서버로만 시험(`fakeimap.Post`). 진짜 네이버·지메일로 한 통은 사용자가 해 볼 것. PC 만 해당.

## 2027-01-03 · 메일 붙이기 창이 안 닫히던 것

- 닫기(X·Esc)를 누르면 "붙었어요!"가 뜨고 창이 그대로 남음. `MailAdd.done(err)` 가 `QDialog.done(결과)` 를 덮어써서, 닫을 때 Qt 가 `done(0)` 을 부르면 '오류 없음 = 붙었음'으로 읽었음(실제로는 아무것도 안 붙음) → `joined` 로 이름 바꿈. **QDialog 를 이은 클래스에서 `done`·`accept`·`reject`·`open`·`close` 를 다른 뜻으로 쓰지 말 것.** 창을 만들면 X 와 Esc 로 진짜 닫히는지 시험에 넣을 것(`test_add_window_closes`).

## 2027-01-02 · 27탄 1단계: 편지함 (읽기만)

- 기획안 https://claude.ai/artifact/X5MjRi51MUZgNKSTQSmQZ7. 계산·통신은 `minibuddies/mail/`(secret·letter·imap·store·brain, Qt 안 씀), 앱 쪽 `controllers/mail.py`, 화면 `ui/dialogs/mailbox.py`(꼬마 집 쪽)·`mailadd.py`(세 걸음)·`settings/mail_tab.py`. **계정을 안 붙이면 아무 일도 안 함.**
- 네이버·지메일 IMAP 을 앱 비밀번호로. 늘 `EXAMINE` + `BODY.PEEK` 라 안 읽음 표시가 그대로. 비밀번호는 윈도우 DPAPI 로 `%APPDATA%\DesktopPet\mail\key_*.bin`(설정·백업·진단 묶음에 없음), 제목과 한 줄만 `box.json` 에 30일. 본문은 볼 때만 가져옴. 주소가 든 `cfg.mail` 은 진단 묶음에서 뺌(`care.HABITS`).
- 갈래는 `letter.sort` 규칙. 헷갈리면 챙길 것, 내가 메일을 보낸 적 있는 사람은 광고로 안 봄, 사람이 갈래를 바꾸면 그 주소는 앞으로도 그 갈래(`store.rules`).
- **메일 글을 AI 에게 줄 땐 꼭 `ask_bare`**(`--tools ""` + 연결 없음). 메일은 아무나 쓸 수 있어서, 속더라도 할 수 있는 일이 없어야 함. 인터넷·파일을 쓰는 물어보기(`ask_hidden`)에는 `pet_mail` 도구도 막아 둠(`--disallowedTools`). 돌아온 글은 `brain.lines_read/ask_read` 가 모양을 보고 한 줄·기한만 받음. 인증번호 메일(`code`)은 어디로도 안 보냄.
- **만들지 말 것**: 영영 지우기 · 링크 누르기 · 첨부 열기(내려받기) · 전달. 보내기는 2027-01-03 에 사용자가 부탁해서 답장만 만듦(위). 2단계(치우기·읽음)는 일주일 써 보고.
- Claude 앱에서 보기: `pet_mcp.py` 의 `pet_mail`(기본 꺼짐, 누가·제목·한 줄만).
- 시험은 가짜 서버(`tests/fakeimap.py`)로만 했음. **진짜 네이버·지메일 계정, 윈도우 DPAPI, 진짜 Claude 한 줄은 아직 못 봄.** 네이버는 IMAP 을 꺼 둔 것과 비밀번호가 틀린 것을 구분해 주지 않을 수 있어서 둘 다 알려 줌. PC 만 해당.

## 2027-01-02 · 사용량 창 크기 · 옷장 전원 · 좁은 설정 창 · 진짜 화면에 칠하기 (사용자 지적 넷)

- 사용량 창이 손톱만 하게 줄어든 채 안 커지던 것: `#p{max-height:100vh}` 가 지금 창 높이를 재고 있어서 한번 작아지면 계속 작음 → 바깥 `#w` 가 구르고 `fit()` 은 `#w.scrollHeight`. 가장자리 8곳 끌기(`Widget.grip`, 계산은 `grip_box`), 크기마다 따로 기억 `show.json` 의 `dims`, 글자 `zoom` 90~200(⚙ 가−/가＋, Ctrl+휠), 가장자리 두 번 누르기 = 저절로. 옆만 끌면 높이는 계속 내용에 맞춤.
- 옷장은 옷이 둘 이상인 친구만 나오던 것 → 전원(옷 한 벌은 아래 묶음), 좁으면 옷 고르는 칸이 그림 아래로.
- 설정 창 모든 칸: 글자 아주 크게 + 창 1060 에서 오른쪽이 안 잘림. `dialog.soften()`(긴 글 줄 바꾸기·고르기 칸 줄어들기), 줄은 `FlowLayout`, 상자 여러 개는 `flow.Cards`(3→2→1줄). **설정 줄을 새로 만들 땐 `QHBoxLayout` 에 세 개 넘게 넣지 말고 이 둘을 쓸 것.** `tests/test_fits.py` 가 모든 칸을 잼.
- 다니는 곳: 작은 네모 지도만 보고는 어디인지 알 수 없었음 → `ui/zonepaint.py` 가 모니터마다 반투명 판을 깔고 그 위에 바로 칠함(설정 창은 잠깐 숨음, 되돌리기 알림). 지도 바탕은 진짜 화면을 줄인 그림(메모리에만, 저장 안 함).
- 시험: PyQt 타이머는 묶인 함수를 안 붙잡음 → `appkit.NOP` 처럼 살아 있는 함수로 바꿔 끼울 것(안 그러면 몇 초 뒤 통째로 꺼짐).
- 실제 윈도우에서 볼 것: 사용량 창 가장자리 끌기, 모니터 배율이 다를 때 칠하는 판. PC 만 해당.

## 2027-01-02 · 폰: 남은 포인트·머니 (17탄에 더함)

- 안드로이드 `PayParse.left`·`PayStore.lefts/setLeft`·`PayActivity.wallets`. 페이코·삼성페이·네이버페이·카카오페이 알림에 잔액이 적혀 있으면 그 숫자만 `pay_left.json`(폰 안). 없으면 ✎ 로 직접 적기, 줄을 누르면 앱이 열림.
- **페이코 화면을 로그인해서 읽는 것은 안 만듦**: 페이코 로그인 API 는 회원 정보(이름·메일·생일 등)만 주고 포인트가 없음. 회원 약관이 '회사가 제공·승인하지 않은 프로그램을 만들고 나눠 주고 쓰는 것'을 막음. 다시 묻더라도 약관부터 볼 것.
- 진짜 알림 글은 아직 못 봄(시험 글은 지어낸 것). 잔액이 안 잡히면 `pay_test.kt` 에 그 모양을 더하고 `LEFT` 를 고칠 것. PC 만의 바뀐 것은 없음.

## 2027-01-02 · 20·17탄: 처음 5분 · 의견 · 폰에서 오늘 쓴 돈 (6묶음, 열일곱 개 끝)

- **처음 켜기(20)** `ui/firstrun.py`(예전 `picker.first_run_pick` 대신, `CharPicker` 는 '모두 보기'·친구 받기에 그대로). 깔린 친구가 하나도 없을 때만. 네 걸음, 고르면 `STARTER` 그림만 먼저 `_update_tmp` 에 받아 `Walker` 가 걸어 다니고 나머지는 `upd_apply`. 인터넷이 없으면 `first/arisa`(설치 파일에 들어감, 있는 그림을 복사한 것). 고른 값은 settings.json 에 바로(`first` {day, auto}).
- **하루에 하나(20)** `controllers/daily.py` `DAYS`. `cfg.first` 가 있는 사람만. 써 봤는지는 설정에 남은 흔적으로 봄.
- **의견(20)** `controllers/feedback.py` + `devkit/market_worker.js` `/feedback`. **워커를 아직 배포 안 함** → `/feedback/ok` 가 없으면 앱에 단추가 안 보임. 배포하고 환경 변수 `ADMIN_KEY` 를 넣으면 켜짐, 모아 보기는 `/feedback/admin`. 받은 말을 고치면 `whatsnew.json` 그 판에 `"fb": [의견 번호]`.
- **폰에서 오늘 쓴 돈(17 ①)** 안드로이드 `PayBook.kt`(계산만, 안드로이드 것 안 씀)·`PayListener.kt`·`PayStore.kt`·`PayActivity.kt`. 기본 꺼짐, 폰 안에만(`noBackupFilesDir`), 인터넷으로 안 보냄, 원문 안 남김. 시험 `android/tools/pay_test.kt`(글은 지어낸 것). **폰과 PC 잇기(②)·PC 에서 보기(③)는 안 만듦** — 기획안대로 폰에서 일주일 써 보고 알림 글 모양을 모은 뒤.
- 테스트 `test_firstrun`·`test_feedback`(워커를 node 로 돌림).
- **시험이 내 저장소를 지웠던 일**: `test_firstrun` 이 가짜 설치 폴더를 치운 뒤에도 뒤에서 받던 일이 남아 진짜 폴더에서 `upd_swap`(새 목록에 없는 파일 지우기)이 돌았음. 시험은 받기가 끝난 뒤 되돌리게 고쳤고, 앱에도 같은 일이 생길 수 있어 `upd_sane()` 을 넣음 — 목록에 본체가 없거나 본체 파일이 절반 넘게 줄었으면 받지도 지우지도 않음. **큰 정리로 본체 파일을 절반 넘게 줄여 올릴 땐 이걸 볼 것.**

## 2027-01-02 · 8·9·15탄: 한 칸 · 꼬마 집 · 위젯 꾸미기 (5묶음)

- **한 칸(8)** `controllers/onebox.py`(`OneBox`) — 물어보기 칸과 명령 팔레트를 합침. 따닥 = 펫 위, Win+Alt+Space = 가운데, 내용은 같음. 찾을 것 모으기는 `palette.Items.collect`, `askbox.py` 에는 말풍선 단추 줄(ActionBar)만 남음. 맨 윗줄 규칙은 `OneBox.make`, 빈 칸 추천은 `suggest()`. 켜고 끄는 설정은 Enter 로 바로(`flip`), 지우기·종료처럼 `DANGER` 에 걸리는 이름은 두 번 눌러야 함. 최근 것 `cfg.one_recent`.
- **꼬마 집(9)** `ui/dialogs/home.py` — `open_inbox`·`open_diary`·`open_dex`·`open_briefing`·`open_claude_history`·`whatsnew_open` 이 창을 만들어 `home_show(쪽, 창)` 에 넘기면 한 창의 쪽이 됨. **새 읽는 창은 따로 띄우지 말고 `PAGES` 에 더해 이렇게.** 떠난 쪽은 치우고 돌아오면 새로 만듦. 창에 `home_mode()` 가 있으면 끼울 때 부름(닫기 단추 숨기기). 챙길 것 `musts()`. 폭 460 아래면 좁은 모양. 세워 두는 창이라 업데이트를 막지 않음(다시 켠 뒤 `home_again`). Ctrl+Alt+H.
- **위젯 꾸미기(15)** `widgets/deco.py`(판·상자), `controllers/widgetsets.py`(묶음·상황에 맞춰), `widgets/extra.py`(출석·오늘 한 줄·AI 사용량). 꾸미는 동안 진짜 위젯 창은 닫고 그림(`grab`)만 그림. 묶음은 가장자리까지 거리로 저장. 묶음에서 빠진 위젯은 `cfg.widget_keep` 에 남아 메모 글이 안 사라짐. Ctrl+Alt+W 는 '잠그기' → '꾸미기'(끝내면 잠김).
- 칩·단추 줄이 좁은 창에서 잘리면 `ui/flow.FlowLayout`. PyQt 이벤트 함수를 바꿔 끼울 땐 None 을 돌려줄 것(`w.reject = self.close` 가 bool 을 돌려줘서 프로그램이 꺼졌음).
- 테스트 `test_onebox`·`test_home`·`test_widget_deco`. PC 만 해당.

## 2027-01-02 · 14·19·23탄: 옷장 · 친해지면 생기는 것 · 바뀐 것 눌러 보기 (4묶음)

- **옷장(14)** `controllers/wardrobe.py`, 환경설정 › 의상 = `settings/wardrobe.py`. 친구마다 횟수 `cfg.outfit_freq`(자주 5~10분 · 가끔 12~25분 · 안 함 = 예전 `outfit_lock`), ★만 `outfit_star`/`outfit_staronly`. 상황별 옷 `cfg.outfit_rules`{친구: {rain|night|focus|week: 옷}}, 기본 끔(`outfit_rule_on`), 상황이 끝나면 입던 옷으로 · 그동안 직접 고른 옷은 안 건드림 · 합동 장면 중엔 기다림. 이름표 카드에 옷 그림 세 장.
- **친해지면(19)** `controllers/bond.py`(점수·단계·편지·기념일·사진·추억 카드), 친구 도감 오른쪽 = `ui/dialogs/bondbook.py`. **점수는 `aff_gain(b, "pat"|"ask"|"play"|"together")` 로만 올릴 것**(하루 몫을 셈, 최대 14, 깎지 않음). 단계마다 생기는 것 `UNLOCK`. 친구 이름을 보여 줄 땐 `app.nick(c)`(별명). 편지는 하루 한 통(`cfg.letter_day`), 추억 카드는 일기(`diary/*.json`)의 지난달 기록으로. '둘만의 장면'은 그림이 아직 없음(ChatGPT 로 만들 것).
- **바뀐 것 눌러 보기(23)** `whatsnew.py`·`ui/dialogs/newcard.py`. **움직임이 바뀌었거나 새로 누를 게 생겼으면 `whatsnew.json` 의 그 판에 `big` 도 적을 것**(id·title·line·stage·w, 되돌릴 수 있으면 old+was, 아니면 why, `tab`/`mark` = 설정에 분홍 '새로'). 무대 틀 넷: press · steps · monitors · rows. 큰 변화가 없으면 창을 안 띄우고 알림함에만. 예전 방식은 30일 남겨 둘 것. `tests/test_newcard.py` 가 빠진 칸을 잡음.
- 밤 색에서 연분홍이 벽돌색으로 보이던 것 → 자두색(`theme._plum`). PC 만 해당.

## 2027-01-02 · 26·18·13탄: 사용량 창 다시 · 다 되면 알려 줘 · 잘 자 (3묶음)

- **사용량 창(26)** `claude_usage.py` + 계산만 하는 `usage_cast.py`(펫도 같이 씀). 크기 셋(`show.json` 의 `size`: line · card · full — 쓰던 사람은 card), 읽은 값 14일 모음 `history.json`, 줄마다 `fc`{rate, full, warn, reset, say}. 세션은 최근 한 시간, 주간·NovelAI 는 하루 빠르기. 풀리는 시각보다 15분 넘게 먼저 닿을 때만 ⚠. 로그인이 풀리거나 못 읽어도 줄을 안 지우고(일주일까지) 흐리게 + '3시간 전 값'. 읽는 간격 10분(빠르면 3분). 펫 말은 셋: 이 속도면 언제까지(하루 한 번) · 다 씀 · 풀림(막혔던 때만), 기록 `cfg.usage_said`. 초기화 글은 `reset_at()` 이 읽음 — 화면 말이 바뀌면 `tests/test_usage_cast.py` 에 그 글을 더하고 고칠 것.
- **다 되면 알려 줘(18)** `controllers/watch.py`(+`winwatch.py` 창·프로그램 보기). 방법 다섯: file(다운로드 폴더의 받는 중 표시 파일) · title(제목의 %) · idle(CPU) · area(화면 한 곳, 24x24 흑백 차이만) · exit. 그래픽 카드만 쓰는 일은 CPU 로 못 볼 수 있어 그땐 '화면 한 곳'. 켜 둔 동안만 기억하므로 지켜보는 동안엔 업데이트로 다시 안 켬(`upd_blocker`).
- **잘 자(13)** `controllers/night.py`. 끄기는 `shutdown /s /t 0`(강제 아님 — `/t` 를 0 보다 크게 주면 `/f` 가 켜지니 주의), 절전은 `SetSuspendState`. 밤사이 기록 `cfg.night.note`. 새벽 2시 뒤 하루 한 번 먼저 물어봄.
- 실제 윈도우에서 볼 것: 창 위에 놓기(노란 테두리), 절전·끄기, 사용량 창 세 크기와 작업 표시줄 위 자리. 테스트 `test_usage_cast`·`test_usage_window`·`test_watch_night`. PC 만 해당.

## 2027-01-02 · 24·10·25탄: 동그란 메뉴 · 펫 만지는 법 · 여기까지만 다녀 (2묶음)

- **동그란 메뉴(24)** `ui/ringmenu.py`. 펫 오른쪽 클릭 = `App.menu_open` → `Ring`(여섯 자리 `cfg.ring`, 한 단계만 더) / '더 보기' `More` 는 예전 `menu(build_only=True)` 의 아래 칸을 글자 앞부분으로 찾아 씀 — **예전 메뉴(`menus.menu`)의 칸 이름을 바꾸면 `More.groups` 도 볼 것.** 새 기능은 예전 메뉴에 넣으면 '더 보기'에도 나옴(새 칸이면 groups 에 한 줄). `cfg.menu_style="list"` 면 예전 메뉴. 펫은 늘 바닥에 있어서 대개 위로 펼친 반원이 됨(`place()`).
- **손짓(10)** `controllers/gestures.py`, 설정 `touch_tab.py`. 결과는 `App.gest(k)`(NameCardController 에 있음, `cfg.gest` 없으면 예전 `name_card`·`ask_dbl`). 머리 위 힌트는 두 번 쓰면 사라지고 처음 일주일만. 커서 피해 다니기가 켜져 있으면 달아나서 만져 볼 수가 없었음 → 배우는 동안(`gest_learning`)은 안 도망감. Alt 를 누르는 동안 비치고 클릭이 지나감(`alt_through`, 펫 위일 때만 — Alt+Tab 에 안 깜빡이게). 떠 있는 단추는 새로 깐 사람만 기본으로 숨김.
- **다니는 곳(25)** `controllers/zones.py`, 설정 `zone_tab.py`. `cfg.zones`(모니터마다 비율 네모)·`cfg.home`·`cfg.zone_home`·`cfg.type_way`. 걸음 뒤 `zone_step(b, was)` 가 돌려세우거나 걸어 나오게 함. 다 칠한 모니터는 `desktop.OFF` → `screen_for`·`target_screen` 이 다른 모니터를 돌려줌. 손으로 놓은 자리는 10분(`b.zone_ok`). 글 쓸 때 비키기는 `GetGUIThreadInfo` 의 커서 '자리'가 움직이는지만 봄(글자는 안 읽음). 크롬·일렉트론은 커서 자리를 안 알려 줘서 안 비킴. 예전 '한 자리에 있기' 줄들은 그대로 둠(다음 판에서 없앨지 봄).
- 시험에서 앱을 켤 땐 `tests/appkit.py` 의 `Kit` 을 쓸 것(잠금 이름이 안 겹침). 테스트 `test_ring_zones.py`. 실제 윈도우에서 볼 것: Alt 비치기, 글 쓸 때 비키기(메모장·한글), 투명한 메뉴 창의 바깥 누르기. PC 만 해당.

## 2027-01-02 · 7·11·21탄: 출석 한 바퀴 · 글자 크기와 밤 색 · 말 다듬기 (사용자가 고른 열일곱 개 중 1묶음)

- 사용자가 고른 것: 20, 9, 17, 19, 23, 21, 7, 13, 24, 11, 26, 10, 18, 25, 14, 8, 15탄 (12·16·22 는 안 고름). 기획안의 '지금 제안'대로 만듦.
- **말 다듬기(21)**: 화면 글자 170곳쯤. 낱말은 **친구 · 지우기 · 더하기 · 고르기 · 이 PC · 다시 시작 · 클릭 통과**. 설정 칸 '캐릭터' → '친구'. 이름이 바뀐 설정은 `find.OLD` 에 예전 말을 적어 찾기에서 계속 나옴 — **이름을 바꾸면 여기에도**. 이름 뒤 긴 괄호 대신 `cards.small()` 작은 글. `tests/test_words.py` 가 숫자·영어 뒤 조사 띄어쓰기, 안 쓰기로 한 낱말, 긴 괄호를 걸러 줌(제작 에디터·대사·Claude 에게 보내는 글은 안 봄).
  - 사람이 볼 세 가지: ① 소리 내어 읽어 말이 되나 ② 이름만 보고 무엇이 바뀌는지 아나 ③ 처음 보는 사람이 아는 낱말인가.
- **출석 한 바퀴(7)** `controllers/attend.py`·`ui/dialogs/settings/attend_tab.py`, `cfg.attend`. 묻기는 하루 세 번까지(처음 · 30분 뒤 · 밤 11:30), 게임·회의·집중·자리 비움이면 안 물음. **사이트 버튼은 절대 대신 안 누름(세 곳 약관).** 공개판이라 목록은 비어 있고, `KNOWN` 이름(크랙·바베챗·챗플)만 쳐도 주소가 채워짐. 도는 중에 게임을 켜면 남은 곳을 기억. 말로 '출석하자', 빠른 패널 한 줄, 알림함 종류 `attend`.
- **글자 크기·밤 색(11)** `ui/theme.py`. 창마다 QSS 가 따로라 길목을 바꿈: `QWidget.setStyleSheet`·`QLabel.setText` 를 감싸 크기를 곱하고 밤엔 색을 바꿈(바탕은 어둡게, 글자는 밝게). **새 창도 평소처럼 밝은 색으로 쓰면 됨. 고정 너비는 `th.px(360)`, 창 처음 크기는 `*th.size(w, h)`, 직접 그리는 색은 `th.bg/fg/line(QColor(…))`.** `cfg.text_size` 0~3(말풍선 = 창의 1.25배, 예전 `bubble_px` 는 처음 한 번 옮길 때만 봄), `cfg.theme` night/light/dark. 제작 에디터·사용량 창은 그대로.
- 흐린 글자 색 6종을 진하게(#8a7080·#a0708a→#7d6573, #b08a9c→#856174, #d0588a→#c23f72, #b0476f→#a83b65), 흰 글자 바탕은 #cf3f76. `tests/test_theme.py` 가 대비 4.5 를 봄.
- 끌 때 가끔 튕기던 것(crash.log 의 access violation, 파이썬이 끝나며 Qt 창을 치우다): `App.run()` 이 정리(aboutToQuit)가 끝난 뒤 `os._exit`. **끌 때 할 일은 aboutToQuit 에 달 것 — atexit 는 안 불림.**
- 말풍선 `paintEvent` 의 `th`(높이)와 테마 `th` 이름이 겹쳤음 → 파일 안에서 `th` 를 다른 뜻으로 쓰지 말 것. PC 만 해당.

## 2027-01-02 · 오류 기록이 두 달째 멈춰 있던 것 · 단체 놀이 중에 옷을 바꾸면 끝없이 돌던 것

- **실제 PC 의 crash.log 가 2026-11-03 04:08 뒤로 파이썬 오류를 하나도 안 적고 있었음.** 512KB 가 넘으면 `os.replace` 로 치우려 했는데, 튕김 기록(faulthandler)이 그 파일을 늘 열어 두고 있어서 윈도우에선 언제나 실패했고, 같은 try 안이라 적으려던 글까지 버려졌음. 6탄에서 넣은 '켜짐' 줄이 두 번 켜졌는데도 없는 걸 보고 찾음.
  - `runtime._crash_trim()`: 이름을 안 바꾸고 제자리에서 줄임(통째로 `crash.log.old`, 뒤쪽 128KB 는 남김). 못 줄여도 적기는 함. 오류 하나는 80줄까지만(끝없이 도는 오류는 하나가 188KB 라 세 번 만에 꽉 찼음).
  - **그러니 11-03 ~ 01-02 사이에 그 PC 기록을 보고 쓴 '오류 없음'은 믿지 말 것.** 기록을 볼 땐 crash.log 에 오늘 '켜짐' 줄이 있는지부터. 윈도우에서는 열려 있는 파일의 이름을 못 바꾸거나 못 지운다는 것도 기억.
- 기록을 꽉 채운 그 오류가 아직 살아 있었음: 마리안·도로시·홍련(`TRANSFORM`)이 단체 놀이 중일 때 옷을 바꾸면 `transform` ↔ `set_outfit` 가 서로 끝없이 부름 → 옷은 그대로고 오류만(12~25분마다 알아서 갈아입을 때도). `set_outfit(..., show=False)` = 연출 없이 바로.
- 확인: 옷이 둘 이상인 19명 전원, 단체 놀이 6가지 도중에 갈아입기 511번 오류 0(예전 코드는 마리안 팀에서 4번). 테스트 `tests/test_crash_log.py`. PC 만 해당(안드로이드는 연출을 못 하면 `switchOutfit` 으로 바로 갈아입혀서 안 돎, crash.log 도 없음).

## 2027-01-02 · 그룹이 다 나와 있으면 우클릭 메뉴가 안 열리던 것 · 팔레트가 놀이를 못 찾던 것 · 틀린 안내 · 기획서 스무 개

- **1기생·유니버스·클리셰·어비스처럼 합동 장면이 되는 그룹이 다 나와 있으면 우클릭 메뉴가 안 열림**(12-30 부터): `menus.menu()` 의 합동 장면 칸이 `top = m.addMenu(...)` 로 맨 위 메뉴 변수를 덮어써서 메뉴가 자기 자신을 품음 → 예전엔 뒤섞여 보이기만 했는데, 12-30 에 '최근 쓴 것'(`menu_add_recent`)이 메뉴를 훑으면서 끝없이 돌다 RecursionError. 명령 팔레트(`build_only`)에선 지워진 메뉴를 만져 우클릭 항목이 통째로 안 나왔음. 이름을 `sc_m` 으로. **메뉴를 고치면 그룹 네 명을 세워 놓고도 눌러 볼 것**(`tests/test_menu.py`).
- `QMenu.addMenu(QMenu)` 는 주인이 안 됨 → `build_only` 로 돌려줄 땐 `top._kept` 에 붙잡음. 안 그러면 '다 같이 · 부르기 · 놀이'·'○○이랑 놀기' 가 사라져서 팔레트가 못 찾았음. 팔레트는 놀이를 글자 쳤을 때만 보여 주고, 이미 나와 있는 친구의 '부르기' 는 뺌(누르면 보내 버림).
- '리제이랑 놀기' → `josa()` 로 '리제랑 놀기'.
- 안내 글의 길: 'AI 연결'·'노래'·'에디터 → 창작마당'·'설치·연결 방법' 처럼 없어진 칸·단추를 가리키던 12곳 고침. `tests/test_menu.py` 의 `DirectionsTest` 가 코드와 whatsnew 의 '환경설정 › ○○' 가 지금 있는 칸(`nav.PLACE`)인지 봄 — **칸 이름을 바꾸면 여기서 걸림.**
- 내 시험 기록 `claude_history/2026-12-31.jsonl` 이 12-31 부터 같이 나가던 것 뺌. `claude_history/`·`브리핑/`·`wallpapers/` 는 올리지도(`make_manifest.NOT_SHIPPED_DIRS`) 받지도 지우지도(`updates.UPD_KEEP_DIR`) 않음.
- 캐릭터 칸 고르기 단추가 창이 작을 때 납작해지던 것(`#chip min-height`), 위젯 칸 안내 글이 줄을 안 바꿔 오른쪽이 잘리던 것.
- 다음 기획 스무 개(7~26탄, 눌러 보는 시안) 목차: https://claude.ai/artifact/8gd1mQYHngMJ9PCAuYJ3MV — **아직 아무것도 만들지 않음. 사용자가 번호를 고르면 그것부터.** 출석(7탄)은 크랙·바베챗·챗플 약관이 자동 접속을 막아서 '펫이 열어 주고 버튼은 사람이 누름'.

## 2027-01-02 · 사용자 지적 넷: 이름표 카드 · '말 많기' · 설정 왼쪽 목록 · '자주 찾는 것'

- "이게 언제 뜨는지도 불명확하네"(이름표 카드): 마우스를 1.5초 올려 두면 뜨던 것이 쓰다듬기와 같은 동작이라 알 수 없었음 → **한 번 누르면** 뜸(`namecard.name_card_click`, 누르고 0.22초 뒤, 따닥이면 안 뜸, 또 누르거나 마우스를 0.6초 치우면 닫힘). `cfg.name_card`(켜기/끄기) + `name_card_how`(click 기본 / hover). 카드 위 ⚙ = 그 설정으로. 처음 세 번은 카드 아래에 설명 한 줄.
- '말 많기'는 비문 → **수다스러운 정도**. 화면 글자를 새로 지을 땐 소리 내어 읽어서 말이 되는지 볼 것('말 많기'·'더 하기'·'바꿈 3'이 다 걸림).
- 설정 왼쪽 목록 `ui/dialogs/settings/nav.py`: 묶음마다 상자 하나(펫 · 바탕화면 · 비서 · 컴퓨터 · 창작), 칸마다 그림. 칸 간격 41px·묶음 이름 간격 35px 라 묶음이 안 보이던 것 → 묶음 안은 붙이고 묶음끼리 33px. **새 탭은 `PLACE` 에 (묶음, 그림)을 적고, 같은 묶음끼리 붙여서 addTab 할 것.** '업데이트'는 '연결·도구' 뒤로 옮김.
- '자주 찾는 것' 버튼(누르면 위 찾기 칸에 글자가 들어가고 결과가 위에 떴음) 없앰 → '자주 쓰는 것'에 수다스러운 정도 버튼 + 아래 '바로 가기' 6칸(지금 상태가 보이고, 누르면 `settings_goto` 로 그 카드를 펼치고 반짝).
- 설정 찾기 `ui/dialogs/settings/find.py`: 설정 하나에 한 줄(이름 + 지금 값, 오른쪽에 칸 › 카드). 도움말 글·고르기 칸 보기는 이름으로 안 나오고, 칸 이름만 맞으면 카드만. 화면에 없는 말로 찾게 하려면 위젯 속성 `find`, 빼려면 `nosearch`. **Qt 가 만든 이름표(addRow 글자)는 파이썬 `id()` 가 부를 때마다 달라짐 → `sip.unwrapinstance` 로 비교.**
- 설정 창이 이미 열려 있을 때 메뉴의 '배경 고르기…' 같은 게 칸을 안 옮기던 것 고침(`menus._settings_tab`).
- [전부 보기] → [고급 설정까지 보기], [바꾼 것만] → [내가 바꾼 설정].
- PC 만 해당. 테스트 `test_settings_ux`, 아무거나 누르기 1,090번에 오류 0.

## 2027-01-02 · 6탄: 네 시간에 맞추기 (기획안 https://claude.ai/artifact/TGvY3W5vbVPoCZktahGXXj)

- 결정(사용자 "기획서는 반영하는데 터치 on 플로팅도 게임 모드에선 꺼지게"): 기획안 제안 전부 A + 게임하는 동안 떠 있는 '터치/투명도' 버튼 숨김(`passthrough._pt_bar_update` 가 `game_busy()` 면 안 띄움). PC 만 해당(안드로이드 브리핑 카드는 다음).
- **게임할 때** `controllers/gameside.py`(`game_side`) — 전체화면이 덮은 모니터에 없는 펫은 안 숨고 `rest._rest_play` 로 게임기(108~115번). 배경은 둘 다 멈춤, 펫 타이머 32ms, 말 안 검(`chat_ok`, 쓰다듬으면 반응), 게임 모니터의 펫·위젯·사용량 창은 2초마다 쓸어 숨김. 모니터 하나·펫이 게임 모니터에 있음·잠금 화면·`cfg.game_scope="all"`·Ctrl+Alt+G 는 전부 숨는 예전 게임 모드. `game_busy()` = 둘 중 하나. 게임 중에 펫이 켜지면 처음부터 숨음(`game_auto_start`). 떠 있던 물어보기 칸·팔레트·되돌리기 알림도 치움(`game_clear`). `say_line`(잡담)·`alarm`(시각 인사)은 게임 중에 안 하고 안 모음(예전엔 정각 인사 때 숨은 펫이 게임 위로 나올 수 있었음).
- **매일 하는 게임** `controllers/games.py` — `cfg.games[exe]`{name, reset, daily, log 14일}. 전체화면으로 앞에 있던 분(30분 넘게 입력 없으면 안 셈), 하루는 초기화 시각부터. 10분 넘게 한 새 게임은 끝난 뒤 물어봄(세 번까지). 초기화 90분 전·자리에 있음·3분 미만이면 하루 한 번 + [30분 뒤] 한 번. 브라우저·플레이어는 `NOT_GAME`.
- **업데이트는 자리 비웠을 때만** `controllers/updatewait.py` + `updates.py`(`upd_apply` = `upd_fetch` 받기 + `upd_swap` 바꾸기) — 3시간마다 하는 확인은 `_update_tmp` 에 받아만 두고 `_update_ready.json` 표식. 입력 없음 10분(게임·영상이 떠 있으면 60분) + 회의·집중·대답 중·노래·열린 창 없음 → 바꾸고 다시 켬. 못 바꾸고 껐으면 다음에 켤 때 펫이 나오기 전에(`upd_boot_install`, 400개까지). 사흘이면 한 번 물어봄. '다시 시작'·설정의 확인 단추·`upd_when="now"` 는 예전처럼 바로. **바꾸기 직전까지 설치 폴더 파일을 건드리지 말 것**(늦게 import 하는 모듈이 섞임). 바뀐 것 말풍선은 사람이 돌아온 뒤에.
- **브리핑** `controllers/assistant/briefing.py`·`briefdata.py`(계산만)·`ui/dialogs/briefcard.py`(카드·편지·소식 줄)·`briefing.py`(창) — Claude 에게 한 줄에 하나씩 JSON(title/line/detail/date/until/code/url/official)으로 받음, 안 지키면 예전처럼 글로. `브리핑/날짜.json`(눌러 둔 것 포함) + 예전 모양 `날짜.txt`. 찾는 때 = 앉는 시각(3시간 넘게 비운 뒤 첫 입력, `cfg.sits` 2주, 날마다 첫 것의 가운데값) − 1시간, 사흘 치 미만이거나 `brief_when="fix"` 면 `brief_time`. 보여 주는 때 = `cfg.brief_card.st` 가 ready 이고 사람이 있고 바쁘지 않을 때. 카드가 떠 있는 동안 펫은 `b.pin`(그 자리에서 책 읽기).
- **Claude 한도** `cfg.limit`{until, what, brief, said} — "resets Dec 12, 3pm" 를 읽어(`briefdata.limit_of`) 그때까지 안 해 보고, 풀리면 `brief_due` 가 바로 True. 빠른 패널 `limit_row`.
- **바로 시키기** `controllers/quickdo.py` — 물어보기 칸(`AskBox.look`)·팔레트. 할 일마다 알맹이 정규식(core) + 꾸밈말·말끝만으로 된 글이면 `sure`(Enter 로 바로), 아니면 Claude 줄이 먼저. 새 말을 더할 땐 `tests/test_quickdo.py` 의 두 목록(되는 말·안 되는 말)에 같이 넣을 것. 한글은 마지막 글자가 조합 중이라 `inputMethodEvent` 의 preedit 까지 봄.
- **왜 꺼졌어** `controllers/boots.py` — `cfg.boots`(켜짐 30개와 까닭), 꺼질 때 `cfg.alive.why` 를 적고 비어 있으면 튕김/갑자기. 다시 켤 땐 `restart_self("까닭")`.
- 설정: 화면 › 게임할 때 숨길 곳 / AI 대화 › 시키는 말은 바로 · 언제 찾아 둘까요(그래프) · 더·그만 목록 / 알림·노래 › 매일 하는 게임 / 업데이트 › 자리 비웠을 때 켜기(`ui/dialogs/settings/sit_tab.py`, 저장 `sit_apply`).
- 확인: 테스트 `test_gamemode`·`test_games`·`test_update_wait`·`test_briefing`·`test_quickdo`, 가짜 설치 폴더에서 진짜 프로세스로 켤 때 바꾸기 → 자리 비움 → 바꾸고 다시 켜기까지. 실제 PC(윈도우)에서는 읽기만 확인: 메모리 표(`procinfo._win_all`, NtQuerySystemInformation 한 번에 330개 7ms — 하나씩 여는 방법은 126개를 못 잼), 사용량 창 찾기(`desktop_win.usage_window`). 창 숨기기·되살리기와 한글 조합 중 글자 보기는 올린 뒤 볼 것.

## 2027-01-02 · 실제 PC 기록(ask.log·wallpaper_host.log)을 보고 고친 것

- 배경이 켤 때마다 20~40초 늦게 뜸(77번 중 23번, 최근엔 거의 매번): `wallpaper_host.py` 가 `w.events.shown += 함수` 로 '떴다'를 기다렸는데, pywebview 의 Event 는 **신호가 온 뒤에 단 함수는 안 부름** → 창이 먼저 떠 버리면 20초 헛기다리고 새로 만듦(로그 '창이 안 떠서 다시' 36번에 '늦게 뜬 창 닫음' 0번). `w.events.shown.wait()` 로 바꿈 — 이미 뜬 뒤에 불러도 바로 지나감. 12-30 의 `_wait_webview_free()` 는 그대로 둠.
- 자동 게임 모드가 하루 100번 안팎 켜졌다 꺼짐(젠존제 하다 다른 창 볼 때마다, 나와 있던 시간 가운데값 18초 + 매번 '다녀왔어~'): `gamemode.py` — 게임 창이 그대로면(`desktop_win.still_full`: 살아 있고·제목 표시줄 없고·최소화했거나 모니터를 덮음) 2분 기다리고, 게임을 끄거나 전체화면을 끝냈으면 예전처럼 4초. 그 기록을 새 코드에 흘리면 245번 → 29번. 직접 끄면 그 게임을 끌 때까지 안 켬. 인사는 10분 넘게 켜져 있었을 때만. 로그에 프로그램 이름(`exe_of`). 잠금 화면(LockApp.exe)은 쉬는 건 같고 말만 '자리 비운 동안'. 30분 넘게 자리 비운 시간은 게임 시간(`game_min`, 일기)에 안 셈.
- 안 본 말풍선이 업데이트로 다시 켜질 때 사라짐(아침 9시 브리핑 45번 중 21번): 알림함 기록에 `seen`. 눌러야 닫히는 말풍선(`force_say` secs 없음)은 `seen: false` 로 남고 눌러서 닫으면(`bubble.note_ids`) true, 켜고 40초 뒤 `inbox_unread_tick` 이 하루 안 것을 다시 말함. 게임·회의 중 모아 둔 것도 번호를 같이 들고 있음(`game_missed`·`meet_missed` 는 이제 (글, 번호들)). **알림을 새로 만들 땐 `force_say(..., log=)` 로 — 그래야 안 사라짐.**
- 다시 켜진 뒤 단축키가 통째로 안 먹음(꺼지는 중인 예전 펫이 몇 초 더 쥐고 있음, 12-31 23:34~1-1 17:34): 꺼질 때 맨 먼저 놓고, 못 잡은 건 3·7·20·60초 뒤 다시(`hotkeys.RETRY`).
- 문제 보기: crash.log 는 최근 14일만(머리줄 날짜 기준, 켤 때마다 `[날짜] 켜짐` 줄), COM 신호(`code 0x8001…`)는 뺌. 단축키 실패 풀이 추가.
- PC 만 해당(안드로이드엔 배경·단축키·게임 모드·자동 다시 켜기가 없음). 테스트 `test_wallpaper_host`·`test_gamemode`·`test_hotkeys`·`test_inbox`·`test_care`.

## 2027-01-01 · 켜기 빠르게 · 지금 쓰는 양 · 환경설정 요약 카드 (4탄 ④ + 5탄 ①②③ 일부·④ 일부)

- 켜기: 캐릭터 폴더 180개의 meta.json·name.txt 356개를 켤 때마다 전부 열던 것 → `minibuddies/charindex.py` 가 `%APPDATA%\DesktopPet\chars_index.json` 한 파일로. 수정 시각·크기가 바뀐 폴더만 다시 읽음. 디스크가 식은 상태에서 재 보니 읽기만 28초 → 목록 파일은 0.02초(캐시가 데워진 상태). 깨지면 버리고 새로, 깨진 meta 는 기억 안 함. **meta.json 에 새 항목을 더해서 앱이 읽게 하려면 `charindex.EXTRA` 에 넣고 `VERSION` 을 올릴 것.**
- 켜는 시간은 ask.log `boot: 첫 친구까지 N초`.
- 지금 쓰는 양: `minibuddies/procinfo.py`(psutil 없이 ctypes, 리눅스는 /proc) + `controllers/light.py`. 빠른 패널 한 줄(펫+배경 재생기+사용량 창, 패널 열려 있을 때만 5초마다), [가볍게] = 펫 30fps·배경 15fps·그림 보관 비움, 원래 값은 `cfg.light_prev`. 진단 묶음에도 들어감. 윈도우 API 부분은 실제 PC 파이썬으로 확인(프로세스 316개 11ms).
- 평소 CPU 는 재 보니 코어 하나의 2~3% 라 손 안 댐.
- 빠른 패널에 말 많기 4단계 버튼.
- 환경설정 `ui/dialogs/settings/cards.py`: 움직임·놀이 / 알림·노래 / AI 대화 / 연결·도구 의 제목 상자를 요약 카드로 감쌈(한 번에 하나만 펼침). 고급 줄은 '▾ 고급 N개 더', 왼쪽 아래 [전부 보기] = `cfg.settings_all`. 기본값에서 바꾼 줄은 늘 보임. 조작칸·저장 코드는 그대로라 **새 설정을 더할 때 `CARDS` 에 안 적으면 그냥 늘 보임**(고급으로 접으려면 (속성 이름, 기본값) 추가).
- 설정 찾기: 켜고 끄기는 결과 줄의 체크로 바로(저장은 [확인]/[적용]), '자주 쓰는 것' 맨 위에 자주 찾는 말 6개. 찾기에 안 걸려야 하는 글자는 `nosearch` 속성.
- 안 한 것: 5탄 이름표 ⚙, 검색 홈 화면, 칸 14→6 / 4탄-B 폰·업데이트·키보드.

## 2026-12-31 · 4탄-A: 말 많기·방해 금지 · 설정 다이어트 · 캐릭터 팀 · 스스로 고치기 (기획안 https://claude.ai/artifact/X18miMB21B5Jv6s7QWkXwH, 개발자 노트 https://claude.ai/artifact/TAhS9QqgSRmu18UxqrVwCo)

- 결정(사용자가 "잘 고려해봐"로 맡김): 기획안 제안대로 + 회의 중 예약 알림·브리핑·업데이트 소식은 모아 뒀다가 끝나면 한 번에(화면 공유 중 민망함). 4탄-B(가벼움·폰·업데이트·키보드)는 다음.
- 말 많기 `controllers/quiet.py` — `cfg.chat` 0~3(기본 2). `Buddy.say`(force 아님)가 `chat_ok(b)` 물어봄: 사용자가 4초 안에 건드린 펫(`b.user_t`, input.py 누르기·쓰담)은 언제나, 조용할 땐 막음, 가끔=1/3. 수다쟁이는 75초마다 persona 대사 하나 더. 밤 `quiet_night`·`quiet_from/to`(기본 켬 23~7), 회의 `quiet_meet`(기본 켬)·`quiet_meet_how`(quiet/hide) — `meeting_apps()` 가 HKCU ConsentStore microphone·webcam(+NonPackaged) 의 LastUsedTimeStop==0 을 2초마다(펫 자기 exe 빼고, `quiet_meet_skip`). 숨기기는 게임 모드처럼 `GAME_TIMERS` 멈추고 펫만 숨김(위젯·배경 그대로), 게임 모드가 켜지면 풀고 넘김. `meet_keep(text, log)` 이 force_say 에서 remind/brief/update 를 모음. 🌙 `Moon` 창(클릭 통과). 설정 › 움직임·놀이 맨 위 `quiet_tab.py`, 빠른 패널 상태 줄.
- 설정 다이어트 `ui/dialogs/settings/diet.py` — `NavDelegate`(목록 머리글 기본/더 하기/만드는 사람 + '바꿈 N'), `changed_settings()` = settings_talk.SETTINGS 의 getter 를 cfg={} 로 한 번 더 불러 기본값과 비교(앱 속성 읽는 것은 `DEF_OVERRIDE`). 검색칸 옆 [바꾼 것만] → set_res 목록 → 누르면 검색으로 그 칸. '▾ 자세히' 접기 `FOLD`(지금은 화면 칸 4줄) — 접힌 칸은 property mbfold, 검색엔 나오고 고르면 펼침. 칸 이름·순서는 안 바꿈.
- 팀 `controllers/teams.py` — `cfg.teams`[{name, chars}] 12개, `team_apply` = set_team + 되돌리기 알림, 없는 친구는 빼고. `cfg.team_fav`. chargrid: 팀 줄(우클릭 이름 바꾸기·덮어쓰기·지우기), ★ 칩 보기 `fav`, 카드 별, 마우스 올리면 `preview_frames`(300~307, 없으면 0~7, LD·MMD 제외) 110ms. 팔레트(친구 묶음 '팀: …')·빠른 패널 친구 부르기 메뉴에도.
- 스스로 고치기 `care.py` `FIXES`/`fix_for`/`care_fix`(claude=PowerShell `claude auth login` 새 창, token=설정 검색, wall=wall_apply_all, memory=그림 보관 비움)/`care_notice`(로그인 끊김이면 물어보기·브리핑 대신 펫이 [로그인 창 열기][나중에], 나중에=하루 `care_snooze`). 문제 보기 창 → '문제 해결' 창 위에 고칠 수 있는 것 + 버튼. 켤 때 settings.json 이 깨졌으면 `.bad` 로 두고 최근 백업을 읽음(`_cfg_auto_restore`) → 6초 뒤 `care_startup` 이 저장·알림.
- **이벤트 함수(mousePressEvent 등)를 lambda 로 바꿔 끼울 때 튜플을 돌려주면 PyQt 가 프로그램을 끔(sipBadCatcherResult)** — 배경화면 설정 모니터 칸 클릭이 그랬음(wall.py, 고침). 새로 끼울 땐 None 을 돌려주는 함수로.
- 팔레트: 메뉴 글자 끝 단축키(Ctrl+Alt+G)는 경로 쪽으로 옮김.

## 2026-12-31 · 3탄: 명령 팔레트 · 되돌리기 알림 · 단축키 한곳에 · 위젯 자석 (기획안 https://claude.ai/artifact/Ucu1JTSfcxAj9EJvCt7rD1)

- 결정(사용자): 팔레트 키 Win+Alt+Space(Ctrl+Space 는 한/영·IME 와 겹쳐서), 확인 창은 되돌릴 수 있는 4가지만 없앰, 새 단축키 기본 켬, 위젯 자석 기본 켬.
- 단축키 `controllers/hotkeys.py` — `HOTKEYS`(palette·game·lock·panel·ask·focus·bubble), `cfg.hotkeys`, 예전 `widgets.hotkey: False` 는 lock "" 로 옮김. `hotkeys_register` 가 RegisterHotKey(MOD_NOREPEAT, id 0x5720+) 전부 다시, 실패는 `hotkey_failed`. 메뉴 글자는 `hotkey_label(k)`. `widget_hotkey` 는 이제 이걸 부르기만 함.
- 설정 › 단축키 `ui/dialogs/settings/hotkeys_tab.py` — 바꾸기 누르면 앱 전체 이벤트 필터로 키 기록(그동안 전역 단축키 풀어 둠 `hotkeys_paused`), 겹침·등록 실패 빨간 글자, [확인]/[적용] 때 저장+다시 등록.
- 팔레트 `controllers/palette.py` — 우클릭 메뉴(`menu(..., build_only=True)`, 실행 때까지 `_menu` 붙잡음)·친구·`SETTINGS`·배경(글자 칠 때만)을 모아 글자/초성 찾기, 최근 3개 `cfg.palette_recent`, 없으면 앞 친구에게 물어보기. 한 번 앞에 왔다가 다른 데 누르면 닫힘(**지워진 뒤 타이머 RuntimeError 막아 둠**). 빠른 패널 맨 위·도구 메뉴에도.
- 되돌리기 `controllers/undo.py` — `undo_toast(msg, undo)` 오른쪽 아래 최대 3개·6초(마우스 올리면 멈춤), 게임 모드면 안 띄움. `undo_leave`(떠나는 중이면 바로 치우고 제자리 stand)·`undo_widget_remove`·`undo_inbox_clear`·`wall_undoable(fn)`(메뉴 무작위·설정 고르기/무작위·팔레트).
- 위젯 자석 `desk.snap_pos` — 가장자리 16px·다른 위젯 끝/12px 간격, 12px 안이면 붙음, Alt=끔, `cfg.widget_snap`(설정 › 위젯, 말로 설정). 가이드 선은 클릭 통과 창 `_GuideOverlay`. 우클릭 › 위젯 정리하기 `widgets_tidy`(오른쪽 위부터 / 줄만 맞춤, 잠긴 위젯 제외, 되돌리기).

## 2026-12-31 · 2탄: 말풍선 물어보기 · 이름표 카드 · 친구 도감 · 펫 일기 (기획안 https://claude.ai/artifact/2qVuUUPovWWNZWrq1cW1GV)

- 결정(사용자 OK, 제안대로): 카드는 1.5초 마우스 올리기(설정 name_card), 일기 기본 정해진 문장 + Claude 선택(diary_claude), 23:00(놓치면 다음 켤 때 어제 것), 들은 말은 단계 기준.
- 물어보기 `controllers/askbox.py` — `ask_claude` 는 인사 + `ask_open_box`, 보내면 `conversation.ask_send`(예전 QInputDialog 뒤 로직: 숨은 실행/ChatGPT·Claude 창). 쓰던 글 `cfg.ask_drafts[캐릭터]`, 칩 두 줄(+ '이어서', `ask_hist` — 이제 claude 엔진도 남김). 생각 중: `ask_thinking` 이 말풍선 글 뒤 점 + `ActionBar`[그만 물어보기] → `ask_cancel`(Popen kill, `_ask_cancel[room]` 이면 done 에서 조용히 끝). 대답 뒤 `ask_answer_bar`[이어서 물어보기][알림함]. **ActionBar 는 부모 없는 창이라 `app._action_bars` 에 붙잡아 둠(안 그러면 바로 지워짐).**
- 이름표 카드 `controllers/namecard.py` — `input.check_pat` 에서 pat==90(1.5초) → `name_card_maybe`. 게임·집중(work)·끌기·장면 중엔 안 뜸. 마우스가 펫+카드 밖이면 숨김, 옷 메뉴 떠 있으면 유지. LD(stay) 는 외출 흐림.
- 기록 `controllers/friends.py` — `friend_stats[c]`(first·pats·pokes·asks·min), `day_stats[날짜]`(min·pats·asks·game_min·focus_n·focus_min·chars, 3일). 1분 타이머 `friends_minute`(→ `diary_tick`). 친구 도감 `DexWindow`(팀 기준, 보기 3종, `LevelBar`, 들은 말 = `touch_lines(c)['pat']` 단계 잠금).
- 일기 `controllers/diary.py` — `%APPDATA%\DesktopPet\diary\날짜.json` 60개, 쓴 뒤 말풍선 + 알림함 kind `diary`. 창: 날짜 목록·읽어 주기·복사·지금 쓰기·옵션.

## 2026-12-30 · 트레이 빠른 패널 · 알림함 · 집중 타이머 위젯 · 자주 쓰는 것 (기획안 https://claude.ai/artifact/BS8giWj1AHn77r6mWcW6kA)

- 결정(사용자 OK, 기획안 제안대로): 트레이 한 번 클릭 = 패널(게임 모드 중이면 돌아오기)·두 번 = 환경설정, 알림 200개, 자주 쓰는 것 7칸 고정, 집중 위젯은 자동으로 안 띄움.
- 빠른 패널 `controllers/quickpanel.py` — Qt.Popup, 분홍 판. 상태 한 줄·토글 4(게임·집중·배경 멈춤·말풍선)·집중 진행(잠깐 멈춤·지금 쉬기·끝내기)·최근 알림 3·친구 부르기·환경설정·다시 시작. `menus.tray_clicked` 가 더블클릭 간격만큼 기다려 한 번/두 번 구분. 트레이 없으면 우클릭 › 도구 › 빠른 패널 열기.
- 알림함 `controllers/inbox.py` — `force_say(..., log="claude"|"remind"|"brief"|"update")` 로 부른 것만 `%APPDATA%\DesktopPet\inbox.json`(200개, 깨지면 .bad). 물어보기 대답은 `inbox_add` 직접. 게임 중이면 `game:true`. 창: 찾기·종류 칩·다시 띄우기·복사·지우기·모두 지우기. 진단 묶음엔 안 넣음. **열린 창 갱신 콜백은 창이 지워졌을 수 있어 RuntimeError 막아 둠(안 막으면 PyQt 가 프로그램을 끔).**
- 집중: `focus_pause`(잠깐 멈춤)·`focus_skip`·`focus_progress`·`focus_default`(cfg `focus_len` 25/50/90)·`focus_today`(cfg `focus_today`, 자정에 새로).
- 위젯 `desk.FocusW`(종류 `focus`, 고리 `FocusRing`) — 집중 모드를 보여 주고 조작, 여러 개여도 같은 타이머.
- 자주 쓰는 것 `ui/dialogs/settings/quick.py` — 다른 탭을 다 만든 뒤 맨 앞에 끼움. 크기 슬라이더·체크(bb·game_auto·remember_pos·au)는 원래 칸과 서로 이어짐(저장은 원래 칸이 [확인]/[적용] 때), 배경 fps(`wall_fps_cb` 와 이어짐)·집중 기본 시간은 바로 반영.

## 2026-12-30 · 집중 모드 · 자동 게임 모드 · 자리 기억 · 처음 안내 · 썸네일 보관 · 안드로이드

- 집중 모드: `controllers/focus.py` — 25·50·90분 집중/쉬기 되풀이(끝내기 전까지). 집중 중엔 `Buddy.say`(force 아닌 것)·`auto_group`·`surprise`·`duo_tick` 쉼 + 제자리 모드(끝나면 원래대로). 메뉴·트레이 '집중 모드', 말로 `focus`(분).
- 자동 게임 모드: `desktop_win.fullscreen_app()`(앞 창이 제목 표시줄 없이 모니터 통째로 덮을 때, 펫 자기 창 제외) 2초마다, 4초 이어지면 켬·4초 없으면 끔. 사용자가 끄면 그 창 동안은 다시 안 켬. 자동일 땐 트레이 알림 안 띄움. 설정 `game_auto`(기본 켬).
- 자리 기억: `controllers/places.py` — 1분마다·끌 때 `cfg.pet_pos[캐릭터]` = 화면 왼쪽부터 비율. 켜고 30초 안에 처음 등장하는 캐릭터만 그 x 에 'stand' 로(`roster.add`, 캐릭터가 정해진 경우만). 설정 `remember_pos`.
- 처음 안내: `whatsnew.tour_start` 말풍선 3번. 새로 깐 사람 판단 = 켤 때 ask.log 없음 + 설정 키 6개 미만(`used_before`·`cfg_keys_at_start`, 기본값 채우기 전 값). 원래 쓰던 사람은 `FIRST_VER` 뒤 소식을 봄.
- 썸네일: `chargrid.thumb` 가 `%APPDATA%\DesktopPet\thumbs\<캐릭터>_<크기>_<mtime>_<size>.png` 보관, 켜고 45초 뒤 `thumbs_warm` 이 뒤에서 미리 만듦(QImage, 스레드).
- 안드로이드: `Focus.kt`(길게 누르기 메뉴 '집중 모드', 수다 쉼, 끝나면 만세+알림), `WhatsNew.kt` + `assets/whatsnew_android.json`(폰용 바뀐 것, 켜고 8초 뒤 말풍선). 여기엔 안드로이드 SDK 가 없어 빌드는 GitHub Actions(android-apk)로만 확인.

## 2026-12-30 · UX: 바뀐 것 안내 · 게임 모드 · 문제 보기·진단 · 설정 되돌리기 · 말로 설정

- 바뀐 것: 루트 `whatsnew.json`(사용자 말투, `ver`=올린 시각 yy.mm.dd.HHMM, 새 항목 맨 위) — **눈에 띄는 걸 바꾸면 여기 한 줄 꼭 추가**. `minibuddies/whatsnew.py` 가 켜고 8초 뒤 `cfg.seen_version` 보다 새 항목을 말풍선으로(처음 깐 사람은 안 보여 줌). 환경설정 › 업데이트 › 바뀐 것 보기.
- 게임 모드: `controllers/gamemode.py` — 메뉴·트레이·Ctrl+Alt+G(`widget_hotkey` 가 W·G 둘 다 등록, G 는 늘). 펫 타이머(`GAME_TIMERS`) 멈춤·펫·말풍선·위젯 숨김·배경 멈춤, 합동 장면은 끝냄. 그동안 `force_say` 는 `game_missed` 에 모았다가 돌아올 때 한 번에. 트레이 클릭 = 돌아오기.
- 문제 해결(환경설정 › 업데이트): `controllers/care.py` — `problems()` 가 ask.log·wallpaper_host.log·crash.log 에서 문제 줄 + `HINTS` 풀이. 진단 묶음 zip(다운로드 폴더): info·로그·설정(`redact`, 토큰·키 ***)·problems. update.json·토큰 파일은 안 넣음.
- 설정 백업: `settings_backup/` — day(켤 때 하루 한 번, 14개)·open(환경설정 열 때, 10)·talk(말로 바꾸기 전, 10)·restore(되돌리기 전, 5). 되돌리면 다시 시작.
- 말로 설정: `controllers/settings_talk.py` `SETTINGS`(보기·편의만 — AI 권한·연결·토큰은 일부러 뺌) + bridge op `settings` + `pet_mcp.py` 도구 `pet_settings`(find/set/open). open 은 설정 창 검색칸에 넣어 그 칸으로.
- 설정 검색칸은 원래 있었음(`dialog.search_bar`).
- 우클릭 메뉴 정리(`menus.menu`): 캐릭터 칸 → ★최근 쓴 것 3개(`menu_add_recent`, `cfg.menu_recent` 에 메뉴 글자 경로로 6개 기억, 글자가 바뀌는 항목은 안 뜸) → 다 같이·노래·배경·위젯·도구(사용량·브리핑·예약 알림) → 터치·투명도 → 게임 모드·환경설정 → 다시 시작·종료. '캐릭터 고르기'는 펫 메뉴에서 빼고 환경설정 › 업데이트·트레이에만.

## 2026-12-30 · 다시 시작 때 업데이트 · 배경 fps 제한 · Claude 에러 한국어

- 다시 시작: 메뉴(펫·트레이) '다시 시작' → `distribution.restart_with_update()`. 설치본이면 업데이트 확인(조용히) → 새 버전이면 받고 켜짐(`upd_restarting`), 없거나 실패면 바로 다시 켬, 10초 안에 확인이 안 끝나면 기다리지 않고 켬. 다른 확인이 돌고 있으면 최대 30초 기다림.
- 배경 fps: `WE_SHIM` 이 `requestAnimationFrame` 을 한 줄로 모아 `__mbFps` 마다 한 번 돌림(`cancelAnimationFrame` 도 감쌈), 멈춤도 같은 줄. 설정 `wallpaper.fps`(기본 30, 15/24/30/60/0=제한 없음) — 설정 › 배경화면 › 재생. 바꾸면 `{"cmd":"fps"}` 로 바로 적용, `set` 명령에도 실림. 동영상 배경엔 상관없음. node 로 60Hz 흉내 → 30fps 30번, 15fps 15번 확인.
- Claude 에러: `providers.claude_err_msg()` — 로그인 끊김(`claude auth login` 안내)·사용량·시간 초과·못 찾음. 브리핑·물어보기가 `is_error` 결과 글을 그대로 대답/브리핑으로 쓰던 것도 고침(에러면 out 비움).

## 2026-12-30 · 사용량 창 Cloudflare 예상 요금·결제일

- `claude_usage.py`: 줄마다 넘은 양 요금(`CF_PRICE`, Cloudflare 문서 2026-12 기준)을 `+$0.05` 처럼 표시, 카드 아래에 '다음 결제 1월 26일 · 예상 $5.05 (기본 $5 + 넘은 양)'. 쓴 양은 결제 주기 경과 비율로 결제일까지 늘려 잡고, 저장 용량은 지금 크기가 한 달 간다고 봄. 세금·환율 뺌.
- R2 저장: 2027-01-01 전에 시작한 구독은 2027-03-15 까지 $0.015/GB·월, 그 뒤 $0.0185 (`cf_r2_price`). R2 는 무료 계획에서도 넘으면 청구.
- 결제일: Cloudflare 구독(`current_period_start`, 토큰에 결제 읽기 권한 필요)이 있으면 그걸, 없으면 카드에서 적은 `bill_day`(한국 시간). 지보 계정 결제일은 매달 26일.
- 무료/유료 버튼 누르면 바로 다시 읽음(예전엔 10분 뒤까지 그대로), 결제 정보 못 보면 '무료?'.
- 같은 날: 배경 창을 화면 밖(-32000)에서 만들고 붙일 때 제자리로 — 다시 시작할 때 검은 창이 화면을 가리던 것.
- 같은 날: 다시 시작하면 모니터 1 배경이 1분 넘게 안 뜨던 것(로그 '창이 안 떠서 다시'·'창이 안 떠요') — 예전 재생기의 WebView2 가 같은 저장 폴더(`wallweb`)를 쥐고 있는데 새 창을 만들어서. `wallpaper_host.py` `_wait_webview_free()` 가 그 msedgewebview2 가 다 꺼질 때까지(최대 10초) 기다린 뒤 시작.

## 2026-12-26 · 사용량 창 '주간 · ?'

- 증상: 추가 계정 카드에 '주간 · ?' (이름을 못 찾음). claude.ai 설정 화면은 브라우저 도구로 못 열어서 화면 글자는 직접 못 봄.
- 짐작: 새 주간 칸 이름에 숫자(모델 이름·버전 등)가 들어가서, 숫자 섞인 줄을 안내 줄로 보고 건너뛰는 `parse()` 가 이름을 못 찾음.
- 고친 곳: `claude_usage.py` `parse()` — 맞는 이름이 없으면 숫자 섞인 줄(초기화 줄·'현재: 5시간 중 24분' 같은 `GUIDE` 줄 빼고)을 이름으로 씀. 그래도 '?' 면 화면 글자를 `%APPDATA%\DesktopPet\claude_usage\last_usage_unknown.txt` 에 남김 → 또 나오면 그걸 보고 고칠 것. 안드로이드 `UsageActivity.parse()` 는 이 저장소에 없음.

## 2026-12-25 · 오래 켜 두면 메모리가 계속 늘던 것 (그림 보관 한도)

- 증상: 오래 켜 둘수록 RAM 이 늘고 버벅임. 펫만 5분 돌려 보니(offscreen) 창·파이썬 객체 수는 그대로, 늘어나는 건 그림 보관(`controllers/sprites.py`)뿐.
- 원인: 줄인 그림 보관 `_spix` 한도 640MB 를 새 동작이 나올 때마다 끝까지 채움 + 원본 `_pix` 64MB/400장도 같이 남김 + 미리 읽기 `_pre` 는 안 쓰이면 영영 남고 한도 계산에서 빠져 있었음 → 최대 1GB 넘게.
- 고친 곳: 한도를 화면에 있는 캐릭터에 맞춤(`spix_budget`: 기본 192MB + 큰 그림(칸 512 이상) 캐릭터 한 명당 160MB, 최대 640MB). `_trim_spix` 가 `_pre` 까지 합쳐 계산하고 오래된 미리 읽기부터 버림. 줄인 그림 만들 때 원본은 보관 안 함(`_pix` 는 굴러갈 때만, 48장·24MB). 미리 읽기 240장까지.
- 확인: 아리사·마리안·아니스·라피·마리안 LD 5명 5분 → `_spix` 351MB 에서 멈춤, RSS 약 600MB 에서 평평.

## 2026-12-25 · 배경화면이 계속 그려서 PC 전체가 버벅임 (커밋 da689a97)

- 원인: 웹·장면 배경의 '멈춤'이 동영상만 멈추고 `requestAnimationFrame` 그리기는 그대로, 최대화한 창에 가려져도 계속 그림, 늦게 뜬 창이 숨은 채 남을 수 있었음.
- 고친 곳: `wallpaper_host.py` `WE_SHIM`(그리기 반복·CSS 애니메이션 붙잡기), 늦게 뜬 창 닫기, `desktop_win.covered_monitors()` + `pause_covered`(기본 켜짐, 설정 › 배경화면 › 재생).

## 2026-12-24 · 제작 에디터 '도트 만들기' (pixelbanana, MIT)

- 원본: https://github.com/pkid9212/pixelbanana-skills (나노바나나로 정확한 칸 수 도트 그림 만드는 스킬). `vendor/pixelbanana/` 에 그대로 가져옴(LICENSE·UPSTREAM_COMMIT·README_MINIBUDDIES.md). 바꾼 곳은 `anim.py` 의 `WORK` 한 줄(환경 변수 `PIXELBANANA_ANIM_WORK`).
- 반자동: 펫이 체커보드 캔버스+프롬프트를 만들고, 사용자가 Gemini 에 붙여 넣어 받은 그림을 넣으면 칸마다 읽어서 캐릭터 프레임(256×256, 정수배 확대, 같은 바닥선)으로 넣음. Gemini 자동 조작은 안 함(화면 바뀌면 깨지고 약관상 애매).
- 코드: `minibuddies/authoring/pixel_dot.py`(명령·결과 위치·프레임 변환), `minibuddies/ui/editor/pixel_dot.py`('도트 만들기' 탭, 캐릭터 팩에서만 보임). 도구는 numpy·pillow·scipy 가 필요해서 펫 본체에 넣지 않고 따로 된 파이썬(`python.exe`, 창 없이)으로 실행. 부품이 없으면 탭의 [부품 설치] 가 `pip install --user` (사용량 창 pywebview 와 같은 방식).
- 작업 파일: `%APPDATA%\DesktopPet\pixelbanana`. 칸이 어긋난 그림은 원본 규칙대로 거절(REJECTED) → 같은 캔버스 다시 보내기.
- 동작 → 프레임 번호: 걷기 8장 → 300–307(+1·2·3), 달리기 4장 → 308–311(+8·9), 점프 → 10·5·6, 대기 → 0, 공격 → 400–403.
- 테스트 `tests/test_pixel_dot.py`: Gemini 대신 캔버스 설명대로 그린 그림으로 한 장 → 걷기 8장 → 프레임 넣기, 칸 크기 다른 그림 거절. 실제 Gemini 그림으로는 아직 안 해 봄.
- 이미지 작업 규칙(ChatGPT)은 Claude 가 그림을 만들 때 얘기고, 이 기능은 사용자가 직접 Gemini 를 씀.

## 2026-12-22 · 표정·세부 리깅 (MiniBuddies PR #10, ttn218 — pet 에 옮겨 넣고 PR 닫음)

- 제작 에디터 → 리깅 → 표정·세부 리깅: 파라미터·동작 트랙, 메시 변형(격자점), 부분 표정(눈 주변만 교체), 마스크, 물리(가속도·착지 반응, 꼬리 마디 따라가기), 실시간 출력 256/512/1024px·CPU/OpenGL(실패 시 CPU).
- 새 코드: `authoring/rig_controls.py`·`rig_document.py`·`rig_masks.py`·`rig_mesh.py`·`rig_physics.py`, `behaviors/face_region.py`·`rig_gl_mesh.py`·`rig_surface.py`, `ui/editor/rig_control*.py`.
- 팩: 세부 리깅을 쓰거나 커지면 `rig/rig.json` 의 `sections` 로 `rig/bones|clips|behaviors|controls.json` 분리 (항목 1MiB, 합계 2MiB). 파츠 PNG 한 장 최대 2048px·4MiB. 기존 팩은 그대로.
- 창작마당 워커 `devkit/market_worker.js` 도 바뀜(분리 파일 허용, 압축 해제 크기 엄격 검사). 워커를 배포해야 새 형식 팩이 올라감. 예전 앱은 새 형식 팩을 못 읽음.
- 옮겨 넣을 때 테스트 156개 통과(1개 OpenGL 건너뜀, 원래 깨져 있던 test_ld_stay 제외).
- 2026-12-22 워커 배포함(jhr911 대시보드 편집기, 버전 4dcef9be). 실서버에서 분리 설정 팩·예전 형식 리깅 팩 올리기·받기 성공, 분리 파일 빠진 팩은 거부 확인 뒤 테스트 팩 지움. PR #10 댓글 달고 닫음.

## 2026-12-22 · 사용량 창 캐시 1GB · NovelAI 추가 구매 표시

- 증상: `%APPDATA%\DesktopPet\claude_usage\web` 이 0.9GB (WebView2 `Cache` 0.43GB, `Code Cache` 0.31GB). claude.ai 가 자주 업데이트돼서 계속 쌓임.
- 고친 곳: `claude_usage.py` `web_start()` — 위젯·계정 읽기 창 모두 켜기 전에 `Code Cache` 비우고 `Cache` 가 100MB 넘으면 비움, `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` 에 `--disk-cache-size=50MB`. 로그인(쿠키·Local Storage)은 안 건드림.
- NovelAI: `/user/subscription` 의 `usage.purchasedPercent` 가 추가 구매(Extra Usage) 양. `nai_parse()` 에 `extra`·`extra_imgs`, 카드에 '추가 구매 +N% · 약 N장', 요약 줄에 '+N%'. 안드로이드는 이 저장소에 소스 없음.

## 2026-12-21 · 한 파츠의 연속 휘기

- 한 관절로만 휘던 머리카락과 꼬리를 하위 뼈 순서대로 연결할 수 있도록 PC 에디터와 공통 렌더러를 변경함. 첫 `bend.joint`와 `bend.radius`는 그대로 두고 추가 관절을 선택 항목 `bend.chain`에 저장함.
- 리깅 설정과 PNG를 그대로 쓰므로 새 팩 파일 형식이나 별도 창작마당 경로는 필요 없음. 앱 배포 전 `authoring/rig_chain.py`, `ui/editor/rig_bend.py`가 포함되도록 `manifest.json`을 다시 생성할 것.

## 2026-12-21 · 리깅 파츠 이미지와 뼈 개수 분리

- 뼈와 파츠에 같은 32개 제한이 걸려 있어 본체에 연결할 관절과 그림을 늘리기 어려웠음. PC 에디터·팩 입출력·실시간 재생과 창작마당 워커에서 고유 파츠 PNG는 128장까지 사용하고 뼈는 개수 제한 없이 연결하도록 변경함. 긴 뼈 연결도 재귀 없이 처리함.
- 기존 파일 크기와 순환 연결 검사는 유지함. 32장을 초과하는 팩을 공유하려면 앱 업데이트와 `devkit/market_worker.js` 배포가 모두 필요함.
- 2026-12-22 워커 배포함(jhr911 대시보드 편집기, 버전 80ccaa69). 실서버에서 파츠 40·128장 올리기·받기 성공, 129장은 거부 확인 뒤 테스트 팩 지움.

## 2026-12-21 · PC 제작 에디터의 기본 동작 연결 (MiniBuddies PR #9, ttn218 — pet 에 옮겨 넣고 PR 닫음)

- 자동 보행 외의 동작도 펫의 실제 이동과 자세에 맞춰 재생하도록 `minibuddies/behaviors`, `pets/rig*.py`, `ui/editor/behavior*.py`에 동작별 연결과 공통 미리보기를 추가함. 기존 그림은 연결하지 않은 동작에 그대로 사용함.
- `rig/rig.json`의 선택 항목 `source.behaviors`에 뼈 역할·구도·표정·소품·보정 키를 저장함. 예전 앱은 이 항목에서만 쓰는 파츠가 있으면 설치를 거절할 수 있음. 이 저장소에는 안드로이드 소스가 없음.
- 파츠 PNG 최대 128장(뼈 수 제한 없음), 한 파츠에 휘기 관절 여러 개. 창작마당 워커도 `MAX_PARTS = 128` 로 같이 바뀜(재배포 필요).
- 검증은 `tests/test_behavior_*.py`와 다래 팩으로 진행함. 공개 배포 전에 릴리스 절차로 새 모듈을 포함해 `manifest.json`을 다시 생성할 것.

## 2026-12-18 · MiniBuddies PR #8 (ttn218) 옮겨 넣음 — 제작 에디터 리깅

- MiniBuddies(공개)는 pet 코드를 복사해 가는 곳이라 PR 은 거기서 합치지 않고 pet 에 옮겨 넣은 뒤 닫음 (예전 PR #1~#7 도 같은 식).
- 들어온 것: 제작 에디터 리깅 탭(파츠·뼈·키프레임, 원화 지정, 양방향 보간, 레이어 순서, IK, 자동 보행, 32/64/128 픽셀 출력), 경량 팩 v2(`rig.json` + 파츠), 캐릭터 탭 ↻ 새로고침.
- 본체 쪽 변경은 작음: `pixel_frames` 인 프레임은 확대할 때 흐리게 안 함(`sprites.py`, 숨쉬기·찌부도 안 함), 플러그인 동작 `lock_ground`.
- 새 코드: `minibuddies/authoring/rig*.py`, `minibuddies/ui/editor/rig*.py`, `rigging.py`.
- 창작마당 워커(`devkit/market_worker.js`, minibuddies-market)도 맞춤: `rig/rig.json`·`rig/parts/<24자리>.png` 허용, 팩 버전 1·2, 앱 `archive.py` 와 같은 리깅 규칙(rig 플래그=rig.json 유무, 캐릭터 팩만, 파츠 최대 32, v2 는 character/meta.json 없이). 크기·경로 검사는 그대로. 2026-12-19 jhr911 계정 대시보드 편집기로 배포(버전 35a2e887), 실서버에서 리깅 v1·경량 v2 올리기·목록·받기 확인 뒤 테스트 팩 지움. 워커 배포는 대시보드 API 쓰기가 막혀(403) 편집기에 붙여 넣고 [배포] 눌러야 함.

## 2026-12-18 · 사용량 창 끌 때 버벅임

- 원인: ① pywebview 끌기 영역(`pywebview-drag-region`)은 마우스 움직일 때마다 웹→파이썬 왕복으로 창을 옮김 ② 옮기는 동안 `moved` 이벤트마다 위치 파일 저장 ③ 투명도 100% 여도 창을 계층 창(WS_EX_LAYERED)으로 둬서 웹뷰 그리기가 느림.
- 고친 곳: `claude_usage.py` — 끌기 영역을 `drg` 클래스로 바꾸고 mousedown 때 `Api.drag()` → 파이썬이 버튼 뗄 때까지 커서 따라 `SetWindowPos` 직접. 위치 저장은 0.8초 묶어서 한 번. 계층 창은 투명도 100 미만일 때만.

## 2026-12-16 · 사용량 창 Cloudflare 유료(Workers Paid) 한도

- 증상: Workers Paid 결제했는데 사용량 창이 계속 무료 한도(하루 10만 요청, D1 하루 500만 줄 등)로 % 를 냄.
- 고친 곳: `claude_usage.py` — 계정마다 `plan`(auto/paid/free). auto 면 `/accounts/{id}/subscriptions` 로 Workers Paid 인지 봄(토큰에 결제 읽기 권한 있을 때만). 카드의 '무료/유료' 버튼으로 직접 바꿀 수 있음.
- 유료 한도(한 달 포함량): Workers 요청 1000만, KV 읽기 1000만·쓰기/지우기/목록 100만, D1 읽은 줄 250억·쓴 줄 5000만·저장 5GB, DO 요청 100만. 기간은 결제 주기 시작일(모르면 1일)부터. R2 는 무료·유료 같음. 안드로이드엔 Cloudflare 칸 없음.

## 2026-12-12 · 사용량 창 Claude 숫자를 못 읽던 버그

- 증상: 사용량 창 Claude 칸이 "숫자를 못 읽었어요", 남은 줄은 "주간 · □".
- 원인: claude.ai 사용량 화면이 바뀜. 숫자 줄이 'NN% 사용됨' → 'NN%' 만 한 줄, 주간 제목이 '주간 한도' → '이번 주', 이름 줄 위에 아이콘 줄(글자 없음), 세션 아래 '현재: 5시간 중 24분' 안내 줄. 주소도 /new#settings/usage 로 넘어감.
- 고친 곳: `claude_usage.py` `parse()` · 안드로이드 `UsageActivity.parse()` — 숫자 줄은 줄 전체가 'NN%'(+사용됨)일 때만, 위로 올라가며 아이콘·숫자 섞인 줄은 건너뜀, '이번 주' 바로 아래 숫자는 이름 '주간'.
- 진단: 못 읽으면 `%APPDATA%\DesktopPet\claude_usage\last_usage_page.txt` 에 마지막 화면 글자가 남음. 화면이 또 바뀌면 그걸 보고 고칠 것.

## 2026-12-08 · 특정 PC 에서 LD 캐릭터가 안 나오던 버그

- 증상: 한 PC 에서만 LD 모음(마리안·도로시 LD, 제미니판)이 화면에 안 나옴. 펫이 꺼져 있기도 했음.
- 원인: 그 PC 설정이 `size` 702px. LD 는 meta `scale`(1.7~2.0)을 더 곱해서 한 변이 1404px 이 됨.
  `Buddy.__init__` 의 등장 위치 `random.randint(scr.left() + size, scr.right() - size)` 가 2560 폭 화면에서 빈 범위가 되어 ValueError.
  PyQt 타이머 안에서 난 오류라 캐릭터가 안 나오고 프로그램이 꺼질 수도 있음.
- 재현: 그 PC 설치 폴더의 코드·settings.json·chars meta 를 그대로 가져와 offscreen 으로 `app.add(char="marian_gem")` → 오류.
- 고친 곳 (커밋 9f824f4, 9826cd7, 배포 v26.12.08.1326)
  - `minibuddies/pets/buddy.py`: `self.S` 를 화면 높이의 95%, 화면 폭 - 8 이하로 제한. 등장 x 는 범위가 없으면 화면 가운데.
  - `minibuddies/controllers/roster.py`: `randint(scr.left(), scr.right() - b.S)` 도 음수 범위가 안 되게 막음.
- 주의: 크기 설정은 최대 800px 까지 가능하고 LD 는 거기에 배율을 곱함. 화면 폭·높이를 쓰는 `randint` 는 범위를 꼭 확인할 것.

## 2026-12-02 ~ 12-03 · LD 캐릭터 기본 규칙 (마리안 LD 기준)

- LD 는 meta.json `"stay": true` 인 캐릭터. `cycles` 에 `idle`(스파인 대기), `touch`(누르기 장면), `walk`(옆모습 걷기), `touch_rest`(대기 주기), `cycle_size.walk`(걸음 한 바퀴 길이, 셀 대비) 를 둠.
- 마리안 LD 걷기: 사용자가 준 초록 배경 영상에서 한 바퀴(2걸음)를 잘라 키잉. 반짝이·꽃잎 제거, 베일 반투명 유지, 영상 속 겹친 장면 제거 → 49장(970~1018), `cycle_size.walk` 0.5.
- PC (`minibuddies/pets`)
  - LD 는 대기·걷기만 함. `Buddy.set()` 이 다른 상태를 대기로 바꾸고, `step()` 이 단체 놀이 등이 직접 바꾼 상태도 `ld_settle()` 로 되돌림.
  - 떨어지기·던지기 없음: `fall()`·끌어서 놓기 → `ld_settle()`(그 자리 바닥에 바로 섬). 등장은 바닥에 바로 서기(`ent = "stand"`). 퇴장은 풍선·땅속 없이 사라짐. 숨바꼭질 제외.
  - 화면 끝에서 벽 타기 대신 돌아섬. 찌부·출렁임(`squash`) 없음.
  - 걷기 속도는 2틱에 정확히 한 장(`size * S / (len(walk) * 2)`) — 들쭉날쭉하면 버벅여 보임.
  - 누르면 대기 그림을 가까운 쪽으로 빨리 감아(틱당 최대 5장) 쉬는 자세에서 바로 터치 장면 시작. 터치 장면 동안엔 걷지 않음.
  - 정면 대기는 좌우 반전 안 함, 걷기 그림만 방향 따라 반전.
- 안드로이드 (`android/`)
  - `tools/prep_assets.py` 가 index.json 에 `"ld"`(idle·touch·rest·scale·walk·walkSize) 를 넣음 → `PetData.LdInfo`.
  - `Pet.kt` 의 `"ld"` 상태가 대기·걷기·터치를 모두 처리 (다른 상태는 전부 `"ld"` 로). 걷기 그림을 다 받기 전엔 안 걸음(`Sprites.hasAll`).
  - 곧 그릴 6장을 미리 풀어 둠(`ldWarm`/`Sprites.warm`) — LD 는 장이 많아 캐시에 다 안 들어감.
  - 발 높이는 대기 첫 장 기준으로 고정 (장마다 맞추면 위아래로 출렁임).
  - `CharStore.kt`: LD(`_ld` 로 끝나는 폴더)는 256px 로 줄이지 않고 최대 1024px, webp 품질 96. 표시 `@hd` 로 예전에 받은 흐린 판은 한 번 다시 받음.
