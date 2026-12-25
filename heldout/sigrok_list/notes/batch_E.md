<!-- 묶음 E(지금 있는 행의 조건 1~5 확인과 iec 판정)를 하며 본 문제와 공용 도구에 대한 메모 (sub3 하위, 2026-12-26) -->
# 묶음 E 메모

- 결과: `EXISTING_rows.md`(지금 있는 29 행 + 도구 2 행), `notes/iec.md`(iec: run_row PASS, judge_row AGREES, 오류 사본 FAIL).
- run_row.sh, judge_row.py: 고칠 문제를 찾지 못했습니다. iec 는 첫 실행에서 그대로 돌았습니다.
- 계획 4 절의 (R) 정의와 기록의 차이: 계획은 (R) 을 "v4 재생에서 보드 캡처가 같은 디코더로 같은 값을 읽은 행" 이라 적었으나, v4 B 단계(129 run)에 없는 행과 보드에서 own 판정(`sigrok=none`)만 받은 행이 있습니다. dali, i2s, ir_nec, ir_rc5, ir_rc6, morse, pwm, qi, rc_encode, rgb_led_ws281x, spdif, wiegand 는 v4 보드에서 sigrok 판정 줄이 하나도 없습니다(rest1·rest2 의 재생은 모두 own 판정). 이 행들의 (R) 은 시뮬 VCD 디코드(GATE/allproto_board_20261216/expect)뿐입니다.
- pwm: `expect/101_servo.json` 의 `decoded` 가 빈 목록입니다. sigrok `pwm` 이 시뮬 VCD 에서 아무것도 내지 않았으므로 (2) 를 없음으로 적었습니다. 계획 4 절 18 행 "된다" 예측과 다릅니다.
- ook: 기록상 칩이 선을 구동하지 않습니다(plan.tsv 26 행, edge_rx.pe 는 수신만). 계획 4 절 16 행이 "조건 1 확인 필요" 로 둔 것의 답은 "없음" 입니다.
- (4) 를 찾은 곳은 `test/controls*.sh`(펌웨어 줄만), `test/fw_controls/`, `firmware/*_bug*.pe`, `evidence/controls_e80d7aa8_20261225/controls.tsv`, `docs/flexibility.md`, `heldout/` 입니다. RTL 대조군은 세지 않았습니다.
