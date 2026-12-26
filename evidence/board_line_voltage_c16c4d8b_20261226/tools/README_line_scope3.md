<!-- line_scope2 에 G474 가 SWD 호스트가 되어 F446 의 SWJ-DP 를 일부러 SWD 로 바꾸는 판(line_scope3)의 설명서(부르는 법, 더한 것, 판단 규칙, 지휘의 셈 검토, 시험, 남은 위험) -->
# line_scope3: H-F446 을 일부러 일으키는 판

`line_scope2/` 의 사본입니다. line_scope2 는 그대로 두었습니다. 앞의 기능은 사본으로 둔 `README_line_scope.md`, `README_line_scope2.md` 를 봅니다.

## 0. 부르는 명령

```
cd $H/line_scope3
PLAN=plan_scope3_f446_a.tsv PRECHECK_ONLY=1 UNITS_DEV=1 bash run_units.sh   # PRECHECK_PASS 확인함 (b 도)
PLAN=plan_scope3_f446_a.tsv UNITS_DEV=1 bash run_units.sh                   # 1~4단계, 약 19분, 한도 1150 s
PLAN=plan_scope3_f446_b.tsv UNITS_DEV=1 bash run_units.sh                   # 1~5단계, 약 29분, 한도 1730 s
python3 -B classify_scope.py <증거폴더>/run_main/scope3_f446_a.txt
```

| 단계 | 보드 단계 | PC 부분 |
|---|---|---|
| 1 | `rel:40` (칩 적재, 하트 정지: soft reset 이 모든 핀을 놓음, docs/architecture.md 149 줄) | `f446 swd 100 7` |
| 2 | `0=001908000100000000:520` (echo, 1 Mbaud) | `waitrun` → `wet 3` → `echo 5` (S3 은 놓아 둠) |
| 3 | `rel:40` | `waitrel` → `f446 jtag 100 7` |
| 4 | `...:550` | `waitrun` → `wet 3` → `echo 5` |
| 5 (b만) | `rel:40`, `...:570` | `waitrel` → `f446 swd` → `hold 1` → `waitrun` → `wet 3` → `echo 5` → `hold 0` |

- PC 와 보드는 시계를 맞추지 않습니다. 대신 칩이 되돌리는지로 맞춥니다.
  - `waitrun` 은 탐침이 깨끗해질 때까지(칩이 돎) 기다리고, `waitrel` 은 탐침이 두 번 연달아 실패할 때까지(칩이 놓임) 기다립니다. 둘 다 180 s 가 한도입니다.
  - 보드의 run 단계는 PC 의 wet 3 + echo 5(약 8분 10초)보다 길게 잡았습니다.
- 계획 b 는 25분을 넘습니다. 시간이 모자라면 a 만 돌립니다.

## 1. 더한 것 (`g474/g474_uart_scope3_unit.c`)

- 빌드 결과: BUILD_PASS, libgcc 없음, RAM 87,460 B 입니다.
  - bin `g474/build/g474_uart_scope3_unit_flash.bin`, 26,567 B, sha256 `cfd1f8c298e74bcb6aee80288dd8299d247bf073d0f0306e59ee19bf0f32eb2c`
- `f446 swd <n> <7|9>`: G474 를 SWD 호스트로 씁니다.
  - SWCLK = PA4(S3), SWDIO = PA7 이나 PA9(S0) 입니다. F446 PA13 은 R30 220 Ω 뒤에 있습니다.
  - 반 주기 5 us(약 100 kHz)이고, CMSIS-DAP 순서(SWCLK 쉼은 high, 쓰기는 SWCLK low 동안, 읽기는 올라가기 직전)를 따릅니다.
  - 차례: 1 을 56개 → 0xE79E(LSB 먼저) → 1 을 56개 → idle 8 → DPIDR 읽기 n번입니다.
  - 읽기 한 번은 요청 0xA5, turnaround, ACK 3비트, 자료 32비트, parity, turnaround, idle 8 입니다.
  - 답: `U_F446 mode=swd reads= ok= ack_ok= ack_bad= par_bad= other= dpidr=0x... last_ack=`
    - ok 는 ACK 가 OK(001)이고, parity 가 맞고, 값이 0x2BA01477 인 수입니다.
  - **F446 에는 아무것도 쓰지 않습니다.** DP/AP 쓰기, 플래시, 리셋이 없습니다. 끝나면 두 핀을 놓고(analog), F446 은 SWD 에 남깁니다.
- `f446 jtag <n> <7|9>`: 1 을 56개 → 0xE73C → TMS 1 로 8 클록을 보냅니다. 그 뒤 n번, 전환열 없이 "1 을 56개 + idle 8 + DPIDR 읽기"를 시도합니다. 기대는 ACK 없음(ok = 0)입니다.
- PC 부분 `f446`, `waitrel`, `waitrun` 을 더했고, classify 에 `F446` 줄 요약을 더했습니다.
- `run_units.sh` 사본은 인사 표에 `uart_scope3` 를 더한 것이 전부입니다(`run_units.diff`).

## 2. 판단 (지휘)

| 결과 | 판단 |
|---|---|
| 1단계 DPIDR ok > 0 이고, 2단계에서만 S0 사건(w-F446, 약 0.4 V)이 나며, 4·5단계에서는 안 남 | 원인 확정(H-F446) |
| 1단계 DPIDR 0/100 | F446 이 이 선으로 SWD 를 받지 않음 → H-F446 은 버림 |
| 3단계 jtag 뒤 0/100 | 되돌림이 된 것 |

- DPIDR 0x2BA01477 은 STM32F4 SW-DP 의 값입니다. RM0390 33.8.3 에 있다고 지휘가 적었습니다. **RM0390 본문은 이 PC 에 없어 확인하지 못했습니다**(datasheets_20261216 에는 RM0440, DS12288, UM1724 등만 있음). 값이 다르면 `other` 로 셉니다.
- F446 의 NRST 는 GND 입니다. SW-DP 는 디버그 쪽이라 리셋 중에도 답하는 것이 보통입니다(connect under reset). 이 점은 보드에서만 확인됩니다. 0/100 이 이 때문일 수도 있다는 점을 남깁니다.

## 3. 지휘의 셈 검토 (ARM ADIv5 SWJ-DP 의 규칙, 공개 문서 IHI0031; 이 PC 에 본문 없음, 기억에 기댐)

지휘의 셈: "SPI 줄에서 S3 = chip-select(전송마다 한 번), S0 = MOSI(임의 자료)라 F446 에 임의 비트가 한 바퀴에 6만 개쯤 들어가고, 16비트 0xE79E 는 한 바퀴에 한 번꼴로 우연히 맞을 수 있다(앞에 1 이 50개 넘게 필요하면 더 드묾)."

틀린 데는 넷입니다.

1. **F446 이 받는 비트 수는 MOSI 비트 수가 아니라 S3 의 올라가는 엣지 수입니다.**
   - SWD 는 SWCLK 의 올라가는 엣지마다 SWDIO 를 한 번 읽습니다.
   - S3 이 전송마다 한 번 움직이는 chip-select 라면, 한 전송에 한 비트(그 순간의 S0 값)만 들어갑니다. 한 바퀴의 비트 수는 그 바퀴의 전송 수(spic 한 줄 2,000개)와 같고, "6만" 은 엣지 수로 다시 세야 합니다.
   - 그 비트는 대개 CS 가 바뀌는 순간의 MOSI 값입니다. 쉼 수준이나 마지막 비트이므로 "임의" 가 아닙니다.
   - spic 줄에서는 칩이 SCK 를 S1 로 내고 S3 은 아무도 몰지 않습니다(칩 P3 은 읽기만, G474 PA4 는 analog). 이때 F446 이 보는 엣지는 떠 있는 S3 에 옆 줄이 실어 준 잡음입니다. 그 수는 셈으로 정할 수 없고, U_LVL 과 wet 창의 S3 이 보여 줍니다.
2. **16비트 창이 아무 자리에서나 맞으면 되는 것이 아닙니다.**
   - SWJ-DP 는 1 이 50개 이상 이어진 직후의 16비트만 전환열로 봅니다.
   - 그래서 기회의 수는 "비트 수 / 2^16" 이 아니라 "1 이 50개 넘게 이어지다 끊긴 횟수" 입니다. 그 끊김 비트 자체가 0xE79E 의 첫 비트 0 이므로, 기회 하나의 확률은 2^-15 입니다.
   - 쉬는 동안(S0 high)에 S3 엣지가 계속 오면 1 의 연속은 쉽게 생깁니다. 대신 기회는 쉼이 끝날 때마다 한 번뿐입니다.
3. **전환만으로는 S0 가 끌리지 않습니다.** F446 이 SWDIO 를 모는 것은 ACK·자료를 낼 때뿐입니다. 여기까지 가려면 셋이 더 있어야 합니다.
   - 전환 뒤 줄 리셋(1 을 50개 이상)
   - 올바른 요청 머리(start 1, stop 0, park 1, parity 맞음): 8비트 가운데 자유 비트가 4개라 무작위로는 1/16 입니다.
   - 첫 요청은 DPIDR 읽기여야 합니다. 아니면 프로토콜 오류로 다음 줄 리셋까지 답하지 않습니다(ADIv5 의 "DPIDR read after line reset" 규칙).
   - 셋 다 맞아도 F446 은 3 + 33 클록만 몹니다. S0 를 쉼 동안 low 로 붙잡으려면, F446 이 0 을 내는 클록에서 SWCLK 가 멈춰야 합니다. ACK OK = 1,0,0 이라 둘째·셋째 비트가 0 입니다.
4. "앞에 1 이 50개" 조건은 덤이 아니라 필수입니다(2번).

정리: "한 바퀴 한 번꼴" 은 1 의 연속이 끊긴 횟수 × 2^-15 × (줄 리셋·머리·DPIDR 조건)으로 바꿔야 합니다. 앞의 수는 S3 엣지가 언제 오는지에 달려 있어 셈으로 정할 수 없습니다. 그래서 이 판은 셈 대신 일부러 SWD 로 바꾸어 S0 가 끌리는지를 봅니다.

## 4. 시험 (이 PC, 코어 4)

- 흉내 장치에 F446 SWJ-DP 대역을 더했습니다.
  - JTAG 로 시작합니다. 1 이 50개 이상 이어진 뒤 0xE79E 가 오면 SWD 로, 0xE73C 가 오면 JTAG 로 바꿉니다.
  - SWD 에서는 줄 리셋 뒤 0xA5 에 ACK 001, 0x2BA01477, parity 로 답합니다.
  - `SWD_TARGET=0` 이면 대상이 없습니다.
- `dev/test_emu.sh swd swdnone` 결과입니다.

| 경우 | 결과 |
|---|---|
| swd: `f446 swd 100 7` | ok=100 dpidr=0x2BA01477 |
| swd: `waitrun` | ok |
| swd: `f446 jtag 100 7` | ok=0 ack_bad=100 last_ack=7 |
| swd: `f446 swd 100 9` | ok=100 |
| swdnone | ok=0 ack_bad=100 |

- 앞 판의 경우들(w-F446, hold, R18 등)은 같은 흉내 장치에서 이어 받았습니다. 펌웨어는 f446 말고 바뀐 곳이 없습니다.
- PRECHECK_PASS: plan_scope3_f446_a.tsv, plan_scope3_f446_b.tsv.

## 5. 남은 위험

- **SWD 전환은 F446 의 상태를 실제로 바꿉니다.** 쓰지는 않지만, F446 은 SWD 에 남습니다(4단계 전에 3단계에서 JTAG 로 되돌림).
- G474 가 SWDIO 를 push-pull 로 몰 때 S0 를 다투는 것은 F446 PA13(220 Ω 뒤) 하나뿐이어야 합니다. 그래서 1·3·5단계는 칩이 핀을 놓은 rel 단계에서만 합니다. waitrel 이 이를 확인합니다(칩이 되돌리지 않음).
- 1단계가 0/100 이면 그 까닭이 셋일 수 있습니다: F446 이 SWD 를 받지 않음(H-F446 버림), NRST 가 GND 라 DP 가 잠김, 배선이 지휘의 표와 다름. 이 판만으로는 셋을 가르지 못합니다.
- 보드와 PC 의 단계 맞춤은 탐침에 기댑니다. 줄이 심하게 끊겨 탐침이 늘 실패하면 waitrun 이 180 s 에 끝나고, 그 단계는 비어 기록됩니다(`WAIT run timeout`).
