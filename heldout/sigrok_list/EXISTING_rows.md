<!-- 지금 있는 sigrok 행(existing 29 + 도구 2)의 조건 1~5 를 기록에서만 한 줄씩 확인한 표 (묶음 E, sub3 하위, 2026-12-26 01:4x 작성) -->
# 지금 있는 행의 조건 1~5 확인 (묶음 E)

기록만 읽었고 시뮬레이션은 돌리지 않았습니다. 찾지 못한 것은 "없음", 기록이 있으나 판단할 수 없는 것은 "모름" 으로 적었습니다. 줄 번호는 파일의 실제 줄입니다.

## 줄여 쓴 경로

| 약어 | 경로 |
|---|---|
| EXP/<job> | `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/allproto_board_20261216/expect/<job>.json` (`decoded` 항목 수 = 시뮬 VCD 에서 sigrok 이 읽은 주석 수) |
| PLAN | 같은 폴더의 `plan.tsv` (칩 역할 `class_basis`, 대표 시험 `rep_test`) |
| B_all, B_2nd | `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/40_BOARD_EVIDENCE_20261119/board_v4_8ead8296_B_20261223_0855/B_all.out`, `B_2nd.out` (v4 보드 재생, `sigrok=PASS` 줄) |
| RERUN | `.../board_v4_8ead8296_Brerun_20261223_1216/rerun.out` |
| REST1 | `.../board_rest1_v4_8ead8296_20261225_2118/run1/RESULT_lines.txt` (보드 own 판정만, `sigrok=none`; 참고로만 적음) |
| NEG | `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v2_20261220/negctl/board_run/NEGCTL_board.tsv` (`evidence/board_v2_b9921653_20261222/negctl` 의 행별 원표, v2 보드 캡처의 한 채널 한 구간을 뒤집은 M1; FAIL = 디코드가 달라짐) |
| SREP | `evidence/sigrok_v4_8c316b21_20261225/report.txt` (S 22 사례, 102~107 행이 망가뜨린 파형 대조군) |
| GAPS, CTL | `test/controls_gaps.sh`, `evidence/controls_e80d7aa8_20261225/controls.tsv` (펌웨어에 심은 오류와 그 결과 `caught`) |

## 판정 규칙(이 표에서 쓴 것)

- (1) PLAN 의 `class_basis` 또는 S 사례 설명에 칩이 그 선을 구동한다고 적힌 행이 하나라도 있으면 있음.
- (2) EXP 의 `spec` 이 순정 디코더이고 `decoded` 가 비어 있지 않으면 있음(PREREG_ALLPROTO 4 절 (나): 시뮬 디코드가 시험의 `expected` 와 맞는 행만 보드에 올림). 보드 캡처를 sigrok 이 같은 값으로 읽었는지는 "보드" 칸에 따로 적었습니다. S 사례 PASS 도 있음.
- (3) 그 디코더의 뒤집은/망가뜨린 기록이 다르게 읽힌 기록만 셉니다: NEG 의 M1 FAIL, SREP 의 FLAGGED, `docs/flexibility.md` 의 flip DIFFERS. v4 재생의 기대값 음성(OWN_NEG)은 v4_pel_host·v4_pel_rate·v4_dummy 와 REST1 own 행에만 있고 sigrok 디코더 행에는 없어 세지 않았습니다.
- (4) 그 행 펌웨어에 오류를 심은 대조군이 저장소에 있고 CTL 에서 `caught` 인 것만 셉니다. 찾은 곳: `test/controls*.sh`, `test/fw_controls/`, `firmware/*_bug*.pe`, `evidence/controls_*`, `docs/flexibility.md`, `heldout/`. RTL 에 심은 대조군은 세지 않았습니다.
- (5) 대표 시험 함수에 `@no_late_at_end` 가 붙어 있고 그 모듈이 v4 전체 회귀(`evidence/regression_r3_8c316b21_20261224/summary.tsv`, `docs/verification.md:74`)에서 통과했으면 있음.

## 표

| # | 디코더 | 펌웨어 / 시험 | (1) 칩이 구동 | (2) sigrok 이 기대값을 읽음 | 보드 | (3) 뒤집은 기록 | (4) 심은 오류 | (5) late 0 | 속도 | 빠진 것 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | can | can.pe, can_gen.pe / test_can_tx, test_can_gen_tx | 있음 (PLAN:10, TXD 송신) | 있음 (EXP/007_can 92, EXP/009_can_gen 152; SREP:27-33) | sigrok PASS (B_2nd:232, B_all:388) | 있음 (NEG:394, NEG:137; SREP:106 은 디코더에 CRC 검사가 없어 info) | 있음 (GAPS:84 → CTL:292, GAPS:85 → CTL:293; `controls_can_fc.sh:14` → CTL:267) | 있음 (test/test_can.py:410, test_can_gen.py:472) | 규격 (125 / 250 kbit/s) | 없음 |
| 2 | cec | cec.pe / test_cec_transmit, test_cec_realtime | 있음 (PLAN:13, open-drain 송신) | 있음 (EXP/010_cec 40; SREP:82) | sigrok PASS (B_all:408, :416) | 있음 (NEG:167, NEG:182) | 있음 (GAPS:91 → CTL:298, GAPS:92 → CTL:299) | 있음 (test_cec.py:294, :503) | 규격 (실시간 시험) | 없음 |
| 3 | dali | dali_gear*.pe, gen/dali_tx.pe / test_dali_loopback_pegen, test_dali_realtime 등 | 있음 (SREP:85 칩의 backward frame; PLAN:16 pegen 송신) | 있음 (EXP/012~014, 143; SREP:84-85) | 없음 (B 단계에 네 행 모두 없음) | 없음 | 없음 | 있음 (test_dali.py:414, :391; test_pegen.py:236) | 규격 (1200 bit/s) | (3), (4), 보드 sigrok |
| 4 | dmx512 | dmx.pe, rdm.pe / test_dmx_controller_timing, test_rdm_discovery | 있음 (PLAN:22 controller 송신, PLAN:100 RDM 응답) | 있음 (EXP/018_dmx 30, EXP/092_rdm 138; SREP:49-50) | sigrok PASS 092 (B_all:354); 018 은 own 만 (REST1:8) | 있음 (NEG:79, 092_rdm) | 있음 (GAPS:89 → CTL:337, rdm.pe) | 있음 (test_dmx.py:276, test_rdm.py:251) | 규격 (250 kbit/s) | 없음 (dmx.pe 만 보면 (3)(4) 없음) |
| 5 | graycode | abz.pe / test_abz_loop | 있음 (PLAN:2, hart0 발생기가 A/B 구동) | 있음 (EXP/000_abz 1477) | sigrok PASS (B_all:304, B_2nd:126, RERUN:126) | 있음 (NEG:9, NEG:10) | 없음 | 있음 (test_abz.py:248) | 규격 속도 없음 | (4) |
| 6 | i2c | 17 행 (i2c_master.pe 등) / test_i2c_master_default_100k 등 | 있음 (PLAN:38 master) | 있음 (EXP/159_i2c_master 23 외 16 행; SREP:25, :87-88) | sigrok PASS 16 행 (예: B_2nd:140, B_all:364); 034 은 own 만 (REST1:14) | 있음 (NEG:222-223, NEG:303-304 등) | 있음 (GAPS:60 → CTL:311; GAPS:58 → CTL:305; GAPS:61 → CTL:290 등) | 있음 (test_i2c.py:579, test_eeprom24.py:227 등; 159 은 test.py:534 `@late_only_by_wait`) | 규격 (100 / 400 kHz) | 없음 |
| 7 | i2s | i2s.pe, i2s_frac.pe / test_i2s_tx_timing, test_i2s_frac | 있음 (PLAN:45, PLAN:46 송신) | 있음 (EXP/040_i2s 133, EXP/041_i2s_frac 486) | own 만 (B_all:366, REST1:16) | 없음 | 없음 | 있음 (test_i2s.py:416, :910) | 규격 (32 / 44.1 / 48 kHz, docs/i2s.md:6) | (3), (4), 보드 sigrok |
| 8 | ir_nec | nec_rx.pe, gen/nec_ir.pe / test_nec_loopback, test_pegen_nec | 있음 (PLAN:155 gen/nec_ir 송신; nec_rx 와 S nec 사례는 칩이 받는 쪽) | 있음 (EXP/069 10, EXP/144 10; SREP:58-59 는 칩 수신) | 없음 (B 단계에 없음) | 없음 | 없음 | 있음 (test_pegen.py:209, test_ir.py:215) | 규격 | (3), (4), 보드 sigrok |
| 9 | ir_rc5 | rc5.pe / test_rc5_tx | 있음 (PLAN:96 송신) | 있음 (EXP/089_rc5 10; SREP:55) | own 만 (B_all:400, :446) | 없음 | 없음 | 있음 (test_ir.py:377) | 규격 (36 kHz) | (3), (4), 보드 sigrok |
| 10 | ir_rc6 | rc6.pe / test_ir2_rc6_tx | 있음 (PLAN:97 송신) | 있음 (EXP/090_rc6 4) | own 만 (REST1:22) | 없음 | 없음 | 있음 (test_ir2.py:212) | 규격 | (3), (4), 보드 sigrok |
| 11 | jtag | jtag.pe, jtag_idcode.pe, jtag_tap.pe / test_tap_loopback, test_jtag_idcode, test_jtag_single_tap | 있음 (PLAN:59 어댑터) | 있음 (EXP/054 996, 055 40, 056 996; SREP:63) | sigrok PASS (B_all:302, :384, :386) | 있음 (NEG:125-127, NEG:4) | 없음 | 있음 (test_jtag_tap.py:642, test.py:555, test_jtag.py:269) | 규격 (1.25 MHz, 정해진 속도 없음) | (4) |
| 12 | mdio | mdio.pe / test_mdio_loopback, test_mdio_sta | 있음 (PLAN:68 STA) | 있음 (EXP/063_mdio 20; SREP:74) | sigrok PASS (B_2nd:204) | 있음 (NEG:335) | 없음 | 있음 (test_mdio.py:635, :374) | 규격 (2.5 MHz 상한) | (4) |
| 13 | microwire | eeprom93.pe / test_mw_ops | 있음 (PLAN:30 장치, DO 구동) | 있음 (EXP/026_eeprom93 99) | sigrok PASS (B_all:344) | 있음 (NEG:62-65) | 있음 (GAPS:56 → CTL:307) | 있음 (test_eeprom93.py:241) | 규격 (1 MHz, docs/eeprom93.md:82) | 없음 |
| 14 | morse | morse.pe / test_morse_loopback | 있음 (PLAN:73 KEY 송신) | 있음 (EXP/068_morse 15) | 없음 (B 단계에 없음) | 없음 | 없음 | 있음 (test_morse.py:162) | 규격 속도 없음 (점 80 us) | (3), (4), 보드 sigrok |
| 15 | onewire_link | ds18b20.pe, onewire.pe / test_ds18b20_rom_scratchpad, test_ow_presence, test_ow_rom_and_scratchpad | 있음 (PLAN:79 master, PLAN:23 장치) | 있음 (EXP/019 274, EXP/074 16; SREP:77-78) | sigrok PASS (B_2nd:172, :220) | 있음 (NEG:270, NEG:363) | 있음 (GAPS:42 → CTL:302, GAPS:43 → CTL:303) | 있음 (test_ds18b20.py:215, test_onewire.py:310) | 규격 (standard) | 없음 |
| 16 | ook | edge_rx.pe / test_su_edge_board_examples | 없음 (PLAN:26 수신만, 선은 시험이 만듦) | 있음 (EXP/022_edge_rx 2, 주석은 'T' 두 개뿐) | sigrok PASS 2/3 (B_2nd:138) | 없음 (NEG:219 M1 PASS = 미검출) | 없음 | 있음 (test_su_edge.py:415) | 규격 속도 없음 | (1), (3), (4) |
| 17 | ps2 | ps2_device.pe, ps2_host.pe, ps2_loop.pe / test_ps2_* | 있음 (PLAN:88-89) | 있음 (EXP/083 12, 084 24, 085 22; SREP:41) | sigrok PASS 084, 085 (B_all:412, :380, :402); 083 은 own 만 (REST1:20) | 있음 (NEG:175, NEG:115-116) | 없음 | 있음 (test_ps2.py:543, :674, :799) | 규격 (12.5 kHz) | (4) |
| 18 | pwm | servo.pe / test_servo_defaults | 있음 (PLAN:110) | 없음 (EXP/101_servo `decoded` 0 개) | own 만 (B_all:340) | 없음 | 없음 | 있음 (test_servo.py:201) | 규격 (50 Hz) | (2), (3), (4) |
| 19 | qi | qi.pe / test_qi_sender | 있음 (PLAN:94 PRx 송신) | 있음 (EXP/087_qi 32) | 없음 (B 단계에 없음) | 없음 | 있음 (GAPS:111 → CTL:335, GAPS:115 → CTL:336; 둘 다 hart1 해독 쪽 오류) | 있음 (test_qi.py:123) | 규격 (2 kbit/s) | (3), 보드 sigrok, 송신 쪽 심은 오류 |
| 20 | rc_encode | ook.pe / test_ook_realtime | 있음 (PLAN:80 hart0 송신) | 있음 (EXP/075_ook 25) | 없음 (B 단계에 없음) | 없음 | 없음 | 있음 (test_ook.py:283) | 모름 | (3), (4), 보드 sigrok |
| 21 | rgb_led_ws281x | ws2812.pe, gen/ws2812.pe / test_ws2812_frames, test_pegen_ws2812 | 있음 (PLAN:151) | 있음 (EXP/140 10, EXP/156 43); S 는 다름 (SREP:47, 33/36, 디코더의 50 % 규칙) | own 만 (REST1:56, :58) | 없음 | 있음 (GAPS:101 → CTL:329, GAPS:102 → CTL:356, GAPS:103 → CTL:330) | 있음 (test_ws2812.py:124, test_pegen.py:180) | 규격 (800 kbit/s) | (3), 보드 sigrok |
| 22 | sdcard_sd | sdnative.pe / test_sdn_identify_read | 있음 (PLAN:105 카드 응답, EXP 에 Reply R1/R3/R6/R7) | 있음 (EXP/097_sdnative 94) | sigrok PASS (B_all:372) | 없음 (NEG:98-100 M1 모두 PASS = 미검출) | 없음 | 있음 (test_sdnative.py:172) | 규격 (400 kHz, docs/sdnative.md:22) | (3), (4) |
| 23 | spdif | spdif.pe, spdif_frac.pe / test_spdif_block, test_spdif_frac | 있음 (PLAN:118) | 있음 (EXP/109 845, EXP/110 2) | own 만 (REST1:38, :40) | 없음 | 없음 | 있음 (test_spdif.py:203, :350) | spdif.pe 는 48,828 Hz (48 kHz +1.73 %, docs/spdif.md:35), spdif_frac.pe 는 규격 | (3), (4), 보드 sigrok |
| 24 | spi | 13 행 (spi_master.pe 등) / test_spi_master 등 | 있음 (PLAN:123 master) | 있음 (EXP/114 6 외; SREP:22-23, :65-71) | sigrok PASS 10 행 (예: B_2nd:130, B_all:382); 002·004·108 은 B 단계에 없음 | 있음 (NEG:56-59, NEG:200-202 등; docs/flexibility.md:16 psx_pad flip DIFFER) | 있음 (GAPS:70 → CTL:343, GAPS:74 → CTL:301, GAPS:104 → CTL:328) | 있음 (test.py:401 등) | 규격 (정해진 속도 없음, 장치 상한 안) | 없음 |
| 25 | swd | swd_host*.pe, swd_target*.pe / test_swd_host 등 | 있음 (PLAN:127 host) | 있음 (EXP/118 6, 119 132, 121 48, 122 284; SREP:61) | sigrok PASS (B_2nd:134, :236, :142, :212) | 있음 (NEG:226-227, NEG:401, NEG:347; 118 은 미검출) | 있음 (GAPS:39 → CTL:344, swd_host_gen.pe) | 있음 (test_swd.py:381, :280; 119 는 test_swd_gen.py:666 `@late_on_purpose`) | 규격 (1.25 MHz) | 없음 |
| 26 | uart | 19 행 (uart.pe, uart_gen.pe 등) / test_uart_formats 등 | 있음 (PLAN:137 TX) | 있음 (EXP/126_uart 5 외; SREP:3-20, :43-44, :52, :90) | sigrok PASS 8 행 (예: B_2nd:128, :178); kline·modbus_ascii 는 own 만 | 있음 (SREP:102-105 FLAGGED; NEG:196-197; docs/flexibility.md:15 seatalk1 flip DIFFERS) | 있음 (GAPS:63 → CTL:347, GAPS:64 → CTL:346, GAPS:65 → CTL:350 등) | 있음 (test_uart.py:263) | 규격 | 없음 |
| 27 | usb_power_delivery | usbpd_sink.pe / test_pd_contract | 있음 (PLAN:144 sink, EXP 네 번째 주석이 칩의 Request) | 있음 (EXP/133_usbpd_sink 4) | sigrok PASS (B_all:358) | 없음 (NEG:86 M1 PASS = 미검출) | 없음 | 있음 (test_usbpd.py:441) | 규격 (297.6 kbit/s, docs/usbpd.md:21) | (3), (4) |
| 28 | usb_signalling | usb_ls.pe / test_usb_tx (S 만, R 행 없음) | 있음 (SREP:34, 칩 D+/D- 송신) | 있음 (SREP:34-38) | 없음 | 있음 (SREP:107 FLAGGED, usb_signalling + usb_packet CRC16) | 없음 (usb_ls.pe 대조군 못 찾음) | 있음 (test_usb.py:327) | 규격 (1.5 Mbit/s) | (4), 보드 sigrok |
| 29 | wiegand | wiegand.pe / test_wiegand_loopback, test_wiegand_reader_default | 있음 (PLAN:148 reader 가 D0/D1 구동) | 있음 (EXP/137_wiegand 122; SREP:80) | own 만 (REST1:52) | 없음 | 있음 (GAPS:106 → CTL:354) | 있음 (test_wiegand.py:367, :260) | 규격 | (3), 보드 sigrok |
| 30 | guess_bitrate (도구) | edge_learn.pe / test_su_edge_interval_sum | 없음 (PLAN:25 핀 구동 없음) | 있음 (EXP/021_edge_learn 4, 비트율만) | 없음 | 없음 | 없음 | 있음 (test_su_edge.py:135) | 해당 없음 | (1), (3), (4); "된다" 에 세지 않음 |
| 31 | parallel (도구) | hd44780.pe / test_hd44780 | 있음 (PLAN:35 4 비트 송신) | 있음 (EXP/031_hd44780 31) | 없음 | 없음 | 없음 | 있음 (test_display.py:290) | 모름 | (3), (4); "된다" 에 세지 않음 |

## 셈 (existing 29 행)

| 조건 | 있음 | 없음 |
|---|---|---|
| (1) 칩이 구동 | 28 | 1 (ook) |
| (2) sigrok 이 기대값을 읽음 | 28 | 1 (pwm) |
| (3) 뒤집은 기록 | 14 (can, cec, dmx512, graycode, i2c, jtag, mdio, microwire, onewire_link, ps2, spi, swd, uart, usb_signalling) | 15 |
| (4) 심은 오류 | 12 (can, cec, dmx512, i2c, microwire, onewire_link, qi, rgb_led_ws281x, spi, swd, uart, wiegand) | 17 |
| (5) late 0 | 29 | 0 |

다섯 조건이 모두 기록된 행은 9 개입니다: can, cec, dmx512, i2c, microwire, onewire_link, spi, swd, uart. 계획 4 절의 예측("3 은 S 사례만 있고 R 행은 negctl 이 일부만, 4 는 대부분 있음")과 비교하면 (3) 은 NEG 덕에 예측보다 많고, (4) 는 예측과 달리 절반이 안 됩니다.

## 덧붙임

- 보드 칸: 계획 4 절의 (R) 정의는 "v4 재생에서 보드 캡처가 같은 디코더로 같은 값을 읽은 행" 입니다. dali, i2s, ir_nec, ir_rc5, ir_rc6, morse, qi, rc_encode, rgb_led_ws281x, spdif, wiegand, pwm 은 v4 보드에서 sigrok 으로 판정한 줄이 없습니다(B 단계에 없거나, REST1·B 단계에서 own 판정 `sigrok=none` 만 있음). 이 행들은 (R) 의 보드 절반이 비어 있고, (2) 는 시뮬 VCD 디코드로만 있음입니다.
- ook 은 계획 4 절에서 "조건 1 확인 필요" 로 둔 행이며, 기록으로는 칩이 선을 구동하지 않습니다(조건 1 없음). 디코드 결과도 'T' 두 개라 값 비교로서 약합니다.
- pwm: EXP/101_servo 의 `decoded` 가 빈 목록입니다. sigrok `pwm` 이 이 기록에서 아무 주석도 내지 않았으므로 (2) 없음입니다(원인은 확인하지 않음).
- (5) 는 데코레이터와 회귀 통과로만 판단했습니다. 재생 기대값을 만든 시뮬레이션(v1·v4 트리) 자체의 late flag 기록을 따로 읽지는 않았습니다.
- NEG 는 v2 RTL 보드 캡처(bit 278a2d1c 재생)에서 한 것이고, SREP 는 v4 RTL 시뮬레이션입니다.

## iec (existing_nojudge, 이번에 sigrok 판정을 더함)

| # | 디코더 | 펌웨어 / 시험 | (1) | (2) | 보드 | (3) | (4) | (5) | 속도 | 빠진 것 |
|---|---|---|---|---|---|---|---|---|---|---|
| 32 | iec | fw/iec.pe (= firmware/cbm_iec.pe) / test/test_iec.py (test_cbm_iec.py 의 session 을 불러 씀) | 있음 (talker 바이트 $4F $4B $0D 의 비트와 listener EOI 응답을 칩이 냄) | 있음 (runs/iec/judge.json, 42 of 42) | 이번에 없음 | 있음 (DATA 비트 0 뒤집기 → `4E`/`N`) | 있음 (fw/iec_bug.pe = cbm_iec_bug_tv.pe, FAIL, runs/iec_iec_bug/sim.log:49) | 있음 (`@no_late_at_end` PASS) | 규격 | 보드 sigrok 판정 (상세 notes/iec.md) |


## 대조군 추가 (2026-12-26, PLAN_controls18.md)

위 표에서 조건 3 또는 4 가 없던 18 행에 같은 방법으로 대조군을 더했습니다. 결과(원문 영어, CONTROLS18_RESULT.md 와 같음):

Plan and tool stamped 2026-12-26 03:25 KST (PLAN_controls18.md, SHA256SUMS_controls18.txt.ots); amendments 1-3 stamped before the runs they change. Clean copy of ff431522 for every run; nothing in firmware/, test/, src/ changed.

| Row | Lacked | Condition 3 (flipped record) | Condition 4 (planted bug) | All five now | Decode | Notes |
|---|---|---|---|---|---|---|
| `dali` | 3,4 | DETECTED | CAUGHT | yes | 173 decoded | time base as in amendment 2 (AMEND_controls18_2.md) |
| `i2s` | 3,4 | DETECTED | CAUGHT | yes | 133 decoded |  |
| `ir_nec` | 3,4 | NOT_DETECTED | CAUGHT | no | 80 decoded | bug in gen/nec_ir.json (AMEND 1); the .pe copy does not reach the test |
| `ir_rc5` | 3,4 | NOT_DETECTED | CAUGHT | no | 38 decoded |  |
| `ir_rc6` | 3,4 | DETECTED | CAUGHT | yes | 28 decoded |  |
| `morse` | 3,4 | DETECTED | CAUGHT | yes | 193 decoded |  |
| `rc_encode` | 3,4 | DETECTED | CAUGHT | yes | 50 decoded |  |
| `spdif` | 3,4 | DETECTED | CAUGHT | yes | 846 decoded | decoder settings as in amendment 3 (AMEND_controls18_3.md) |
| `sdcard_sd` | 3,4 | NOT_DETECTED | CAUGHT | no | 2079 decoded |  |
| `usb_power_delivery` | 3,4 | DETECTED | CAUGHT | yes | 208 decoded |  |
| `graycode` | 4 | on record | CAUGHT | yes | sigrok-cli crashed (free(): invalid pointer) on this record |  |
| `jtag` | 4 | on record | CAUGHT | yes | 2124 decoded |  |
| `mdio` | 4 | on record | CAUGHT | yes | 1441 decoded |  |
| `ps2` | 4 | on record | CAUGHT | yes | 180 decoded |  |
| `usb_signalling` | 4 | on record | CAUGHT | yes | 41 decoded |  |
| `qi` | 3 | DETECTED | on record | yes | 150 decoded |  |
| `rgb_led_ws281x` | 3 | DETECTED | on record | yes | 303 decoded |  |
| `wiegand` | 3 | DETECTED | on record | yes | 124 decoded |  |

15 of 18 rows now have all five conditions; `ir_nec`, `ir_rc5`, `sdcard_sd` do not.
