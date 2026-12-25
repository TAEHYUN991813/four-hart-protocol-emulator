# The chip against every line-level decoder of sigrok

**48 of the 60 sigrok decoders that read wires directly decode the chip's own pins as the protocol.** The list is not ours: it is every decoder of libsigrokdecode4 0.5.3 whose input is `logic` (60 of 111; the other 51 decode the output of another decoder). 21 of the 48 (firmware written for this check, and iec on the repository's cbm_iec firmware) were judged here from a clean copy of the repository (the test passes, sigrok-cli 0.7.2 decodes exactly what the test expected, a record with one bit flipped decodes differently, a planted firmware bug is caught); 27 rest on earlier records (the FPGA replay or `tools/sigrok_judge.py`; only 9 of them also have a flipped-record control and a planted-bug control on record). 4 cannot be done with 8 pins, 5 are measuring tools rather than protocols, and 3 are not counted or failed: `ook`, `pwm`, `lpc`.

The firmware and tests of the new rows were written by the same session (an AI agent); the only outside judge is sigrok. The plan, the list and a prediction for every row were time-stamped before the new firmware was written: [PLAN_sigrok_list.md](PLAN_sigrok_list.md), [SHA256SUMS_plan.txt](SHA256SUMS_plan.txt) with its OpenTimestamps proof.

| # | Decoder | Firmware | Speed | Result | Why not, or what to know |
|---|---|---|---|---|---|
| 1 | `can` | [can.pe](../../firmware/can.pe), [can_gen.pe](../../firmware/can_gen.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | all five conditions on record |
| 2 | `cec` | [cec.pe](../../firmware/cec.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | all five conditions on record |
| 3 | `dali` | [dali_gear.pe](../../firmware/dali_gear.pe), [dali_gear_addr.pe](../../firmware/dali_gear_addr.pe), [dali_gear_scene.pe](../../firmware/dali_gear_scene.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 4 | `dmx512` | [dmx.pe](../../firmware/dmx.pe), [rdm.pe](../../firmware/rdm.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | all five conditions on record |
| 5 | `graycode` | [abz.pe](../../firmware/abz.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 6 | `i2c` | [edid.pe](../../firmware/edid.pe), [eeprom24.pe](../../firmware/eeprom24.pe), [eeprom256.pe](../../firmware/eeprom256.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | all five conditions on record |
| 7 | `i2s` | [i2s.pe](../../firmware/i2s.pe), [i2s_frac.pe](../../firmware/i2s_frac.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 8 | `ir_nec` | [gen/nec_ir.pe](../../firmware/gen/nec_ir.pe), [nec_rx.pe](../../firmware/nec_rx.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 9 | `ir_rc5` | [rc5.pe](../../firmware/rc5.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 10 | `ir_rc6` | [rc6.pe](../../firmware/rc6.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 11 | `jtag` | [jtag.pe](../../firmware/jtag.pe), [jtag_idcode.pe](../../firmware/jtag_idcode.pe), [jtag_tap.pe](../../firmware/jtag_tap.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 12 | `mdio` | [mdio.pe](../../firmware/mdio.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 13 | `microwire` | [eeprom93.pe](../../firmware/eeprom93.pe) | earlier record | read by sigrok (FPGA replay) | all five conditions on record |
| 14 | `morse` | [morse.pe](../../firmware/morse.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 15 | `onewire_link` | [ds18b20.pe](../../firmware/ds18b20.pe), [onewire.pe](../../firmware/onewire.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | all five conditions on record |
| 16 | `ook` | edge_rx.pe | earlier record | **not counted** | the chip only receives in this firmware (condition 1 not met); see EXISTING_rows.md |
| 17 | `ps2` | [ps2_device.pe](../../firmware/ps2_device.pe), [ps2_host.pe](../../firmware/ps2_host.pe), [ps2_loop.pe](../../firmware/ps2_loop.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 18 | `pwm` | servo.pe | earlier record | **not counted** | sigrok decoded nothing from the simulation record (GATE expect 101_servo, empty); see EXISTING_rows.md |
| 19 | `qi` | [qi.pe](../../firmware/qi.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 20 | `rc_encode` | [ook.pe](../../firmware/ook.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 21 | `rgb_led_ws281x` | [gen/ws2812.pe](../../firmware/gen/ws2812.pe), [ws2812.pe](../../firmware/ws2812.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 22 | `sdcard_sd` | [sdnative.pe](../../firmware/sdnative.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 23 | `spdif` | [spdif.pe](../../firmware/spdif.pe), [spdif_frac.pe](../../firmware/spdif_frac.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 24 | `spi` | [apa102.pe](../../firmware/apa102.pe), [avrisp.pe](../../firmware/avrisp.pe), [fram.pe](../../firmware/fram.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | all five conditions on record |
| 25 | `swd` | [swd_host.pe](../../firmware/swd_host.pe), [swd_host_gen.pe](../../firmware/swd_host_gen.pe), [swd_target.pe](../../firmware/swd_target.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | all five conditions on record |
| 26 | `uart` | [autobaud.pe](../../firmware/autobaud.pe), [iolink.pe](../../firmware/iolink.pe), [iso7816.pe](../../firmware/iso7816.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | all five conditions on record |
| 27 | `usb_power_delivery` | [usbpd_sink.pe](../../firmware/usbpd_sink.pe) | earlier record | read by sigrok (FPGA replay) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 28 | `usb_signalling` | see [tools/sigrok_judge.py](../../tools/sigrok_judge.py) | earlier record | read by sigrok (sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 29 | `wiegand` | [wiegand.pe](../../firmware/wiegand.pe) | earlier record | read by sigrok (FPGA replay and sigrok_judge) | a flipped-record control and/or a planted-bug control is not on record; see [EXISTING_rows.md](EXISTING_rows.md) |
| 30 | `guess_bitrate` | edge_learn.pe | - | measuring tool, not a protocol | used as a check in the replay |
| 31 | `parallel` | hd44780.pe | - | measuring tool, not a protocol | used as a check in the replay |
| 32 | `iec` | [fw/iec.pe](fw/iec.pe) | spec | read by sigrok (judged here) | see [notes](notes/iec.md) |
| 33 | `stepper_motor` | [fw/stepper_motor.pe](fw/stepper_motor.pe) | spec | read by sigrok (judged here) | see [notes](notes/stepper_motor.md) |
| 34 | `seven_segment` | [fw/seven_segment.pe](fw/seven_segment.pe) | spec | read by sigrok (judged here) | see [notes](notes/seven_segment.md) |
| 35 | `tlc5620` | [fw/tlc5620.pe](fw/tlc5620.pe) | spec | read by sigrok (judged here) | see [notes](notes/tlc5620.md) |
| 36 | `signature` | [fw/signature.pe](fw/signature.pe) | spec | read by sigrok (judged here) | see [notes](notes/signature.md) |
| 37 | `st7735` | [fw/st7735.pe](fw/st7735.pe) | slower (SCL 6.25 MHz, inside spec timing) | read by sigrok (judged here) | see [notes](notes/st7735.md) |
| 38 | `em4100` | [fw/em4100.pe](fw/em4100.pe) | spec | read by sigrok (judged here) | see [notes](notes/em4100.md) |
| 39 | `t55xx` | [fw/t55xx.pe](fw/t55xx.pe) | spec | read by sigrok (judged here) | see [notes](notes/t55xx.md) |
| 40 | `em4305` | [fw/em4305.pe](fw/em4305.pe) | spec | read by sigrok (judged here) | predicted maybe; works; see [notes](notes/em4305.md) |
| 41 | `miller` | [fw/miller.pe](fw/miller.pe) | spec | read by sigrok (judged here) | see [notes](notes/miller.md) |
| 42 | `dsi` | [fw/dsi.pe](fw/dsi.pe) | the decoder's bit time (1666.7 us) | read by sigrok (judged here) | written from the decoder source; see [notes](notes/dsi.md) |
| 43 | `am230x` | [fw/am230x.pe](fw/am230x.pe) | spec | read by sigrok (judged here) | see [notes](notes/am230x.md) |
| 44 | `sda2506` | [fw/sda2506.pe](fw/sda2506.pe) | slower (CLK 100 kHz) | read by sigrok (judged here) | written from the decoder source (datasheet not reachable); see [notes](notes/sda2506.md) |
| 45 | `avr_pdi` | [fw/avr_pdi.pe](fw/avr_pdi.pe) | spec (PDI_CLK 1.04 MHz) | read by sigrok (judged here) | see [notes](notes/avr_pdi.md) |
| 46 | `swim` | [fw/swim.pe](fw/swim.pe) | spec (low-speed bit 2.76 us) | read by sigrok (judged here) | decoded through srzip: sigrok-cli 0.7.2 gives a VCD's samplerate too late for this decoder; see [notes](notes/swim.md) |
| 47 | `dcf77` | [fw/dcf77.pe](fw/dcf77.pe) | time base shortened x25000 (1 s = 40 us) | read by sigrok (judged here) | the decoder is given the shortened time base as its samplerate; see [notes](notes/dcf77.md) |
| 48 | `tdm_audio` | [fw/tdm_audio.pe](fw/tdm_audio.pe) | slower (BCK 1.5625 MHz; spec 12.288) | read by sigrok (judged here) | see [notes](notes/tdm_audio.md) |
| 49 | `aud` | [fw/aud.pe](fw/aud.pe) | slower (AUDCK 893 kHz) | read by sigrok (judged here) | see [notes](notes/aud.md) |
| 50 | `maple_bus` | [fw/maple_bus.pe](fw/maple_bus.pe) | slower (1.19 Mbit/s; spec 2) | read by sigrok (judged here) | see [notes](notes/maple_bus.md) |
| 51 | `flexray` | [fw/flexray.pe](fw/flexray.pe) | slower (2.5 Mbit/s; spec 10) | read by sigrok (judged here) | see [notes](notes/flexray.md) |
| 52 | `lpc` | [fw/lpc.pe](fw/lpc.pe) | slower (LCLK 781 kHz; spec 33 MHz) | **failed**: DIFFERS | sigrok's lpc decoder (0.5.3) takes the clock after LFRAME# rises as START; LPC 1.1 says START is the last clock with LFRAME# low. A hand-made spec waveform fails the same way. Not changed to suit the decoder.; see [notes](notes/lpc.md) |
| 53 | `ac97` | [fw/ac97.pe](fw/ac97.pe) | slower (BIT_CLK 1 MHz; spec 12.288 MHz) | read by sigrok (judged here) | predicted not possible; works when slower, not at 12.288 MHz; see [notes](notes/ac97.md) |
| 54 | `gpib` | - | - | cannot be done | needs more than 8 pins |
| 55 | `ieee488` | - | - | cannot be done | needs more than 8 pins |
| 56 | `z80` | - | - | cannot be done | needs more than 8 pins |
| 57 | `mcs48` | - | - | cannot be done | needs more than 8 pins |
| 58 | `counter` | - | - | measuring tool, not a protocol |  |
| 59 | `jitter` | - | - | measuring tool, not a protocol |  |
| 60 | `timing` | - | - | measuring tool, not a protocol |  |

Predictions that came out differently are listed in [RESULT_sigrok_list.md](RESULT_sigrok_list.md); every row keeps its first failures in its notes.
