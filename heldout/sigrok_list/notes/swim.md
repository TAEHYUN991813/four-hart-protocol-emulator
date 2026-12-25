<!-- sigrok 행 swim(STM8 SWIM, 칩 = 디버거 호스트)의 출처·판정·속도·실패 기록 -->
# swim (계획 5 절 46 행, 예측 "아마")

- 칩의 역할: 디버거(호스트). 진입 순서를 내고 대상의 동기 프레임을 확인하고, 저속 비트로 명령·바이트 프레임을 보내고 ACK 와 읽기 바이트를 받습니다. 시험이 STM8 대상을 흉내 냅니다. 펌웨어 `fw/swim.pe`, 시험 `heldout/sigrok_list/test/test_swim.py`, 심은 오류 `fw/swim_bug.pe`.
- 출처: ST UM0470 "STM8 SWIM communication protocol and debug module"(이 세션에 원본은 없었고 기억으로 씀): 진입 순서 = 1 kHz 펄스 넷 뒤 2 kHz 펄스 넷, 대상의 동기 프레임 = 128 SWIM 클럭 low(HSI/2 = 8 MHz 에서 16 us), 저속 비트 = 22 SWIM 클럭("0" = low 20 + high 2, "1" = low 2 + high 20), 프레임 = 시작 비트(호스트 0, 대상 1) + 명령 3 비트 또는 바이트 8 비트 MSB 먼저 + 짝수 패리티 + 받는 쪽의 ACK(1)/NACK(0), ROTF = 001, N, 주소 E·H·L 뒤 대상이 N 바이트, WOTF = 010, N, E·H·L 뒤 호스트가 N 바이트.
- 기억이 확실하지 않은 곳: 진입 순서 맨 앞의 low(펌웨어는 16 us low 로 시작)와 펄스를 세는 법. 디코더는 상승 edge 사이 간격을 "길이 L 넷, 그 반 넷" 으로 찾으므로, 펌웨어는 16 us low 뒤 (high 500 us, low 500 us) 넷, (high 250 us, low 250 us) 넷을 냅니다. 대상 모델도 상승 edge 간격(1 ms 넷, 0.5 ms 넷)으로 진입을 알아봅니다. 이 부분은 디코더 소스를 보고 맞춘 것이라 UM0470 의 그림과 다를 수 있습니다. 16 us low 는 디코더의 동기 프레임 길이 창(7.3 ~ 35.5 us)에 들어 디코더가 `synchronization frame` 으로도 표시합니다(기대값의 첫 줄).
- 시험 모델이 보는 것: 진입 순서의 간격(±2 %), 호스트 비트의 주기 21 ~ 23 SWIM 클럭과 low 길이(1 ~ 3 / 19 ~ 21 클럭), 시작 비트와 패리티(틀리면 NACK), ROTF/WOTF 의 바이트 수와 주소, 대상 바이트마다 호스트의 ACK. 칩 쪽도 동기 프레임 길이(8 ~ 32 us), 대상 프레임의 시작 비트 1 과 패리티를 확인해 호스트에 알립니다.
- 디코더가 보지 않는 것: 패리티(자리만 표시), 진입 순서의 절대 주파수(비율만 봄), 비트 주기의 범위(첫 비트 길이에 맞춰 따라감), NACK 뒤 다시 보내기.
- 단어 수(peasm): 209 (심은 오류 211).
- 속도: 규격(저속 비트 2.76 us = 69 tick: low 63 + high 6 / low 6 + high 63, SWIM 클럭 8 MHz 기준 22.1 클럭).
- 심은 오류: 바이트 프레임의 패리티를 뒤집어 냄(명령 프레임은 그대로). 대상 모델이 NACK 을 내고 시험이 ACK 검사에서 잡습니다.
- 처음 실패와 까닭:
  1. 시험의 진입 명령 대기 시간을 1 ms 로 두어(진입 순서만 6 ms) 시험 쪽 timeout 으로 실패했습니다. 10 ms 로 고쳤습니다.
  2. ROTF 의 둘째 바이트를 놓쳤습니다(`timeout, got [1, 90, 1]`). 칩이 첫 바이트에 ACK 를 보낸 뒤 그 비트의 high 63 tick 을 다 기다리고 나서야 다음 시작 비트를 기다렸는데, 대상의 시작 비트("1" = 250 ns low)가 그 사이에 이미 지나가 칩이 첫 데이터 비트를 시작 비트로 잡았습니다. ACK 를 low 6 tick 만 내고 바로 다음 시작 비트를 기다리게 고쳤습니다.
- 판정기 문제: swim 디코더는 `start()` 에서 표본율을 읽는데 sigrok-cli 0.7.2 는 VCD 입력의 표본율을 세션 시작 뒤에 넘기므로, judge_row.py(VCD)로는 어떤 기록이든 예외로 끝납니다(notes/batch_C.md 둘째 절). 같은 VCD 를 srzip 으로 바꾸어 같은 `-P`, `-A` 로 돌린 결과를 따로 적습니다.

## 확인 결과

| 확인 | 결과 |
|---|---|
| `run_row.sh swim` | PASS (TESTS=1 PASS=1, late flag 0; 9.57 ms 시뮬레이션, 벽시계 364 s; 호스트 비트 주기 2760 ns 고정) |
| `judge_row.py swim` (01:23 에 고친 공용 판정기로도 같음) | 판정 못 함: sigrok-cli 가 `Failed to start decode session.` 으로 끝남(VCD 입력, batch_C.md 둘째 절) |
| 같은 판정, timescale 정수 + srzip 으로 디코딩한 래퍼 | AGREES (22 of 22: 진입 순서, 동기 프레임 둘, WOTF 두 번, ROTF 두 번의 명령·바이트 수·주소·자료; 뒤집은 기록은 다름) |
| `FW=swim_bug.pe run_row.sh swim` | FAIL (rc 2, 대상 모델이 첫 바이트 프레임을 거절: `host frame [0, 0, 0, 0, 0, 0, 0, 0, 1, 0] rejected`) |
