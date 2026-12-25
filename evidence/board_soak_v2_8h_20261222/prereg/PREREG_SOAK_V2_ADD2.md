<!-- v2 soak 추가 등록 2: C2 단계 판정이 정상 정리 줄 STOPPED 를 STOP 으로 읽는 도구 결함의 정정 (지휘, 2026-12-22, r1 첫 주기 결과를 본 뒤) -->
# PREREG SOAK_V2 ADD2: C2 단계의 STOPPED 줄

이 추가 등록은 r1 실행(soak_v2r1_20261222_1919)이 첫 주기에서 끝난 **뒤에** 정했습니다.

## 1. 무슨 일이 있었나
- r1 은 19:23:56 에 `SOAK_END FAIL c1 C2_PADS (C2_PADS PASS) cycles_ok 0` 으로 끝났습니다(종료 코드 3). 재생 단계는 돌지 않았습니다.
- 그 주기의 c2.out 은 `C2_PADS PASS`, 앞뒤 GATE_OK, 종료 코드 0 입니다. 실행기가 시험 뒤 칩을 멈추며 찍는 `STOPPED` 줄이 "STOP" 검색에 걸렸습니다. 정상 주기에도 늘 나오는 줄이라 r1 은 통과할 수 없었습니다.
- PRECHECK 는 C2 단계의 판정 줄을 시험하지 않아 이것을 잡지 못했습니다.

## 2. 정정
- C2 단계 통과 = `^C2_PADS PASS` 가 있고, 줄 전체가 정확히 `STOPPED` 인 줄을 뺀 나머지에 `STOP` 과 `PIN_GATE_AFTER changed` 가 없음. 그 밖의 규칙(ADD1, 정지 규칙, 8 시간, 종료 코드)은 r1 과 같습니다.
- r1 실행은 soak 결과로 세지 않고, 도구 결함으로 끝난 실행으로 기록에 남깁니다. 시간도 새 실행의 8 시간에 더하지 않습니다.

## 3. 시험(보드 없음, PRECHECK 안)
tests_r2/ 8 경우: r1 의 실제 c2.out -> 통과, STOPPED 줄이 없는 사본 -> 통과, `STOP: pin gate before` 추가 -> 실패, `MON_STOP` 추가 -> 실패, `PIN_GATE_AFTER changed` 추가 -> 실패, C2_PADS FAIL -> 실패, `STOPPED early`(정확히 같지 않은 줄) -> 실패, 빈 파일 -> 실패.
