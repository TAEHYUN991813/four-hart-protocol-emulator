# 교차검토 겸 재실행: 블라인드 3 과제 rcmm (sub2, 2026-12-14)

대상: 07_WT/blind3_fw_rcmm, 브랜치 blind3/fw-rcmm, HEAD 93ba7d0a 입니다. 정정 모형의 기준은 988e087d 입니다.
브랜치에는 커밋하지 않았습니다. 작업 산출물은 heldout/review_blind3/rcmm_judge_work/ 에 두었습니다(포락선 도구 envelope.py, 깨끗한 포락선 clean_env.vcd, IRMP 상수로 만든 양성 대조 irmp_timing_posctl.vcd).
재실행 로그는 두 번째 PC <sim work>/trees/xr_rcmm/{main,c_40khz,c_nogap,c_swap_tx,c_swap_rx}.log 에 있습니다.

**판정: (1)~(4) 모두 PASS, 외부 판정기는 none.** 대조군 셋이 모두 지정 시험에서 실패했으므로, 보류할 경우(대조군이 지정 시험을 통과하는 경우)는 없었습니다.

| 항목 | 결과 | 근거 |
|---|---|---|
| (1) 금지 경로와 모형 변경 | PASS | `git diff --name-status c65265b3..93ba7d0a -- test src macro info.yaml MD5SUMS docs .github` 를 보면, 추가는 test/fw_controls 의 .pe 3 개이고 수정은 test/test_rcmm.py 하나뿐입니다. 이 수정이 정정 단독 커밋 858a0ace 이고, patch-id 가 988e087d 와 같습니다(56123465bc77). src, macro, info.yaml, MD5SUMS, test/test.py, rcmm 모형 파일은 바뀌지 않았습니다. |
| (2) prereg 순서 | PASS | prereg 커밋 d2b3bacb 의 시각은 01:23:19 KST 입니다(파일 안 시각 01:23:00 KST). 작업 트리에서 추적되지 않는 첫 시뮬 산출물인 test/sim_build 는 01:24:04 KST 에 생겼습니다. 01:19:53 의 results.xml 들은 git 에 들어 있는 옛 evidence 이고, worktree 를 만든 시각(01:19:52)에 함께 checkout 되었습니다. 그 밖의 산출물(tb.fst 02:32, results.xml 02:40)은 모두 더 늦습니다. |
| (3) test_rcmm 재실행 | 5/5 PASS | `make -B NODUMP=1 COCOTB_TEST_MODULES=test_rcmm` (두 번째 PC, taskset 8-23). model, tx, tx_args, rx, rx_boundary 가 모두 통과했습니다. 송신 측정값은 carrier 27.760 us, duty 25.1 %, gaps 3504 / 3492 us 이고, result_rcmm.md 에 적힌 값과 같습니다. |
| (4) 대조군 | 3/3 지정 시험 실패 | 40khz 는 test_rcmm_tx 에서 `ModelError: carrier period 25.000 us at 1015.6 us, want 27.78 +- 1 %` 로 실패했습니다. nogap 은 test_rcmm_rx_boundary 에서 `AssertionError: ('space between 01 and 10', [176, 12, 2, 0], None)` 로 실패했습니다. 두 결과 모두 브랜치 기록(carrier 25.000 us, 01+85 us 열을 보고함)과 같습니다. swap 은 test_rcmm_tx 와 test_rcmm_rx 에서 모두 실패했습니다. tx 는 첫 메시지를 0x941 이 아니라 1666(0x682)으로 보냈고(`AssertionError: [(12, 1666, ...), (24, 851978, ...), (12, 4095, ...)]`), rx 는 0x941 을 0x682 로 읽었습니다(`AssertionError: ('0x941', 12, [176, 12, 6, 130], (12, 2369))`). 0x682 는 0x941 의 01 과 10 을 맞바꾼 값입니다. |
| (5) 외부 판정기 ir_irmp | none | 아래 절에 이유를 적었습니다. 판정기가 시험과 어긋난 것이 아니라, 깨끗한 대조에서 칩 신호를 RC-MM 으로 해독하지 못한 것입니다. |

## 외부 판정기가 none 인 이유

지휘가 고정 커밋 71f45144 의 irmp 소스로 빌드한 <tools>/lib/libirmp.so(md5 3e4ecffc…)를 `LD_LIBRARY_PATH=<tools>/lib` 로 넣으면, sigrok 의 ir_irmp 디코더가 이제 불러집니다. judge_rules_blind3.md 21 행의 조건대로 먼저 깨끗한 대조(통과 실행의 P0 VCD, evidence/blind3_rcmm_20261214/judge_clean_p0.vcd)를 넣었습니다.

1. **원본 P0 를 그대로 넣었을 때:** 출력이 없었습니다(active-high, active-low 모두 0 건). P0 는 반송파(27.76 us 주기, high 7 us)가 실린 신호이고, ir_irmp 는 반송파를 걷어낸 신호를 20 kHz(50 us)마다 표본으로 읽기 때문입니다.
2. **포락선으로 바꿨을 때:** envelope.py 로 반송파를 걷어내 clean_env.vcd 를 만들었습니다. 시각 0 의 high 는 버렸고, 각 mark 는 마지막 상승 시각에 반송파 한 주기를 더한 시각에 끝냅니다. 측정한 mark 폭은 416.4 us 와 166.6 us, space 는 277.6 / 444.1 / 610.7 us 이므로 SB-Projects RC-MM 원문(머리 416.7 / 277.8 us, pulse 166.7 us, space 277.8 / 444.4 / 611.1 / 777.8 us)과 맞습니다.
   - `sigrok-cli -I vcd:downsample=20000 -i clean_env.vcd -P ir_irmp` (active-high): `Protocol: A1TVBOX (32), Address 0x00a6, Command: 0x0008` 로 다른 프로토콜로 잘못 읽었습니다.
   - 극성을 반전한 active-low: `RCMM32, Address 0x0010` 이 나왔고, 이 값은 시험이 보낸 메시지와 맞지 않습니다.
3. **라이브러리 자체가 동작하는지 본 양성 대조:** IRMP 자신의 상수로 RCMM12 0x5A3 을 만든 irmp_timing_posctl.vcd 를 같은 명령으로 넣으면 `RCMM12 (38), Address 0x0005, Command: 0x00a3` 으로 바르게 읽습니다.
4. **원인:** 고정 커밋의 irmpprotocols.h(932 행부터)에 적힌 RCMM 은 Fujitsu-Siemens(Activy) 변형입니다. 머리 pulse 500 us, pause 220 us, bit pulse 230 us, pause 220 / 370 / 540 / 720 us 이고, 허용 오차는 ±5 % 에 표본 ±1 개입니다(F_INTERRUPTS 20000). 따라서 머리 pulse 는 약 450 ~ 550 us 만 받으며, 원문 RC-MM 의 416.7 us 머리는 이 범위 밖입니다. irmpconfig.h 108 행에서 IRMP_SUPPORT_RCMM_PROTOCOL 은 1 로 켜져 있습니다.

깨끗한 대조 ①이 기대값으로 해독되지 않았으므로, judge_rules 29 ~ 35 행에 따라 판정기는 none 이고 음성 대조 ②(신호를 바꾼 사본)와 ③(버그를 심은 펌웨어)은 돌리지 않았습니다. 판정기를 맞추려고 IRMP 상수를 고치는 것은 고정 커밋을 벗어나므로 하지 않았습니다.

## 실행상 메모

- 처음 실행 스크립트(xr_run.sh)에서 swap 대조군의 FILTER `test_rcmm_tx$|test_rcmm_rx$` 는 make 를 거치며 `|` 가 빠져 `test_rcmm_txtest_rcmm_rx$` 가 되었고, 시험 0 건으로 끝났습니다(rc=0, "No tests left after filtering"). 그래서 xr_swap.sh 로 tx 와 rx 를 따로 다시 돌렸습니다.
- 처음 실행에서 main 과 대조군 사슬이 동시에 돌아, 동시 make 1 개 규칙을 어겼습니다. swap 재실행은 main 의 vvp 가 끝난 뒤에 시작하도록 했습니다.
