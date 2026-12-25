# Time code decoders: DCF77 and IRIG-B

| File | Role | Words |
|---|---|---|
| `firmware/timecode.pe` | Hart 0 decodes DCF77 from a receiver module's pulse output: second marks of 0.1 s (0) and 0.2 s (1), the missing 59th mark as the minute boundary, 59 bits checked (bit 0 = 0, bit 20 = 1, parities P1, P2, P3, BCD digits) and stored as minute, hour, day, weekday, month, year and the announcement / time zone bits. Hart 1 decodes IRIG-B 000 (DC level shift): 2, 5 and 8 ms pulses at 100 pps, frame start on two identifiers in a row (P0, Pr), identifiers checked at every tenth bit, BCD seconds, minutes, hours, day of year, year and the straight binary seconds of day stored. Each runs alone or both at once. | 388 of 512 (hart 1 from word 161) |

No RTL change: each hart samples its input on a `twait` grid (1 ms and 0.1 ms by default) and counts; a shared routine (`fld`) takes a bit field out of the stored bit array, the CRC unit of hart 0 serves as the parity generator. Checked in simulation only, not on a board.

## Sources

| Source | Used for |
|---|---|
| PTB (Physikalisch-Technische Bundesanstalt), web page "DCF77 time code" | second marks at the start of each second, 0.1 s = binary 0, 0.2 s = binary 1; bit 0 always 0; call bit 15; A1 16 (time zone change announced), Z1/Z2 17/18 (CEST: Z1 = 1, Z2 = 0; CET the other way), A2 19 (leap second); BCD minutes, hours and date with the weekday (1 = Monday) and a two-digit year; test bits P1, P2, P3 make each field's count of ones even |
| Wikipedia, "DCF77", time code table (secondary; the bit positions are not on the PTB page) | bit 20 always 1; minutes 21-27 (1, 2, 4, 8, 10, 20, 40), P1 28; hours 29-34, P2 35; day 36-41, weekday 42-44, month 45-49, year 50-57 (1 to 80), P3 58 over 36-57; no reduction in second 59 |
| IRIG Standard 200-04, IRIG Serial Time Code Formats (Range Commanders Council, September 2004) | 3.2: on-time point is the leading edge of a bit; a frame starts with P0 followed by the reference bit Pr (both 0.8 of the index interval), identifiers every tenth bit; binary 1 0.5, binary 0 and index bits 0.2 of the interval; 6.3: format B at 100 pps, 2, 5 and 8 ms; Table 6-5 and Figure 6-2: seconds 1-4 and 6-8, minutes 10-13 and 15-17, hours 20-23 and 25-26, days 30-33, 35-38 and 40-41, year 50-53 and 55-58, straight binary seconds 80-88 and 90-97, LSB first |

## Pins

| Constant | Default | Use |
|---|---|---|
| `DIN` | P0 | DCF77 input: high while the carrier is reduced |
| `IIN` | P1 | IRIG-B input: high during each pulse (DC level shift code, after a line receiver) |

## Decoding

DCF77 (hart 0), unit `DUH:DUL` ticks (25,000: 1 ms):

| Pulse width | Meaning |
|---|---|
| 40 to 139 units | 0 |
| 140 to 250 units | 1 |
| below 40 or above 250 | the minute is spoiled |
| 1,500 units without a new pulse start | the missing 59th mark: the minute ends |

A minute of exactly 59 bits is checked: bit 0 = 0, bit 20 = 1, P1 (bits 21-28), P2 (29-35) and P3 (36-58) even, every BCD units digit 0 to 9. The parity is the CRC unit of hart 0 with the polynomial 0x8000 (a 1-bit CRC); it is cleared once before P1, so each later check also covers the fields before it, which are already known to be even. Only then are the fields copied to the results and `DOK` counted; otherwise `DERR` counts and the results stay. The first minute boundary after start only synchronizes.

IRIG-B (hart 1), unit `IUNIT` ticks (2,500: 0.1 ms):

| Pulse width | Meaning |
|---|---|
| 10 to 34 units | 0 or index bit (2 ms) |
| 35 to 64 units | 1 (5 ms) |
| 65 to 95 units | position identifier (8 ms) |
| other | error: hunt again |

While hunting, two identifiers in a row are P0 and Pr; Pr is bit 0. An identifier must come at bits 9, 19, ..., 99 and nowhere else, and Pr must follow P0. After P0 the frame is decoded: BCD units digits 0 to 9, then the fields are copied and `IOK` counted. A misplaced or missing identifier counts `IERR` and starts the hunt again.

| Data memory | DCF77 | Data memory | IRIG-B |
|---|---|---|---|
| `0x00` | minute (BCD) | `0x10` | seconds (BCD) |
| `0x01` | hour | `0x11` | minutes |
| `0x02` | day of month | `0x12` | hours |
| `0x03` | weekday, 1 = Monday | `0x13` | day of year, tens and units |
| `0x04` | month | `0x14` | day of year, hundreds |
| `0x05` | year | `0x15` | year (BCD) |
| `0x06` | bits 15-19 in bits 0-4: call bit, A1, Z1, Z2, A2 | `0x16`-`0x18` | straight binary seconds: bits 0-7, bit 8, bits 9-16 |
| `0x07` | minutes decoded | `0x19` | frames decoded |
| `0x08` | minutes dropped | `0x1A` | errors |
| `0x09` | width of the last pulse, units | `0x1B` | width of the last pulse, units |
| `0xA0`-`0xA7` | bits 0-58 | `0xB0`-`0xBC` | bits 0-99 |
| `0xC0`-`0xC6` | results before the checks pass | `0xD0`-`0xD8` | same |

## Tests

`test/test_timecode.py`, run from a private directory:

    T=<repo>/test; R=$T/sim_build/<name>; mkdir -p $R; cd $R
    PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_timecode

The transmitter models are written from the sources above, not from the firmware: the 59 DCF77 bits of a date and time with the parities, sent as pulses at the start of each second with no pulse in second 59; the 100 IRIG-B symbols of a time with identifiers and the straight binary seconds, sent as 2, 5 and 8 ms pulses every 10 ms. A minute of DCF77 is 60 s and an IRIG-B frame 1 s, which an RTL simulation at about 6 s of wall time per simulated ms cannot run in real time many times; so the decoding is checked with the time units scaled (DCF77 1/500, IRIG-B 1/20, both decoders at once), and the default units in real time on single pulses.

Results (Icarus Verilog 11, cocotb 2.0.1, RTL of `d4ef761`, two simulations sharing a machine at load 23 of 32):

| Test | Checks | Result | Measured | Wall |
|---|---|---|---|---|
| `test_tc_model` | the models alone: DCF77 parities even, bit 0 = 0, bit 20 = 1, Z1/Z2 for CET, minutes field 0x37; IRIG-B identifiers at 0, 9, ..., 99 and the straight binary seconds of 23:59:59 | PASS | | 0 s |
| `test_tc_scaled` | both harts at once. DCF77 at 1/500 (unit 2 us, 50 ticks): two seconds and a minute mark, minute A 2026-11-11 (Wed) 21:37 CET with random weather bits, minute B with P1 wrong, minute C 1999-12-31 (Sun) 23:59 CEST with A1 and every pulse at 60 or 130 ms (zeros) or 160 or 240 ms (ones), minute D with 12 in the hour units and right parities, then 5 seconds and a minute mark. IRIG-B at 1/20 (unit 5 us, 125 ticks): P0, frames of day 100 10:15:30 and :31 of 2026, a frame with P5 missing, the next frame, a frame with 12 in the units of days | PASS | DCF77: minute A decoded (minute 37, hour 21, day 11, weekday 3, month 11, year 26, flags 01000); minute B dropped (DERR 1) with the results kept; minute C decoded (59, 23, 31, 7, 12, 99, flags 00110); minute D dropped and counted once (DERR 2); the 5-bit minute dropped (DERR 3). IRIG-B: both frames decoded, straight binary seconds 36930 and 36931; the frame without P5 dropped (IERR 1) and the next one (:33) found again from P0 and Pr and decoded; the BCD 12 frame dropped (IERR 2) with the results kept. 388 words; late flags 0 | 1,943 s |
| `test_tc_realtime` (run on the firmware before the one-line change after a dropped minute, `ldi r2, 0x06` in `d_new`, which this test does not reach) | both harts at the default units (DCF77 1 ms = 25,000 ticks, IRIG-B 0.1 ms = 2,500 ticks): DCF77 pulses of 100 and 200 ms; IRIG-B P0, Pr and bits 1 to 12 (2, 5 and 8 ms pulses every 10 ms) | PASS | DCF77 widths 99 and 200 units (a pulse is counted in whole units from its first sampled unit; thresholds 40/140/250); IRIG-B every 0 at 20 units, every 1 at 50, every identifier at 80; no errors; late flags 0 | 2,077 s |

## Controls

Each control is a copy of `timecode.pe` with one planted bug, run with `TC_FW=<path>`.

| Planted bug | Test | First failure |
|---|---|---|
| IRIG-B: a data bit in an identifier slot not checked (the `r3 = 9` test in `i_chk` left out) | `test_tc_scaled` | the frame without P5 is decoded (IOK 3, IERR 0) where the model wants it dropped |
| DCF77: minute field taken from bit 22 instead of 21 | `test_tc_scaled` | minute A is dropped (DOK 0, DERR 1) where the model wants 21:37 |
| DCF77: the P1 check left out | `test_tc_scaled` | no failure: minute B (P1 wrong) is still dropped. The parity register is not cleared between P1 and P2, so a wrong P1 also makes the P2 check fail; this change does not alter what the decoder accepts for a single parity error, so it is an equivalent change rather than a gap in the test (a minute with both P1 and P2 wrong would need the P1 check) |

Two of the three fail at the check they aim at; the third is equivalent, as explained.

## Limits

- DCF77: amplitude modulation only (no phase-modulated pseudo-random code), no leap second (a minute of 60 bits is dropped), no check of the date's range beyond the BCD digits, the weather bits 1-14 are not kept.
- IRIG-B: format B with a DC level shift input (no 1 kHz carrier demodulation), the control functions 60-78 are not kept; no check of the index bits.
- Results go to the data memory only (the host polls the counters); there is no 1 PPS output.
- The real-time runs check the time units on a few pulses, not a whole minute or frame.
- Simulation only: no board, no gate-level run.
