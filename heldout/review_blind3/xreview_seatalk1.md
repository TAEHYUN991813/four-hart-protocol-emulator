# 교차검토: 블라인드 3 과제 3 seatalk1 (결과 pass)

검토: Jane_sub3, 2026-12-14
대상: 작업 트리 07_WT/blind3_fw_seatalk1, 브랜치 blind3/fw-seatalk1, d7960686, 모형 기준 b79f0eba
이 브랜치에는 커밋하지 않았습니다.

## 판정 요약

| 항목 | 판정 | 근거 |
|---|---|---|
| (1) 금지 경로와 모형 변경 0 | 통과 | `git diff --shortstat rtl-freeze-v1..d7960686 -- src macro info.yaml` 가 비어 있습니다.<br>b79f0eba..d7960686 에서 test/seatalk1_model.py, test/test_seatalk1_tx.py, test/test_seatalk1_rx.py 는 바뀌지 않았습니다.<br>더해진 파일은 firmware, heldout 3 개, test/fw_controls(대조군 5 개와 실행 스크립트 2 개), test/seatalk1_sigrok_judge.py, evidence 묶음입니다. |
| (2) prereg(90618c21)가 첫 시뮬보다 앞 | 통과 | 90618c21 커밋 시각은 00:27:40 +0900 입니다.<br>이 트리에서 가장 이른 sim_build 는 _run_a/sim_build 이고, 생성 시각이 00:29:05 +0900 로 약 1.5 분 뒤입니다. |
| (3) tx 4/4, rx 3/3 재실행 | 통과(tx 4/4, rx 3/3) | 1 차(모듈 단위): tx_datagrams, tx_wait_idle, rx_datagrams, rx_cancel PASS. 이때 tx_collision, tx_errors, rx_rate 는 제 스크립트의 `timeout 5400` 이 시뮬레이터를 끊어 FAIL 로 찍혔습니다(로그 끝 `make: *** ... Terminated`, 펌웨어 원인 아님).<br>2 차(시험 단위, 제한 없음, `xr_seatalk1_b.sh`): tx_collision PASS(1347 s), tx_errors PASS(367 s), rx_rate PASS(775 s).<br>모듈 하나를 통째로 돌리면 두 번째 PC 에서 5,400 s 를 넘습니다. |
| (4) 대조군 5 개 중 2 개 이상 재실행 | 통과(3/3) | idle10 -> tx_wait_idle 실패 "(0, [160, 1])" (839 s).<br>cmdbit_all -> tx_datagrams 실패 "30: line carried [('0x30', 1), ('0x0', 1), ('0x8', 1)]" (599 s).<br>msb_first -> rx_datagrams 실패 "host got 15 of 17 bytes" (2775 s).<br>세 메시지 모두 evidence/.../controls.txt 와 같습니다. |
| (5) sigrok uart 9 bit 판정과 음성 대조 3 가지 | 통과(3 가지 모두 재현) | 아래 절을 봅니다. |
| (6) failures 2 행 | 판정은 유효합니다. 시험은 원문보다 1 bit 엄격합니다. | 아래 절을 봅니다. |

재실행 환경과 기록 위치는 다음과 같습니다.
- 대상: 두 번째 PC, `git archive d7960686` 사본
- 실행 조건: 실행 하나에 코어 하나, nice 19. tx 와 cmdbit_all 은 sigrok 판정용으로 덤프를 남기고, 나머지는 NODUMP 입니다.
- 로그: `<sim work>/runs/xr_seatalk1_20261214/`
- 스크립트: `<sim work>/runner/xr_seatalk1.sh`

## (5) sigrok 판정 재현

디코더는 judge_rules 가 정한 libsigrokdecode 71f4514 입니다.
명령: `sigrok-cli -I vcd -i p0.vcd -P uart:rx=p0:baudrate=4800:data_bits=9:parity=none:bit_order=lsb-first -A uart=rx-data:rx-warnings`

| 대조 | 입력 | 결과 |
|---|---|---|
| clean | 커밋된 evidence/.../clean/p0.vcd | 20 자 모두 기대값과 같습니다(MATCH). |
| flip(음성 대조 2) | 커밋된 evidence/.../flip/p0.vcd | 6 번째 문자가 000 대신 001 로 읽혀 DIFFER 입니다. 판정기가 비트 하나의 차이를 잡습니다. |
| clean, 새 실행 | 재실행 tx.fst(57,532,980 ns 까지, datagrams 시험 구간) | 20 자 모두 같습니다(MATCH). 커밋된 증거와 같은 값입니다. |
| cmdbit_all(음성 대조 3) | 재실행 ctl_cmdbit_all.fst | 130 100 108 세 문자만 읽혀 DIFFER 입니다. 두 번째와 세 번째 문자에 명령 비트가 켜진 것을 판정기가 잡습니다. 커밋된 증거와 같습니다. |

## (6) failures_seatalk1.md 2 행

- 모형의 "9.5 bit gap" 은 정지 비트 뒤에 붙습니다(seatalk1_model.talk 의 gaps). 그래서 선이 +12V 로 있는 시간은 10.5 bit 입니다.
- 원문 Part 1 의 정의("idle (+12V for at least 10/4800 seconds)")로는 이 구간이 이미 idle 이므로, 원문은 여기서 송신을 허용합니다.
- 시험 test_seatalk1_tx_wait_idle 은 이 구간에서 송신을 금지합니다. 원문대로 10.0 bit idle 직후에 보내는 펌웨어는 이 시험에서 FAIL 합니다. 즉 이 시험은 원문보다 1 bit 엄격합니다.
- 펌웨어의 11 + W bit 대기(정지 비트 뒤 10 + W)는 계약 하한 "at least 10 + W" 보다 길고, 시험 상한 12 + W 안에 있습니다. 원문도 더 긴 대기를 허용합니다("longer ... idle-bus-waiting-time"). 따라서 이번 pass 판정은 유효합니다.
- 다만 시험이 원문의 10 bit 경계를 정확히 재지 못합니다. 모형 작성자에게 gap 을 8.5 로 바꾸는 정정을 권고합니다. 그러면 실제 idle 이 9.5 bit 가 되어, 원문의 경계 바로 아래를 잽니다. 이 정정은 모형 변경이므로 실패 표 기록과 단독 커밋 절차를 따라야 합니다.

## waitp.to 재무장(failures 1 행)

pocsag 의 블랙박스 발견과 같은 사안입니다. docs/cec.md 28 행에만 적혀 있고, architecture.md, isa3.md, pblock.md 의 명령 설명에는 빠져 있습니다. 상세는 xreview_pocsag.md (5) 를 봅니다.
