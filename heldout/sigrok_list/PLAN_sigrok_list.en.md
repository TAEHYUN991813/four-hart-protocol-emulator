<!-- A document that compares how far the chip does an outside list (all 60 line-level decoders of sigrok), and that fixes the list, the rules and a prediction for each row before the missing ones are filled with firmware only (sub3, 2026-12-26 00:13 draft, four places fixed after the director's review, then time-stamped) -->
English translation of PLAN_sigrok_list.md. The Korean file is the one that was time-stamped.

# Plan: compare and fill all 60 line-level decoders of sigrok

## 1. Why

Line 149 of `docs/flexibility.md` says that the evidence for flexibility is weak because it is a list that we wrote, and that there should be an outside list that the author did not choose. The decoder list of sigrok was made outside, and the decoders become the outside judge as they are. It is not a draw but all of them, so nothing was chosen.

## 2. List (fixed)

- Source: `/usr/share/libsigrokdecode/decoders` on this PC, package `libsigrokdecode4 0.5.3-2ubuntu1` (amd64). The judge `sigrok-cli 0.7.2-1` calls these decoders. Of 111 folders, 60 have `inputs = ['logic']` in `pd.py`.
- Names, number of required and optional channels, sha256 of `pd.py`: `decoders_logic.tsv` (this folder, 61 lines, sha256 `47c4a1f9719667e1…`).
- The other 51 are upper-layer decoders that take the output of another decoder (spi, i2c, uart, jtag and so on), so they are not covered.

## 3. Conditions for a row to "work" (the director's instruction as it is)

1. The chip acts as a device or a host on the wire (only watching another party's wire does not count).
2. The sigrok decoder (that version of section 2) reads from the chip pin record (simulation VCD; for the replay a board capture) exactly the values that the test expected.
3. If a record with one bit flipped is given to the same decoder, the values read are different (control).
4. At least one bug planted in the firmware is caught by the test of that row.
5. The late flag at the end of the run is 0.
6. The speed column is written separately: specified speed / slower / time base shortened (the decoder is told a false sample rate, only for a case like dcf77 where one frame is 60 s).
- Rows that do not work and rows that failed at first are not left out but written with the reason. The rules are not changed after a judgement.

## 4. What exists now (compared with repository 9af5a333)

Basis of judgement: (R) = rows where `spec` of the replay expected values `GATE/allproto_board_20261216/expect/*.json` is a stock decoder and, in the v4 replay, the board capture read the same values with the same decoder (all 129 rows are in `replay_expect_decoders.tsv`), (S) = the 22 cases of `tools/sigrok_judge.py` (`evidence/sigrok_v4_8c316b21_20261225`, including the flipped waveform controls).
Whether conditions 3·4·5 are all on record for each row is checked line by line in batch E, and what is missing is added this time (prediction: 3 only for the S cases, and for R rows negctl covers only a part; 4 mostly present; 5 mostly read by the tests).

| # | Decoder | Firmware of the chip (replay row / S case) | Basis | Prediction |
|---|---|---|---|---|
| 1 | can | can.pe, can_gen.pe (007, 009 / can) | R, S | works |
| 2 | cec | cec.pe (010 / cec) | R, S | works |
| 3 | dali | dali_gear*.pe, gen/dali_tx.pe (012~014, 143 / dali) | R, S | works |
| 4 | dmx512 | dmx.pe, rdm.pe (018, 092 / dmx) | R, S | works |
| 5 | graycode | abz.pe (000) | R | works |
| 6 | i2c | 17 rows (023~038 and others / i2c, eeprom) | R, S | works |
| 7 | i2s | i2s.pe, i2s_frac.pe (040, 041) | R | works |
| 8 | ir_nec | nec_rx.pe, gen/nec_ir.pe (069, 144 / nec) | R, S | works |
| 9 | ir_rc5 | rc5.pe (089 / rc5) | R, S | works |
| 10 | ir_rc6 | rc6.pe (090) | R | works |
| 11 | jtag | jtag.pe, jtag_idcode.pe, jtag_tap.pe (054~056 / jtag) | R, S | works |
| 12 | mdio | mdio.pe (063 / mdio) | R, S | works |
| 13 | microwire | eeprom93.pe (026) | R | works |
| 14 | morse | morse.pe (068) | R | works |
| 15 | onewire_link | ds18b20.pe, onewire.pe (019, 074 / onewire) | R, S | works |
| 16 | ook | edge_rx.pe (022) | R | works (the chip is the receiving side: condition 1 needs checking) |
| 17 | ps2 | ps2_device, ps2_host, ps2_loop (083~085 / ps2) | R, S | works |
| 18 | pwm | servo.pe (101) | R | works |
| 19 | qi | qi.pe (087) | R | works |
| 20 | rc_encode | ook.pe (075) | R | works |
| 21 | rgb_led_ws281x | ws2812.pe, gen/ws2812.pe (140, 156 / ws2812) | R, S | the WS2812B case of S differs from the prediction (current record), R works |
| 22 | sdcard_sd | sdnative.pe (097) | R | works |
| 23 | spdif | spdif.pe, spdif_frac.pe (109, 110) | R | works |
| 24 | spi | 13 rows (002, 004, 029, 072 and others / spi, w25q) | R, S | works |
| 25 | swd | swd_host*, swd_target* (118~122 / swd) | R, S | works |
| 26 | uart | 19 rows (048, 050, 051, 059, 061, 065~067 and others / uart, lin, midi, modbus) | R, S | works |
| 27 | usb_power_delivery | usbpd_sink.pe (133) | R | works |
| 28 | usb_signalling | usb_fs_pb.pe and others (/ usb) | S | works |
| 29 | wiegand | wiegand.pe (137 / wiegand) | R, S | works |
| 30 | guess_bitrate | edge_learn.pe (021) | R | tool (the decoder only outputs the bit rate). Not counted in "works", written separately |
| 31 | parallel | hd44780.pe (031) | R | tool (sample of a parallel bus). Written only as evidence for hd44780 and not counted in "works" |
| 32 | iec | cbm_iec.pe (test_cbm_iec, test_cbm_iec_edge; three buggy firmware) | none | sigrok judgement added this time: works |

## 5. What is to be made new (21, firmware only, written after the time stamp)

The predicted word counts are rough (±50 %). The speed is based on the default of the decoder option or the specified value.
The result table has two more columns for each row: **source** (what besides the decoder it was made from: data sheet, specification, document number. If there was only the decoder source, that is written) and **what the decoder does not look at** (in one phrase: timing margin, error handling and so on). This is where a judge would ask "is it not fitted to the decoder only?".

| # | Decoder | Channels | Role of the chip | Prediction | Words | Speed |
|---|---|---|---|---|---|---|
| 33 | stepper_motor | 2 (step, dir) | driver (host) | works | 30 | specification (the decoder does not look at the speed) |
| 34 | seven_segment | 7 (+dp) | display driver | works | 40 | specification |
| 35 | tlc5620 | 2 (+load, ldac) | DAC host | works | 45 | within the specified 1 MHz |
| 36 | signature | 4 (data, clk, start, stop) | measuring instrument: one hart outputs the signals and another hart reads the same pins, computes the signature (16 bits) and sends it to the host. Looks whether the signature of the decoder and of the chip are the same (director's proposal) | works | 70 | specification |
| 37 | st7735 | 4 (cs, clk, mosi, dc) | LCD host | works | 60 | slower (SCK below the specified 15 MHz) |
| 38 | em4100 | 1 | RFID tag (Manchester, RF/64) | works | 50 | specification (time counting the 125 kHz carrier) |
| 39 | t55xx | 1 | reader (write command, gap coding) | works | 80 | specification |
| 40 | em4305 | 1 | reader or tag | maybe (the gaps and responses the decoder demands are complex) | 120 | specification |
| 41 | miller | 1 | ISO 14443A reader (modified Miller, 106 kbit/s) | works | 60 | specified 106 kbit/s |
| 42 | dsi | 1 | lighting Digital Serial Interface (Manchester) | works | 50 | specification |
| 43 | am230x | 1 | sensor (AM2302/DHT) device side | works | 70 | specification |
| 44 | sda2506 | 3 | EEPROM device side | works | 120 | specification |
| 45 | avr_pdi | 2 (clk, data) | programmer (host) | works | 90 | slower possible |
| 46 | swim | 1 | STM8 debugger (host), start sequence and bit time | maybe (the time window is narrow) | 150 | specification (SWIM low speed) |
| 47 | dcf77 | 1 | time signal generator (transmission). Reception already exists (hart 0 of firmware/timecode.pe, docs/timecode.md, 3 test_timecode), but the chip does not drive the pin and so it does not come under condition 1, so the transmission is made new | works | 50 | time base shortened (one minute = 60 s makes the simulation long) |
| 48 | tdm_audio | 3 | TDM transmitter | works | 60 | slower possible |
| 49 | aud | 6 | imitation of the Renesas AUD trace output | works | 60 | specification (clock based) |
| 50 | maple_bus | 2 | Dreamcast device or host | maybe (the two wires clock in turn) | 120 | near the specified 2 Mbit/s is hard → slower |
| 51 | flexray | 1 | node transmitter (header CRC, frame CRC) | maybe | 150 | 2.5 Mbit/s (decoder option), not the specified 10 Mbit/s |
| 52 | lpc | 6 (lframe, lclk, lad0~3) | host | works | 100 | slower (LCLK is not 33 MHz) |
| 53 | ac97 | 5 | codec or controller | expected not to work (12.288 MHz bit clock and 256-bit frame, will be tried) | 150 | slower |

## 6. What does not work (reason)

| # | Decoder | Reason |
|---|---|---|
| 54 | gpib | 16 required channels, 8 pins |
| 55 | ieee488 | 8 data + 8 control needed, 8 pins |
| 56 | z80 | a meaningful reading needs 8 data + address + control (24 optional channels), 8 pins |
| 57 | mcs48 | ALE, PSEN + 8 data, 8 pins |
| 58 | counter | not a protocol (edge counting) |
| 59 | jitter | not a protocol (time difference of two signals) |
| 60 | timing | not a protocol (time between edges) |

## 7. Count (prediction)

Works 29 + iec 1 = 30 (exist now; dcf77 reception is not counted here because the chip does not drive it), newly works 16, maybe 4 (em4305, swim, maple_bus, flexray), will not work 1 (ac97), not enough pins 4, tools 5 (counter, jitter, timing, guess_bitrate, parallel).

## 8. How it is done

- **Who wrote it:** the firmware and test of a new row are written by the same session (the subagent in charge of that batch). There is only one outside judge, sigrok. The final judgement is not by the subagent that made the row but by the result of sub3 running all 60 rows at once with one script (`judge_all.py`) in a clean checkout. This fact is also written at the head of the result document.

- Working tree: `07_WT/sigrok_list_sub3_20261226` (branch `heldout/sigrok-list-sub3` from 9af5a333). All new files are put inside `heldout/sigrok_list/` (firmware `fw/`, tests `test/`, raw data `runs/`). `src/`, `test/`, `firmware/` and the `tools/` files that are in the fingerprint are not changed.
- For each row: firmware (.pe) → cocotb test of this folder (expected values, late flag, at least one planted bug) → the VCD is read with the sigrok-cli and decoder of section 2 and compared with the expected values → it is read again with a VCD with one bit flipped to see that it differs.
- Subagents: opus, up to three at the same time, 4~6 rows per batch. All commands with `taskset -c 4,8 nice -n 19`. Batch A: stepper_motor, seven_segment, tlc5620, signature, st7735. Batch B: em4100, t55xx, em4305, miller, dsi. Batch C: am230x, sda2506, avr_pdi, swim, dcf77. Batch D: tdm_audio, aud, maple_bus, flexray, lpc, ac97. Batch E (checking conditions 3·4·5 of the 30 existing rows and judging iec).
- The result table `RESULT_sigrok_list.md` keeps the row order of sections 4~6, with the columns decoder, role of the chip, firmware, words, speed, expected values match, flip control, planted bug, late flag, judgement, first failure and reason.
- New firmware is written after this document is time-stamped. The constants, plan and registration of the outside chip I2C come first.
