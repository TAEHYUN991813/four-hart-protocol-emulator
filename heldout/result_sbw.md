# 결과: 블라인드 3 차 과제 5, sbw (TI Spy-Bi-Wire master 펌웨어)

사전 등록: heldout/prereg_sbw.md (커밋 2c63f635, 첫 시뮬레이션 전). 원문 SLAU320AJ 2.2.3, 2.3.1.1.
docs/su.md 는 동결 전에 docs/pblock.md 로 이름이 바뀌었습니다(이 과제에서는 Protocol Block 을 쓰지 않았습니다).

| Started (UTC) | First passing test (UTC) | Ended (UTC) | Time taken | Firmware words | Setting bytes | External judge | Tests / firmware controls | What the chip could not do | Outcome |
|---|---|---|---|---|---|---|---|---|---|
| 2026-12-13T15:32:49Z | 2026-12-13T15:39:15Z (첫 실행, 15:36:27Z 시작, 5 시험 모두 통과) | 2026-12-13T15:44:26Z | 0 h 12 min | 169 | 0 | none (judge_rules_blind3.md, no decoder) | test_sbw 5/5 통과; 심은 버그 대조군 3/3 이 지정 시험에서 실패; 깨끗한 사본 5/5 통과 | 없음 | pass |

## 시험 (firmware/sbw.pe, `make -B COCOTB_TEST_MODULES=test_sbw NODUMP=1`, Icarus, RTL)

| 시험 | 결과 | 측정값 |
|---|---|---|
| test_sbw_entry_id | PASS | JTAG ID 0x91 두 번, 36 triplet, SBWTCK low 최장 0.24 us |
| test_sbw_dr_shift | PASS | 0x55AA, 0x158B, 0xA55AA, 0x12568 (그림 2-4, 2-5) |
| test_sbw_tclk | PASS | TCLK 기록 0,1,0,1,0,1 |
| test_sbw_exit_reentry | PASS | EXIT 뒤 135.7 us low 후 A0, 재진입 |
| test_sbw_timing | PASS | 722 triplet / 4672 us, SBWTCK low 최장 0.240 us (7 us 한계의 1/29) |

로그: evidence/blind3_sbw_20261214/run1_clean.log

## 심은 버그 대조군 (test/fw_controls/, SBW_FW 로 지정)

| 파일 | 바꾼 것 | 지정 시험 | 결과 |
|---|---|---|---|
| sbw_bug_tmsldh.pe | TMS slot low 구간의 `high DIO` 제거(TMSLDH 누락) | test_sbw_tclk | FAIL (TMS slots [7, 22, 24, 26] ... TMSLDH, 2.2.3.5.1) |
| sbw_bug_dr20order.pe | DR20 회신의 15..8 과 7..0 바이트 순서 교환 | test_sbw_dr_shift | FAIL (0xaaa55, 0x16825) |
| sbw_bug_exit80us.pe | EXIT 의 low 를 3000 tick 에서 2000 tick(80 us)으로 | test_sbw_exit_reentry | FAIL (A0 after 97.7 us) |

깨끗한 사본(firmware/sbw.pe)은 같은 세 시험을 포함해 5/5 통과(위 표).

## 경계 시험 (evidence/blind3_sbw_20261214/boundary_fw/, 결과 controls_boundary_summary.txt)

| 사본 | 바꾼 것 | 시험 | 결과 | 읽은 것 |
|---|---|---|---|---|
| bnd_shin0 | TDO slot 하강 뒤 shin 까지 nop 0 | test_sbw_dr_shift | FAIL (ID 255) | 동기화기 지연 전에 읽음 |
| bnd_shin1 | nop 1 | test_sbw_dr_shift | FAIL (ID 255) | 같음 |
| bnd_shin2 | nop 2 | test_sbw_dr_shift | PASS | 하한 |
| bnd_shin3 | nop 3 | test_sbw_dr_shift | PASS | |
| (본 펌웨어) | nop 4 | 전체 | PASS | 하한보다 2 tick(80 ns) 여유 |
| bnd_exit2490 | EXIT low 2490 tick(99.6 us) | test_sbw_exit_reentry | PASS | 시험은 호스트가 A0 을 읽은 시각으로 재므로 FIFO 폴링 지연(약 18 us, 대조군의 80 us -> 97.7 us)이 더해짐 |
| bnd_exit2510 | 2510 tick(100.4 us) | test_sbw_exit_reentry | PASS | 본 펌웨어는 3000 tick(120 us)로 원문 100 us 에 20 us 여유 |

TDO 읽기 하한(nop 2)은 사전 등록 예상(대략 3 tick)과 1 tick 차이였습니다. 100 us 경계는 시험이 펌웨어 내부 low 시간을
직접 재지 않아서 이 시험으로는 날카롭게 잡히지 않습니다(펌웨어 자체는 120 us 를 둡니다).

## 사전 등록 대비

- 예상: 전체 5 시험 통과 75 %, word 130~180. 결과: 첫 실행에 5/5, 169 word, 펌웨어 수정 0 회.
- 안 A(소프트웨어 bit-bang, 서브루틴 `trip` 하나)로 끝났고 안 B(Protocol Block)는 검토하지 않았습니다.
- 모형과 원문이 다르다고 본 곳은 없어서 heldout/failures_sbw.md 는 만들지 않았습니다.

## 칩이 못 한 것

없습니다. 다만 비트율은 triplet 당 약 0.8 us(약 1.2 MHz 급 TCK)로, 원문 SBW 의 최대 클록보다 느린 소프트웨어 구현입니다.
시험과 원문 규칙(7 us, TMSLDH, 100 us) 안에서는 제약이 되지 않습니다.

`git diff --shortstat rtl-freeze-v1..HEAD -- src macro info.yaml`: 비어 있음(커밋마다 확인).
