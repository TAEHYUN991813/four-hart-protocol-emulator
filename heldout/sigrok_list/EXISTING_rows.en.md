<!-- Table that checks conditions 1~5 of the existing sigrok rows (29 existing + 2 tools) line by line from the records only (batch E, sub3 subagent, written 2026-12-26 01:4x) -->
English translation of EXISTING_rows.md.

# Check of conditions 1~5 of the existing rows (batch E)

Only records were read and no simulation was run. What was not found is written as "none", and what has a record but cannot be decided as "unknown". Line numbers are the real lines of the files.

## Abbreviated paths

| Abbreviation | Path |
|---|---|
| EXP/<job> | `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/allproto_board_20261216/expect/<job>.json` (number of `decoded` items = number of annotations sigrok read in the simulation VCD) |
| PLAN | `plan.tsv` in the same folder (chip role `class_basis`, representative test `rep_test`) |
| B_all, B_2nd | `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/40_BOARD_EVIDENCE_20261119/board_v4_8ead8296_B_20261223_0855/B_all.out`, `B_2nd.out` (v4 board replay, `sigrok=PASS` lines) |
| RERUN | `.../board_v4_8ead8296_Brerun_20261223_1216/rerun.out` |
| REST1 | `.../board_rest1_v4_8ead8296_20261225_2118/run1/RESULT_lines.txt` (board own judgement only, `sigrok=none`; written for reference only) |
| NEG | `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v2_20261220/negctl/board_run/NEGCTL_board.tsv` (the per-row source table of `evidence/board_v2_b9921653_20261222/negctl`, M1 that flips one stretch of one channel of a v2 board capture; FAIL = the decoding changed) |
| SREP | `evidence/sigrok_v4_8c316b21_20261225/report.txt` (22 S cases, lines 102~107 are the broken waveform controls) |
| GAPS, CTL | `test/controls_gaps.sh`, `evidence/controls_e80d7aa8_20261225/controls.tsv` (bugs planted in the firmware and their result `caught`) |

## Rules of judgement (used in this table)

- (1) Present if at least one row says in the `class_basis` of PLAN or in the description of the S case that the chip drives that wire.
- (2) Present if `spec` of EXP is a stock decoder and `decoded` is not empty (PREREG_ALLPROTO section 4 (나): only rows whose simulation decoding matches the `expected` of the test are put on the board). Whether sigrok read the board capture with the same values is written separately in the "Board" column. A PASS of an S case also counts.
- (3) Only records where a flipped or broken record of that decoder was read differently are counted: M1 FAIL of NEG, FLAGGED of SREP, flip DIFFERS of `docs/flexibility.md`. The expected-value negatives of the v4 replay (OWN_NEG) exist only in v4_pel_host·v4_pel_rate·v4_dummy and the REST1 own rows, and not in the sigrok decoder rows, so they were not counted.
- (4) Only counted if a control with a bug planted in the firmware of that row is in the repository and is `caught` in CTL. Places looked: `test/controls*.sh`, `test/fw_controls/`, `firmware/*_bug*.pe`, `evidence/controls_*`, `docs/flexibility.md`, `heldout/`. Controls planted in the RTL were not counted.
- (5) Present if the representative test function carries `@no_late_at_end` and that module passed the full v4 regression (`evidence/regression_r3_8c316b21_20261224/summary.tsv`, `docs/verification.md:74`).

## Table

| # | Decoder | Firmware / test | (1) chip drives | (2) sigrok reads the expected values | Board | (3) flipped record | (4) planted bug | (5) late 0 | Speed | Missing |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | can | can.pe, can_gen.pe / test_can_tx, test_can_gen_tx | yes (PLAN:10, TXD transmit) | yes (EXP/007_can 92, EXP/009_can_gen 152; SREP:27-33) | sigrok PASS (B_2nd:232, B_all:388) | yes (NEG:394, NEG:137; SREP:106 is info because the decoder has no CRC check) | yes (GAPS:84 → CTL:292, GAPS:85 → CTL:293; `controls_can_fc.sh:14` → CTL:267) | yes (test/test_can.py:410, test_can_gen.py:472) | specification (125 / 250 kbit/s) | none |
| 2 | cec | cec.pe / test_cec_transmit, test_cec_realtime | yes (PLAN:13, open-drain transmit) | yes (EXP/010_cec 40; SREP:82) | sigrok PASS (B_all:408, :416) | yes (NEG:167, NEG:182) | yes (GAPS:91 → CTL:298, GAPS:92 → CTL:299) | yes (test_cec.py:294, :503) | specification (real-time test) | none |
| 3 | dali | dali_gear*.pe, gen/dali_tx.pe / test_dali_loopback_pegen, test_dali_realtime and others | yes (SREP:85 the chip's backward frame; PLAN:16 pegen transmit) | yes (EXP/012~014, 143; SREP:84-85) | none (none of the four rows is in stage B) | none | none | yes (test_dali.py:414, :391; test_pegen.py:236) | specification (1200 bit/s) | (3), (4), board sigrok |
| 4 | dmx512 | dmx.pe, rdm.pe / test_dmx_controller_timing, test_rdm_discovery | yes (PLAN:22 controller transmit, PLAN:100 RDM response) | yes (EXP/018_dmx 30, EXP/092_rdm 138; SREP:49-50) | sigrok PASS 092 (B_all:354); 018 own only (REST1:8) | yes (NEG:79, 092_rdm) | yes (GAPS:89 → CTL:337, rdm.pe) | yes (test_dmx.py:276, test_rdm.py:251) | specification (250 kbit/s) | none (looking at dmx.pe alone, no (3)(4)) |
| 5 | graycode | abz.pe / test_abz_loop | yes (PLAN:2, hart0 generator drives A/B) | yes (EXP/000_abz 1477) | sigrok PASS (B_all:304, B_2nd:126, RERUN:126) | yes (NEG:9, NEG:10) | none | yes (test_abz.py:248) | no specified speed | (4) |
| 6 | i2c | 17 rows (i2c_master.pe and others) / test_i2c_master_default_100k and others | yes (PLAN:38 master) | yes (EXP/159_i2c_master 23 and 16 more rows; SREP:25, :87-88) | sigrok PASS 16 rows (for example B_2nd:140, B_all:364); 034 own only (REST1:14) | yes (NEG:222-223, NEG:303-304 and others) | yes (GAPS:60 → CTL:311; GAPS:58 → CTL:305; GAPS:61 → CTL:290 and others) | yes (test_i2c.py:579, test_eeprom24.py:227 and others; 159 is test.py:534 `@late_only_by_wait`) | specification (100 / 400 kHz) | none |
| 7 | i2s | i2s.pe, i2s_frac.pe / test_i2s_tx_timing, test_i2s_frac | yes (PLAN:45, PLAN:46 transmit) | yes (EXP/040_i2s 133, EXP/041_i2s_frac 486) | own only (B_all:366, REST1:16) | none | none | yes (test_i2s.py:416, :910) | specification (32 / 44.1 / 48 kHz, docs/i2s.md:6) | (3), (4), board sigrok |
| 8 | ir_nec | nec_rx.pe, gen/nec_ir.pe / test_nec_loopback, test_pegen_nec | yes (PLAN:155 gen/nec_ir transmit; in nec_rx and the S nec case the chip is the receiver) | yes (EXP/069 10, EXP/144 10; SREP:58-59 is chip reception) | none (not in stage B) | none | none | yes (test_pegen.py:209, test_ir.py:215) | specification | (3), (4), board sigrok |
| 9 | ir_rc5 | rc5.pe / test_rc5_tx | yes (PLAN:96 transmit) | yes (EXP/089_rc5 10; SREP:55) | own only (B_all:400, :446) | none | none | yes (test_ir.py:377) | specification (36 kHz) | (3), (4), board sigrok |
| 10 | ir_rc6 | rc6.pe / test_ir2_rc6_tx | yes (PLAN:97 transmit) | yes (EXP/090_rc6 4) | own only (REST1:22) | none | none | yes (test_ir2.py:212) | specification | (3), (4), board sigrok |
| 11 | jtag | jtag.pe, jtag_idcode.pe, jtag_tap.pe / test_tap_loopback, test_jtag_idcode, test_jtag_single_tap | yes (PLAN:59 adapter) | yes (EXP/054 996, 055 40, 056 996; SREP:63) | sigrok PASS (B_all:302, :384, :386) | yes (NEG:125-127, NEG:4) | none | yes (test_jtag_tap.py:642, test.py:555, test_jtag.py:269) | specification (1.25 MHz, no fixed speed) | (4) |
| 12 | mdio | mdio.pe / test_mdio_loopback, test_mdio_sta | yes (PLAN:68 STA) | yes (EXP/063_mdio 20; SREP:74) | sigrok PASS (B_2nd:204) | yes (NEG:335) | none | yes (test_mdio.py:635, :374) | specification (2.5 MHz upper limit) | (4) |
| 13 | microwire | eeprom93.pe / test_mw_ops | yes (PLAN:30 device, drives DO) | yes (EXP/026_eeprom93 99) | sigrok PASS (B_all:344) | yes (NEG:62-65) | yes (GAPS:56 → CTL:307) | yes (test_eeprom93.py:241) | specification (1 MHz, docs/eeprom93.md:82) | none |
| 14 | morse | morse.pe / test_morse_loopback | yes (PLAN:73 KEY transmit) | yes (EXP/068_morse 15) | none (not in stage B) | none | none | yes (test_morse.py:162) | no specified speed (dot 80 us) | (3), (4), board sigrok |
| 15 | onewire_link | ds18b20.pe, onewire.pe / test_ds18b20_rom_scratchpad, test_ow_presence, test_ow_rom_and_scratchpad | yes (PLAN:79 master, PLAN:23 device) | yes (EXP/019 274, EXP/074 16; SREP:77-78) | sigrok PASS (B_2nd:172, :220) | yes (NEG:270, NEG:363) | yes (GAPS:42 → CTL:302, GAPS:43 → CTL:303) | yes (test_ds18b20.py:215, test_onewire.py:310) | specification (standard) | none |
| 16 | ook | edge_rx.pe / test_su_edge_board_examples | no (PLAN:26 receive only, the test makes the wire) | yes (EXP/022_edge_rx 2, the annotations are only two 'T') | sigrok PASS 2/3 (B_2nd:138) | none (NEG:219 M1 PASS = not detected) | none | yes (test_su_edge.py:415) | no specified speed | (1), (3), (4) |
| 17 | ps2 | ps2_device.pe, ps2_host.pe, ps2_loop.pe / test_ps2_* | yes (PLAN:88-89) | yes (EXP/083 12, 084 24, 085 22; SREP:41) | sigrok PASS 084, 085 (B_all:412, :380, :402); 083 own only (REST1:20) | yes (NEG:175, NEG:115-116) | none | yes (test_ps2.py:543, :674, :799) | specification (12.5 kHz) | (4) |
| 18 | pwm | servo.pe / test_servo_defaults | yes (PLAN:110) | none (EXP/101_servo `decoded` 0 items) | own only (B_all:340) | none | none | yes (test_servo.py:201) | specification (50 Hz) | (2), (3), (4) |
| 19 | qi | qi.pe / test_qi_sender | yes (PLAN:94 PRx transmit) | yes (EXP/087_qi 32) | none (not in stage B) | none | yes (GAPS:111 → CTL:335, GAPS:115 → CTL:336; both are bugs on the hart1 decoding side) | yes (test_qi.py:123) | specification (2 kbit/s) | (3), board sigrok, planted bug on the transmit side |
| 20 | rc_encode | ook.pe / test_ook_realtime | yes (PLAN:80 hart0 transmit) | yes (EXP/075_ook 25) | none (not in stage B) | none | none | yes (test_ook.py:283) | unknown | (3), (4), board sigrok |
| 21 | rgb_led_ws281x | ws2812.pe, gen/ws2812.pe / test_ws2812_frames, test_pegen_ws2812 | yes (PLAN:151) | yes (EXP/140 10, EXP/156 43); S differs (SREP:47, 33/36, the 50 % rule of the decoder) | own only (REST1:56, :58) | none | yes (GAPS:101 → CTL:329, GAPS:102 → CTL:356, GAPS:103 → CTL:330) | yes (test_ws2812.py:124, test_pegen.py:180) | specification (800 kbit/s) | (3), board sigrok |
| 22 | sdcard_sd | sdnative.pe / test_sdn_identify_read | yes (PLAN:105 card response, EXP has Reply R1/R3/R6/R7) | yes (EXP/097_sdnative 94) | sigrok PASS (B_all:372) | none (NEG:98-100 all M1 PASS = not detected) | none | yes (test_sdnative.py:172) | specification (400 kHz, docs/sdnative.md:22) | (3), (4) |
| 23 | spdif | spdif.pe, spdif_frac.pe / test_spdif_block, test_spdif_frac | yes (PLAN:118) | yes (EXP/109 845, EXP/110 2) | own only (REST1:38, :40) | none | none | yes (test_spdif.py:203, :350) | spdif.pe is 48,828 Hz (48 kHz +1.73 %, docs/spdif.md:35), spdif_frac.pe is the specification | (3), (4), board sigrok |
| 24 | spi | 13 rows (spi_master.pe and others) / test_spi_master and others | yes (PLAN:123 master) | yes (EXP/114 6 and others; SREP:22-23, :65-71) | sigrok PASS 10 rows (for example B_2nd:130, B_all:382); 002·004·108 are not in stage B | yes (NEG:56-59, NEG:200-202 and others; docs/flexibility.md:16 psx_pad flip DIFFER) | yes (GAPS:70 → CTL:343, GAPS:74 → CTL:301, GAPS:104 → CTL:328) | yes (test.py:401 and others) | specification (no fixed speed, within the device limit) | none |
| 25 | swd | swd_host*.pe, swd_target*.pe / test_swd_host and others | yes (PLAN:127 host) | yes (EXP/118 6, 119 132, 121 48, 122 284; SREP:61) | sigrok PASS (B_2nd:134, :236, :142, :212) | yes (NEG:226-227, NEG:401, NEG:347; 118 not detected) | yes (GAPS:39 → CTL:344, swd_host_gen.pe) | yes (test_swd.py:381, :280; 119 is test_swd_gen.py:666 `@late_on_purpose`) | specification (1.25 MHz) | none |
| 26 | uart | 19 rows (uart.pe, uart_gen.pe and others) / test_uart_formats and others | yes (PLAN:137 TX) | yes (EXP/126_uart 5 and others; SREP:3-20, :43-44, :52, :90) | sigrok PASS 8 rows (for example B_2nd:128, :178); kline·modbus_ascii own only | yes (SREP:102-105 FLAGGED; NEG:196-197; docs/flexibility.md:15 seatalk1 flip DIFFERS) | yes (GAPS:63 → CTL:347, GAPS:64 → CTL:346, GAPS:65 → CTL:350 and others) | yes (test_uart.py:263) | specification | none |
| 27 | usb_power_delivery | usbpd_sink.pe / test_pd_contract | yes (PLAN:144 sink, the fourth annotation of EXP is the chip's Request) | yes (EXP/133_usbpd_sink 4) | sigrok PASS (B_all:358) | none (NEG:86 M1 PASS = not detected) | none | yes (test_usbpd.py:441) | specification (297.6 kbit/s, docs/usbpd.md:21) | (3), (4) |
| 28 | usb_signalling | usb_ls.pe / test_usb_tx (S only, no R row) | yes (SREP:34, chip D+/D- transmit) | yes (SREP:34-38) | none | yes (SREP:107 FLAGGED, usb_signalling + usb_packet CRC16) | none (no control of usb_ls.pe found) | yes (test_usb.py:327) | specification (1.5 Mbit/s) | (4), board sigrok |
| 29 | wiegand | wiegand.pe / test_wiegand_loopback, test_wiegand_reader_default | yes (PLAN:148 the reader drives D0/D1) | yes (EXP/137_wiegand 122; SREP:80) | own only (REST1:52) | none | yes (GAPS:106 → CTL:354) | yes (test_wiegand.py:367, :260) | specification | (3), board sigrok |
| 30 | guess_bitrate (tool) | edge_learn.pe / test_su_edge_interval_sum | no (PLAN:25 no pin driving) | yes (EXP/021_edge_learn 4, bit rate only) | none | none | none | yes (test_su_edge.py:135) | not applicable | (1), (3), (4); not counted in "works" |
| 31 | parallel (tool) | hd44780.pe / test_hd44780 | yes (PLAN:35 4-bit transmit) | yes (EXP/031_hd44780 31) | none | none | none | yes (test_display.py:290) | unknown | (3), (4); not counted in "works" |

## Count (29 existing rows)

| Condition | Present | None |
|---|---|---|
| (1) chip drives | 28 | 1 (ook) |
| (2) sigrok reads the expected values | 28 | 1 (pwm) |
| (3) flipped record | 14 (can, cec, dmx512, graycode, i2c, jtag, mdio, microwire, onewire_link, ps2, spi, swd, uart, usb_signalling) | 15 |
| (4) planted bug | 12 (can, cec, dmx512, i2c, microwire, onewire_link, qi, rgb_led_ws281x, spi, swd, uart, wiegand) | 17 |
| (5) late 0 | 29 | 0 |

There are 9 rows with all five conditions on record: can, cec, dmx512, i2c, microwire, onewire_link, spi, swd, uart. Compared with the prediction of plan section 4 ("3 only for the S cases, and for R rows negctl covers only a part; 4 mostly present"), (3) is more than predicted thanks to NEG, and (4), unlike the prediction, is less than half.

## Additions

- Board column: the definition of (R) in plan section 4 is "a row where the board capture in the v4 replay read the same values with the same decoder". dali, i2s, ir_nec, ir_rc5, ir_rc6, morse, qi, rc_encode, rgb_led_ws281x, spdif, wiegand and pwm have no line judged with sigrok on the v4 board (not in stage B, or only the own judgement `sigrok=none` in REST1 or stage B). For these rows the board half of (R) is empty, and (2) is present only as the decoding of the simulation VCD.
- ook is the row that plan section 4 left as "condition 1 needs checking", and by the records the chip does not drive the wire (no condition 1). The decoding result is also two 'T', so it is weak as a comparison of values.
- pwm: `decoded` of EXP/101_servo is an empty list. sigrok `pwm` gave no annotation on this record, so (2) is none (the cause was not checked).
- (5) was decided only by the decorator and the regression pass. The late flag records of the simulations that made the replay expected values (v1·v4 trees) themselves were not read separately.
- NEG was done on v2 RTL board captures (replay of bit 278a2d1c), and SREP is v4 RTL simulation.

## iec (existing_nojudge, sigrok judgement added this time)

| # | Decoder | Firmware / test | (1) | (2) | Board | (3) | (4) | (5) | Speed | Missing |
|---|---|---|---|---|---|---|---|---|---|---|
| 32 | iec | fw/iec.pe (= firmware/cbm_iec.pe) / test/test_iec.py (calls the session of test_cbm_iec.py) | yes (the chip drives the bits of the talker bytes $4F $4B $0D and the listener EOI response) | yes (runs/iec/judge.json, 42 of 42) | none this time | yes (flip of DATA bit 0 → `4E`/`N`) | yes (fw/iec_bug.pe = cbm_iec_bug_tv.pe, FAIL, runs/iec_iec_bug/sim.log:49) | yes (`@no_late_at_end` PASS) | specification | board sigrok judgement (details in notes/iec.md) |


## Added controls (2026-12-26, PLAN_controls18.md)

Controls were added in the same way to the 18 rows that lacked condition 3 or 4 in the table above. Results (the original in English, the same as CONTROLS18_RESULT.md):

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
