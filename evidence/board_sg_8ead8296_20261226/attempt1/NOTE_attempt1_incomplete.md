<!-- sigrok 재생의 첫 시도가 도구 오류로 미완료로 끝난 기록과, 등록 규칙에 따른 한 번의 재시도 결정 -->
# 첫 시도: NOT_PASS (2회차 미완료), 이유는 도구 오류 (2026-12-26 05:56:22 에 적음)

- 1회차(05:06:14 ~ 05:31:58): `NEWFW_RUN PASS fail [] incomplete [] invalid []`
- 2회차(05:31:58 ~ 05:55:26): `NEWFW_RUN INCOMPLETE fail [] incomplete ['sg_dsi'] invalid []`. 나머지 19 행은 PASS, 대조군은 모두 규칙대로입니다.
- 이유: `run2/03_logs/sg_dsi_w0.ila.try1.log` 의 `ERROR: [Labtools 27-3733] Error during cs_server initialization` 과 `connect_hw_server failed`(05:46:20). ILA 가 무장되지 않아 그 행은 재지 못했습니다(NOTRUN). 칩의 출력이 틀린 행은 없습니다.
- 규칙: 등록문의 판정은 board1, board_newfw_v4 를 거쳐 `J/GATE/v2_20261220/board_newfw/PREREG_board_newfw.md` 89 행을 따릅니다: "이유가 ILA 무장, 케이블, cs_server 같은 도구 오류일 때만 전체를 한 번 더 돌리고, 재시도 횟수를 결과와 함께 적습니다. 두 번째도 INCOMPLETE 이면 멈춥니다."
- 결정: 같은 등록 파일과 같은 실행기로 전체(두 실행)를 한 번 더 돌립니다. 결과가 무엇이든 이 첫 시도를 함께 적습니다.
