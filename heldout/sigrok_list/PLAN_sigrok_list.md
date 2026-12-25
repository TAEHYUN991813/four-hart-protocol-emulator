<!-- 바깥에서 만든 목록(sigrok 의 선로 수준 디코더 60 개 전부)을 칩이 어디까지 하는지 대조하고, 모자란 것을 펌웨어만으로 채우기 전에 목록·규칙·행마다의 예측을 고정하는 문서 (sub3, 2026-12-26 00:13 초안, 지휘 검토 뒤 네 곳 고쳐 도장) -->
# 계획: sigrok 선로 수준 디코더 60 개를 전부 대조하고 채우기

## 1. 왜

`docs/flexibility.md` 149 행은 유연성의 근거가 우리가 쓴 목록이라 약하고, 저자가 고르지 않은 바깥 목록이 있어야 한다고 적습니다. sigrok 의 디코더 목록은 바깥에서 만든 것이고, 디코더가 그대로 바깥 판정기가 됩니다. 추첨이 아니라 전수이므로 고른 것이 없습니다.

## 2. 목록 (고정)

- 출처: 이 PC 의 `/usr/share/libsigrokdecode/decoders`, 패키지 `libsigrokdecode4 0.5.3-2ubuntu1` (amd64). 판정기는 `sigrok-cli 0.7.2-1` 로 이 디코더들을 부릅니다. 폴더 111 개 가운데 `pd.py` 의 `inputs = ['logic']` 인 것이 60 개입니다.
- 이름, 필수·선택 채널 수, `pd.py` 의 sha256: `decoders_logic.tsv`(이 폴더, 61 줄, sha256 `47c4a1f9719667e1…`).
- 나머지 51 개는 다른 디코더의 출력(spi, i2c, uart, jtag 등)을 받는 위층 디코더라 대상이 아닙니다.

## 3. 행이 "된다" 의 조건 (지휘 지시 그대로)

1. 칩이 선로에서 장치나 호스트 역할을 합니다(남의 선로를 보기만 하는 것은 안 됨).
2. sigrok 디코더(2 절의 그 판)가 칩 핀 기록(시뮬레이션 VCD, 재생은 보드 캡처)에서 시험이 기대한 값을 그대로 읽습니다.
3. 비트 하나를 뒤집은 기록을 같은 디코더에 넣으면 읽힌 값이 달라집니다(대조군).
4. 펌웨어에 심은 오류가 하나 이상 그 행의 시험에서 잡힙니다.
5. 실행 끝의 late flag 가 0 입니다.
6. 속도 열을 따로 적습니다: 규격 속도 / 느리게 / 시간축을 줄여(디코더에 표본율을 거짓으로 알려 줌, dcf77 처럼 한 프레임이 60 초인 경우만).
- 안 되는 행과 처음에 실패한 행은 빼지 않고 까닭과 함께 적습니다. 판정 뒤에 규칙을 바꾸지 않습니다.

## 4. 지금 있는 것 (저장소 9af5a333 대조)

판정 근거: (R) = 재생 기대값 `GATE/allproto_board_20261216/expect/*.json` 의 `spec` 이 순정 디코더이고 v4 재생에서 보드 캡처가 같은 디코더로 같은 값을 읽은 행(`replay_expect_decoders.tsv` 에 129 행 전부), (S) = `tools/sigrok_judge.py` 의 22 사례(`evidence/sigrok_v4_8c316b21_20261225`, 뒤집은 파형 대조군 포함).
조건 3·4·5 가 행마다 모두 기록돼 있는지는 묶음 E 에서 한 줄씩 확인하고, 빠진 것은 이번에 더합니다(예측: 3 은 S 사례만 있고 R 행은 negctl 이 일부만, 4 는 대부분 있음, 5 는 시험이 대부분 읽음).

| # | 디코더 | 칩의 펌웨어 (재생 행 / S 사례) | 근거 | 예측 |
|---|---|---|---|---|
| 1 | can | can.pe, can_gen.pe (007, 009 / can) | R, S | 된다 |
| 2 | cec | cec.pe (010 / cec) | R, S | 된다 |
| 3 | dali | dali_gear*.pe, gen/dali_tx.pe (012~014, 143 / dali) | R, S | 된다 |
| 4 | dmx512 | dmx.pe, rdm.pe (018, 092 / dmx) | R, S | 된다 |
| 5 | graycode | abz.pe (000) | R | 된다 |
| 6 | i2c | 17 행 (023~038 등 / i2c, eeprom) | R, S | 된다 |
| 7 | i2s | i2s.pe, i2s_frac.pe (040, 041) | R | 된다 |
| 8 | ir_nec | nec_rx.pe, gen/nec_ir.pe (069, 144 / nec) | R, S | 된다 |
| 9 | ir_rc5 | rc5.pe (089 / rc5) | R, S | 된다 |
| 10 | ir_rc6 | rc6.pe (090) | R | 된다 |
| 11 | jtag | jtag.pe, jtag_idcode.pe, jtag_tap.pe (054~056 / jtag) | R, S | 된다 |
| 12 | mdio | mdio.pe (063 / mdio) | R, S | 된다 |
| 13 | microwire | eeprom93.pe (026) | R | 된다 |
| 14 | morse | morse.pe (068) | R | 된다 |
| 15 | onewire_link | ds18b20.pe, onewire.pe (019, 074 / onewire) | R, S | 된다 |
| 16 | ook | edge_rx.pe (022) | R | 된다 (칩이 받는 쪽: 조건 1 확인 필요) |
| 17 | ps2 | ps2_device, ps2_host, ps2_loop (083~085 / ps2) | R, S | 된다 |
| 18 | pwm | servo.pe (101) | R | 된다 |
| 19 | qi | qi.pe (087) | R | 된다 |
| 20 | rc_encode | ook.pe (075) | R | 된다 |
| 21 | rgb_led_ws281x | ws2812.pe, gen/ws2812.pe (140, 156 / ws2812) | R, S | S 의 WS2812B 사례는 예측과 다름(지금 기록), R 은 됨 |
| 22 | sdcard_sd | sdnative.pe (097) | R | 된다 |
| 23 | spdif | spdif.pe, spdif_frac.pe (109, 110) | R | 된다 |
| 24 | spi | 13 행 (002, 004, 029, 072 등 / spi, w25q) | R, S | 된다 |
| 25 | swd | swd_host*, swd_target* (118~122 / swd) | R, S | 된다 |
| 26 | uart | 19 행 (048, 050, 051, 059, 061, 065~067 등 / uart, lin, midi, modbus) | R, S | 된다 |
| 27 | usb_power_delivery | usbpd_sink.pe (133) | R | 된다 |
| 28 | usb_signalling | usb_fs_pb.pe 등 (/ usb) | S | 된다 |
| 29 | wiegand | wiegand.pe (137 / wiegand) | R, S | 된다 |
| 30 | guess_bitrate | edge_learn.pe (021) | R | 도구(디코더가 비트율만 냄). "된다" 에 세지 않고 따로 적음 |
| 31 | parallel | hd44780.pe (031) | R | 도구(병렬 버스 표본). hd44780 의 근거로만 적고 "된다" 에 세지 않음 |
| 32 | iec | cbm_iec.pe (test_cbm_iec, test_cbm_iec_edge; 오류 펌웨어 셋) | 없음 | sigrok 판정을 이번에 더함: 된다 |

## 5. 새로 만들 것 (21 개, 펌웨어만, 도장 뒤에 씀)

예측 단어 수는 어림입니다(±50 %). 속도는 디코더 옵션의 기본값 또는 규격값 기준입니다.
결과 표에는 행마다 두 열을 더 둡니다: **출처**(디코더 말고 무엇을 보고 만들었는지: 데이터시트, 규격, 문서 번호. 디코더 소스밖에 없었으면 그렇게 적음)와 **디코더가 보지 않는 것**(시간 여유, 오류 처리 등 한마디). 심사관이 "디코더에만 맞춘 것 아닌가" 를 물을 자리입니다.

| # | 디코더 | 채널 | 칩의 역할 | 예측 | 단어 | 속도 |
|---|---|---|---|---|---|---|
| 33 | stepper_motor | 2 (step, dir) | 구동기(호스트) | 된다 | 30 | 규격(디코더가 속도를 보지 않음) |
| 34 | seven_segment | 7 (+dp) | 표시 구동 | 된다 | 40 | 규격 |
| 35 | tlc5620 | 2 (+load, ldac) | DAC 호스트 | 된다 | 45 | 규격 1 MHz 안 |
| 36 | signature | 4 (data, clk, start, stop) | 계측기: hart 하나가 신호를 내고 다른 hart 가 같은 핀을 읽어 서명(16 비트)을 계산해 호스트로 냄. 디코더의 서명과 칩의 서명이 같은지 봄(지휘 제안) | 된다 | 70 | 규격 |
| 37 | st7735 | 4 (cs, clk, mosi, dc) | LCD 호스트 | 된다 | 60 | 느리게(규격 15 MHz 보다 낮은 SCK) |
| 38 | em4100 | 1 | RFID 태그(맨체스터, RF/64) | 된다 | 50 | 규격(125 kHz 반송파를 셈한 시간) |
| 39 | t55xx | 1 | 리더(쓰기 명령, 틈 부호) | 된다 | 80 | 규격 |
| 40 | em4305 | 1 | 리더 또는 태그 | 아마(디코더가 요구하는 틈·응답이 복잡) | 120 | 규격 |
| 41 | miller | 1 | ISO 14443A 리더(수정 밀러, 106 kbit/s) | 된다 | 60 | 규격 106 kbit/s |
| 42 | dsi | 1 | 조명 Digital Serial Interface(맨체스터) | 된다 | 50 | 규격 |
| 43 | am230x | 1 | 센서(AM2302/DHT) 장치 쪽 | 된다 | 70 | 규격 |
| 44 | sda2506 | 3 | EEPROM 장치 쪽 | 된다 | 120 | 규격 |
| 45 | avr_pdi | 2 (clk, data) | 프로그래머(호스트) | 된다 | 90 | 느리게 가능 |
| 46 | swim | 1 | STM8 디버거(호스트), 시작 순서와 비트 시간 | 아마(시간 창이 좁음) | 150 | 규격(SWIM 저속) |
| 47 | dcf77 | 1 | 시각 신호 발생(송신). 수신은 이미 있음(firmware/timecode.pe 의 hart 0, docs/timecode.md, test_timecode 3 개)이나 칩이 핀을 구동하지 않아 조건 1 에 들지 않으므로 송신을 새로 만듦 | 된다 | 50 | 시간축을 줄여(한 분 = 60 초라 시뮬레이션이 길어짐) |
| 48 | tdm_audio | 3 | TDM 송신 | 된다 | 60 | 느리게 가능 |
| 49 | aud | 6 | Renesas AUD 추적 출력 흉내 | 된다 | 60 | 규격(클럭 기준) |
| 50 | maple_bus | 2 | Dreamcast 장치 또는 호스트 | 아마(두 선이 번갈아 클록) | 120 | 규격 2 Mbit/s 근처는 어려움 → 느리게 |
| 51 | flexray | 1 | 노드 송신(헤더 CRC, 프레임 CRC) | 아마 | 150 | 2.5 Mbit/s(디코더 옵션), 규격 10 Mbit/s 아님 |
| 52 | lpc | 6 (lframe, lclk, lad0~3) | 호스트 | 된다 | 100 | 느리게(LCLK 33 MHz 아님) |
| 53 | ac97 | 5 | 코덱 또는 컨트롤러 | 안 될 것으로 봄(12.288 MHz 비트 클럭과 256 비트 프레임, 시도는 함) | 150 | 느리게 |

## 6. 안 되는 것 (까닭)

| # | 디코더 | 까닭 |
|---|---|---|
| 54 | gpib | 필수 채널 16 개, 핀 8 개 |
| 55 | ieee488 | 데이터 8 + 제어 8 개가 필요, 핀 8 개 |
| 56 | z80 | 데이터 8 + 주소 + 제어(선택 채널 24 개)가 있어야 뜻 있는 판독, 핀 8 개 |
| 57 | mcs48 | ALE, PSEN + 데이터 8 개, 핀 8 개 |
| 58 | counter | 프로토콜이 아님(edge 세기) |
| 59 | jitter | 프로토콜이 아님(두 신호의 시간 차) |
| 60 | timing | 프로토콜이 아님(edge 사이 시간) |

## 7. 셈 (예측)

된다 29 + iec 1 = 30 (지금 있음; dcf77 수신은 칩이 구동하지 않아 여기 세지 않음), 새로 된다 16, 아마 4(em4305, swim, maple_bus, flexray), 안 될 것 1(ac97), 핀 모자람 4, 도구 5(counter, jitter, timing, guess_bitrate, parallel).

## 8. 하는 방법

- **누가 썼는가:** 새 행의 펌웨어와 시험은 같은 세션(그 묶음을 맡은 하위 에이전트)이 씁니다. 바깥 판정기는 sigrok 하나뿐입니다. 마지막 판정은 행을 만든 하위 에이전트가 아니라 sub3 이 깨끗한 checkout 에서 한 스크립트(`judge_all.py`)로 60 행을 한꺼번에 돌린 결과로 합니다. 이 사실을 결과 문서 첫머리에도 적습니다.

- 작업 트리: `07_WT/sigrok_list_sub3_20261226`(9af5a333 에서 가지 `heldout/sigrok-list-sub3`). 새 파일은 모두 `heldout/sigrok_list/` 안에 둡니다(펌웨어 `fw/`, 시험 `test/`, 원자료 `runs/`). `src/`, `test/`, `firmware/`, 지문에 든 `tools/` 파일은 바꾸지 않습니다.
- 행마다: 펌웨어(.pe) → 이 폴더의 cocotb 시험(기대값, late flag, 심은 오류 하나 이상) → VCD 를 2 절의 sigrok-cli 와 디코더로 읽어 기대값과 견줌 → 비트 하나를 뒤집은 VCD 로 다시 읽어 달라지는지.
- 하위 에이전트: opus, 동시에 셋까지, 묶음마다 4~6 개. 모든 명령은 `taskset -c 4,8 nice -n 19`. 묶음 A: stepper_motor, seven_segment, tlc5620, signature, st7735. 묶음 B: em4100, t55xx, em4305, miller, dsi. 묶음 C: am230x, sda2506, avr_pdi, swim, dcf77. 묶음 D: tdm_audio, aud, maple_bus, flexray, lpc, ac97. 묶음 E(지금 있는 30 행의 조건 3·4·5 확인과 iec 판정).
- 결과 표 `RESULT_sigrok_list.md` 는 4~6 절의 행 순서 그대로, 열은 디코더, 칩 역할, 펌웨어, 단어, 속도, 기대값 일치, 뒤집기 대조, 심은 오류, late flag, 판정, 처음 실패와 까닭.
- 이 문서에 도장을 찍은 뒤에 새 펌웨어를 씁니다. 바깥 칩 I2C 의 상수·계획·등록문이 먼저입니다.
