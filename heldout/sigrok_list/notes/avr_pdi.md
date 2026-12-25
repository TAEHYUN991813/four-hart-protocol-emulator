<!-- sigrok 행 avr_pdi(Atmel XMEGA PDI, 칩 = 프로그래머)의 출처·판정·속도·실패 기록 -->
# avr_pdi (계획 5 절 45 행)

- 칩의 역할: 프로그래머(호스트). PDI_CLK 를 늘 내고, 호스트가 준 바이트를 PDI 프레임으로 보내고 대상의 응답 프레임을 받아 호스트에 돌려줍니다. 시험이 XMEGA 대상(장치)을 흉내 냅니다. 펌웨어 `fw/avr_pdi.pe`, 시험 `heldout/sigrok_list/test/test_avr_pdi.py`, 심은 오류 `fw/avr_pdi_bug.pe`.
- 출처: Atmel AVR XMEGA AU 설명서의 "PDI - Program and Debug Interface" 장(이 세션에 원본은 없었고 기억으로 씀): 상승 edge 표본·하강 edge 변경, 프레임 = 시작 0 + 8 비트 LSB 먼저 + 짝수 패리티 + 정지 2, 프레임 사이 IDLE 허용, PDI_DATA high 로 클록 16 번 이상이면 켜짐, 명령 LDS/LD/STS/ST/LDCS/REPEAT/STCS/KEY 와 피연산자 크기, CTRL.GTVAL 의 guard time(0: 128 ~ 6·7: 2 비트), STATUS.NVMEN 은 NVM 키 0x1289AB45CDD888FF 로 켜짐, 패리티나 정지 비트가 틀리면 대상은 오류 상태로 들어가 BREAK 까지 아무것도 받지 않음.
- 시험 모델이 보는 것: 켜기 조건(DATA high 16 클록), 프로그래머 프레임마다 패리티와 정지 비트 둘, 명령 해석, guard time 뒤 응답. 차례: STCS CTRL 0x05(guard 4 비트), LDCS STATUS(0x00), KEY, LDCS STATUS(0x02), LDS 0x01000090(장치 ID 0x1E), STS 0x01002000 = 0x5A, LDS 로 다시 읽기(0x5A). 칩 쪽도 받은 프레임의 패리티와 정지 비트를 보고 오류를 data memory 0x10 에 남기며, 시험은 0 인지 봅니다.
- 디코더가 보지 않는 것: 정지 비트 둘째(디코더는 하나만 봄), 켜기 순서와 guard time, 방향 바꿈, 클록 주파수. 패리티 오류 프레임은 바이트로 넘기지 않지만 해당 명령이 틀렸다는 표시는 따로 없습니다. BREAK 처리에 `bitval == '0'`(글자와 비교) 같은 결함이 있어 BREAK 는 쓰지 않았습니다.
- 단어 수(peasm): 119 (심은 오류 121).
- 속도: 규격(PDI_CLK 1.04 MHz, 반주기 12 tick = 480 ns; 설명서의 PDI_CLK 범위 안으로 기억함).
- 심은 오류: 보내는 프레임의 패리티를 홀수로 냄. 대상 모델이 첫 프레임에서 패리티 오류로 오류 상태에 들어가 시험이 잡습니다.
- 처음 실패와 까닭: 첫 실행 PASS(1.80 ms 시뮬레이션, 벽시계 721 s), 첫 판정 AGREES(7 of 7). 이 디코더는 표본율을 쓰지 않아 공용 judge_row.py 의 timescale 문제와 무관합니다.

## 확인 결과

| 확인 | 결과 |
|---|---|
| `run_row.sh avr_pdi` | PASS (TESTS=1 PASS=1, late flag 0) |
| `judge_row.py avr_pdi` (고치기 전과 01:23 에 고친 공용 판정기 둘 다) | AGREES (7 of 7, 뒤집은 기록은 다름) |
| `FW=avr_pdi_bug.pe run_row.sh avr_pdi` | FAIL (rc 2, `AssertionError: parity error in frame 0xc2`: 대상 모델이 첫 프레임에서 잡음) |
