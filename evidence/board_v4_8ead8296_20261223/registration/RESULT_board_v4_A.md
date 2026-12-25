<!-- v4 재생기 비트(8ead8296)의 보드 A 단계 결과 초안: 1 차 FAIL 과 원인, 기대값을 바꾼 내용, 2 차 PASS, B 단계 결과(재실행 자리) (sub3, 2026-12-23) -->
# v4 보드 시험 결과: A 단계

**판정: 2 차 시도가 등록 기준(PREREG_board_v4 6 절, ADD1)으로 PASS 입니다.** 두 실행 모두 PASS 였습니다. 1 차 시도는 FAIL 이고, 그 결과도 그대로 공개합니다.

- 비트: 재생기 y03 비트, md5 8ead829630165cd6dbc4a3b185615acc. 칩 소스 a637e2c4(src 8c316b21)이고, 적재한 칩의 RTL_REV 는 0x10 입니다(`rtl_rev.txt`).
- FPGA 에뮬레이션입니다. 실리콘의 타이밍, 전원, 온도 변동은 보지 못합니다.

## 1. 1 차 시도: FAIL (12-23 07:24~07:39)
- 증거: `40_BOARD_EVIDENCE_20261119/board_v4_8ead8296_A_20261223_0724/run1`. run 1 에서 멈췄고 run 2 는 돌지 않았습니다.
- `V4_RUN FAIL fail ['v4_pel_host']`. v4_pel_host 는 `states=771/780 judged=11759 mismatch=113` 이고, 첫 불일치는 clock 211,794 입니다. 055_jtag_idcode, 000_abz, v4_pel_rate, v4_dummy 는 PASS 였고, 음성 대조 여섯 개는 등록대로였습니다.
- 원인: 기대값을 만든 RTL 시뮬의 지연 모형이 비트와 달랐습니다. 다른 값은 두 `dlyr.cal` 읽기뿐입니다. 보드는 core 0, core 1 모두 46(0x2E, NT)을 읽었고, 시뮬은 153 을 읽었습니다. `src/pe_dly.v` 279~287 행에서 `SYNTHESIS` 가 정의되면(Vivado 합성) 지연 칸이 전선이 되어 cal 이 NT 로 읽힙니다. 정의가 없는 RTL 시뮬은 칸마다 770 ps 지연을 둡니다. 등록 때의 시뮬에는 `SYNTHESIS` 가 없었습니다. 칩 출력이 RTL 과 다른 것이 아니라, 기대값 쪽의 모형 문제입니다.

## 2. 바꾼 것 (ADD1, 2 차 시작 전 08:05 도장)
- 기대값을 같은 트리와 같은 도구로, `-DSYNTHESIS` 만 더한 RTL 시뮬에서 다시 만들었습니다. 행을 자르거나 읽기를 판정에서 빼지 않았습니다.
- 옛 기대값과의 차이:
  - v4_pel_rate: 6,421 단계 중 차이 0
  - v4_dummy: 9,027 단계 중 차이 0
  - v4_pel_host: 두 dlyr.cal 응답 구간의 720 clock 에서 비트 0x100 하나만 다름. 나머지 213,400 clock 은 같음
  - 입력 음성 재생표 세 개는 바이트가 같음
- `SYNTHESIS` 를 보는 곳은 src 와 macro 를 합쳐 다섯 곳이고, 동작에 닿는 것은 지연 칸 하나입니다.
- 시험 사본의 한 줄: `test/test_pel.py` 492 행의 단언은 RTL 지연 모형의 cal 값({153, 154})을 요구합니다. 그래서 `SYNTHESIS` 에서는 시험이 4,245,660 ns 에서 멈추고, 행의 끝 1,841 clock 이 시뮬에 없게 됩니다. 이 때문에 시뮬용 사본에서만 그 집합에 46 을 더했습니다. 자극은 바꾸지 않았고, 저장소의 시험 파일도 고치지 않았습니다.
- 두 PC 대조: linux-mini 에서 같은 조건으로 만든 v4_pel_rate 와 v4_dummy 의 기대값이 로컬 것과 단계까지 같았습니다(Icarus 11.0, cocotb 2.0.1, 두 PC 같은 판).
- 그 밖: ILA 무장 전 재시도 조건에 `Labtoolstcl 44-199` 를 더했습니다(board_newfw r2 와 같은 문구). 판정기, 허용 clock, 재생표, 비트, 행은 바꾸지 않았습니다.
- 참고(판정 아님): 1 차 캡처를 새 기대값으로 다시 판정하면 PASS(불일치 0)이고, 새 기대값 음성은 FAIL(불일치 1)입니다.

## 3. 2 차 시도: PASS (12-23 08:32~08:51)
- 증거: `40_BOARD_EVIDENCE_20261119/board_v4_8ead8296_Ar2_20261223_0832`, 진단 `v4_diag_8ead8296_20261223_0832`(V4_DIAG PASS, 33 줄). `BOARD_V4_END PASS 2 of 2 runs`.

| 행 | run 1 | run 2 |
|---|---|---|
| 055_jtag_idcode (양성 대조) | PASS | PASS |
| 000_abz (양성 대조) | PASS | PASS |
| v4_pel_host | PASS, 상태 775/776, 불일치 0 | PASS, 상태 775/776, 불일치 0 |
| v4_pel_rate | PASS, 상태 6421/6421, 불일치 0 | PASS, 상태 6421/6421, 불일치 0 |
| v4_dummy | PASS, 상태 9027/9027, 불일치 0 | PASS, 상태 9027/9027, 불일치 0 |
| 기대값 음성 3 개 | 모두 FAIL (등록대로) | 모두 FAIL |
| 입력 음성 3 개 | CONTROL_OK, 첫 불일치 36643, 43673, 243736 (예측과 같음) | 같음 |

- 재시도 0 회(두 실행 모두 `retry.log` 없음).
- VCCINT 4,125~4,750 mA, 최고 온도 PS 47.7 C, PL 49.4 C.
- 읽은 값은 두 실행이 같았습니다(값 해석 출력의 md5 가 같음).
  - pelper 값: 8.0195, 8.5312, 100.2539, 433.6758, 5000.0117, 30000.0078 clock 이고, core 0, core 1, PEL_R 이 서로 같습니다(PREREG 8 절의 예측과 같음).
  - dlyr.cal: 46(ADD1 의 예측).
  - 송신 주기: 57.3050, 57.3100, 57.0200, 57.0000 clock.
  - steal 표시: 0x36 읽기 뒤 0, 0x32 읽기 뒤 1.
- 값 해석기의 전송 수(보드 70, 시뮬 69)는 리셋 해제 전 clock -4 의 CS 하강 하나 때문입니다. 판정 범위 밖입니다(NOTE_ADD1_after_stamp.md).

## 4. B 단계 (v2 재생 132 행을 v4 비트로, 12-23 08:55~12:13)
- 증거: `40_BOARD_EVIDENCE_20261119/board_v4_8ead8296_B_20261223_0855` (steps.log, B_all.out, B_2nd.out, 각 묶음의 RESULT_lines.txt, mon.txt). 비트 8ead8296, rtl_rev 0x10, 두 묶음 모두 rc 0 입니다. 결과는 보고만 하고 A 의 판정에는 넣지 않습니다.
- 행 수: B_all 75 행, B_2nd 57 행, 합쳐 132 행입니다. **서로 다른 행은 130 개이고**, 양성 대조인 `000_abz` 와 `055_jtag_idcode` 두 행이 두 묶음에서 한 번씩, 모두 두 번 돌았습니다.
- 결과: 132 행 가운데 PASS 131, FAIL 0, NOTRUN 1 입니다.
  - B_all(08:55:48~11:31:13): 75 행 모두 PASS 입니다(BOARD_OWN_JUDGE:PASS 31, PASS 44).
  - B_2nd(11:31:13~12:12:17): 57 행 가운데 PASS 56(BOARD_OWN_JUDGE:PASS 5, PASS 51), NOTRUN 1 입니다.
- NOTRUN 한 행은 `125_tmp102` 입니다. ILA 를 무장하는 순간 케이블 37829A 가 hw_server 의 목록에 없었습니다(`reason=ILA not armed window 0`, B_2nd.out 190 행). 칩을 판정한 값은 없습니다. v2 재생 때의 089, 025 와 같은 원인입니다. 이 첫 결과(NOTRUN)는 그대로 둡니다.
- 재실행: 지휘가 `PREREG_board_v4_ADD2.md`(.ots)로 등록했습니다. K3b r3 뒤에 `055_jtag_idcode`, `000_abz`(양성 대조), `125_tmp102` 세 행만 같은 비트, 재생표, 기대값, 판정기로 한 번 돕니다. 폴더는 `board_v4_8ead8296_Brerun_*` 입니다.
  - 재실행 결과(12:17:04~12:21:16, `board_v4_8ead8296_Brerun_20261223_1216`, rc 0): `055_jtag_idcode`, `000_abz`, `125_tmp102` 세 행 모두 PASS 입니다(rerun/RESULT_lines.txt, vccint 최댓값 4,875 mA). 등록한 판정 규칙에 따라 125_tmp102 는 재실행에서 PASS 이고, 위의 첫 결과 NOTRUN 은 지우지 않고 그대로 둡니다. 양성 대조 두 행은 이로써 세 번 돌았습니다.
- 전원: mon.txt 1,036 개 표본에서 vccint 최댓값은 5,000 mA 이고, 알람은 0 이었습니다.

## 5. 볼 수 없는 것
- PREREG_board_v4 10 절과 같습니다. 기대값은 v4 RTL 시뮬에서 나왔으므로, RTL 자체가 규격과 어긋난 부분은 이 시험으로 드러나지 않습니다. 지연선은 FPGA 에서 전선이므로, 지연 칸의 실제 지연은 이 시험이 보지 않습니다.
