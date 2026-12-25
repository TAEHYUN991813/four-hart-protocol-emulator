# 교차검토: 블라인드 3 과제 4 psx_pad (sub2, 2026-12-14)

대상: 07_WT/blind3_fw_psx_pad, 브랜치 blind3/fw-psx_pad, cee3fed7 (모형 기준 0f110fed). 이 브랜치에는 커밋하지 않았습니다.
작업 산출물: GATE/drawday_v4_real_20261214/xreview_psx_pad_work/ (재실행 FST 3 개, 판정기 출력 5 개). 재실행 로그는 두 번째 PC <sim work>/trees/xr_psx_pad/{clean,host_msb,pad_ack_last}.log 에 있습니다.

**판정: PASS (다섯 항목 모두 확인)**

| 항목 | 결과 | 근거 |
|---|---|---|
| (1) 금지 경로 변경 없음 | PASS | `git diff --stat 0f110fed..cee3fed7`: 20 파일, 1208 줄 추가, 삭제·수정 0. 바뀐 경로는 firmware/psx_{host,pad}.pe, heldout/, test/fw_controls/ 뿐입니다. src, macro, gds, lef, gl, .github, info.yaml, MD5SUMS, test/test.py, test/psx_pad_model.py, test/test_psx_pad.py 는 바뀌지 않았습니다. |
| (2) 사전 등록이 첫 시뮬보다 앞섬 | PASS | prereg 커밋 59156da5 의 author·commit 시각은 모두 2026-12-14T00:40:29+09:00 (15:40:29Z) 입니다. test/sim_build 폴더가 생긴 시각(stat birth)은 00:41:18 KST (15:41:18Z) 이고, 이는 result 에 적힌 첫 실행 시작 15:41:17Z 와 맞습니다. 펌웨어 커밋 474ee0cc 은 00:47:03 입니다. |
| (3) test_psx_pad 8/8 재실행 | PASS | 두 번째 PC (taskset 8-23, 동시 make 1 개): `make -B COCOTB_TEST_MODULES=test_psx_pad` 에서 TESTS=8 PASS=8. 시험마다의 시뮬 시간(1199800, 1057820, 1903020, 755420, 1370380, 1530980, 1312100 ns)이 브랜치의 test_runs.txt 와 같습니다. |
| (4) 대조군 2 개 이상 재실행 | PASS (2/4) | psx_host_msb.pe 는 test_psx_host_digital 이 실패했습니다(ask 응답 불일치 뒤 timeout, 5556.78 us; 원래 기록과 같음). psx_pad_ack_last.pe 는 test_psx_pad_digital 이 실패했습니다("[S] 5 /ACK pulses, want 4"). 대조군 네 개 모두 깨끗한 펌웨어와 비교하면 머리 주석과 한 곳만 다릅니다(shout.lsb 를 shout 로, ACKTO 2500 을 1250 으로, ACKW 75 를 37 로, 마지막 바이트 뒤 /ACK 4 줄 추가). |
| (5) sigrok 판정과 음성 대조 3 가지 재현 | PASS | 재실행 FST 로 heldout/psx_pad_judge/judge.py 를 돌렸습니다(sigrok-cli 0.7.2, 같은 decoder 경로). clean 은 JUDGE AGREES 16/16, flip_dat(--flip 0,3,3,dat)와 flip_cmd(--flip 8,3,0,cmd)는 JUDGE DIFFERS(접근 하나씩), bug_host_msb(--range 0:2)는 JUDGE DIFFERS(CMD 80h, 두 번째 접근 없음)였습니다. 참고로 돌린 bug_pad_ack_last 는 브랜치와 같이 AGREES 였습니다(/ACK 는 바이트 판정기의 범위 밖). 다섯 verdict.txt 가 브랜치 파일과 바이트 단위로 같고, sigrok.txt 도 명령 줄의 입력 경로만 다르며 해독한 바이트는 5/5 파일에서 같습니다. |

## 참고 (판정에 영향 없음)

- 재실행 첫 시도에서 `COCOTB_TEST_MODULES` 를 환경 변수로 넘겼더니 test/Makefile 의 `COCOTB_TEST_MODULES = test` 대입이 이를 덮어써 test.py 가 돌았습니다. make 인자로 넘겨 다시 돌렸습니다. result 의 test_runs.txt 머리글도 make 인자 형식이라 브랜치 쪽 실행과는 맞습니다.
- 판정기 음성 대조의 bug_pad_ack_last 가 AGREES 인 것은 result 에 이미 적힌 범위 한계이고, 그 버그는 시험 모형이 잡았습니다(위 (4)).
