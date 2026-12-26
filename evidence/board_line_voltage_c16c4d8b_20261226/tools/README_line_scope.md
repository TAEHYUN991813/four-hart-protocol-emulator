<!-- 8시간 시험의 UART·spic 오류(S0·S1 이 잠깐 끊김) 원인을 가리기 위한 G474 진단 프로그램 uart_scope 와 PC·보드 도구 묶음의 설명서(부르는 법, 바꾼 것, ADC 영향 근거, 판별 규칙, 시험 결과, 남은 위험) -->
# line_scope: S0·S1 줄 진단 묶음 (uart_scope)

보드·ST-LINK·VCP 에는 손대지 않았습니다. 실행은 지휘 세션이 합니다.
근거 줄 번호는 `J/05_REFERENCE/datasheets_20261216/` 아래 텍스트 기준입니다(RM = `RM0440/rm0440.txt`, DS = `DS12288/stm32g474re.txt`).

## 0. 부르는 명령

```
cd $H/line_scope
PLAN=plan_scope_first.tsv PRECHECK_ONLY=1 UNITS_DEV=1 bash run_units.sh    # 점검(PRECHECK_PASS 확인함)
PLAN=plan_scope_first.tsv UNITS_DEV=1 bash run_units.sh                    # 첫 실행: 적시기 감시 8분 + echo 11.5분, 한도 1230 s
python3 -B classify_scope.py <증거폴더>/run_main/scope_wet8_echo12.txt       # 판별
```

- 증거 폴더는 `40_BOARD_EVIDENCE_20261119/g474_scope_dev_c16c4d8b_<시각>/` 입니다.
- 다른 계획표 두 개도 PRECHECK_PASS 입니다.
  - `plan_scope_60.tsv`: 1 Mbaud 30분 줄과 115200 30분 줄입니다. 줄마다 처음 5분은 적시기 감시입니다.
  - `plan_scope_watchpd.tsv`: 둘째 선택인 pull-down 감시 9분입니다.

## 1. 줄 방향 (지휘 정정과 같음)

- `g474_uart_unit.c` 는 SWAP = 1 입니다. TX = PA10(S1, push-pull), RX = PA9(S0) 입니다.
- 칩 `uart_echo.pe` 는 P0 = TX, P1 = RX 입니다.
- 그래서 uart 시험에서 칩 → G474 방향은 **S0** 입니다. S1 은 G474 가 직접 몹니다.
- spic 에서는 S1 이 칩의 SCK(칩 → G474)이고, S0 는 MOSI 입니다.

## 2. G474 프로그램 `g474/g474_uart_scope_unit.c`

- 등록본 `g474_uart_unit.c` 의 사본입니다. 기존 명령(uart, echo, ustat, uoff, enc, pwm)과 답은 그대로 두었습니다.
  - 바뀐 것은 첫 줄 주석, 머리 주석, U_INIT 문구(`uart_scope` 추가), all_off 안의 `if (adc_on) adc_stop();` 입니다.
  - 핀, 칩 프로그램(images_uart.json 사본), 데이터 생성(xorshift32)은 같습니다.
- 빌드: `taskset -c 4 nice -n 19 bash g474/build_scope.sh` → BUILD_PASS 입니다.
  - libgcc 기호가 없고, RAM 은 87,432 B / 96 KB 입니다(스택 8 KB 남김 검사 통과).
  - bin: `g474/build/g474_uart_scope_unit_flash.bin`, 21,977 B, sha256 `8450b0d7092a9e6046a2b134552b9119912a44a3b79e912aab1b21eae7e55308`
- 원본 재빌드: `ref/` 에서 등록 build.sh 사본으로 빌드했습니다. 등록 bin(8e57be8f…, 6,797 B)과 `cmp` 결과가 같습니다. 도구가 같다는 뜻입니다.

### 새 명령 (모두 한 명령에 한 줄 답)

| 명령 | 하는 일 | 답 |
|---|---|---|
| `scope <n> <seed> <block> <gap_bits> <maxev>` | echo 와 같은 송수신을 하면서 ADC2 로 S0·S1 을 계속 담습니다. 사건이 나면 창을 남기고 다시 맞춘 뒤 이어 갑니다 | `U_SCOPE sent= got= bad= ... events= kept= dropped= ... s0_* s1_*` |
| `uwet <s> <burst> <idle_ms> <maxev> [mV]` | **적시기 감시**(지휘 최신안)입니다. 칩은 echo 를 돌립니다. 바퀴마다 글자 burst 개를 보낸 뒤 PA10 을 analog 로 놓고(S1 은 풀업만 남음), idle_ms 동안 S0·S1 이 mV(기본 2500) 아래로 내려가는지, 또는 아무것도 안 보냈는데 글자가 들어오는지 봅니다 | `U_WET s= cycles= burst_bad= idle_rx= events= kept= ... s0_mean_mv= s0_min_mv= s0_below= s1_...` |
| `uwatch <s> <maxev> <8\|10>` | **둘째 선택**입니다. 칩이 P0·P1 을 놓은 상태에서 PA9 와 PA8 또는 PA10 을 내부 pull-down 입력으로 두고 봅니다(문턱 2.6 V) | `U_WATCH ...` (같은 꼴) |
| `uev <i>` | 마지막 명령에서 남긴 사건 i 를 냅니다 | `U_EV i= kind= idx= us= sent= got= ... order= sps= wthr= exp= rx= pexp= post= S=<hex>` |

사건(scope)은 다음 가운데 하나가 처음 날 때입니다.
- 틀린 글자, 또는 보낸 것보다 많이 받은 글자(K_BAD)
- PE, FE, NE, ORE 깃발
- 받을 글자가 있는데 16 글자 시간 동안 아무것도 안 옴(K_LATE)

사건이 나면 다음 순서로 처리합니다.
1. 뒤로 0.3 ms 를 더 담습니다. 그동안 온 글자는 `post`, 그 기대값은 `pexp` 에 남깁니다.
2. ADSTP 로 ADC 를 멈추고 창 4,608 표본을 복사한 뒤, ADC 를 다시 켭니다.
3. 송신기가 빌 때까지 기다립니다. 2 ms 동안 아무것도 안 오면(최대 100 ms) 넘어갑니다.
4. 다음에 보내는 글자부터 다시 비교합니다.

그 밖의 규칙입니다.
- 한 실행(PC 스크립트 하나)에서 창은 16개까지 남깁니다. 그 뒤로는 세기만 합니다.
- 한 scope 에서 사건이 200개를 넘으면 `fail too many events` 로 끝냅니다.

`uwet` 사건의 기록입니다.
- `got` 은 **burst 의 마지막 글자가 돌아온 때부터의 us** 입니다.
- `idx` 는 바퀴 번호입니다.
- kind 비트는 rx(1: 보내지 않았는데 글자가 옴), S0(64), S1(128), awd(256: 깃발만 섰음)입니다.

### 바퀴(줄) 한 줄 — 느린 변화(풀업 접촉 저항)를 보려고

- `U_SCOPE` 의 `s0_hi_mode / hi_min / hi_q001 / lo_mode / lo_max / n_hi / n_lo / rises / rise_ns / glitch` 와 s1 의 같은 칸을 씁니다.
  - stable 표본만 셉니다. 같은 채널의 바로 앞 표본과 같은 쪽(1.0 V 위/아래)인 표본이 stable 입니다.
  - `rise_ns` 는 10 %→90 % 상승 시간의 **평균** 추정입니다(최빈값이 아님).
    - 표본 간격(S0 555.6 ns)이 상승 시간(130 ns 남짓)보다 길어서 하나하나 잴 수 없습니다.
    - 그래서 상승 엣지 둘레 표본 가운데 10~90 % 띠에 든 수 × 평균 간격 ÷ 엣지 수로 셉니다.
    - 흉내 장치(τ 60 ns, 이론값 132 ns)에서 138 ns 가 나왔습니다.
- `U_WET` / `U_WATCH` 는 1분에 한 줄입니다. 칸은 두 줄의 평균(mV), 최솟값, 문턱 아래 표본 수, 사건 수입니다.
  - 적시기 감시에서는 쉬는 구간 표본만 셉니다.
  - pull-down 방식에서 R18·R5 접촉 저항이 1 kΩ 늘면 평균이 약 75 mV 내려갑니다. 40 kΩ 과 1.5 kΩ 의 분압에서 나온 값입니다.

## 3. ADC 설정과 근거

| 항목 | scope (echo 중) | uwet / uwatch |
|---|---|---|
| 순서 (SQR1, RM 21.7.11) | S0, S0, S0, S1 (IN4, IN4, IN4, IN3) | S0, S1 |
| 샘플 시간 (SMPR1, 21.7.6) | 6.5 cycle | 2.5 cycle |
| 변환당 | 15 cycle @ 36 MHz | 11 cycle |
| 표본률 | 2.4 MS/s: S0 1.8 MS/s, S1 0.6 MS/s | 3.27 MS/s: 줄마다 1.64 MS/s (0.61 us) |
| 창 4,608 표본 | 1.92 ms (사건 앞 1.62 ms) | 1.41 ms (앞 1.1 ms) |
| 문턱 | 1.0 V(수준 나눔) | AWD1 2.5 V(uwet) / 2.6 V(uwatch) |

- 핀 확인: PA7 = ADC2_IN4, PA6 = ADC2_IN3 입니다(DS 3990~4005 줄). 둘 다 fast channel 입니다.
  - uart 프로그램에서 PA6·PA7 은 enc 명령 말고는 쓰지 않습니다. bus_pins_detach 가 analog, 풀 없음으로 둡니다.
  - RM 9.3.2(21350 줄 부근)는 ADC 입력이 analog 모드여야 한다고 적고 있고, 이 조건을 지킵니다.
- 클록은 CKMODE = 11(HCLK/4 = 36 MHz)이고, 분해능은 8 bit 입니다.
  - DMA2 ch1 / DMAMUX ch8 / 요청 36 을 원형으로 씁니다. 링은 8,192 B 입니다.
  - VREFINT 보정은 spic_diag 와 같습니다(ADC1 ch18 을 명령마다 한 번).
- AWD1 설정입니다(RM 21.4.28, 43340~43450 줄, table 172·173).
  - CFGR 의 AWD1EN = 1, AWD1SGL = 0 으로 모든 regular 채널을 봅니다.
  - 8 bit 에서는 DATA[11:4],0000 으로 비교하므로 LT1 = code << 4, HT1 = 0xFF0 으로 둡니다(TR1, 21.7.8).
  - AWDFILT 는 여러 채널일 때 쓸 수 없어서 0 입니다.
  - 깃발 ISR bit 7 을 폴링합니다. 창 안의 어느 채널이 내려갔는지는 표본으로 정합니다.
- **echo 중에는 AWD 를 쓰지 않습니다.** 데이터가 계속 문턱을 넘나들기 때문입니다. uwet 는 burst 동안 깃발과 표본을 버리고, 쉬는 구간만 봅니다.
- pull-down 입력 핀(PA9 등)과 analog 핀(PA7 등)이 같은 줄에 있어도 괜찮은지 확인했습니다.
  - 둘은 서로 다른 핀이 바깥 줄에서 만나는 것뿐입니다. 입력 모드 핀은 슈미트 트리거만 켜지고 정적 전류가 없습니다(RM 9.3.11, 9.3.12).
  - 줄에 더해지는 부하는 RPD 25~55 kΩ(typ 40 kΩ, DS 8604 줄) 하나입니다. 정상 high 는 3.3 × 40/41.5 ≈ 3.18 V 입니다.

## 4. ADC 가 받기·답 내기에 주는 영향 (spic_diag README 5절과 같은 셈)

1. DMA2 만 씁니다. uart 프로그램은 DMA 를 쓰지 않습니다. 버스 점유는 AHB2 와 SRAM1 에서 약 5 % 이고, USART 는 FIFO 8단 폴링이라 영향이 없습니다.
2. **샘플 커패시터 주입**(CADC 5 pF, DS 9214 줄)
   - S0 (칩 TX + 1.5 kΩ 풀업)
     - spic_diag 와 같이 최악 0.37~0.55 V 이고, τ 45~68 ns 안에 돌아옵니다.
     - '1' 이 3.3 V 이면 바닥이 2.75 V 이상이라 VIH 2.31 V 보다 높습니다.
     - S0 는 이제 S1 과 번갈아 담기므로, 앞 채널(S1)이 '0' 일 때만 최악이 됩니다.
   - S1 (scope 중)
     - G474 PA10 이 push-pull(중간 속도)로 몰기 때문에 주입은 무시할 수 있습니다.
   - uwet 의 쉬는 구간
     - S1 이 풀업만 남지만 두 채널이 모두 high(같은 전압)라 주입 전하가 거의 없습니다.
3. **S1 을 놓는 것(uwet)**
   - 쉬는 구간에 PA10 을 analog 로 바꿉니다. TX 는 idle high 이고 줄도 풀업으로 high 라 펄스가 생기지 않습니다(RM 40.5.5).
   - burst 를 시작할 때 AF 로 되돌리는 것도 같은 까닭으로 펄스가 없습니다.
   - S1 이 처지면 칩이 가짜 글자를 받아 되돌려 보낼 수 있습니다. 이것도 rx 사건으로 잡힙니다.
4. **지휘의 안과 다른 점 하나**
   - uwet 에서 PA9 는 analog 가 아니라 AF 입력(풀 없음)으로 둡니다. 실패한 echo 와 같은 조건입니다.
   - 이렇게 두어야 "아무것도 안 보냈는데 들어온 글자"를 USART 로 함께 잡을 수 있습니다. 전기적으로는 둘 다 고저항이고 풀이 없습니다.
   - PA8 은 analog 입니다.
5. 평균 부하, 누설, 상승 시간 증가는 spic_diag README 5-3 과 같습니다(+17 % 이하, 수십 uA).

## 5. 판별 규칙 (`classify_scope.py`)

echo 사건(scope)은 다음 순서로 판별합니다. 기준은 사건 앞 3 글자 시간 구간과 사건 글자 하나의 구간입니다.

| 표시 | 조건 | 문턱의 근거 |
|---|---|---|
| da | S0 가 2 글자 시간보다 오래 high(≥ 2.9 V)에 머물고, 그동안 S1 에 상승이 있음 → J87 쪽 가닥(풀업은 붙어 있음) | 정상 흐름의 high 연속은 많아야 10 비트(stop, gap, 1 8개)입니다 |
| da | S0 low 연속이 0.95 글자 + 1 us 보다 김 → 풀업과 가닥이 함께(또는 칩이 붙잡음) | 정상 low 연속은 많아야 10/11 비트(0x00 에 짝 패리티)입니다. 1 us 는 표본 간격 여유입니다 |
| na | 사건 글자에서 S0·S1 low 가 함께 0.4 V 위이거나, high 가 함께 2.9 V 아래이고 S0 low 가 들뜸 → GND(또는 전원) | 정상 low 는 0.05 V 안팎입니다(칩이 세게 당김, G474 push-pull) |
| ga | 사건 글자의 S0 stable high 가 1.3~2.3 V 이고 low 는 정상 → 풀업을 잃음(칩은 정상) | 풀업이 없으면 FPGA 패드만으로 약 1.35 V 입니다(지휘). 2.3 V 는 VIH 2.31 V 입니다(DS table 54) |
| ma | 사건 앞 구간 S0 에 표본 한 개짜리 펄스가 있음(115200 처럼 한 비트가 4 표본 이상일 때만) → 잡음 | |
| ra | 115200 에서 S0 표본을 UART 로 풀어 마지막 글자를 비교함. 선 = 받은 값이면 칩이 다른 것을 보냄(또는 S1 에서 다른 것을 받음), 선 = 기대값이면 PA9 가닥 / G474 입력 | |
| ra? | 1 Mbaud: S0 는 비트당 1.8 표본이라 비트를 가를 수 없습니다. 수준만 정상입니다 | |

감시 사건(wet / watch)은 다음과 같이 판별합니다.

| 표시 | 조건 |
|---|---|
| w-R18 | S0 만 문턱 아래입니다. 1.2~1.5 V 이면 "FPGA 의 약한 '1' 만 남음"을 덧붙입니다 → R18 쪽(5h, R18 다리, + 레일) |
| w-R5 | S1 만 문턱 아래입니다 → R5 쪽(9h→6h, 6줄 j→위 + 레일) |
| w-rail | 둘이 함께 문턱 아래입니다 → + 레일이나 J55-11 |
| w-rx | 표본은 문턱 아래로 가지 않았는데 글자가 들어왔습니다 → 0.61 us 보다 짧은 펄스, 또는 PA9 쪽 |

- 감시 사건 없이 echo 사건만 있으면 NOTE 를 냅니다. 이때는 FPGA 쪽 가닥(S0: J87-2, 1j, R24 / S1: J87-8, 24j, R33, 27j~9j)이나 PA9·PA8 가닥을 봅니다.
- 끝에는 LEVELS(바퀴별 최소·최대·처음·끝)와 WET_MINUTES / WATCH_MINUTES 를 요약합니다.

## 6. PC·보드 스크립트

`pc/uart_scope_pc.py <tty> <out> <part> ...` 는 부분을 차례로 부릅니다.
- `wet <분> <brr> <fmt> <burst> <idle_ms> [mV]`
- `watch <분> [8|10]`
- `echo <분> <echo_s> <brr> <fmt> [<brr> <fmt> ...]`

echo 부분은 다음과 같이 돕니다.
- 매번 짧은 탐침(16 글자, 깨끗해야 함)으로 칩의 설정을 찾습니다. 맞는 것이 없으면 PROBE_FAIL 을 적고 1초 뒤 다시 합니다.
- 사건이 난 뒤 다시 탐침했을 때 설정이 바뀌었으면, 그 사건은 EV_SWITCH 로 따로 셉니다.

남기는 것은 다음과 같습니다.
- 사건마다 파일 `<out>_evNN.txt` 를 남깁니다. 첫 줄은 벽시계 시각, 둘째 줄은 U_EV 원문입니다.
- 기록 파일 끝 두 줄은 `DONE uart_scope ...` 와 `SCOPE_DONE events N minutes M` 입니다. run_units 의 PART 줄에는 마지막 줄이 보입니다.

보드 스크립트 `board/uart_scope_board.py <images> <key> <seconds> <phase> ...` 는 units_board.py 꼴입니다.
- 단계는 `0=<hex>:<s>`(설정 바이트로 echo 를 돌림)와 `rel:<s>`(적재만 하고 하트를 돌리지 않음) 두 가지입니다.
- `rel` 에서는 적재의 soft reset 이 모든 핀을 놓습니다(docs/architecture.md 149 줄). uwatch 용입니다.
- 단계는 시간이 끝날 때까지 되풀이합니다. 단계 끝마다 칩 계수기(WATCH)와 STATUS 를 적습니다.
- 칩 설정은 단계마다 하나라서, 한 줄 안에서 1 Mbaud 와 115200 을 바꾸려면 단계를 둘 둡니다. 계획표에서는 줄을 둘로 나눴습니다.

## 7. 실행기 `run_units.sh` (사본; 바꾼 줄은 `run_units.diff`)

- 바꾼 것은 세 줄입니다.
  - 주석
  - 증거 폴더 이름 `g474_scope*`
  - VCP 인사 표에 `uart_scope` 추가
- owner, soak 잠금, 원본 플래시 복원, pin gate, ILA 확인은 그대로입니다.
- **줄별 시간 한도**는 원래 6열(seconds)입니다. 이 값이 보드 스크립트 한도, `timeout $sec` PC 한도, zcu_exec 한도(sec + 120)가 됩니다.
  - 그 밖에 줄 길이를 자르는 곳은 없습니다. zcu_exec 의 기본 900 s 도 sec + 120 으로 덮입니다.
  - 첫 계획 1230 s, 60분 계획 1860 s × 2 를 그대로 받습니다.
- UNITS_DEV 없이 돌리는 등록 실행은 judge_units.py 가 이 폴더에 없어서 끝에서 실패합니다. 이 묶음은 개발 측정(UNITS_DEV=1)용입니다.

## 8. 시험 (이 PC, 코어 4)

- BUILD_PASS, 원본 재빌드 동일(2절), PRECHECK_PASS 3개 계획표(0절)입니다.
- 흉내 시험 `dev/test_emu.sh` → `dev/test_emu_out.txt` 입니다. 펌웨어를 이 PC 용으로 컴파일했고, 칩 되돌림·S0/S1 전압·ADC/DMA/AWD 를 모형으로 두었습니다.
- 각 경우에서 고장을 하나씩 심어 덤프와 판별이 맞는지 보았습니다.

| 경우 | 심은 것 | 판별 |
|---|---|---|
| clean | 없음 | 사건 0 |
| weak | S0 high 1.35 V | ga |
| gnd | 두 줄 low +0.8 V | na |
| hi | S0 3.25 V 고정, 되돌림 없음 | da(high) |
| low | S0 0 V 고정 | da(low) |
| pin | 선은 맞고 USART 만 틀림 | ra(PA9) |
| chip | 칩이 다른 글자를 보냄 | ra(칩) |
| glitch | 300 ns 펄스 | ma |
| fast | 1 Mbaud 에서 hi, pin | da, ra? |
| wet0 | 쉬는 중 S0 → 1.35 V | w-R18, 마지막 글자 뒤 us 기록 |
| wetb | S0·S1 함께 | w-rail |
| watch0 | S0 2 us 열림 | w-R18 (2 표본 잡힘) |
| watchb | 둘 다 5 us 열림 | w-rail |
| mixed | wet 다음 echo | 두 부분이 이어짐 |

- 흉내 장치는 시각 모형이 아닙니다(레지스터 접근 8 클록). 루프 지연과 버스 지연은 보드에서만 확인됩니다.

## 9. 남은 위험

- 1 Mbaud echo 에서는 S0 비트를 풀 수 없어 ra 와 다(PA9)를 가르지 못합니다. 115200 줄이나 적시기 감시가 그 몫입니다.
- 적시기·pull-down 감시에서 문턱 아래 시간이 0.6 us 보다 짧으면 표본 사이로 빠질 수 있습니다.
  - pull-down 감시에서는 40 kΩ × 줄 용량 30~45 pF 로 τ ≈ 1.6 us 입니다. 열린 뒤 0.3 us 면 2.6 V 아래로 가므로, 1 us 열림은 한두 표본에 걸립니다(흉내에서 2 us 열림을 2 표본으로 잡음).
- 사건 창은 RAM 때문에 1.41~1.92 ms 입니다(요구 "약 2 ms" 보다 조금 짧음).
- S1 을 놓는 uwet 에서는 S1 이 처지면 칩이 가짜 글자를 받아 되돌릴 수 있습니다(rx 사건으로 보임). 이 상태는 실패한 echo 조건과 다릅니다. S1 쪽 결과는 따로 읽어야 합니다.
- CADC 의 남은 전압은 데이터시트에 없습니다. 주입량은 0 V 를 놓고 셈한 최악입니다.
- 이 이미지는 등록되지 않았습니다.

## 10. 파일

| 파일 | 내용 |
|---|---|
| `g474/g474_uart_scope_unit.c`, `g474/build_scope.sh`, `g474/build/` | 진단 펌웨어, 빌드, bin |
| `g474/common.h`, `startup_flash.c`, `g474_flash.ld`, `images_uart.json` | 등록본 사본(바꾸지 않음) |
| `ref/` | 원본 uart 사본·재빌드 결과, units_board.py 사본 |
| `board/uart_scope_board.py` | 보드 스크립트(단계) |
| `pc/uart_scope_pc.py` | PC 스크립트 |
| `classify_scope.py` | 판별·요약 |
| `run_units.sh`, `run_units.diff` | 실행기 사본과 바꾼 줄 |
| `plan_scope_first.tsv`, `plan_scope_60.tsv`, `plan_scope_watchpd.tsv` | 계획표 |
| `dev/emu_uart_scope.cpp`, `dev/test_emu.sh`, `dev/test_emu_out.txt` | 흉내 시험 |
