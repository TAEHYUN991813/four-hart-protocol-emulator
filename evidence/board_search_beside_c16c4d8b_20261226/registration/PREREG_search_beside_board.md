<!-- 봉인 시험(하트 0 의 창 찾기)을 그대로 두고, 같은 칩에서 하트 1 이 UART 를 보내고 하트 2·3 이 서로 I2C 로 통신하는 동안에도 찾기와 세 프로토콜이 서로 바뀌지 않는지 보는 보드 시험의 등록 문서 초안 -->
# PREREG search_beside_board: 찾기 옆 세 하트 (등록 문서)

- 등록 시각(date 출력): `2026-12-26 22:29:09 KST`
- 앞 시험: `../../board_known_answer_20261225/PREREG_known_answer.md`(봉인 시험, 2026-12-25 00:25 등록, 결과 `KA_JUDGE AGREES` 9,388/9,388, 612/612)
- 같은 질문의 시뮬레이션: `../search_beside/PLAN.md`(다른 하위 작업, 137 설정). 이 문서는 그 결과를 판정에 쓰지 않습니다.
- 이 문서가 봉인 시험과 다른 곳은 **칩 이미지, 보드 스크립트, 더한 판정 규칙(R0, R2 ~ R7), 시간** 뿐입니다. 나머지(2.1 ~ 2.3 절의 호스트와 설정, 4 절의 KA 판정, 5 절의 멈춤)는 봉인 시험 문서를 그대로 따릅니다.

## 1. 목적

봉인 시험에서 칩의 하트 0 은 혼자 돌며 호스트(G474)가 MISO 를 읽는 순간을 찾았습니다. 이 시험은 같은 칩의 나머지 세 하트가 동시에 다른 프로토콜을 돌릴 때를 봅니다.

- 하트 0: 호스트의 읽는 순간을 찾음(봉인 시험 그대로, P0 ~ P3)
- 하트 1: UART 를 보냄(P4)
- 하트 2: I2C 제어기(P5 SCL, P6 SDA)
- 하트 3: I2C target(주소 0x42, 같은 P5, P6)

한 하트는 호스트를 재고, 하나는 UART 를 보내고, 둘은 서로 I2C 로 통신합니다. 묻는 것은 두 가지입니다. (1) 찾기의 답이 혼자 돌 때와 같은가. (2) 세 프로토콜의 모든 edge 가 혼자 돌 때와, 시뮬레이션이 예측한 clock 과 같은가.

## 2. 구성

### 2.1 구성 결정: 하트 3 = I2C target (DShot 대신)

보드에는 I2C 상대 장치가 없으므로, 하트 3 에 DShot 을 두면 하트 2 는 주소 NACK 만 보냅니다. 하트 3 에 `firmware/i2c_target.pe` 를 두면 하트 2 와 하트 3 이 P5, P6 에서 서로 읽고 써서 주소, 데이터, ACK 이 모두 오갑니다. 다음을 확인해 이 구성으로 정했습니다.

- 프로그램 메모리: core 1 = 212 낱말(대조 이미지 213), core 0 = 286 낱말. 이 RTL 의 코어마다 1,024 낱말(`src/project.v` `pe_progmem1k`)이고, 512 낱말이었더라도 들어갑니다.
- 같은 핀의 열린 드레인: 칩 안에서 두 하트의 요구는 wired AND 로 합쳐집니다(`src/pe_pad.v` 머리말 "already the wired AND of everybody"). 같은 칩의 두 하트가 I2C 제어기와 target 으로 같은 두 핀을 쓰는 방식은 `test/test_dual_role.py`, `docs/dual_role.md` 에 있습니다.
- 바꾼 곳 하나: target 의 `gpi r3` 네 곳을 `ldi r3, 0` 으로 바꿨습니다(지연 N = 0, 낱말 수 같음). 이 비트에서 `ui_in[7]` 은 J87-2(S0, G474 의 MOSI)이므로(`T/rtl/zcu104_demo_top.v` 224 행), 그대로 두면 G474 의 SPI 신호에 따라 target 의 응답 시각이 바뀝니다.
- I2C 명령은 FIFO(깊이 4)에 한 번에 들어가는 크기로만 보냅니다: 쓰기 `84 02 ptr val`(답 `A0`), 읽기 `85 03`(답 `A0` + 3 바이트). 그래서 거래 도중 제어기가 호스트 바이트를 기다리지 않습니다.

### 2.2 칩 이미지 `images_beside.json`

| 코어 | 하트 | 펌웨어 | 핀 |
|---|---|---|---|
| core 0 | 0 | `fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe`, 바꾸지 않음 | P0 ~ P3 |
| core 0 | 1 | `firmware/uart.pe` 의 hart 0(TX = 4, 500 kbit/s), 이름 앞에 `U_` | P4 |
| core 1 | 2 | `firmware/i2c_master.pe`(SCL 5, SDA 6), 이름 앞에 `I_` | P5, P6 |
| core 1 | 3 | `firmware/i2c_target.pe`(SCL 5, SDA 6, `gpi r3` -> `ldi r3, 0`), 이름 앞에 `T_` | P5, P6 |

- **core 0 의 앞 274 낱말은 봉인 시험의 `images_pel_auto2.json` 과 낱말까지 같습니다**(`make_images.py` 가 확인하고 멈춤). 274 낱말의 sha256(빅엔디언 2 바이트씩): `b51670f69f65b02a1f1d5701293e1f85d81dee37e273571a0b92be5d246b2ee3`(봉인 이미지의 낱말과 같은 값 `b51670f69f65b02a1f1d5701293e1f85d81dee37e273571a0b92be5d246b2ee3`). 하트 1 의 시작은 274 입니다.
- 대조 이미지 `ctl_ack_nop`: core 1 의 target 에서 `ackl` 의 `low SDA` 앞에 `nop` 하나. ACK 의 SDA 하강만 2 clock 늦어야 합니다.
- 어셈블러와 펌웨어: 커밋 2a8d8f9a(`src` 트리 8c316b21 = 비트 c16c4d8b 의 칩 트리)의 `tools/peasm.py`, `firmware/`, `test/test_four_protocols.py` 의 `prefixed()`, `uart_tx_fw()`.
- `images_beside.json` sha256: `f67d0b936309bc134b3ffc0238c82273fc90a201373fbb2498f372bbe44bf930`

### 2.3 바꾸지 않는 것

G474 펌웨어(`g474_ka/`), `ka_common.py`, `ka_loop.py`, `judge_ka.py`, 봉인 방식, 설정 범위, 기준과 한도(2.5 clock, 기울기 1 %), FPGA 비트 c16c4d8b, 배선, 핀 관문, 경합 검사, ILA idle 검사. P4 ~ P7 은 보드의 어느 핀으로도 나가지 않으므로(`PLAN_board.md` 1 절) 경합 대상은 늘지 않습니다.

## 3. 방법

### 3.1 보는 도구

칩의 deep capture(512 개, prescale 0, 핀 마스크 0xF0 = P4 ~ P7)입니다. 기록되는 값은 FPGA 의 pad 모형(칩이 구동하는 값 AND 호스트 구동, 끌어올림)을 칩이 2 단 동기화한 값이므로, 열린 드레인인 I2C 도 줄의 값으로 보입니다. PADS[15:8] 이 0 이 아니면 호스트가 줄을 끌어내리므로, 보드 스크립트가 시작마다 `uio_drive(0, 0)` 를 쓰고 다시 읽어 0 이 아니면 멈춥니다.

UART 와 I2C 는 호스트가 FIFO 에 바이트를 넣는 때에 시작하므로, 보드의 capture 에서 거래가 시작하는 clock 은 PS 의 시간에 달려 있습니다. 그래서 견주는 단위는 다음 둘입니다. 둘 다 칩만으로 정해집니다.

- **UART 프레임:** P4 의 start bit 하강부터 stop bit 가운데(950 clock)까지의 edge, start bit 기준 clock.
- **I2C 거래:** START(SCL 이 1 일 때 SDA 하강)부터 STOP(SCL 이 1 일 때 SDA 상승)까지 P5, P6 의 모든 edge, START 기준 clock.

capture 한 번에 보내는 것은 언제나 같습니다: UART `55 00 FF 0F`, I2C 쓰기 `84 02 00 30`, I2C 읽기 `85 03`. 그 앞에 target 의 네 레지스터를 처음 값(A5 5A C3 3C)으로 되돌리는 쓰기 네 번을 하고(기록하지 않음), 그다음에 capture 를 무장합니다. 하트 시작은 soft reset 과 run 을 한 CTRL 바이트로 보냅니다(K2 v2 `four_seq_v2.py` 와 같은 까닭: 한 코어 두 하트의 slot 위상 고정).

**capture 의 I2C 쓰기는 제어기(하트 2)를 멈춘 채 넣습니다.** 보드의 `DemoChip.xfer` 는 SPI 한 바이트마다 MMIO 를 네 번 넘게 하고(한 번에 약 6 us, `pe_demo.py` 595 행), 한 바이트에 약 25 us(약 1,250 clock)가 걸립니다. `i2c_master.pe` 는 주소와 길이 두 바이트를 받으면 START 를 내고, 셋째 바이트(ptr)는 주소 바이트와 그 ACK 클록을 다 보낸 뒤(START 에서 약 1,200 clock 뒤, 넷째 바이트는 약 2,280 clock 뒤)에 읽습니다. 그래서 PS 가 멈추지 않아도 쓰기 거래 안에서 제어기가 호스트 바이트를 기다려 SCL low 가 길어질 수 있습니다(시뮬레이션의 호스트가 빨라 처음 예측에는 없던 경우입니다). 그래서 capture 한 바퀴의 쓰기는 다음 순서로 보냅니다: ① CTRL = 그 런의 run 비트에서 하트 2 만 뺀 값(soft reset 비트 없음) ② FIFO_W `84 02 ptr val` ③ CTRL = 그 런의 run 비트. `src/pe_hostif.v` S_CTRL(519 ~ 522 행)은 run 네 비트를 한 번에 싣고, `src/pe_core.v` 268 행의 `exec` 는 run 이 0 인 하트의 명령만 건너뜁니다(PC, FIFO, 핀은 그대로). 제어기는 다시 돌 때 네 바이트를 모두 FIFO 에서 찾습니다. 읽기 `85 03` 은 두 바이트를 START 앞에서 다 읽고 답 4 바이트가 FIFO 깊이 안이므로 그대로 보냅니다. 재충전 바퀴(답의 값만 확인)와 capture 앞의 레지스터 되돌림(기록하지 않음)도 그대로입니다.

### 3.2 보드 순서 (`run_beside.sh` 4.6 절, 한 세션)

1. **혼자:** 봉인 이미지 `images_pel_auto2.json` 을 하트 0 에 혼자 적재(`beside_board.py solo`, `k3b_board.py` 와 같은 적재), PADS bit 18 켬, `ka_loop.py <VCP> run_solo 0`(열린 설정 64 개만, 숨긴 시험 없음).
2. **capture 네 번**(G474 쉼, bit 18 끔): `joint`(네 하트), `solo_uart`(하트 1), `solo_i2c`(하트 2, 3), `ctl_nop`(대조 이미지, 네 하트). 각각 적재, 읽어 확인(verify), 시작, capture 한 번.
3. **함께:** `images_beside.json` 적재, 네 하트 시작, capture(`start`), bit 18 켬, READY. `ka_loop.py <VCP> run_main 10000`(봉인 시험 그대로: 열린 64 개, 상수, 숨긴 10,000 번). 그동안 보드 스크립트가 10 ms 마다 한 바퀴(UART 4 바이트, I2C 쓰기와 읽기, 답 확인)를 돌립니다. END 뒤 target 레지스터를 되돌리고 capture(`end`), 두 코어 STATUS, bit 18 끔, 멈춤.
4. `judge_ka.py`(봉인 그대로), `judge_search_beside.py`, `count2_beside.py`.

## 4. 예측

시뮬레이션: 커밋 2a8d8f9a 의 `src/`(트리 8c316b21), Icarus Verilog 11 + cocotb 2.0.1, 호스트는 보드와 같은 `beside_seq.py`(3.1 절의 하트 2 멈춤 포함)를 `pehost.Chip` 위에서 돌림(`sim/test_beside_board.py`). 결과 `prediction_beside_board.json`, 요약 `prediction_summary.txt`. 하트 2 를 멈추기 전 순서의 첫 예측(`sim/out_v1/`)과 여섯 런 모두 UART 프레임과 I2C 거래가 edge 까지 같습니다.

시뮬레이션은 한 CPU 코어를 여러 작업이 나눠 쓰는 조건이라 다음을 보드와 다르게 했습니다. 프로그램은 이미지마다 한 번, SRAM 모형에 직접 쓰고 일부(0 ~ 3, 250 ~ 끝 또는 마지막 넷)를 PROG_R 로 읽어 확인했습니다(보드는 PROG_W 로 쓰고 전부 읽어 확인). FIFO 를 1,500 clock 마다 봤고(보드 200), capture 는 거래가 끝나고 6,000 clock 뒤에 멈췄습니다(보드는 512 개가 찰 때까지). 바로 soft reset 한 뒤에는 레지스터 되돌림을 건너뛰었습니다. 어느 것도 UART 프레임이나 I2C 거래 안의 edge 를 바꾸지 않습니다(그 근거로 `joint_d1`, `joint_r2` 가 `joint` 와 같음).

| 런 | 하트 | 결과 |
|---|---|---|
| `joint` | 네 하트 | UART 프레임 4 개 `55 00 FF 0F`(정지 비트 1), I2C 거래 2 개: 쓰기 `84 A, 00 A, 30 A`(edge 70 개, START ~ STOP 3,480 clock), 읽기 `85 A, 5A A, C3 A, 3C N`(edge 96 개, 4,740 clock). late core 0 = 0, core 1 = 0x08 |
| `solo_uart` | 하트 1 | UART 프레임 4 개, `joint` 와 edge 까지 같음. late 0, 0 |
| `solo_i2c` | 하트 2, 3 | I2C 거래 2 개, `joint` 와 edge 까지 같음. late 0, 0x08 |
| `joint_d1` | 네 하트, 시작 CTRL 1 clock 늦게 | `joint` 와 같음 |
| `joint_r2` | 네 하트, 재충전 두 바퀴와 레지스터 되돌림 뒤 | `joint` 와 같음(보드의 끝 capture 와 같은 경우) |
| `ctl_nop` | 대조 이미지 | UART 는 `joint` 와 같음. I2C 는 target 이 내는 ACK 하강 넷(쓰기 셋, 읽기의 주소 ACK 하나)만 2 clock 늦음(쓰기 1,125 -> 1,127, 2,195 -> 2,197, 3,275 -> 3,277; 읽기 1,125 -> 1,127) |

- UART 비트 폭은 정확히 100 clock(BIT 50 tick), I2C SCL 의 반 주기는 60 clock(HALF 30 tick)입니다. target 의 ACK 하강은 SCL 하강 45 clock 뒤입니다(쓰기 첫 ACK: SCL 하강 1,080, SDA 하강 1,125).
- 프레임과 거래의 edge 전체는 `prediction_summary.txt` 에 있습니다. 판정기는 `prediction_beside_board.json` 의 capture 항목에서 같은 함수로 단위를 다시 뽑아 견줍니다.
- 보드에서는 capture 마다 512 개가 차야 하고(남는 칸은 dt 255 의 채움 항목), 거래가 시작하는 clock 은 예측과 다를 수 있습니다(3.1 절).
- 하트 2 의 late 0x08 은 제어기가 FIFO 의 호스트 바이트를 기다린 표시입니다. target(하트 3, 0x80)과 core 0 에는 late 가 없습니다.

## 5. 판정

`judge_search_beside.py` 가 보드 기록만 처음부터 다시 읽어 판정합니다. `BESIDE_JUDGE AGREES` 는 아래가 모두 맞을 때입니다. 하나라도 어긋나면 `BESIDE_JUDGE DIFFERS` 이고, 어긋난 규칙과 첫 차이를 그대로 적습니다.

- **R0** `images_beside.json` 이 core 0 의 앞 274 낱말이 봉인 이미지와 같다고 적고 있음.
- **R1** 함께 돌린 실행(`run_main`)에서 `judge_ka.py` 가 `KA_JUDGE AGREES`(봉인 시험 4 절의 기준 그대로).
- **R2** 혼자(`run_solo`)와 함께(`run_main`)의 열린 설정 64 개가 등록한 목록(`ka_common.open_settings()`) 그대로이고 읽기 오류가 없으며, 설정마다 두 끝(lo, hi)이 서로 **1 clock 넘게 다르지 않음**. 1 clock 은 47,063 번 되풀이에서 본 최대 흔들림입니다(`R/README.md` 95 행). 두 실행의 c_lo, c_hi 를 함께 적습니다(판정에는 쓰지 않음).
- **R3** capture `start`, `end`, `joint`, `solo_uart`, `solo_i2c` 마다: 512 개가 다 찼고 프로그램 읽어 확인이 맞으며, UART 프레임과 I2C 거래가 예측의 같은 런(`joint`, `solo_uart`, `solo_i2c`)과 **edge 하나하나 clock 까지 같고**, 디코드가 맞음(UART `55 00 FF 0F` 와 정지 비트, I2C 쓰기 `84 A, 00 A, 30 A`, 읽기 `85 A, 5A A, C3 A, 3C N`). 또 보드의 `joint` 가 보드의 `solo_uart`, `solo_i2c` 와 같음.
- **R4** 대조: `ctl_nop` 의 UART 프레임은 `joint` 예측과 같고, I2C 거래는 `joint` 예측과 **달라야** 하며, 대조 이미지의 예측과는 같음.
- **R5** 끝 STATUS: core 0 late 플래그(바이트 3 AND 0x88) = 0, core 1 = 0 또는 0x08(하트 2 = I2C 제어기가 호스트 바이트를 기다린 플래그만 허용, `test_four_protocols.py` 판정 3 과 같음). target(0x80)은 허용하지 않음.
- **R6** 재충전: 바퀴 수 > 0, 모든 바퀴의 I2C 답이 레지스터 모형과 같음, 호스트 오류(시간 넘김) 0.
- **R7** 다섯 기록 모두 PADS[15:8] = 0 을 다시 읽어 확인함.

**둘째 세기:** `count2_beside.py` 는 판정기, `ka_common.py` 와 코드를 나누지 않습니다. capture 를 clock 마다의 줄 값으로 펼쳐 UART 창(951 clock)과 I2C 창(START ~ STOP)을 바이트 그대로 견주고, VCP 원문을 자기 정규식으로 읽습니다. 판정은 `BESIDE_JUDGE` 와 `COUNT2` 가 둘 다 AGREES 일 때만 맞음으로 적습니다. 둘이 다르면 도구 결함으로 적고 멈춥니다.

결과를 본 뒤 기준, 한도, 도구를 바꾸지 않습니다.

## 6. 횟수와 멈춤

봉인 시험 5 절 그대로입니다(숨긴 10,000 번, `run_main/STOP`, 3.3 V 1,100 mA 두 번, 연속 다섯 번 못 읽음). 더해서, 혼자 실행이나 capture 실행이 실패하면 함께 실행을 시작하지 않습니다. 보드 스크립트가 PADS[15:8] 을 0 으로 읽지 못하면 그 자리에서 멈춥니다.

**순서:** 개발 실행 한 번(`KA_DEV=1 NTRIAL=0 bash run_beside.sh`: 같은 순서를 숨긴 시험 없이, `ka_loop.py` 의 개발 모드로 열린 64 개와 PC 가 고른 열린 설정 하나만) -> 그 결과를 8 절에 적고 등록과 도장 -> 본 실행(`KA_GO=1`) 한 번. 개발 실행의 판정 줄은 숨긴 시험이 없으므로 `KA_JUDGE` 와 R1 이 맞지 않는 것이 정상이고, 판정에 쓰지 않습니다.

**예상 시간(보드):** 혼자 64 개 약 1 분(12-25 실측: 열린 64 개가 약 3 초, 적재와 READY 포함), capture 네 번 약 2 분(한 번 = 적재 약 10 초 + capture 1 초 미만, zcu_exec 왕복), 함께 64 개 + 숨긴 10,000 번 약 10 분(12-25 실측 00:26 ~ 00:35:44), 핀 관문, G474 굽기와 되돌림, 비트 적재 약 10 분. **합해서 약 25 분**, 넉넉히 35 분입니다.

## 7. 이 시험으로 말할 수 없는 것

- P4 ~ P7 은 FPGA 안 pad 모형의 줄이고 실제 핀이 아닙니다. 다른 회사의 장치가 세 프로토콜을 받았다고 쓰지 않습니다. UART 를 받는 쪽은 없고(capture 디코드만), I2C 의 상대는 같은 칩의 하트 3 입니다.
- capture 는 칩 안에 있지만, 기록하는 값은 FPGA 가 `uio_out`/`uio_oe` 로 만든 `uio_in` 이라 칩 밖을 한 번 거칩니다.
- 거래가 시작하는 clock 은 호스트에 달려 있어 견주지 않습니다. 프로토콜 사이의 상대 시각(UART 프레임과 I2C 거래가 서로 몇 clock 떨어졌는가)은 이 시험이 보지 않습니다.
- target 의 지연 노브(GPI)는 0 으로 묶었습니다. 원래 `i2c_target.pe` 와 그 점이 다릅니다.
- capture 의 I2C 쓰기는 제어기를 멈춘 채 넣으므로(3.1 절), capture 는 "제어기가 도는 동안 호스트가 바이트를 늦게 넣는" 경우를 보지 않습니다. 그 경우는 재충전 바퀴에서 일어나고, 거기서는 답의 값만 확인합니다.
- 재충전 바퀴의 UART 바이트는 아무도 받지 않습니다. 시험 동안 UART 가 맞았다는 근거는 시작과 끝 capture 뿐입니다.
- FPGA 에 올린 v4 RTL 의 결과이고 만든 칩의 결과가 아닙니다. 보드 하나, 호스트 하나, 실내 온도 하나입니다.

## 8. 등록 전에 본 것

- 시뮬레이션(4 절): 4 절 그대로. 같은 RTL, 같은 명령 순서로 여섯 런이 모두 예측한 바이트를 내고, 혼자와 함께가 edge 까지 같으며, 대조가 I2C ACK 넷을 2 clock 옮겼습니다(`sim/out/progress.txt`, `sim/out/sim.log`). 시뮬레이션은 하나의 RTL 모형이며 보드의 PS 시간은 들어 있지 않습니다.
- 판정기와 둘째 세기의 책상 시험(`desk/run_desk.sh`, 가짜 `pe_demo` 로 만든 기록): 가짜 기록 아홉 가지에서 두 판정이 모두 기대대로 나왔습니다(`desk_result.txt`). 바꾸지 않은 기록 AGREES; capture 의 I2C edge 하나를 1 clock 옮김, UART edge 하나를 1 clock 옮김, 열린 설정 하나의 위 끝 +2 clock, `KA_JUDGE DIFFERS`, 대조 기록을 `joint` 로 바꿈, I2C 답 50 번에 한 번 틀림, late 플래그, 호스트 시간 넘김 한 번은 모두 DIFFERS 이고, 판정기가 이름 붙인 규칙(R3, R3, R2, R1, R4, R6, R5, R3+R6)과 둘째 세기의 WRONG 줄이 같은 곳을 가리켰습니다. 열린 설정의 원문은 12-25 봉인 시험의 `vcp.txt.gz`(읽기만)에서 앞 64 개를 잘라 썼습니다.
- 보드 스크립트의 책상 시험(가짜 `pe_demo`): `beside_board.py` 의 네 방식(`cap` 네 런, `together`, `solo`)이 가짜 칩에서 끝까지 돌았고(READY/END 파일, 기록 jsonl), PADS[15:8] 을 0 으로 못 읽는 가짜에서는 `PADS[15:8] is not 0` 으로 멈췄습니다(exit 1). 가짜 칩은 명령 순서와 기록 형식만 시험합니다. DemoChip 의 실제 SPI 엔진, 시간, FIFO 동작은 시험하지 않았습니다.
- 호스트 바이트 간격 시험(시뮬레이션, `sim/compare_gaps.py`, `sim/out2/`): 시험대의 호스트가 SPI 한 거래 안의 바이트마다 간격을 넣었습니다. 고치기 전 순서(쓰기 때 하트 2 가 돎)에 1,300 clock 간격이면 쓰기 거래가 예측과 달라졌습니다(edge 74 대 70, START ~ STOP 3,910 대 3,480 clock, ptr 바이트를 기다려 SCL low 가 길어짐). 3.1 절의 순서로 고친 뒤에는 (가) 간격 없음(여섯 런, 이것이 4 절의 예측), (나) 1,300 clock(joint, solo_i2c), (다) 200 ~ 6,000 clock 무작위, 씨앗 20261226(joint, 8 바이트 이하 거래에만 간격: CTRL, FIFO_W, STATUS, CAP_CFG; linux-mini 가 응답하지 않아 모든 거래에 간격을 넣은 판은 결과를 얻지 못함) 에서 UART 프레임과 I2C 거래가 예측과 edge 까지 같았습니다.
- 개발 실행(`KA_DEV=1 NTRIAL=0`, 보드): Development run (KA_DEV=1 NTRIAL=0) on 2026-12-26 from 22:24 KST (folder name) to 22:27 KST (last write of RESULT_lines.txt), evidence folder search_beside_dev_c16c4d8b_20261226_2224. Alone: KA_CONST c_lo -0.60 c_hi -6.02, open trials that match 64 of 64; KA_LOOP_END 2026-12-26 22:26:24 hidden trials 0, unreadable 0 (development run, open settings only, 0 unreadable); LOOP_RC 0. Capture runs: BESIDE_CAP joint entries 512 full True late 0x0 0x8 verify (-1, -1) traffic True; BESIDE_CAP solo_uart entries 512 full True late 0x0 0x0 verify (-1, -1) traffic True; BESIDE_CAP solo_i2c entries 512 full True late 0x0 0x8 verify (-1, -1) traffic True; BESIDE_CAP ctl_nop entries 512 full True late 0x0 0x8 verify (-1, -1) traffic True. Together: KA_CONST c_lo -0.59 c_hi -6.00, open trials that match 64 of 64; KA_LOOP_END 2026-12-26 22:26:43 hidden trials 0, unreadable 0 (development run, open settings only, 0 unreadable); LOOP_RC 0; KA_JUDGE DIFFERS true envelopes matched 0 of 0, false envelopes noticed 0 of 0. Recount with judge_search_beside.py: R1 FAIL as expected for a development run (KA_JUDGE: judge_ka.py: KA_JUDGE DIFFERS true envelopes matched 0 of 0, false envelopes noticed 0 of 0), and PASS for R0, R2, R3, R4, R5, R6, R7 (alone=together: 64 open settings 64/64 rows, largest |dlo| 1 |dhi| 1, settings over 1 clock 0 []; late: core 0 late 0x0 (want 0), core 1 late 0x8 (want 0 or 0x08); refill: rounds 441, I2C replies right 442 (the rounds and the start capture's round), wrong 0, host errors 0; pads: PADS[15:8] = 0 read back in 5 of 5 logs); COUNT2 DIFFERS 12 of 13. Changed after development (sha256 of the kit and sealed files against the copies in 05_scripts): none. The development folder also records G474_RESTORE OK, RTL_REV 0x10.
- 이 문서를 쓰는 동안 보드에서는 아무것도 돌리지 않았습니다.

## 9. 파일

도장은 이 문서에 찍고, 아래 파일은 sha256 으로 고정합니다. `run_beside.sh` 가 시작할 때마다 대조합니다(봉인 시험의 파일은 봉인 문서의 sha256 그대로).

| 파일 | sha256 |
|---|---|
| `run_beside.sh` | `6c729752ab99d858b46e3b53571c7dd50f549a29250209497344cf82d0adac24` |
| `beside_board.py` | `bea22ca07f372085a703e2b4fb8ca57fc78581613d5c7294ad66a8b6494c15d1` |
| `beside_seq.py` | `7914b330144ed617499a3ed239b2005af3bac8a06163f24396ac5a7b462d7eb0` |
| `images_beside.json` | `f67d0b936309bc134b3ffc0238c82273fc90a201373fbb2498f372bbe44bf930` |
| `make_images.py` | `ff2f7ef6f724e770896967982f1419193415d99b237218d69b2291266b405e23` |
| `judge_search_beside.py` | `5f91872906b322fe01c5a62489669cc4f97f033ac9f70f49ab7d8668f08bacfb` |
| `count2_beside.py` | `99f803904d66086ef89e542dbc3ecf69a5089beafc2e694e6abb743d6950b513` |
| `prediction_beside_board.json` | `fba194b0e5111f59ed3e9fa16231261906e866dfe4a50457b34f845e0f4131a6` |
| `prediction_summary.txt` | `747b916a918bcc1faf1b76fe3039be56e1959621a2fbaf6e29d5d373872b5011` |
| `sim/test_beside_board.py` | `ec49c268d6fac3c5c9fc330cea8ee75941ad8f579b027f21273437fa0ee07140` |
| `sim/summarize.py` | `9f072f696987ebd3d7cc828973a13de2319cfe7085b7946d9760c8c4ffd8f331` |
| `sim/compare_gaps.py` | `bd25d184cbd2fbc756b79001937c5d1fb63edd2f173bde424b05e36600edf130` |
| `desk/pe_demo.py` | `f5a1248df8433cb5cef921cd847ae7080ecc880d741133434ef68f24b36de34b` |
| `desk/run_desk.sh` | `3841a4c9b1ac9ad35b78c80cdc84fe2846c7dc4b105a2d2b2d1c59da573f1097` |
| `ka_common.py (sealed)` | `a3749fbc0452f717c8cee488e8cf6c3012ad7125923bcc20dec398b55faa175a` |
| `ka_loop.py (sealed)` | `10f00fd3f3033c088582064d2ee6093799d2eddf29ffb07058ce2c7479b5ef62` |
| `judge_ka.py (sealed)` | `5bf9d8fa97ce42dcf2ce5157352bf3b79842e0014eec255a7c56ae8d79b5bb22` |
| `g474_ka/main_ka.c (sealed)` | `afbc14462748229bccbd5b3e9ac8324adcdc2936c2a7f53222fc813ba77840fe` |
| `g474_ka/ka_core.h (sealed)` | `d4eeaceb34c4721c16936e910a2f7d01900cc9a69e5ac2c1bf9c7f33c2a44811` |
| `g474_ka/g474_ka.bin (sealed)` | `9b43dd389b2f145f36568b1bf0d32181af8e20fc1d590b236510bb5d4d5a3d03` |
| `pel_auto/images_pel_auto2.json (sealed)` | `fd7b79cc6a92e1cb0c773e307977e62f22462bcb8cbf76c7a4b0791d56267d7a` |
| `zcu104_demo_e3_strip.bit (c16c4d8b)` | `5ac6524decd1a8f8c459f0e24f1b562728facc68542b4d68c74429d5601df0f9` |
