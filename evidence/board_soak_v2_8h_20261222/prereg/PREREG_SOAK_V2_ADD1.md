<!-- v2 soak 추가 등록 1: 재생 단계의 JTAG 케이블 끊김(NOTRUN)을 INFRA_RETRY 로 한 번만 다시 하는 좁은 규칙 (sub3, 2026-12-22, soak 데이터를 보기 전, soak 시작 전) -->
# PREREG SOAK_V2 ADD1: INFRA_RETRY

PREREG_SOAK_V2.md(16:40 도장)와 soak_v2.sh 는 고치지 않았습니다. 이 규칙은 사본 soak_v2r1.sh 에만 들어가며, soak 는 아직 한 번도 돌지 않았습니다(soak 데이터를 보기 전에 정함).

## 1. 더하는 이유(12-22 18:04 관측)
- v2 재생 1 차의 089_rc5_s1 이 18:04:45 에 NOTRUN 으로 끝났습니다. 창 2 의 ila.log 에 `JTAG_TARGETS localhost:3121/xilinx_tcf/Xilinx/XFL1XXADSET5A` 만 있고 ZCU104 케이블(37829A)이 없어, `ERROR: [Labtoolstcl 44-199] No matching targets found on connected servers` 로 get_hw_targets 가 실패했습니다. 다음 행부터는 정상이었습니다.
- 재생 증거 전체의 ila.log 886 개 중 2 개(replay_2ed190d1_20261217_1711, replay_278a2d1c_20261222_1610)에서 났습니다(지휘 집계).
- soak_v2.sh 는 재생 두 행이 모두 PASS 가 아니면 FAIL 이라, 창이 수백 개인 8 h 에서 칩과 무관한 이 끊김으로 FAIL 이 날 확률이 큽니다.

## 2. 규칙(judge_replay.py, soak_v2r1_lib.sh)
1. 통과하지 못한 행이 모두 NOTRUN 이고, 그 이유가 `ILA not armed window <w>` 이며, 그 창의 ila.log 에 케이블 문구가 **실행 출력으로** 있을 때만 INFRA 입니다. 케이블 문구 = 줄 맨 앞의 `CABLE_NOT_ONE pattern ...`(Tcl puts 의 출력) 또는 줄 맨 앞의 `ERROR: [Labtoolstcl 44-199] No matching targets found on connected servers`. 오류 메시지 안에 스크립트 원문으로 찍히는 `puts "CABLE_NOT_ONE ...` 는 따옴표 안이라 세지 않습니다. 허용하는 INVALID 줄은 그 NOTRUN 행에 대한 `ADD9G_INVALID control <행> not PASS` 뿐입니다.
2. INFRA 이면 INFRA_RETRY 를 1 늘리고 그 주기의 재생을 한 번 다시 합니다(출력 cycles/c<n>/replay_r1). 판정이 나온 결과(FAIL, SHORT, PASS_PARTIAL, NOJUDGE, DISAGREE), 다른 NOTRUN, 다른 INVALID, C2_PADS 실패는 다시 하지 않고 지금처럼 FAIL 입니다.
3. 다시 한 재생도 INFRA 이거나, INFRA_RETRY 가 5 를 넘으면(6 번째) FAIL 이 아니라 INCONCLUSIVE 로 끝냅니다(종료 코드 5).
4. SOAK_END 줄에 infra_retry 횟수를 적습니다. 결과를 인용할 때 이 횟수를 함께 밝힙니다.

## 3. 시험(보드 없음, PRECHECK 안에 들어 있음)
가짜 재생 출력(tests_r1/: 실제 089_rc5_s1_w2.ila.log 사본, 그 로그의 스크립트 원문 줄만 남긴 사본, 손으로 만든 RESULT_lines)으로 10 경우: 정상 -> PASS, 케이블 1 회 뒤 PASS -> PASS(1), 케이블 연속 2 회 -> INCONCLUSIVE(1), SHORT -> FAIL, 다른 이유 NOTRUN -> FAIL, 스크립트 원문만 -> FAIL, 케이블 뒤 SHORT -> FAIL(1), 다른 INVALID -> FAIL, INVALID 줄 없는 케이블 1 회 뒤 PASS -> PASS(1), 이미 5 회 뒤 케이블 -> INCONCLUSIVE.

## 4. C2 PADS 단계의 ILA·hw_server
- c2_pads.py 는 MMIO 만 쓰고 ILA 를 쓰지 않습니다. 하지만 그 실행기는 앞뒤로 pin_gate_y03.sh(pmod_health_read.tcl, Vivado 로 hw_server 에 붙어 VIO 를 읽음)와 idle_board_y03.sh(idle_read.tcl, 같은 경로)를 부릅니다. 핀 관문에는 Labtoolstcl 44-199 때 도구를 15 초 뒤 한 번 다시 부르는 재시도가 이미 있습니다(pin_gate_y03.sh 57 행). 그 재시도까지 실패하면 C2 단계는 'STOP: pin gate before' 로 끝나고, 이 규칙에서는 FAIL 입니다(규칙 2, 넓히지 않음).

## 5. 실행 조건
- 본 실행은 `bash soak_v2r1.sh` 로, 환경 변수 INFRA_MAX 를 주지 않습니다(기본 5). INFRA_MAX 는 자체 시험의 대조군에만 씁니다: INFRA_MAX=0 이면 PRECHECK 가 세 경우에서 PRE_FAIL 을 내고 SOAK_V2_PRECHECK_FAIL 로 끝남을 12-22 에 확인했습니다.
- PRECHECK(INFRA_MAX 없음): SOAK_V2_PRECHECK_PASS, R1_RULE_SELFTEST_PASS 10 of 10, MON_EVAL_SELFTEST_PASS, 보드 미접촉.
- 증거 폴더 이름: 40_BOARD_EVIDENCE_20261119/soak_v2r1_<시각>(soak_v2 와 구분).
