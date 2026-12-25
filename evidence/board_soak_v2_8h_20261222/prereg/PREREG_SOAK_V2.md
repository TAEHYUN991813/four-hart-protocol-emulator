<!-- v2 비트 soak 사전 등록: 비트·주기·판정·정지 규칙·예측을 보드 실행 전에 고정 (sub3, 2026-12-22) -->
# PREREG SOAK_V2: v2 비트 장시간 시험

작성 sub3, 2026-12-22. 실행은 지휘가 재생 -> C1 -> I2C 시험 뒤에 겁니다. 이 문서와 SHA256SUMS_soak_v2.txt 의 파일은 도장 뒤 바꾸지 않습니다.

## 1. 쓰는 비트(모두 y03 허용 목록, GATE/v2_20261220/zcu104_g_y03/allow_md5.txt)
- b9921653: 02_FPGA_BUILD/zcu104_demo_v2c1c2_886ffd37_y03_20261222/zcu104_demo_e3_strip.bit (v2 칩, C2 PADS 시험), BIT_ACCEPTED 있음
- 278a2d1c: 02_FPGA_BUILD/zcu104_allproto_play256k_rep_noY72_v2c1c2_886ffd37_y03_20261222/zcu104_demo_y03_strip.bit (v2 재생기), BIT_ACCEPTED 있음
- a6a5d931: health_y03/health_pd.bit (쉼 비트), 시작·끝·정지 때 idle_board_y03.sh 로 적재
- 핀 관문 비트(health_pu/pd)는 각 실행기 안의 pin_gate_y03.sh 가 올립니다.

## 2. 주기와 판정
- 주기 c: (1) C2 PADS: run_c2_pads_soak.sh(run_c2_pads_y03.sh 와 출력 폴더 한 줄만 다른 사본) b9921653. 통과 = 출력에 "C2_PADS PASS", "PIN_GATE_AFTER changed"·"STOP" 없음. (2) 재생: run_replay_v2_y03.sh, ROWS=v2g_055_000_rows.tsv, 278a2d1c. 통과 = RESULT_lines 에서 055_jtag_idcode 와 000_abz 가 모두 PASS, INVALID 없음.
- 기간: 시작부터 8 시간(SOAK_HOURS=8). 8 시간이 지난 뒤 처음 끝나는 주기 경계에서 멈춥니다.
- 판정: 8 시간 동안 모든 주기가 통과하고 정지 규칙이 한 번도 걸리지 않으면 PASS. 처음으로 통과하지 못한 주기에서 멈추고 FAIL(무엇이 어느 주기에서 어긋났는지 기록). 정지 규칙에 걸리면 STOP(이유). 시작 전 기준 읽기가 정지 규칙에 걸리면 NOT_STARTED(보드 시험 없음).

## 3. 정지 규칙(30 초마다 보드 한 줄, mon_eval.py)
- OVERCURRENT: VCCINT(hwmon0 curr2_input) > 8,000 mA
- STATUS: hwmon0 의 *alarm 파일 중 0 이 아닌 것이 하나라도 있음
- OVERTEMP: AMS ps 또는 pl >= 85.0 C
- PL_STATE: fpga_manager 상태가 operating 이 아님
- HWMON: hwmon0 이름이 시작 때와 다름
- LINK: 보드가 3 번 연속(90 초) 답하지 않음
- 걸리면: STOP 파일, 돌던 단계의 프로세스 그룹 종료, 5 초 뒤 쉼 비트(idle_board_y03.sh), 쉼 비트 뒤 한 번 더 읽어 기록.

## 4. 예측
- P1: 판정 PASS(8 시간, 정지 0).
- P2: VCCINT 최대 5,500 mA 미만(12-22 실측: b9921653 4.375 A 최대 4.88 A, 278a2d1c 4.25 A, 쉼 4.1 A).
- P3: PL 온도 최대 70 C 미만(12-22 실측 PL 45 C).
- P4: 주기마다 C2 PADS 판정 줄과 055·000 재생 판정이 12-22 16:04 기록과 같은 PASS.

## 5. 볼 수 없는 것
- 실리콘의 전원·온도 변동: FPGA 에뮬레이션입니다.
- 손상된 PL 구역(행 4·5): 이 비트들은 정상 구역(Y0~Y3)에만 배치되어 있어 그 구역은 시험하지 않습니다.
- 상대 장치와의 장시간 상호작용: 055·000 은 재생기 입력이고, C2 PADS 는 칩 핀 자가 시험입니다. F446·KD240 은 쓰지 않습니다.

## 6. 사전 검사(보드 미접촉, 12-22)
- `PRECHECK_ONLY=1 bash soak_v2.sh`: 허용 목록 3 비트 ALLOW_OK, BIT_ACCEPTED 2 개, C2·재생 실행기 PRECHECK_PASS, 정지 규칙 자체 시험(정상 1, 정지 6, 경계 8,000 mA 통과 1) PASS, SOAK_V2_PRECHECK_PASS.
- 단계 종료 방식(setsid + kill -- -pgid) 가짜 단계 시험: 그룹 종료, 자식 EXIT trap 실행, 남는 프로세스 0.

## 7. 실행
- `bash GATE/v2_20261220/soak_v2/soak_v2.sh` (run_in_background 권장). 증거 40_BOARD_EVIDENCE_20261119/soak_v2_<시각>/(steps.log, mon.txt, cycles/).
- 잠금 /tmp/jane_zcu104_soak.lock, 소유 표지 /tmp/jane_zcu104.owner.
