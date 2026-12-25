<!-- v4 칩의 주기 측정기(pelper)를 처음으로 실기(ZCU104 위 칩 RTL + NUCLEO-G474RE)에서 확인하는 clkfollow_tx 보드 시험의 등록 문서 -->
# PREREG board_clkfollow: pelper 로 읽은 주기를 따라 응답하는지 보드에서 재기

- 초안 작성 시각(date 출력): `2026-12-24 22:05:11`
- 상태: **확정**입니다. 지휘가 2026-12-24 22:09:01 에 초안(`PREREG_board_clkfollow_DRAFT.md`)과 실행기, 판정기, G474 프로그램을 읽고 이 파일로 옮겼습니다. 규칙, 한도, 예측, 파일은 초안과 같고, 바뀐 곳은 제목, 이 줄, 다음의 '실행 전 조건' 줄, 9 절 끝 문단입니다.
- 앞 시험: `../r5_clkfollow_sub2/PREREG_r5_clkfollow.md`(시뮬레이션, 등록 2026-12-24 13:09:53), 결과 `RESULT_r5_clkfollow_sub2.md`(시험 넷 PASS).
- 실행 전 조건: K3b 반복 시험(`../board_k3b_v4_repeat_20261224/`)이 보드를 쓰고 있습니다. 그 등록 문서 5 절의 규칙(보드를 다른 시험에 내줘야 할 때 `run_main/STOP`)대로 이 시험 앞에 멈추고, 이 시험 뒤에 다시 이어 돌립니다. 멈추는 까닭은 순서이며 결과가 아닙니다(그때까지의 두 구간은 4,956 번 모두 맞음). 이 문서를 도장 찍을 때까지 이 시험의 펌웨어로 보드나 G474 에 접속한 일은 없습니다.

## 1. 목적

`pelper` 는 v4 에서 새로 생긴 명령이며 실물 장치에서 확인한 적이 없습니다. 이 시험은 펌웨어 `clkfollow_tx.pe` 가 보드에서 다음을 하는지 봅니다.

1. 호스트(G474)가 낸 기준 펄스열의 주기를 `pelper` 로 읽고(정수, 소수, 상위 바이트),
2. 그 값을 tick 생성기(N + k/256)에 넣어,
3. 기준이 멈춘 뒤 64 주기 동안 같은 주기로 응답 edge 를 냅니다.

시뮬레이션 등록과 같은 질문을, 서로 맞춰지지 않은 두 시계(칩 50 MHz, G474 144 MHz) 사이에서 묻습니다.

## 2. 방법, 그리고 지휘의 제안에서 바꾼 것

### 2.1 칩 이미지 (제안대로, 보조 이미지 둘을 더함)

| 키 | 내용 | 만드는 법 |
|---|---|---|
| `cf_main` | `clkfollow_tx.pe` 에서 `.equ REF, 4` → `.equ REF, 2`, `.equ OUT, 5` → `.equ OUT, 1` 만 바꿈(각각 정확히 한 번) | `chip/make_images.py` |
| `cf_ctl` | `cf_main` 에서 `tfk r7, r2` → `tfk r7, r7`(정확히 한 번, k = 0). 시뮬레이션 등록의 대조와 같은 치환입니다 | 같음 |
| `cf_echo` | P2 의 수준을 P1 로 되돌려 보냄 (`chip/cf_echo.pe`, 6 word) | 같음 |
| `cf_cal` | tick 생성기 N = 20000, k = 0 으로 P1 을 20000 clock 마다 뒤집음 (`chip/cf_cal.pe`, 14 word) | 같음 |

- 원본 `clkfollow_tx.pe` 의 sha256 이 `SHA256SUMS_r5_clkfollow.txt` 의 값(`dab7b67d…`)과 같을 때만 만듭니다. `cf_main` 과 `cf_ctl` 은 word 19 하나만 다릅니다(`0xf76a` → `0xf76f`).
- 어셈블러는 r5 tree(`042dc351` + 새 파일)의 `tools/peasm.py` 를 쓰고, 비트의 칩 tree(`07_WT/v4_pelper_20261222`)의 어셈블러가 같은 word 를 내는지 비교합니다(네 이미지 모두 같음).
- r5 tree 의 `src` 는 비트를 만든 src tree `8c316b21` 과 같습니다(`git rev-parse HEAD^{tree}:src`, 그리고 `diff -r`).
- 보드 적재: 실행기가 json 을 보드 폴더 `~/pe_cf` 에 복사하고, K3b 의 `k3b_board.py` 를 **고치지 않고** 부릅니다. 이 스크립트가 이미지를 적재(soft reset 포함)한 뒤 PADS bit 18 을 켜고, 끝날 때 bit 18 을 끄고 칩을 멈춥니다.

**바꾼 것과 까닭 1 (보조 이미지 둘).** 고정 지연과 시계비를 등록한 규칙으로 따로 재려고 더했습니다. `cf_echo` 는 PA5 → P2 와 P1 → PA6 두 선을 한 번에 확인하고(배선 관문), 선과 capture 의 지연을 잽니다. `cf_cal` 은 정확히 20000 clock 간격의 edge 로 칩 clock 과 G474 tick 의 비를 잽니다. K3b 의 배선 확인(`pel_sweep` + SPI 읽기)은 G474 SPI 펌웨어가 있어야 하므로 이 시험에서는 쓸 수 없습니다.

### 2.2 핀과 배선 (바꾸지 않음)

| G474 | 방향 | 보드 | 칩 | 이 시험에서 |
|---|---|---|---|---|
| PA5 | 출력, TIM2_CH1 (AF1) | J55-8 | P2 | 기준 펄스열 (`REF = 2`) |
| PA6 | 입력, TIM3_CH1 (AF2) | J87-8 | P1 | 응답 (`OUT = 1`), PADS bit 18 이 켜진 동안만 FPGA 가 구동 |
| PA7 | 입력, pull-down | J87-2 | P0 | 쓰지 않음 |
| PA4 | 입력, pull-down | J87-4 | P3 | 쓰지 않음 |

- 대체 기능 확인: STM32G474 데이터시트 원문 `05_REFERENCE/datasheets_20261216/DS12288/stm32g474re.pdf`(DS12288 Rev 6) Table 13 "Alternate function" 에서 PA5 의 AF1 = TIM2_CH1, PA6 의 AF2 = TIM3_CH1 임을 확인했습니다(PA6 의 AF1 은 TIM16_CH1, PA5 의 AF2 는 TIM2_ETR).
- TIM3 의 시작 신호: RM0440 Rev 9 Table 291 에서 TIM3 의 `tim_itr1` = `tim2_trgo` 입니다.
- 래퍼(`wrapper_k3b.diff`): preset 0, PADS bit 18 에서 P2 는 J55-8(pad 7)을 읽고 FPGA 는 J55-8 을 구동하지 않습니다. P1 은 `pads_spis && uio_oe[1]` 일 때만 J87-8 로 나갑니다(`zcu104_demo_top.v` 158-159 행).
- 이 펌웨어가 구동하는 G474 핀은 PA5 하나입니다. K3b 의 `spi_master`(PA4, PA5, PA7 출력)의 부분 집합이므로 `contention_check_k3b.py --fw spi_master` 의 검사가 이 경우를 덮습니다.

### 2.3 G474 펌웨어 (`g474/main_clkfollow.c`, 새 파일)

- `main_autooff2.c` 의 시계(PLL 144 MHz, AHB = APB = 144 MHz)와 LPUART1 VCP(115200) 설정을 그대로 씁니다.
- `P<tick>;`: TIM2 CH1 PWM mode 1, ARR = p − 1, CCR1 = p / 2. 카운터를 p − 2 에서 시작해 상승 edge n(1 ~ 65)이 TIM2 시각 2 + (n − 1) p 에 나옵니다. 65 번째 update 를 본 직후 CCR1 = 0 을 써서(preload) 66 번째부터는 상승 edge 가 없습니다. TIM3 은 TIM2 의 enable(TRGO)로 같이 시작해 PA6 의 두 방향 edge 를 64 개까지 잡습니다. capture 창은 (65 + 70) p + 100000 tick 이고, 64 개 뒤의 edge 수를 X 로 셉니다. polling 으로 하며 인터럽트와 DMA 는 쓰지 않습니다.
- `C`: TIM3 만 소프트웨어로 시작해 64 edge 를 잡습니다(`cf_cal` 용).
- `I`: 시계원을 답합니다.
- G474 는 판정하지 않고 원값만 냅니다(`CF RUN …`, `CF T …`, `CF END`).

**바꾼 것과 까닭 2 (시계원).** PLL 입력을 Nucleo 의 24 MHz 수정(HSE, X3, UM2505 7.5.1: 20 ppm)으로 바꾸고, 시작 시간 안에 수정이 서지 않으면 `main_autooff2.c` 처럼 HSI16 으로 돌아갑니다. 어느 쪽인지 `I` 의 답(`CF ID CLK HSE24|HSI16`)에 남습니다. 수정도 보드의 50 MHz 와 독립이라는 점은 HSI 와 같습니다. HSI16 은 0 ~ 85 °C 에서 ±1 %(DS12288 Table 43)라서 실행 중의 온도 변화로 비가 수십 ppm 움직일 수 있고, 3500 clock 주기에서 수십 ppm 은 주기의 소수 부분을 0.1 clock 넘게 바꿉니다. 판정 자체는 비의 오차에 거의 영향을 받지 않지만(2.5 절), 주기가 정수에 가까운지와 대조를 판정할지는 소수 부분으로 정하므로 비가 안정해야 합니다. HSI 전용 이미지(`g474_clkfollow_hsi.bin`, `-DCF_FORCE_HSI`)도 만들었으나 실행기는 HSE 판만 씁니다.

**바꾼 것과 까닭 3 (DMA 대신 polling, 16 bit 펼치기).** PA6 에 걸 수 있는 timer 는 TIM3 와 TIM16 이고 둘 다 16 bit 입니다. 응답 64 edge 는 3500 clock 주기에서 약 66 만 tick 에 걸치므로 카운터가 여러 번 넘칩니다. 이웃 edge 사이(최대 10079 tick)와 마지막 기준 edge 에서 첫 응답까지(최대 약 2 만 tick)가 65536 tick 보다 짧으므로, `cf_common.py` 의 규칙으로 모호함 없이 펼칩니다. 가장 짧은 주기(107 tick)에서도 polling 한 바퀴(수십 cycle)가 edge 간격보다 짧습니다. 65 번째 update 를 늦게 보아 66 번째 상승 edge 가 나갔을 수 있으면 `L 1` 로 표시하고 그 burst 는 읽지 못한 것으로 셉니다.

### 2.4 주기 목록과 순서

- 주기는 G474 tick 으로 정합니다: `107 130 158 194 235 287 349 426 519 632 770 940 1144 1395 1700 2071 2524 3077 3749 4569 5569 6787 8271 10079`(24 개). 명목 비(50/144)로 37.15 ~ 3499.65 clock 이고, 72 tick 의 배수(명목 정수 clock)는 없으며, 명목으로 정수에서 0.08 clock 안에 드는 값도 없습니다. 실제 소수 부분은 CAL 로 잰 비로 정합니다.
- 순서: 작은 절반과 큰 절반을 번갈아(107, 1144, 130, 1395, …, 940, 10079) 보냅니다. MAIN 은 이 24 개를 6 번(144 burst), CTL 은 2 번(48 burst) 보냅니다. 한 이미지 적재 안에서 burst 를 이어 보냅니다.

**바꾼 것과 까닭 4 (순서를 섞음).** `pelsel` 은 추정기를 지우지 않습니다. 지우는 것은 soft reset 뿐입니다(`src/pe_pel.v` 121-129 행, 갈래는 99-100 행). 펌웨어는 응답을 마친 뒤 `jmp start` 로 돌아가 다음 burst 를 기다리므로, 다음 burst 의 첫 edge 는 긴 간격(`e_gap`, 주기 유지)이 되고, 두 번째 edge 에서 새 주기가 옛 추정과 −8 ~ +7 clock 밖이면 `e_reinit` 으로 새로 시작합니다. 이 경로는 soft reset 직후와 같은 수의 갱신(38 번)을 거칩니다. 옛 추정과 가까운 주기가 이어지면 이득 1/16 로 천천히 따라가 등록한 오차를 넘을 수 있으므로, 이웃한 두 burst 가 352 clock 이상 다르게 순서를 정했습니다. 시뮬레이션도 이 순서를 한 번의 적재 안에서 그대로 돌립니다(5 절).

### 2.5 시계비와 단위

- 칩 clock: ZCU104 의 300 MHz 보드 clock 을 MMCM 이 4/24 배 해 만든 50 MHz 입니다(`zcu104_demo_top.v` 39-53 행, `CLKFBOUT_MULT_F 4.0`, `CLKOUT0_DIVIDE_F 24.0`). G474 timer: 144 MHz. 명목 비 ρ = 50/144 = 0.347222 clock/tick 입니다.
- 두 시계는 서로 맞춰져 있지 않으므로 "칩 clock 으로 몇 주기인가" 는 재야만 압니다. ρ 는 `cf_cal` 의 64 edge(20000 clock 간격)에 최소제곱 직선을 맞춘 기울기로 정합니다. CAL 은 MAIN 앞, MAIN 과 CTL 사이, CTL 뒤에 네 번씩 합니다.
- **판정은 G474 시각으로 합니다.** 기준과 응답을 같은 G474 timer 로 재므로, 칩 쪽 오차(응답 주기 − 기준 주기)는 tick 으로 재든 clock 으로 재든 ρ 를 곱하는 것만 다릅니다. ρ 가 1 % 틀려도 잔차와 한도의 비는 1 % 만 달라집니다. ρ 는 (가) 한도를 tick 에서 clock 으로 옮길 때, (나) 주기의 소수 부분(정수 근처 여부, 대조 판정 여부)을 정할 때만 씁니다.

### 2.6 고정 지연을 다루는 규칙 (실행 전에 정함)

- **본 판정량은 첫 응답 edge 를 기준으로 한 잔차입니다:** d_i = (e_j − e_0) − (i − 2) p, j = 0 ~ 63, i = j + 2. 선과 FPGA pad 의 지연, TIM3 의 시작 지연, capture 지연, 칩의 입력 동기화 위상과 hart slot(한 frame 의 모든 edge 에 같음)이 모두 빠집니다. 아무것도 맞추지(fit) 않습니다.
- 남는 것은 한 번 읽은 주기의 오차 (i − 2)/16 과 두 edge 의 twait.f 흔들림(각각 ±1 clock, `docs/tickgen.md`)입니다. 그래서 올바른 칩이면 |d_i| ≤ (i − 2)/16 + 2 이고, 이는 등록한 i/16 + 2 보다 좁거나 같습니다.
- 보드에서만 더하는 두 항: capture 양자화 Q = 1 tick(0.347 clock, 두 capture 의 차), 하강 edge(j 홀수)에 A_RF = (echo 로 잰 하강 지연 − 상승 지연의 절댓값, 0.1 clock 단위로 올림) + 0.1 clock.
- 정수 주기 항: 잰 ρ 로 구한 주기가 정수에서 8/256 + g clock 안이면(g = 0.005 + P × max(CAL 퍼짐, 2 ppm)) 한도의 기울기를 1/16 + 8/256 으로 합니다.
- 절대 지연(참고, 판정에 넣지 않음): (e_0 − T_LAST) ρ − 2P 는 등록한 중심 10 clock 에 선과 capture 의 지연을 더한 값이어야 합니다. 그 지연은 echo 로 잰 지연에서 칩만의 echo 지연(시뮬레이션 `TRUE ECHO`, 약 5.0 clock)을 뺀 값으로 어림합니다. 결과에 표로 적기만 합니다.

### 2.7 대조 (k = 0)

- k = 0 이면 응답 주기가 N = floor(추정) 이고, 기준의 소수 부분 f 만큼 주기마다 밀립니다. d_i ≈ −(i − 2) f.
- 판정 대상: 잰 ρ 로 구한 f 가 0.20 ~ 0.85 인 burst 만입니다. 이 범위에서는 N = floor(P) 가 확실하고(추정 오차 1/16 안), 확실히 한도를 넘는 tick i_sure = 2 + floor(2 (2 + Q + A_RF) / (f − 1/16)) + 1 이 65 안에 듭니다(f = 0.20, A_RF = 0.2 에서 40).
- 판정 대상인 burst 는 64 edge 가 모두 잡히고, i ≥ i_sure 인 모든 edge 와 i = 65 가 한도 밖이어야 합니다. f 가 범위 밖인 burst 는 표에만 적습니다. 명목 비로 24 개 중 17 개가 범위 안이며, 두 번 돌려 약 34 개를 판정합니다.

## 3. 실행 절차 (`run_clkfollow_board.sh`)

### 3.1 보드 없이 하는 확인 (`PRECHECK_ONLY=1` 은 여기까지)

`run_k3b_v4_rep.sh` 의 것을 그대로 옮겼습니다: 비트 파일, strip OK, OE_CHECK PASS, j87_8 LIVE, contention 검사 둘(spi_master preset 0, 모든 preset), ILA probe `pad_in`, 등록 문서 도장, 덧붙임 문서 도장, 고정 파일의 sha256 이 등록 문서에 있는지. 이 시험에서 더한 것: 판정기 자가 시험(`--selftest`), 시뮬레이션 원문에 대한 판정이 AGREES 인지.

### 3.2 보드 단계 (`CF_GO=1`, 지휘가 시작)

1. allow-list(`allow_md5.txt`)에 비트가 있는지, 보드 소유 파일(`/tmp/jane_zcu104.owner`)이 없고 soak lock 이 비었는지 확인하고 소유 파일을 만듭니다.
2. 1 분마다 VCCINT, 3.3 V 전류, PL 온도, 전원 IC 온도를 `current.tsv` 에 적습니다. 핀 관문(`pin_gate_y03.sh gate`)을 통과해야 합니다.
3. G474 플래시 512 KB 를 백업하고, 원본 `f9c168c2` 가 아니면 아무것도 쓰지 않고 멈춥니다. 맞으면 `g474_clkfollow_hse.bin` 을 쓰고 대조합니다. 끝나면(정상, 멈춤, 오류 모두) 원본을 다시 쓰고 대조한 뒤 `g474_state.sh hold` 로 HOLD 답을 확인합니다(`G474_RESTORE OK|FAIL`).
4. SWD 로 GPIOA MODER, AFRL, PUPDR 과 TIM3_CCMR1 을 읽어 PA4, PA7 입력, PA5 AF1, PA6 AF2, TIM3 CH1 입력(CC1S = 01)인지 확인합니다.
5. 비트를 `~/pe_cf` 에 올리고 chip guard 를 통과한 뒤, PADS bit 18 이 꺼진 상태에서 ILA 로 J87-8 이 움직이지 않는지 봅니다.
6. `I` 로 시계원을 남깁니다.
7. **배선 관문:** `cf_echo` 를 올리고 p = 300, 1000, 2881 tick 의 burst 셋. 세 burst 모두 64 edge 를 잡고 X = 66(130 edge 중 나머지)이며, 모든 edge 가 기준 edge 뒤 0 ~ 60 tick 안이어야 합니다. 실패하면 배선 문제로 적고 측정을 시작하지 않습니다.
8. **CAL 관문:** `cf_cal` 로 `C` 네 번. 64 edge, 간격이 명목 57600 tick 의 2 % 안, 직선 잔차 2.5 clock 이하인 세트가 둘 이상이어야 합니다.
9. MAIN(6 회), CAL, CTL(2 회), CAL. 각 단계는 이미지 하나를 한 번 적재합니다.
10. 판정기를 원문 전체에 돌리고 `RTL_REV` 가 0x10 인지 읽습니다. 보드를 idle 로 되돌리고, G474 를 되돌리고, 핀 관문을 한 번 더 지납니다.

예상 시간: burst 하나는 G474 출력(약 330 byte)을 포함해 0.2 s 안팎, 이미지 적재는 수 초입니다. 보드 단계는 비트 적재와 ILA 를 빼고 5 ~ 10 분으로 어림합니다(예측이 아닌 어림).

## 4. 판정 (`judge_board_clkfollow.py`, 원문만 처음부터 읽음)

4.1 burst 를 셋으로 나눕니다. **읽지 못함**: G474 쪽이 할 일을 못 한 경우(CF END 없음, UPD ≠ 66, L = 1, OVF = 1, CAP 수와 값 수가 다름). **틀림**: G474 는 정상인데 응답이 64 edge 가 아니거나 X ≠ 0. **판정함**: 나머지.

4.2 MAIN 의 판정한 burst 는 모든 i(3 ~ 65)에서 |d_i| ≤ (i − 2) eps + 2 + Q + (하강이면 A_RF) 여야 합니다. eps 는 1/16(정수 근처면 1/16 + 8/256).

4.3 CTL 은 2.7 절대로 합니다.

4.4 `CF_JUDGE AGREES` 는 다음이 모두 맞을 때입니다: 배선 관문과 CAL 관문 통과, MAIN 의 틀림과 한도 밖이 0 burst, 판정 대상 CTL 이 모두 한도를 넘음, 24 개 주기마다 판정한 MAIN burst 가 4 개 이상, 판정 대상 CTL burst 가 8 개 이상, 읽지 못한 burst 가 전체 MAIN 의 5 % 이하.

4.5 MAIN 에 틀림이나 한도 밖이 하나라도 있거나, 판정 대상 CTL 이 하나라도 한도 안이면 `DIFFERS` 입니다. 그렇지 않고 수가 모자라면 `TOO_FEW`, 배선이나 CAL 관문을 못 넘으면 `NOT_JUDGED`(칩의 결과가 아님)입니다.

4.6 함께 적는 것(판정에 넣지 않음): 주기별 최악 |d_i|/한도, 응답 주기의 오차 ppm((e_63 − e_0)/63 과 p 의 차)과 그 한도 (eps + (2 + Q + A_RF)/63)/P, 절대 지연, CTL 이 처음 한도를 넘은 i. 결과를 본 뒤 기준, 한도, 도구를 바꾸지 않습니다.

4.7 판정기의 자가 시험(실행기 1 절이 부름): 시뮬레이션 원문(정상)은 AGREES, 다음 결함은 각각 잡혀야 합니다. MAIN 첫 burst 의 edge 40 ~ 63 을 20 tick 늦춤, 같은 burst 를 주기마다 0.2 clock 밀리게 함, edge 하나 뺌(모두 DIFFERS), UPD 65(읽지 못함으로 세고 DIFFERS 가 아님), CTL burst 에 같은 주기의 MAIN 응답을 넣음(DIFFERS), echo 를 80 tick 늦춤(NOT_JUDGED). 가짜 G474(`selftest/fake_g474.py`, pty)를 상대로 실행기와 같은 순서로 `cf_loop.py` 를 부르는 시험(`selftest/run_selftest.sh`)도 정상 AGREES, 결함 셋(주기 0.2 clock 밀림, 대조가 소수를 씀, echo 80 tick 늦음)을 각각 DIFFERS, DIFFERS, NOT_JUDGED 로 냅니다.

## 5. 예측 (시뮬레이션, 실행 전)

### 5.1 시뮬레이션의 차림

- `sim/run_sim.sh`: r5 tree(src `8c316b21`)를 가리키는 개인 빌드 폴더(`sim/mod`, tree 쪽은 symlink 만)에서 cocotb + Icarus 로 `sim/test_board_clkfollow.py` 하나를 돌립니다. fpga-work 코어 9 고정, nice 19 로 2026-12-24 21:40:52 ~ 22:03:33(1,357 s, 시뮬레이션 시간 27.9 ms)에 돌렸고 PASS 했습니다(`late` flag 없음, `@no_late_at_end`).
- 보드와 같은 순서로 이미지를 차례로 올립니다: `cf_echo`(p = 300, 1000) → `cf_cal`(edge 8 개, 보드는 64) → `cf_main`(p = 107, 1144, 235, 1700, 519, 10079 를 한 번의 적재 안에서) → `cf_ctl`(p = 235, 1144, 632). 둘째 burst 부터는 2.4 절의 gap → re-init 경로를 지납니다.
- G474 는 모형입니다: tick 을 1/144 MHz 보다 37 ppm 길게(두 시계가 맞지 않게), burst 마다 칩 clock 에 대해 임의 위상(`random.Random(20261225)`), 선 지연 2 ns(PA5 → P2)와 2.5 ns(P1 → PA6), TIM3 시작 지연 2 tick, capture 는 tick 으로 내림하고 2 tick 을 더한 뒤 65536 으로 나눈 나머지. 출력은 `main_clkfollow.c` 와 같은 형식의 `sim/out/vcp_sim.txt` 이고, 판정기가 보드 원문과 같은 규칙(`--sim`: 수의 하한만 없음)으로 읽은 결과가 `sim/out/prediction_table.txt` 입니다.

### 5.2 시뮬레이션 결과 (예측표)

정확한 칩 clock 으로 잰 값(`TRUE`, capture 양자화 없음)과, 판정기가 모형 G474 의 capture 로 잰 값입니다. 한도는 `TRUE` 열이 (i − 2)/16 + 2, 판정기 열이 그 값 + Q + A_RF(+0.347 + 0.1)입니다.

| 단계 | p (tick) | P (clock) | 소수 | TRUE 최악 d_i (i, 한도) | TRUE d_65 | 판정기 최악 \|d\|/한도 (i) | 판정기 ppm (한도) | 절대 지연 (clock) |
|---|---|---|---|---|---|---|---|---|
| MAIN | 107 | 37.154 | 0.154 | −1.462 (5, 2.188) | −0.712 | 0.659 (5) | −296.7 (2727.7) | 10.764 |
| MAIN | 1144 | 397.237 | 0.237 | −1.237 (3, 2.062) | −1.926 | 0.519 (18) | −69.4 (255.1) | 10.764 |
| MAIN | 235 | 81.600 | 0.600 | −2.413 (56, 5.375) | −0.815 | 0.448 (14) | −202.6 (1242.0) | 10.070 |
| MAIN | 1700 | 590.300 | 0.300 | −1.198 (6, 2.250) | +1.124 | 0.401 (6) | +28.0 (171.7) | 9.723 |
| MAIN | 519 | 180.215 | 0.215 | −1.505 (9, 2.438) | −1.545 | 0.510 (8) | −152.9 (562.4) | 11.459 |
| MAIN | 10079 | 3499.782 | 0.782 | +1.524 (9, 2.438) | −0.283 | 0.602 (9) | −1.6 (29.0) | 10.070 |
| CTL | 235 | 81.600 | 0.600 | — | −38.815 | 처음 밖 i = 5 (i_sure 12) | — | — |
| CTL | 1144 | 397.237 | 0.237 | — | −15.926 | 처음 밖 i = 11 (i_sure 31) | — | — |
| CTL | 632 | 219.453 | 0.453 | — | −29.512 | 처음 밖 i = 7 (i_sure 15) | — | — |

- echo: 칩만의 지연 4.01 ~ 5.98 clock(상승 평균 4.99, 하강 평균 4.97 ~ 5.00), 130 edge 모두 되돌아옴. 판정기가 capture 로 잰 평균 5.035 clock, A_RF = 0.1 clock.
- CAL: edge 간격 20000.000 clock(모두), 판정기의 ρ = 0.347235356(모형의 참값 0.347235069 와 0.8 ppm 차이, edge 8 개).
- 판정기의 결론: `CF_JUDGE AGREES main ok 6 outside_or_wrong 0 unreadable 0; ctl judged 3 exceeded 3`.

### 5.3 보드 예측 (실행 전)

1. 배선 관문: echo 세 burst 모두 64 edge, X = 66, 지연 평균은 칩의 5.0 clock 에 선과 capture 의 지연을 더해 5 ~ 9 clock(14 ~ 26 tick)으로 어림합니다. 관문의 폭(0 ~ 60 tick)은 이보다 넓습니다.
2. CAL: `I` 의 답이 `HSE24` 이면 ρ 는 명목에서 ±100 ppm 안, 세 번의 CAL 퍼짐은 2 ppm 이하로 어림합니다(보드 발진기의 정확도는 확인하지 않았으므로 어림).
3. MAIN: 144 burst 모두 64 edge, X = 0, 모든 i 에서 한도 안. 시뮬레이션의 최악 |d|/한도는 0.40 ~ 0.66 이었습니다. 응답 주기의 오차는 각 주기의 ppm 한도 안(37 clock 에서 약 2,700 ppm, 3500 clock 에서 약 29 ppm).
4. CTL: 판정 대상(명목 비로 24 개 중 17 개, 두 번 돌려 약 34 burst) 모두 i_sure 뒤와 i = 65 에서 한도 밖. d_65 는 대략 −63 f clock 입니다.
5. 절대 지연(판정에 넣지 않음): 10 + (echo 지연 − 4.99) ± 2 clock. 시뮬레이션은 9.7 ~ 11.5 clock 이었습니다.
6. 결론: `CF_JUDGE AGREES`.

### 5.4 가짜 G474 자가 시험 (`selftest/selftest.out`)

실행기와 같은 명령 순서(`I`, echo 3, CAL 4, MAIN 6 × 24, CAL 4, CTL 2 × 24, CAL 4)를 pty 위의 가짜 G474 에 보내고 판정했습니다. 정상: AGREES(main ok 144, ctl judged 34 exceeded 34). 결함: 주기 0.2 clock 밀림 DIFFERS, 대조가 소수를 씀 DIFFERS, echo 80 tick 늦음 NOT_JUDGED. 이 가짜 G474 의 칩 응답은 식으로 만든 것이며 RTL 이 아닙니다(판정기와 `cf_loop.py` 의 시험일 뿐입니다).


## 6. 멈춤

- `<증거 폴더>/STOP` 파일을 만들면 그 명령을 마치고 끝냅니다. 그때까지의 burst 를 4 절의 같은 기준으로 판정하고, 멈춘 까닭과 시각을 적습니다. 결과가 마음에 들지 않아 멈추는 일은 없습니다.
- 3.3 V 전류가 두 번 이어서 1,100 mA 를 넘으면 멈춥니다(`rep_loop.py` 와 같은 값).
- CF END 가 오지 않는 명령이 다섯 번 이어지면 멈춥니다.
- 핀 관문, G474 백업(원본이 아님), G474 핀 확인, ILA 의 J87-8 확인, 배선 관문, CAL 관문에서 실패하면 측정을 시작하지 않습니다. 까닭을 적고 고친 뒤 다시 부를 수 있습니다.
- 도구의 결함으로 멈추면 고친 내용과 첫 결과를 덧붙임 문서(`PREREG_board_clkfollow_ADD1.md`)에 적고 도장을 찍은 뒤 다시 합니다.

## 7. 이 시험으로 말할 수 없는 것

- FPGA 에 올린 v4 RTL 의 결과이며, 만든 칩의 결과가 아닙니다. 칩 clock 은 50 MHz 하나입니다.
- 보드 하나, 호스트 하나(NUCLEO-G474RE), 배선 하나, 실내 온도 하나입니다.
- 기준은 주기가 고정된 펄스열입니다. 주기가 바뀌는 중(드리프트)의 추종, 50 % 가 아닌 duty, 32 clock 아래와 3500 clock 위의 주기는 시험하지 않습니다.
- 주기를 한 번 읽어 쓰는 펌웨어이므로, 결과는 "한 번 읽은 값의 오차가 1/16 clock 안" 이라는 것까지입니다. 여러 번 읽어 따라가는 방식은 시험하지 않습니다.
- 정수 근처 주기가 몇 개 나올지는 잰 비에 달려 있고, 나오지 않으면 8/256 항은 시험되지 않습니다.
- 판정한 burst 가 모두 한도 안이어도 오류율이 0 이라는 뜻은 아닙니다. N 번에 0 번이면 95 % 상한은 약 3 / N 입니다.

## 8. 남은 위험

1. G474 펌웨어는 빌드만 했고 실물에서 돌린 적이 없습니다. TIM2 의 첫 edge 와 끝내기(CCR1 = 0 preload), TIM3 의 TRGO 시작, HSE 시작은 데이터시트와 RM 을 읽고 짰을 뿐입니다. 배선 관문(echo)과 CAL 관문이 G474 쪽 결함도 잡도록 두었습니다(echo 의 edge 수와 지연, CAL 의 간격).
2. 시뮬레이션의 G474 는 모형입니다(tick 37 ppm 느림, 선 지연 2 ns 와 2.5 ns, capture 지연 상수). 실물의 상승과 하강 지연 차는 A_RF 로 재서 더하지만, echo 로 잰 차와 응답 때의 차가 다르면 하강 edge 의 여유가 달라집니다.
3. HSE 가 서지 않아 HSI 로 돌면 CAL 퍼짐이 커질 수 있습니다. 그 경우 g 가 넓어져 정수 근처로 분류되는 주기가 늘고, 대조 판정 수가 줄어 `TOO_FEW` 가 될 수 있습니다.
4. 3500 clock 근처에서 ρ 의 1 ppm 은 소수 부분 0.0035 clock 입니다. CAL 세 번의 퍼짐이 크면 분류의 경계가 흐려집니다.
5. J87-8 은 PADS bit 18 이 켜진 동안만 구동되고 나머지 시간에는 G474 의 pull-down 만 있습니다. 이미지를 바꾸는 사이 PA6 에 edge 가 생겨도 그때는 capture 하지 않으므로 영향이 없다고 봅니다.
6. 대조 판정 범위(f 0.20 ~ 0.85)에 드는 수는 잰 비로 정해집니다. 명목으로는 17/24 입니다.

## 9. 고정할 파일 (sha256)

| 파일 | sha256 |
|---|---|
| `GATE/v3v4_20261222/board_clkfollow_20261225/run_clkfollow_board.sh` | `31ccc3010583e1598fcbc9fd4f53d95a92fb1a26ca9fe1174c66398a188e26ac` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/cf_common.py` | `60ca88dff3adb1ba9852f5c0b7f0fa14e8b79ecd4cdc388a72e7ca4d24a0e808` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/cf_loop.py` | `0ad135f616be3075a10fc1333bc19ce94bc7c4d96e41000f1d668414701a5222` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/judge_board_clkfollow.py` | `af05dd38dcfd92cdd755de8fce46394eddce510aa00f59e5f6ec4fdf764dc2b1` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/chip/make_images.py` | `69e68b75a94180b58e56cae40fd630c08e956314bb0e647ec78dc6bcf380bcdf` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/chip/cf_echo.pe` | `d661c5eb0ea3dc44547d1e650f00dc2abf58c57bfbd93b60421438fd76d71bc2` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/chip/cf_cal.pe` | `615b702d702a2e9acd8dcffedb8907dd3485264981d4887ab36c170bdfb2d693` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/chip/clkfollow_tx_board.pe` | `2d6646b3cf69053782de4a67632fb127a12367978ddbd1babfb40136a080a490` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/chip/clkfollow_tx_board_ctl.pe` | `03f49ab4ebd31c861153903f592bdf9441360bde71e7237b939dcb0c06b115c7` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/chip/images_board_clkfollow.json` | `0050674e91dee25375d33fe75d4ee4e66dc3906c0122c8d3fd416a18eedf7176` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/g474/main_clkfollow.c` | `1c349e350531da848b465c0cc57f713f8fdc7de2ad85b2dc8ac5648e547d643f` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/g474/startup.c` | `351da7bb1eaaefa71548e391d5605609f17d991d6ba9f56c510baacc0df82391` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/g474/g474.ld` | `f397fd179a9a52ff81e7069ae5f2e30ca6a5db6917e343091fc2fd470a75b797` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/g474/build_clkfollow.sh` | `ad4c83032754d3cb3d2ef1edc96cb1d6cd8a6138595284b8f916336991aadaab` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/g474/g474_clkfollow_hse.bin` | `0de55cf4a8399ff2d802465162bd1bebeea9d0ca853b0693a3aed66450be3400` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/g474/g474_clkfollow_hsi.bin` | `e4e3874422cd571c30beba91b13a9f7b7ba41bdadd6b3263518378b1460f1988` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/sim/test_board_clkfollow.py` | `cdf2853bbf2567ec0502e62e118aa7ae224bfe4bbc7f925970cd38ab87601302` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/sim/run_sim.sh` | `1d4362230a21c1a5ba29e71cbcb6c01b1ddfc6cd92b36c8df502fe64d108df7e` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/sim/out/vcp_sim.txt` | `dff91aec56c63630caf112bd24411fd8c8c283a013d8ded3e65cc50b1f9104ba` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/sim/out/prediction_table.txt` | `089c6e91d0c7ff0afa292a4a5b3850360b0c594ed999acf0ff27a76126473503` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/selftest/fake_g474.py` | `4d47665c7bd6efaf88b6655ae5b85008c9f13fcdd27f8e38819323bcd4da2dbb` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/selftest/run_selftest.sh` | `7836fdac5913241c9a2a0a1f87f05a32d9d94ca4fd3449fce284a79416ed4b10` |
| `GATE/v3v4_20261222/board_clkfollow_20261225/selftest/selftest.out` | `404711893565f576de8ef5bbb5622e3280792138d898610589d1f4bd01aac6f5` |
| `GATE/v3v4_20261222/r5_clkfollow_sub2/clkfollow_tx.pe` (바꾸지 않음) | `dab7b67d6792125ce2e827222addd802a052531341b3b93b78be5a29492d63f2` |
| `GATE/v3v4_20261222/board_k3b_v4_20261224/k3b_board.py` (바꾸지 않음) | `7941ff47c4cff1e9d6d6ea23ab0a725e2e190e19259296da4afad770df808c80` |
| `02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit` (바꾸지 않음) | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
| `02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/contention_check_k3b.py` (바꾸지 않음) | `64b727602aa52e1db7937a829016426812678dd710947e3efd4d6c9180e5a8c4` |
| `BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/pe_demo.py` (바꾸지 않음) | `0f16590ad40bc2bdd51c8f9696d89e78059fb3145dfddb1f89014a94bc3bd0d0` |
| `07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/g474_spi_master/main_autooff2.c` (바꾸지 않음) | `aee3f6582a011a88b0bf0dfee57ec050bac4199f486b32b525532a0906558cdf` |

이 표의 값은 초안과 같습니다. 실행기는 이 문서에 각 파일의 sha256 이 있는지 확인합니다.
