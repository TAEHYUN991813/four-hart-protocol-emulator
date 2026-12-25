<!-- sigrok 행 stepper_motor: 칩이 STEP/DIR 스텝 모터 구동기(A4988 꼴)를 부리는 호스트인 행의 출처·판정·한계 -->
# stepper_motor (묶음 A, 33 번)

- 칩의 역할: 구동기를 부리는 호스트. hart 0 이 호스트의 움직임(방향, 걸음 수, 주기 tick)마다 P1 DIR 을 정하고 P0 STEP 펄스를 `twait` 격자로 정확히 한 주기 간격으로 냅니다. STEP high 32 tick(1.28 us).
- 펌웨어: `fw/stepper_motor.pe`, 19 단어(peasm). 심은 오류: `fw/stepper_motor_bug.pe`(DIR 이 호스트 값과 반대), `fw/stepper_motor_bug2.pe`(STEP high 0.48 us, A4988 의 1 us 최소 위반: 디코더는 못 보고 시험만 잡음).
- 시험: `heldout/sigrok_list/test/test_stepper_motor.py`. 움직임 5 개(6, 3, 9, 4, 2 걸음; 주기 2500, 25000, 250, 100, 2500 tick = 10 000, 1 000, 100 000, 250 000, 10 000 steps/s).

## 출처
- Allegro A4988 데이터시트 A4988-DS Rev. 8(2022-04-05). 이번에 allegromicro.com 에서 받아 pdftotext 로 대조: STEP minimum HIGH pulse width tA 1 us, LOW tB 1 us, setup time input change to STEP tC 200 ns, hold tD 200 ns; 걸음은 STEP 상승 에지에서.

## 판정
| 확인 | 결과 |
|---|---|
| `run_row.sh stepper_motor` | PASS (631 s; 다른 하위 에이전트와 CPU 를 나눔. 시뮬레이션 8.15 ms) |
| `judge_row.py stepper_motor` | AGREES (decoded 23 of 23, 뒤집은 기록은 다름) |
| `FW=stepper_motor_bug.pe run_row.sh stepper_motor` | FAIL (`step 0: DIR 0, commanded 1`) |
| `FW=stepper_motor_bug2.pe run_row.sh stepper_motor` | FAIL (`step 0: STEP high 480 ns < 1 us`) |
| late flag | 0 |

- 시험 모델: STEP 상승 수 = 명령한 걸음 수, 걸음마다 DIR 수준 = 명령 방향, DIR 이 상승 앞뒤 200 ns 안에서 바뀌지 않음, STEP high/low 각각 1 us 이상, 한 움직임 안의 상승 간격 = 정확히 2P 클록. 위치는 걸음마다 ±1 누적(마지막 위치 +6).
- expect: `stepper_motor=position` 23 개(둘째 걸음부터, 앞 걸음까지의 위치).
- 뒤집기: 둘째 걸음 상승 앞뒤 100 ns 의 DIR.
- 속도: 규격(디코더는 속도를 판정하지 않음; 가장 빠른 움직임 250 000 steps/s 도 A4988 의 1 us + 1 us 안).

## 판정기 문제와 피해 가기 (notes/batch_A.md)
- `judge_row.py` 가 VCD timescale 을 `10.0 ns` 로 써서 sigrok-cli 가 표본율을 모르고, 디코더가 속도 주석을 내지 않습니다. 첫 판정이 이 때문에 DIFFERS(23 of 46) 였습니다. expect 를 위치 주석으로 좁혀 판정기가 고쳐지든 아니든 같은 판정이 나오게 했습니다. 속도는 시험이 주기로 판정하고, 디코더 꼴 속도 글자는 sim.log 에 남깁니다.

## 디코더가 보지 않는 것
- 펄스 폭, DIR set-up/hold(bug2 가 그 예), 그리고 방향이 실제 명령과 같은지(디코더는 DIR 의 뜻을 모름: bug 는 위치 부호가 뒤집혀도 디코더 판독 자체는 일관됨). 마지막 걸음의 위치는 주석으로 나오지 않습니다.
