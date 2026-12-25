# Third-party decode with sigrok

The cocotb models (`test/test_*.py`) and the board's ILA decoder (`fpga/board/decode_ila.py`) were written on this project, by the same author as the firmware. A misreading of a bus can therefore be shared by the firmware and the check that passes it. This page hands the same pin waveforms to the protocol decoders of [sigrok](https://sigrok.org) (libsigrokdecode), which nobody on this project wrote, and compares what they decode with what our models judged, byte by byte.

`tools/sigrok_judge.py` does all of it; this page gives the method, the versions and the results.

## Tools

| Package (Ubuntu 22.04 jammy, universe) | Version | SHA-256 of the .deb |
|---|---|---|
| `sigrok-cli` | 0.7.2-1 | `3b5e3e53d9a312626abbcd7ef9a6ef07ca6666dac37b39d02e32a1ea248c3905` |
| `libsigrok4` | 0.5.2-3build1 | `08d245a2520b1cf4cf4daf333551c91bf56af3de8a500ab99a4919f26ed3b518` |
| `libsigrokdecode4` (the decoders) | 0.5.3-2ubuntu1 | `4826051da0dbb5a0e47d3cdf0365326c6d62779aa54a7e24c25c573553f83724` |
| `libzip4`, `libserialport0`, `libhidapi-hidraw0` (not installed on the machine) | 1.7.3-1ubuntu2, 0.1.1-4, 0.11.2-1 | `e129c629...`, `d90a1823...`, `5573b026...` |

The packages come from the Ubuntu archive only and are unpacked without root:

```sh
mkdir deb && cd deb
apt-get download sigrok-cli libsigrok4 libsigrokdecode4 libzip4 libserialport0 libhidapi-hidraw0
for d in *.deb; do dpkg -x "$d" ../sigrok_root; done; cd ..
export LD_LIBRARY_PATH=$PWD/sigrok_root/usr/lib/x86_64-linux-gnu
export SIGROKDECODE_DIR=$PWD/sigrok_root/usr/share/libsigrokdecode/decoders
export SIGROK_CLI=$PWD/sigrok_root/usr/bin/sigrok-cli
$SIGROK_CLI --version     # sigrok-cli 0.7.2, libsigrok 0.5.2, libsigrokdecode 0.5.3 (Python 3.10)
```

The other libraries libsigrok needs (glib, libusb, libftdi, libieee1284, libbluetooth, Python 3.10) were already on the machine.

## Method

**Waveforms from the simulation.** Each case reruns one cocotb test (`make -B EDGE_LOG=<file> FST=-none`). `test/edge_log.v` writes a line at every falling clock edge at which a protocol pin or `uo[2..7]` changed: the chip's `uio_oe` and `uio_out`, and the test's own drive (`ext_oe`, `ext_out`). The tool turns it into the line level the bench itself forms (`test/tb.v`: the chip's level where it drives, the test's where only the test drives, else 1 for the pull-up) and writes one 1-bit VCD wire per pin, `p0` to `p7`, with a 10 ns time unit (sigrok derives a 100 MHz sample rate from it). A change is placed at its clock (20 ns). Segments between soft resets are cut where a test runs several settings in a row (the nine UART formats).

The edge log rounds a line the test changes inside a clock to the clock edge. Only MDIO needs better: its PHY models answer 10 ns after the MDC rise, and on the rounded waveform sigrok reads every read-data bit one MDC period late. That case takes the bench's FST dump instead (`FST=-fst`, read through GTKWave's `fst2vcd`, only `tb.p0` to `tb.p7`, 1 ns steps); the table shows both.

**Waveforms from the boards.** The ILA captures of the self test (`evidence/board_1110e_selftest/ila/` for bit 1110e, and the same three files of the earlier bit of 2026-11-11: `zcu_uart.csv`, `zcu_spi.csv`, `zcu_i2c.csv`; 16,384 samples of `pin_in`, the level the chip sees, at the 50 MHz chip clock) are written to a VCD the same way. They are compared with `fpga/board/decode_ila.py` (same author) and with the frames that `fpga/gen_script.py` defines.

**What is compared.** sigrok's decode, byte by byte (or frame by frame where the decoder gives frames), against what our model judged in the same run: the values the cocotb test printed from its model where it prints them (UART, CAN, PS/2, Modbus, NEC, SWD, W25Q, 1-Wire), otherwise the values the test asserts its model saw, rebuilt from the test module's own constants, seeds and generators (it is imported, not copied). A case passes when the bytes are equal, sigrok reports no error on lines that should be clean, and the cocotb test itself passed in that run.

**Controls.** A decoder that shows nothing wrong on a broken line is no judge. The tool breaks waveforms that decode cleanly (a stop bit held low, one data bit inverted, one USB bit sent as K instead of J) and checks that sigrok reports the error on the broken copy and not on the clean one.

Run everything (about 1 hour of simulation, one test at a time in `test/`):

```sh
python3 tools/sigrok_judge.py all --work /tmp/sigrok_work --rerun \
    --ila evidence/board_1110e_selftest/ila <folder of the 2026-11-11 board capture>
```

`sim <case>` runs single cases, `board <ila dir>` only the board captures, `vcd-edges` and `vcd-ila` only convert. Without `--rerun` a case reuses the edge log already in the work folder.

## Results

Runs of 2026-12-25 on the tree of the submitted design, commit `6974dfd6` (src `8c316b21`, the same src, test and firmware as the final regression's commit `69b0d820`), Icarus Verilog 11.0, cocotb 2.0.1, registered and time-stamped before the first run ([evidence](../evidence/sigrok_v4_8c316b21_20261225)). Every cocotb test below passed in the same run that produced its waveform. "Model" is what the test's own model judged (printed or asserted); "sigrok" is libsigrokdecode's decode of the same pins. The results of 2026-11-11, on commit `f79efff`, are in [revisions.md](revisions.md#sigrok-results-of-2026-11-11).

| Case | cocotb test | sigrok decoder (stack) | What is compared | Agree |
|---|---|---|---|---|
| UART | `test_uart_formats` | `uart` with the format of each segment | 9 formats (8N1 500 k, 8E1, 8O2, 7E1, 7O2, 6N2, 6E1, 5O1, 5N2 83.3 k): 36 bytes the chip sent on P0, 27 bytes the model sent on P1 against the chip's own receive report | 63 of 63 bytes |
| SPI | `test.test_spi_master` | `spi` mode 0 | MOSI from the chip, MISO from the model | 6 of 6 bytes |
| I2C | `test_i2c_master_default_100k` | `i2c` | START, repeated START, STOP, address and data bytes with their ACK/NACK | 20 of 20 tokens |
| CAN | `test_can_tx` | `can`, 125 kbit/s, 75 % | 6 frames: identifier, DLC, data bytes, CRC field, ACK slot (one frame without ACK on purpose) | 6 of 6 frames |
| USB low speed | `test_usb_tx` | `usb_signalling`, `usb_packet` | 5 packets (SETUP, ACK, DATA1, two DATA0) as wire bytes with CRC5/CRC16, no CRC error | 33 of 33 bytes |
| PS/2 | `test_ps2_device_keys` | `ps2` | keyboard to host: BAT, make and break codes | 15 of 15 bytes with one CLK pulse added after each frame (12 of 15 as recorded; see below) |
| Modbus RTU | `test_modbus_19200` | `uart` 8E1, `modbus` | requests from the model (24 bytes) and responses from the chip (17 bytes); one request is dropped by the chip on purpose | 41 of 41 bytes |
| SWD | `test_swd.test_swd_host` | `swd` | line reset, JTAG-to-SWD, line reset, DPIDR read | 6 of 6 items |
| JTAG | `test_jtag_single_tap` | `jtag` | 36 IR and DR scans, every TDI and TDO bit (rebuilt from the test's seed and TAP rules) | 3,242 of 3,242 bits |
| SPI flash (W25Q) | `test_w25q_linux_order` | `spi` per CS# | 7 command frames: command byte and the data bytes read back (ID, 0Bh and 03h reads); the status polls shown | 138 of 138 bytes |
| MDIO | `test_mdio.test_mdio_sta` | `mdio` (FST dump, exact times) | 34 Clause 22 frames: PHY, register, read or write, 16-bit data | 34 of 34 frames |
| DMX512 | `test_dmx_controller_timing` | `dmx512` (break, MAB), `uart` 250 kbit/s 8N2 (slots) | 3 packets of a start code and 8 slots; breaks and marks after break | 3 of 3 packets, 4 of 4 times |
| MIDI | `test_midi_tx` | `uart` 31,250 bit/s, `midi` | 66 bytes with running status, SysEx and real-time bytes inside messages | 66 of 66 bytes; the decoder's messages and real-time bytes agree |
| RC-5 | `test_ir.test_rc5_tx` | `ir_rc5` extended, envelope P1 | 3 frames (toggle, address, command) | 3 of 3 frames, each in its own window (2 of 3 from the whole line; see below) |
| 1-Wire | `test_ow_rom_and_scratchpad` | `onewire_link` | 5 resets with presence, then the bytes after each reset (Read ROM, scratchpad reads and write) | 5 of 5 presence, the bytes after 5 of 5 resets |
| Wiegand | `test_wiegand.test_wiegand_reader_default` | `wiegand` | one 26-bit message (facility 123, card 45678) | 1 of 1 message |
| NEC infrared | `test_ir.test_nec_rx_real` | `ir_nec` | a frame driven by the model, decoded by sigrok and by the chip (its report), and one repeat code | 4 of 4 bytes, the repeat code |
| I2C EEPROM | `test_eeprom_linux_at24` | `i2c` | the Linux at24 sequence against the chip's 24LC02B: the tokens of the acknowledged transfers and the control bytes not acknowledged during write cycles | 68 of 68 tokens; the not-acknowledged polls agree |
| LIN | `test_lin_loopback` | `uart` 19,200 bit/s, `lin` | 8 frames on one wire (sync, PID, data, checksum) | 8 of 8 frames |
| HDMI-CEC | `test_cec.test_cec_realtime` | `cec` | the chip's Give Physical Address (40 83) to the TV model and the TV's polling message (04) to the chip, with EOM and ACK of each block | 3 of 3 blocks (the dump is held idle 5 ms past the end of the test; see below) |
| DALI | `test_dali_realtime` | `dali` | forward frames from the master model and the chip gear's backward frames | 3 of 3 forward, 2 of 2 backward |
| WS2812B | `test_ws2812_frames` | `rgb_led_ws281x` | 3 frames of 4 LEDs | no: 33 of 36 wire bytes, the decoder's 50 % duty rule (see below) |

21 of the 22 protocols agree byte by byte, as registered. Each "Agree" row also requires that sigrok reports no error on the lines of that case (no frame or parity error, no CRC error, no invalid turnaround on a PHY that is present).

### Board captures

`fpga/gen_script.py` sections 2 to 4 on the ZCU104 (UART 500 kbit/s on P0/P1, SPI mode 0 on P2 to P5, I2C about 100 kHz on P6/P7):

| Capture | UART chip / peer | SPI MOSI / MISO | I2C | sigrok = `decode_ila.py` = frame definition |
|---|---|---|---|---|
| bit 1110e (512-word design), `evidence/board_1110e_selftest/ila` | 00 / 01 | 12 FE 70 / A5 ED 01 | S 42W+A 5A+A C3+A P | 5 of 5 |

The capture of the bit of 2026-11-11 is not in the repository and was not decoded again ([revisions.md](revisions.md#sigrok-results-of-2026-11-11)).

### Controls

| Broken waveform | Clean decode | Broken decode |
|---|---|---|
| UART 8N1 (simulation): first stop bit held low | no error | Frame error |
| UART 8N1 (board, bit 1110e): first stop bit held low | no error | Frame error |
| UART 8E1 (simulation): one data bit inverted | no error | Parity error |
| Modbus response: one data bit of the first data byte inverted | no error | `CRC should be 96 232` |
| USB DATA1: one bit sent as K instead of J on both lines | no error | `CRC16 ERROR: 0x1C0E` |
| CAN: one data bit inverted (not a control, see below) | no error | no error |

5 of 5 broken waveforms are flagged, none of the clean ones.

The drawn protocols seatalk1 (`uart`), psx_pad, tm1638 and ds1302 (`spi`) were checked with sigrok in their blind rounds, on the RTL of those rounds ([flexibility.md](flexibility.md)); this tool has no case for them.

## What the decoders could not judge

A third-party decoder has its own reading of the bus, and libsigrokdecode 0.5.3 is not the newest release. Where it disagreed with our model, the cause was traced to its source (`/usr/share/libsigrokdecode/decoders/<name>/pd.py` in the package) before anything else was believed. None of the disagreements below is a fault of the chip; each is listed with what the tool does about it.

| Decoder | What it does | Effect here | What the tool does |
|---|---|---|---|
| `ps2` | Emits a frame only at the twelfth falling CLK edge and drops that edge (`handle_bits`: the frame is decoded after the 12th bit is appended, then the bit list is cleared) | In back-to-back frames it eats the next frame's start bit; from the second key on the bytes are wrong (12 of 15 decoded, 1 right) | Adds one 2 us CLK pulse 10 us after each frame (inside the idle time, DATA high), then all 15 bytes agree. Both decodes are shown |
| `rgb_led_ws281x` | Takes a bit as 1 when its high time is more than half the bit (`duty / period > 0.5`, comment "ideal T0H 33 %, T1H 66 %"); only the last bit of a frame uses a high time of at least 625 ns | `ws2812.pe` sends a 1 as 640 ns high and 640 ns low, exactly 50 %, inside the WS2812B-V5 windows (T1H and T1L 580 ns to 1 us); the decoder reads every 1 but the last bit of a frame as 0 | Shown as information only; no workaround, since the decoder's rule is not the datasheet's |
| `dmx512` | Takes the first run of either level longer than 88 us as the break, looks for a break again only after slot 512, and reads each bit at the end of its 4 us | The line idles high before the first break, the controller sends 8 slots, and the clock-exact edges fall on the decoder's sampling points, so the slot values are wrong | Uses `dmx512` only for the break and the mark after break, each packet in its own window; reads the slots (UART frames, 250 kbit/s, 8N2) with the `uart` decoder |
| `ir_rc5` | Ends a frame at the middle of its 14th bit and takes the next edge of either kind as the start of a new frame | When the last bit is a 1 that edge is the end of the frame's own last burst; `test_rc5_tx` sends its second frame 1 ms after the first (two key presses back to back), and the decoder loses it (2 of 3 frames) | Decodes each frame in its own window, from 0.4 ms before its first edge to 24.3 ms after it; then 3 of 3. Both decodes are shown |
| `can` | `is_valid_crc()` returns `True` ("TODO"); stuffing errors are not reported | A frame with one data bit inverted decodes without an error | Frames are compared field by field (identifier, DLC, data, CRC field, ACK) with the model's decode; the broken-frame row is kept as information |
| `lin` | Stays in its frame state after a header with no response | Decodes the frames up to and including the header-only 0x20, then nothing (the last frame, with its checksum wrong on purpose, is not decoded); flags 0x05, which the test's slave table sends with the classic checksum, as "Checksum invalid" under LIN 2 rules (correct for LIN 2) | Compares the bytes on the wire with the `uart` decoder; the `lin` verdicts are shown as information |
| `modbus` | Separates frames by a gap (28 bit times by default) and has no t1.5 rule | The request with a 1.7-character gap inside it, which the chip correctly drops (MODBUS over Serial Line 2.5.1.1), decodes as a good frame with a correct CRC | Compares the bytes on both lines; the frame verdicts are shown as information |
| `cec` | Emits the ACK of the last block only after more idle time than the test leaves (it ends 0.9 ms after that ACK bit) | Without padding, the TV's polling message decodes without its ACK | Holds the released, idle-high line 5 ms past the end of the simulation |
| `mdio` | Samples MDIO at the MDC rising edge | Correct; but the PHY models change MDIO 10 ns after the edge, which the clock-rounded edge log moves onto the edge, so read data comes out one bit late | Reads the bench's FST dump with exact times for this case |

## What this does not show

- The waveforms are the RTL simulation's and, for UART, SPI and I2C only, the FPGA board's. sigrok reads the same pins a second time; it does not replace a real external device (`docs/verification.md`, section 11).
- Except for MDIO, a line the test drives is placed at the clock edge it changed in; timing finer than 20 ns is not judged here (the cocotb tests judge it).
- HDLC, SENT, DShot, SMBus, the TMP102 register map and the Ethernet frames have no matching decoder in libsigrokdecode 0.5.3 or were not tried.
- The decoder version is the one Ubuntu 22.04 ships (libsigrokdecode 0.5.3). Some of the limits above may be fixed in later releases; no decoder was patched here.
