# Modbus RTU at low bit rates and with 256-byte frames

| File | Role | Words |
|---|---|---|
| `firmware/modbus256.pe` | RTU slave on hart 0: functions 03, 06 and 16 on 125 holding registers, frames of up to 256 bytes, 19200 bit/s down to 150 bit/s and above 19200 bit/s | 241 of 1024 |
| `firmware/modbus_master256.pe` | RTU master on hart 1: requests and replies of up to 256 bytes, the same bit rates | 186 of 1024 |

`firmware/modbus.pe` ([modbus.md](modbus.md)) and `firmware/modbus_master.pe` ([modbus_master.md](modbus_master.md)) stop at two limits: the silences t1.5 and t3.5 do not fit the 16-bit timer at 40 ns a tick much below 19200 bit/s, and a frame has to fit the frame buffer (slave 128 bytes) or the data memory (master 31 bytes). The two files here use `tpre`, which makes the timer unit 2^n ticks, and `ldx`/`stx`, which reach the 256 bytes of a page of the shared SRAM. The RTL is unchanged, and so are the older files. Checked in simulation only, not on a board. Word counts are from `tools/peasm.py`.

The sources, the pins, the frame rules and the exceptions are those of [modbus.md](modbus.md); the host interface of the master (FIFO, status codes, data memory `0x08` to `0x11`) is that of [modbus_master.md](modbus_master.md), with n from 1 to 254 and replies of up to 254 bytes without the CRC. The master has RTU only; ASCII stays in `modbus_ascii_master.pe`.

## Bit rates

`TPRE` (slave) and `MTPRE` (master) are the n of `tpre`. The defaults are 9600 bit/s: `TPRE` 1. With the same other constants, `TPRE` 0 to 7 is 19200, 9600, 4800, 2400, 1200, 600, 300 and 150 bit/s. For any other rate `constants()` in `test/test_modbus256.py` gives them:

| Constant | Default, in units of 2^n ticks | Meaning |
|---|---|---|
| `BIT`, `HBIT` | 1302, 651 | bit time and half of it (9600.61 bit/s) |
| `T15H`, `T15L` | 22134 | t1.5 + half a bit, from the middle of the last stop bit |
| `TCWH`, `TCWL` | 28644 | t3.5 - t1.5 |
| `T35H`, `T35L` | 50778 | t3.5 + half a bit |
| `TRSH`, `TRSL` | 49476 | slave only: t3.5 - half a bit, the silence after its own response |

t3.5 + half a bit is 39 bits and has to fit 65535 units. At one tick a unit that ends at 14,878 bit/s ([modbus.md](modbus.md) says about 14,700), at 128 ticks a unit at 117 bit/s. **The lowest rate that works is 117 bit/s** (`test_m256_lowest_rate`), the lowest standard rate of the series 150 bit/s.

The master's time-outs stay in units of 100 us at every rate: `mwait` runs with `tpre 0`.

## Sample times

`tpre` changes the unit of every timer of the hart, so also of the bit times. Two things decide where a bit is sampled:

- The start edge. `waitp` looks at the pin in every tick whatever the unit is, and `tset` starts a new unit there, so this part does not get coarser.
- The rounding of the bit time to whole units, which adds up over the 11 bits of a character. Below 14,878 bit/s the unit is at most 0.12 % of a bit, as the smallest n that fits is taken.

Measured on the reference model over the 11 bits of the 11 characters of a frame, with the start edges spread over the tick and the synchronizer's 2 to 3 clocks taken off (`test_m256_sampling`):

| Rate (bit/s) | `TPRE` | One unit, % of a bit | Slave samples, % of a bit from the middle | Master |
|---|---|---|---|---|
| 19200 | 0 | 0.077 | +0.00 to +0.42 | +0.00 to +0.86 |
| 14700 | 1 | 0.118 | -0.19 to +0.30 | -0.15 to +0.65 |
| 14400 | 1 | 0.115 | +0.00 to +0.31 | +0.00 to +0.63 |
| 9600 | 1 | 0.077 | +0.00 to +0.21 | +0.00 to +0.44 |
| 4800 | 2 | 0.077 | +0.00 to +0.10 | +0.00 to +0.21 |
| 2400 | 3 | 0.077 | -0.03 to +0.05 | -0.02 to +0.10 |
| 1200 | 4 | 0.077 | -0.05 to +0.02 | -0.04 to +0.05 |
| 600 | 5 | 0.077 | -0.06 to +0.01 | -0.06 to +0.02 |
| 300 | 6 | 0.077 | -0.06 to +0.00 | -0.06 to +0.01 |
| 150 | 7 | 0.077 | -0.07 to +0.00 | -0.06 to +0.00 |
| 117 | 7 | 0.060 | -0.24 to +0.00 | -0.24 to +0.00 |

The samples may be up to 50 % off before a bit is read wrong; the line itself may be 2 % off in rate, which is 21 % of a bit at the stop bit.

`tools/petime.py` gives PASS for both files at 9600, 115200 and 500,000 bit/s and at `TPRE` 7.

## Silences

The slave measures every silence from the middle of the stop bit of the last character, as `modbus.pe` does. Found by bisection on the reference model with the line at the nominal rate (`test_m256_slave_rates`), in characters of 11 bits:

| Rate (bit/s) | Largest silence inside a frame | Smallest silence between frames | After a broken frame | Before the first frame | After the slave's response |
|---|---|---|---|---|---|
| 19200 | 1.501 | 3.501 | 3.500 | 3.500 | 3.454 |
| 14700 to 150 (nine rates) | 1.500 | 3.500 to 3.501 | 3.499 to 3.500 | 3.499 to 3.500 | 3.454 |

A silence of 1.53 characters inside a frame drops it (`MCHR` counts it), one of 1.47 does not. After its own response the slave is ready half a bit early (3.454 characters), so that a master that waits exactly 3.5 is not missed; `modbus.pe` is ready half a bit late (3.545 characters, measured in `test_m256_old_rates`).

## Slave: data memory and registers

| Address | Use |
|---|---|
| `0x00` to `0x05` | MADDR and the counters MBUS, MCRC, MEXC, MSLV, MCHR, as in `modbus.pe`; MCHR counts frames of more than 256 bytes, too |
| `0xA0` + 2k | register k, 0 to 47, high byte first, as in `modbus.pe` |
| `0x06` + 2(k - 48) | register k, 48 to 124 (`0x06` to `0x9F`) |

125 registers are the most that one function 03 can ask for; the response is 255 bytes. Function 16 writes up to 123 registers (255 bytes). The host reaches registers 0 to 60 with `DATA_W` and `DATA_R` and registers 61 to 124 with `FRAME_W` and `CAP_R`, as they are in the frame buffer. `NREG` 48 gives the register map of `modbus.pe` and leaves `0x06` to `0x9F` free.

The frame is in page 1 of the shared SRAM, which the host cannot read. `modbus.pe` keeps it in the frame buffer, where `CAP_R` shows the last frame; this file does not have that.

## Both on one core

`modbus256.pe` followed by `modbus_master256.pe` with `MTX` 1, `MRX` 0 and `NREG` 48 is 427 words, the master from word 241 (`test_m256_one_core`, `test_m256_rtl_one_core`). `NREG` has to be 48 because the master's settings are at `0x08` to `0x11`. The two files may run at different rates: `tpre` belongs to the hart.

## Tests

`test/test_modbus256.py` (cocotb). The slave's answers (`spec_slave`), the frames, the CRC, the silences and the decoder of the line are written from the two specifications; from this page come only addresses, pins and constants. Run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build NODUMP=1 COCOTB_TEST_MODULES=test_modbus256

A 256-byte frame lasts 293 ms at 9600 bit/s and 24 s at 117 bit/s, far beyond the RTL simulator. The long cases run on the reference model of the core ([iss.md](iss.md)), with the waits skipped (`test/iss_fast.py`). The RTL runs short frames at 9600 and 14,700 bit/s and the longest frames at 500 kbit/s; the slave's edges on TX and DE there are compared with the model's, to two clocks.

| Test | On | What | Result (2026-12-23) |
|---|---|---|---|
| `test_m256_model` | model | the examples of 6.3 and 6.12, the constants in both files are those of 9600 bit/s, 256 characters are counted on a line | PASS |
| `test_m256_iss_equals_steps` | model | edges with and without skipped waits, 9600 and 115200 bit/s | PASS: 50 edges equal each |
| `test_m256_slave_rates` | model | 19200, 14700, 14400, 9600, 4800, 2400, 1200, 600, 300, 150 bit/s: a response of 255 bytes, requests of 255, 256 (taken) and 257 bytes (dropped); silences of 1.47 and 1.53 characters inside a frame, 3.47 and 3.53 between frames, after a broken one and before the first; the limits by bisection | PASS |
| `test_m256_sampling`, `test_m256_old_rates` | model | [Sample times](#sample-times), [Against the older files](#against-the-older-files) | PASS |
| `test_m256_slave_functions` | model | 9600, 1200, 115200 bit/s: 35 requests with functions 03, 06, 16 and every exception, across registers 47/48 and up to 124; bit times off by 2 %; broadcasts; another slave; a wrong CRC, 3 bytes, a parity error | PASS: counters (41, 2, 14, 40, 1) |
| `test_m256_lowest_rate` | model | 117 bit/s, both files | PASS; 116 bit/s has no constants |
| `test_m256_master_rates` | model | the ten rates and 115200 bit/s: a request of 256 bytes, replies of 256 (taken) and 257 (status 3); exception, wrong CRC, parity, silences of 0.98 and 1.02 x t1.5, bit times off by 2 %, another slave's reply first, time-out and turnaround | PASS: 30 ms time-out 30.085 ms, 10 ms turnaround 10.029 ms at every rate where those are set |
| `test_m256_one_core` | model | both files on one core: write 48 registers, read them, exception 02 | PASS |
| `test_m256_rtl_9600_silence_taken` | RTL | 9600 bit/s: a request with a silence of 1.47 characters | PASS: DE and the start bit of the answer 3.593 characters after the request, in the clock the model has them (16.4 ms, 609 s) |
| `test_m256_rtl_9600_silence_breaks` | RTL | 9600 bit/s: a silence of 1.53 characters | PASS: no answer, MCHR 1 (14.2 ms, 331 s) |
| `test_m256_rtl_14700` | RTL | 14,700 bit/s: a request and its response | PASS: 28 edges, each in the model's clock (14.1 ms, 367 s) |
| `test_m256_rtl_read_125` | RTL | 500 kbit/s: a response of 255 bytes | PASS: 1,504 edges, each in the model's clock (11.2 ms, 222 s) |
| `test_m256_rtl_write_123` | RTL | 500 kbit/s: a request of 255 bytes, then the host reads all 125 registers | PASS (11.9 ms, 234 s) |
| `test_m256_rtl_256_bytes`, `test_m256_rtl_257_bytes` | RTL | 500 kbit/s: frames of 256 and 257 bytes | PASS: answered; dropped with MCHR 1 (11.1 ms, 214 s and 203 s) |
| `test_m256_rtl_master_9600` | RTL | 9600 bit/s: a request on the bit grid, no reply | PASS: status 1, 3.025 ms after the request for a time-out of 3.0 ms (9.0 ms, 297 s) |
| `test_m256_rtl_master_14700` | RTL | 14,700 bit/s: request, reply, report | PASS (13.4 ms, 390 s) |
| `test_m256_rtl_master_request_256`, `test_m256_rtl_master_reply_256` | RTL | 500 kbit/s: a request of 256 bytes, a reply of 256 bytes | PASS (8.5 ms, 178 s and 11.3 ms, 226 s) |
| `test_m256_rtl_one_core` | RTL | both files on one core at 500 kbit/s: write two registers, read four | PASS (12.3 ms, 216 s) |

## Against the older files

At the rates the older files hold (115200, 57600, 38400, 19200 and 14,881 bit/s) `TPRE` is 0, one tick a unit. The slave samples at the same times as `modbus.pe` and the master a little earlier than `modbus_master.pe` (`test_m256_sampling`); the silences are the same and the response comes at most 0.5 us later (`test_m256_old_rates`):

| Rate (bit/s) | Slave samples, new and old (% of a bit) | Master samples, new and old | t1.5 limit, new and old (x t1.5) | t3.5 limit (x t3.5) | Response after the request, new and old (us) |
|---|---|---|---|---|---|
| 115200 | +0.00 to +2.28; +0.00 to +2.28 | +0.00 to +4.88; +0.00 to +5.80 | 1.0008; 1.0008 | 1.0005; 1.0005 | 1763.5; 1763.0 |
| 57600 | +0.00 to +1.26; +0.00 to +1.26 | +0.00 to +2.55; +0.00 to +3.02 | 1.0009; 1.0009 | 1.0004; 1.0004 | 1772.2; 1771.7 |
| 38400 | +0.00 to +0.76; +0.00 to +0.76 | +0.00 to +1.62; +0.00 to +1.93 | 1.0009; 1.0009 | 1.0004; 1.0004 | 1780.8; 1780.4 |
| 19200 | +0.00 to +0.42; +0.00 to +0.42 | +0.00 to +0.86; +0.00 to +1.02 | 1.0006; 1.0006 | 1.0003; 1.0003 | 2061.9; 2061.5 |
| 14881 | +0.00 to +0.33; +0.00 to +0.33 | +0.00 to +0.64; +0.00 to +0.76 | 1.0006; 1.0006 | 1.0003; 1.0003 | 2659.2; 2658.8 |

## Controls

`test_m256_controls` runs the same judges on the older files and on copies of the new ones with one error each (reference model). All are caught:

| Version | Caught by |
|---|---|
| `modbus.pe` with 9600 bit/s constants (cut to 16 bits) | takes the end of a frame too early: a silence of 1.6 characters after a broken frame ends it |
| `modbus.pe` with its own constants on a 9600 bit/s line | no answer |
| `modbus.pe`, frames of 129 and 256 bytes | no answer (128 bytes are answered) |
| `modbus256.pe` assembled with `tpre 0` for 9600 bit/s | frame boundary wrong, as `modbus.pe`: t3.5 is 101,556 ticks and is cut to 16 bits |
| slave: t1.5 set to 1.05 characters | a silence of 1.47 characters is refused |
| slave: a character after t1.5 is taken | a silence of 1.53 characters is answered |
| slave: the 257th byte not noticed | a frame of 257 bytes is not counted as dropped |
| slave: registers 48 and up one byte off | the data of a read of 125 registers |
| `modbus_master.pe` with 9600 bit/s constants (cut to 16 bits) | reports a broken reply before it is over |
| `modbus_master.pe` with its own constants on a 9600 bit/s line | its request does not decode |
| `modbus_master.pe`, a reply of 256 bytes | wrong bytes |
| master: t1.5 set to 1.05 characters | a silence of 0.98 x t1.5 gives status 3 |
| master: a character after t1.5 not marked | a silence of 1.02 x t1.5 gives status 2, not 3 |
| master: time-outs in timer units | no report within the time-out |
| `modbus_master256.pe` assembled with `tpre 0` for 9600 bit/s | as `modbus_master.pe` |

## Limits

- 117 bit/s is the lowest rate: `tpre` ends at 2^7 ticks a unit.
- The constants are assembler constants, one set for one rate.
- Registers 61 to 124 are in the frame buffer. On core 0 neither the capture nor the Ethernet frame path may run with more than 61 registers.
- After power-up the slave needs 3.545 characters of silence (39 bits), half a bit more than t3.5, before the first frame.
- Whole frames of 255 to 257 bytes were run on the RTL at 500 kbit/s only; at 9600 bit/s and below they were run on the reference model.
- Even parity only in the slave, and the functions and other limits of [modbus.md](modbus.md#limits); no retries in the master.
- Simulation only: no board, no gate-level run.
