# pixelbanana (가져온 코드)

- 원본: https://github.com/pkid9212/pixelbanana-skills (MIT, `LICENSE` 참고). 가져온 커밋은 `UPSTREAM_COMMIT`.
- 제작 에디터의 '도트 만들기' 탭이 이 도구들을 따로 된 파이썬으로 실행함 (`minibuddies/authoring/pixel_dot.py`).
- 가져온 것: `pixelbanana/lab` 전체(테스트 출력 `Test/` 빼고), `pixelbanana-anim/lab/tools/anim.py`.
- 바꾼 곳: `anim.py` 의 `WORK` 가 환경 변수 `PIXELBANANA_ANIM_WORK` 를 따르게 한 한 줄뿐.
- 필요한 부품: numpy, pillow, scipy (펫이 처음 쓸 때 설치 버튼으로 깔아 줌).
- 원본을 새로 가져올 때는 위 한 줄만 다시 고치면 됨.
