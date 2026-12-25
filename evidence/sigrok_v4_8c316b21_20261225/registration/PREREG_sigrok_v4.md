<!-- 제출판(v4) 트리에서 sigrok 제3자 해독을 다시 돌리기 전의 등록: 커밋, case, 도구 판, 합격 기준, 대조 (sub3, 2026-12-25) -->
# PREREG: sigrok 제3자 해독을 제출판에서 다시 (sigrok_v4)

쓴 때: 2026-12-25 03:27:26 KST(date 로 읽음; 도장은 OTS). 쓴 이: Jane_sub3. 지휘의 지시(03:2x 에 받은 메시지)에 따른 실행입니다.

## 1. 무엇을 다시 하나

docs/sigrok.md 의 결과표는 2026-11-11 의 커밋 f79efff 트리(src/*.v 는 f08b33c 와 같음)에서 나온 것입니다. 같은 도구(tools/sigrok_judge.py)와 같은 해독기 판으로, 제출판의 트리에서 22 case 와 대조, 보드 캡처를 다시 돌립니다. 판정 규칙은 11-11 의 것을 그대로 씁니다.

## 2. 트리

- 커밋: `6974dfd676b0`(가지 v4/demo-readme-director-1225 의 끝, 03:22 에 지휘가 ff 로 합침). 마지막 회귀의 커밋 69b0d820 과 src, test, firmware, macro 가 같습니다.
- 트리 id: src `8c316b21ae05f4262fd10074bb8f46d7e16cbb9e`, test `7455663295dc01da57a2115eec6b0fb08cc2bd00`, firmware `956d066c3a54cc492123270744de9fbdf478e75d`, macro `76c290dff1275bee3991beecb7588d27855916d9`.
- tools/sigrok_judge.py: git blob `71c4126b782055fa81c57f710f99e7b2be581d32`, SHA-256 `e90ff87324859300a392d3de0f3855c9c8c7e44908e2ac71cfd2b79e5acdd527`(claims 지문에 든 파일, 고치지 않음). test/edge_log.v: SHA-256 `6db117f9fd32a2467431b587c9124920f9e40c725e5675d43f0929e05bca2d9d`.
- 도구가 이 트리에서 돌지 않으면 고친 사본을 이 폴더(`tools_copy/`)에 두고 원본과의 diff 를 남깁니다. 저장소의 src, test, firmware, tools 는 고치지 않습니다.

## 3. case (도구의 CASES 22 개, 11-11 과 같음)

돌리기 전에 지금 트리의 시험 이름과 대조했습니다(실행 없이 test/test_*.py 의 `@cocotb.test` 이름을 읽음): 22 개 모두 모듈과 시험이 있습니다.

| case | 모듈 | 시험 |
|---|---|---|
| uart | test_uart | test_uart_formats |
| spi | test | test_spi_master |
| i2c | test_i2c | test_i2c_master_default_100k |
| can | test_can | test_can_tx |
| usb | test_usb | test_usb_tx |
| ps2 | test_ps2 | test_ps2_device_keys |
| modbus | test_modbus | test_modbus_19200 |
| ws2812 | test_ws2812 | test_ws2812_frames |
| dmx | test_dmx | test_dmx_controller_timing |
| midi | test_midi | test_midi_tx |
| rc5 | test_ir | test_rc5_tx |
| nec | test_ir | test_nec_rx_real |
| swd | test_swd | test_swd_host |
| jtag | test_jtag | test_jtag_single_tap |
| w25q | test_w25q | test_w25q_linux_order |
| mdio | test_mdio | test_mdio_sta |
| onewire | test_onewire | test_ow_rom_and_scratchpad |
| wiegand | test_wiegand | test_wiegand_reader_default |
| cec | test_cec | test_cec_realtime |
| dali | test_dali | test_dali_realtime |
| eeprom | test_eeprom24 | test_eeprom_linux_at24 |
| lin | test_lin | test_lin_loopback |

더하지 않는 것(이번 범위 밖, 결과에 적음): 추첨된 프로토콜 가운데 sigrok 해독기로 외부 판정을 한 것은 seatalk1(`uart`), psx_pad(`spi`), tm1638(`spi`), ds1302(`spi`)입니다(docs/flexibility.md 의 External judge 열, v1·v2 RTL 에서). 이 도구에는 그 case 코드가 없어, 넣으려면 도구를 고친 사본이 필요합니다. cbm_iec 은 DSView 의 해독기(libsigrokdecode 0.5.3 에 없음), tcp_echo 는 tshark 라 sigrok 이 아닙니다.

## 4. 도구와 판

| 무엇 | 판 | SHA-256 |
|---|---|---|
| sigrok-cli | 0.7.2-1 (Ubuntu jammy) | `3b5e3e53d9a312626abbcd7ef9a6ef07ca6666dac37b39d02e32a1ea248c3905` |
| libsigrok4 | 0.5.2-3build1 | `08d245a2520b1cf4cf4daf333551c91bf56af3de8a500ab99a4919f26ed3b518` |
| libsigrokdecode4 (해독기) | 0.5.3-2ubuntu1 | `4826051da0dbb5a0e47d3cdf0365326c6d62779aa54a7e24c25c573553f83724` |
| libzip4, libserialport0, libhidapi-hidraw0 | 1.7.3-1ubuntu2, 0.1.1-4, 0.11.2-1 | `e129c629f11c1c6b6b8886a3562a56461e4972878c8d859a10cb8d05a08213e9`, `d90a18239398dd465b2ebef2163c8962ea72c6d30db3c359b98a4f1277ba9a0b`, `5573b026e17f297e41515d71c8ebd8169f8de7ae958dd1d08a464d310c8e63ff` |
| gtkwave (fst2vcd, MDIO case) | 3.3.104-2build1 | `5002278229e5780f7195a6973a9a238243017d15955295bebe2ac4859c700f60` |
| libjudydebian1 (fst2vcd 가 씀) | 1.0.5-5 | `61e9dab03540bdb146674914d4c56ec247b8fd21996fb01b13648e1d89dd228e` |

sigrok 셋과 라이브러리 셋의 SHA-256 은 docs/sigrok.md 의 표와 같습니다(같은 때 Ubuntu 저장소에서 다시 받아 대조). 패키지는 linux-mini(Ubuntu 22.04.5)에 root 없이 풀어 씁니다(docs/sigrok.md 의 방법). 시뮬레이터: linux-mini 의 Icarus Verilog 11.0, cocotb 2.0.1(`/home/th/jane_sim/env.sh`, 회귀와 같은 환경).

## 5. 합격 기준 (11-11 의 기준 그대로)

- case 하나가 "agree" 이려면: 같은 실행에서 그 cocotb 시험이 통과하고, sigrok 의 해독이 우리 모형이 판정한 값과 바이트(또는 프레임) 단위로 같고, 그 case 의 선에서 sigrok 이 오류를 내지 않아야 합니다(프레임·패리티 오류, CRC 오류, 있는 PHY 의 잘못된 turnaround 없음). 도구가 case 마다 내는 판정을 그대로 씁니다.
- 11-11 에 적은 해독기의 한계는 같은 규칙으로 다룹니다(도구가 하는 그대로): PS/2 는 프레임마다 CLK 펄스 하나를 더한 파형으로 비교하고, RC-5 는 프레임마다 제 창에서 해독하고, CEC 는 끝에 5 ms 의 idle 을 붙이고, MDIO 는 FST 파형(정확한 시각)을 씁니다. CAN 은 필드 단위 비교, Modbus 와 LIN 은 바이트 비교(프레임 판정은 정보)입니다.
- WS2812B 는 11-11 과 같이 "no"(해독기의 50 % 규칙)로 예측합니다. 이것은 해독기의 한계이고 판정에 넣지 않습니다.
- 예측: 22 case 가운데 21 개 agree, WS2812B no. 대조 5 개 가운데 5 개가 잡히고 깨끗한 쪽에는 오류가 없음(CAN 의 깨뜨린 프레임은 정보 행). 보드 캡처: 저장소에 있는 bit 1110e 의 셋(evidence/board_1110e_selftest/ila/zcu_{uart,spi,i2c}.csv)에서 5 of 5. int1 의 캡처는 저장소에 없어(해시만 있음) 돌리지 않습니다.
- 판정: 21 개 agree 와 대조 5 of 5 이면 AGREES, 하나라도 어긋나면 DIFFERS 로 적고 어긋난 case 와 해독 결과를 그대로 보고합니다. 결과를 본 뒤 기준을 바꾸지 않습니다. 바꿀 일이 생기면 덧붙임(ADD)을 먼저 도장 찍고 적습니다.

## 6. 대조 (틀리게 만든 파형)

도구의 controls 그대로: UART 8N1(시뮬레이션) 첫 정지 비트를 low 로, UART 8N1(보드, bit 1110e) 첫 정지 비트를 low 로, UART 8E1 데이터 비트 하나 뒤집기, Modbus 응답 첫 데이터 바이트의 비트 하나 뒤집기, USB DATA1 의 비트 하나를 J 대신 K 로. 각각 깨끗한 쪽에는 오류가 없고 깨뜨린 쪽에는 오류(Frame error, Parity error, CRC)가 나와야 합니다.

## 7. 자리와 산출물

- linux-mini 코어 20 ~ 23(지휘의 "sigrok 시작" 한 줄을 받은 뒤). 도구는 test/ 에서 한 번에 시험 하나를 돌리므로 트리 사본 넷(`/home/th/jane_sim/trees/sigrok_v4_{a,b,c,d}`)에 case 를 시뮬레이션 시간이 고르게 나눕니다(11-11 의 Sim. s 로 나눔). 대조와 보드는 사본 하나에서 한 번.
- 실행: `python3 tools/sigrok_judge.py sim <case ...> --work <폴더> --rerun`, 대조와 보드는 `all` 의 해당 부분(또는 `board`). 산출물(edge log, VCD, 로그)은 linux-mini 에 두고, 요약과 해독 결과만 가져옵니다.
- 결과가 나오면 증거 폴더 evidence/sigrok_v4_8c316b21_20261225 와 docs/sigrok.md 결과표를 바꾸는 커밋을 만듭니다(옛 표는 revisions 쪽으로). 회귀 증거 커밋 E 와 겹치면 E 를 먼저 합니다.
