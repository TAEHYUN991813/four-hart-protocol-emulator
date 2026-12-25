# SPWLOOP 보드 결과(비트 2d74296b, RTL 66bc7ba3, 펌웨어 spw_pb.pe 수정안 A: .pe sha256 b72295f0…, 올린 .mem sha256 ab63bd70…(644 words, hart1 512)), 결과만 (sub2, 기록 2026-11-28 01:59:47)
- 실행 2026-11-28 01:57~01:59, 증거 40_BOARD_EVIDENCE_20261119/spwloop_2d74296b_20261128_0157. 예측: PREDICTION_PATH1_fixA.md(18:10:08), PREDICTION_E1B_960b421b.md(17:54:08). 보드 차이: BOARD_DIFFERENCES_spwloop.md(결과 전 기록).
- 보드 상태: PL 65.9~66.0 C, guard 새 DOWN 없음, pin gate 앞뒤 GATE_OK(마스크 안 변화만), restore 는 RESTORE_NO_MMIO 다음 쉼 비트(PYNQ).

| 판정 | xsim 예측(fixA) | xsim 결과(fixA) | 보드 | 예측과 |
|---|---|---|---|---|
| L1 (TEST 0~3) | Run | Run 60.0 us | Run, 네 번 모두(PS 폴링 0.4 ms) | 같음 |
| C1 (TEST 0) | MATCH, NERR 0 | MATCH 288/288 | MATCH 208/208, EOP 8/8, NERR 0, 상대 오류 0 | 같음(문자 수는 데이터 차이, 차이표 4) |
| F1 (TEST 1) | HELD_OK, F1b MATCH | HELD_OK, 201/201 | HELD_OK(state 5, NERR 0, 상대 credit 오류 0), F1b MATCH 201/201 | 같음 |
| E1 (TEST 2, 원 판정) | DIFF(LERR 0x02) | DIFF, LERR 0x02, 상대 par 1 | DIFF: NERR 0 -> 1, LERR 0x10(ESC 오류), 다시 Run, 이어 C1 MATCH 208/208; 상대 disc 1 | 판정(DIFF)은 같음, LERR 은 다름(0x02 -> 0x10). 차이표 6 에서 위상에 달린 값으로 미리 적음 |
| E1b (TEST 3) | PASS(LERR 0x20) | PASS, 상대 disc 1 | PARITY_SEEN_RELINKED: NERR 0 -> 1, LERR 0x20, 다시 Run, 이어 C1 MATCH 208/208; 상대 par 1 | 같음 |

- 상대 오류 칸(기록만): E1 은 보드 disc 1 / xsim par 1, E1b 는 보드 par 1 / xsim disc 1 로, 두 경우 모두 xsim 과 반대였습니다. 원인은 확인하지 않았습니다(앞의 '상대 parity 원인 미확인' 과 같은 미해결).
- ILA: 이번 실행에서는 ILA 캡처를 하지 않았습니다(판정에 쓰지 않음, 차이표 9).

> 상대 parity/disc 원인 미확인(덧붙임 2026-11-28 02:00:49, sub2): 보드 SPWLOOP(2d74296b)에서 상대의 셈이 xsim 과 반대로 나왔습니다. E1 은 보드 disc 1, xsim par 1 이고, E1b 는 보드 par 1, xsim disc 1 입니다. 이 반대도 원인을 확인하지 않았습니다.
