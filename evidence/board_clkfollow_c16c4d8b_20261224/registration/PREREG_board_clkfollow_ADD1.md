<!-- PREREG_board_clkfollow.md 의 덧붙임 1: 첫 실행이 배선 관문에서 멈춘 원인(G474 프로그램의 순서 결함), 고친 파일, 더 엄격한 검사. 지휘, 2026-12-24 22:23:05 -->
# PREREG board_clkfollow ADD1

이 문서를 쓸 때까지 칩의 응답(MAIN, CTL)을 잰 일은 없습니다. 첫 실행은 배선 관문에서 멈췄고, 진단 두 번은 메아리 이미지(cf_echo)만 썼습니다.

## 1. 첫 결과 (22:11:28 ~ 22:13:58, clkfollow_c16c4d8b_20261224_2211)

- 배선 관문: `ECHO p 300 / 1000 / 2881: FAIL 64 edges, X 68 (want 64 and 66)`, `GATE echo FAIL`. 실행기는 6 절의 규칙대로 측정을 시작하지 않고 끝났습니다(rc 5, G474 복구 OK). 이 실행의 판정은 **없음**(칩의 결과가 아님)입니다.
- 메아리 edge 가 132 개로, 보내려던 65 펄스(130 edge)보다 한 펄스 많았습니다. G474 는 UPD 66, L 0 으로 정상이라고 적었습니다.

## 2. 원인

진단 1(clkfollow_diag_c16c4d8b_20261224_2216): 저장 칸만 64 에서 140 으로 늘린 프로그램으로 edge 132 개의 시각을 모두 남겼습니다. 펄스는 66 개이고 마지막 펄스의 폭도 다른 펄스와 같았습니다. 첫 상승 edge 만 약 16 tick 이르고 첫 펄스만 길었습니다.

진단 2(clkfollow_diag2_c16c4d8b_20261224_2219): 가설과 예측(`diag_echo_1224/HYPOTHESIS.md`)을 먼저 적고, 옛 순서(P)와 고친 순서(Q)를 번갈아 아홉 쌍 보냈습니다.

| 값 | P(옛 순서), 9 번 모두 | Q(고친 순서), 9 번 모두 |
|---|---|---|
| 시작 직전에 읽은 TIM2 CNT | 0 | p - 2 |
| 첫 update 를 셌을 때의 TIM3 시각 | p + 26 ~ 45 | 45 |
| 메아리 펄스 수 | 66 | 65 |
| 첫 상승 edge 의 지연 | 13 ~ 17 tick(다른 상승 edge 는 32 ~ 39) | 33 ~ 38 tick(다른 상승 edge 와 같음) |

`main_clkfollow.c` 는 `T_EGR(TIM2) = 1`(UG) 바로 뒤에 `T_CNT(TIM2) = p - 2` 를 썼습니다. UG 의 카운터 초기화가 몇 클록 늦게 와서 p - 2 를 0 으로 덮었습니다. 카운터가 0 에서 시작하므로 첫 펄스는 첫 update 앞에 나가고, update 를 65 번 세고 멈추는 프로그램은 펄스를 66 개 냈습니다. **칩의 결함이 아니라 G474 시험 프로그램의 결함입니다.** 예측에서 어긋난 값은 하나입니다: Q 의 첫 update 시각을 2 ~ 40 으로 적었는데 45 였습니다(읽는 명령이 더해진 만큼이며, 가설을 가르는 값은 p 근처인지 아닌지입니다).

## 3. 고친 것

- G474 프로그램: UG 를 쓴 뒤 그 update(UIF)를 기다리고, CNT 를 p - 2 로 쓰고 되읽어 확인합니다. 다른 줄은 같습니다(`g474_add1/main_clkfollow.c`, 달라진 줄 세 개).
- 실행기: 위 프로그램을 쓰고 4 절의 검사를 끝에 부르는 사본 `run_clkfollow_board_add1.sh` 입니다. 안전 절차, 순서, 명령, 멈춤 규칙은 같습니다.
- 칩 이미지, 비트, 판정기(`judge_board_clkfollow.py`), 공통 규칙(`cf_common.py`), 주기 목록, 등록한 한도와 판정(4 절)은 **바꾸지 않습니다**.

## 4. 더 엄격한 검사 (CF_STRICT)

진단에서 배선의 지연이 방향에 따라 다른 것을 보았습니다. 메아리에서 상승 edge 는 32 ~ 39 tick, 하강 edge 는 22 ~ 28 tick 뒤에 돌아옵니다. 차이 약 10 tick 은 3.6 clock 쯤이라, 등록한 규칙의 A_RF 는 하강 edge 의 한도를 약 3.7 clock 넓힙니다. 규칙은 그대로 두되, 이 여유에 기대지 않는 검사를 하나 더합니다(`judge_add1_strict.py`).

- 상승 edge 는 첫 상승 edge 와, 하강 edge 는 첫 하강 edge 와만 비교합니다. 방향마다 일정한 배선 지연은 이 비교에서 없어집니다.
- 한도: |(e_j - e_s) - (i_j - i_s) p| ρ ≤ (i_j - i_s) EPS + 2 + 1 tick. A_RF 는 쓰지 않습니다. EPS 는 등록한 값(1/16, 정수에 가까운 주기는 1/16 + 8/256)입니다.
- MAIN 의 모든 burst 가 이 한도 안에 있고, 판정 대상 CTL 이 모두 마지막 상승 edge 와 마지막 하강 edge 에서 한도를 넘으면 `CF_STRICT PASS` 입니다.
- 이 검사의 결과는 등록한 판정(`CF_JUDGE`)과 나란히 적습니다. 둘이 다르면 둘 다 적고, 더 나쁜 쪽을 결론으로 씁니다.
- 자체 시험(시뮬레이션 자료): 그대로 PASS, 하강 edge 전부를 3.5 clock 당긴 것(배선 차이) PASS, 41 번째부터 하강 edge 를 7 clock 늦춘 것 FAIL, 주기마다 0.2 clock 어긋난 것 FAIL. 시뮬레이션 전체는 CF_STRICT PASS(MAIN 6, CTL 3)입니다.

## 5. 예측

- 배선 관문: 세 burst 모두 64 edge, X 66. 지연은 상승 32 ~ 39, 하강 22 ~ 28 tick 으로 관문(0 ~ 60) 안입니다.
- 그 밖의 예측은 등록 문서 5 절과 같습니다: MAIN 144 burst 모두 한도 안, 판정 대상 CTL 모두 한도 밖, `CF_JUDGE AGREES`. CF_STRICT 도 PASS 입니다.

## 6. 파일 (sha256)

| 파일 | sha256 |
|---|---|
| `run_clkfollow_board_add1.sh` | `0c715594c78e4cc6c822f496b7f69b3ff8754619617937b4c153a1821da2ce73` |
| `judge_add1_strict.py` | `b30aa83ae917071b5f3d9909d2666dd5c944bcb4934be342d28c2f520ac64441` |
| `g474_add1/main_clkfollow.c` | `f2fbb8eb1d8e6c6df7ceb2ba7896526e624875913119d002443e306a84e20edc` |
| `g474_add1/g474_clkfollow_hse.bin` | `b30beb8b017604159b3aa166e09013e2675754cef4d0ee12b94de5343dc2da30` |
| `diag_echo_1224/HYPOTHESIS.md` | `d1ac72126f6ce2767504600d6a813e68dca2a54c47cd7cb2fe234f9d68bc4984` |
| `diag_echo_1224/main_diag.c` | `76c7b3379e8f8b53dded78c54fcc2dfb7594d4b886df6dbe3dca86f91a683f90` |
| `diag_echo_1224/main_diag2.c` | `bb36eae8e36c26a5bb224cd84004399e2582f53680ff8ad315d9c664f8675277` |

실행: `CF_GO=1 bash run_clkfollow_board_add1.sh`. 그 밖의 파일은 등록 문서 9 절의 값과 같아야 합니다.
