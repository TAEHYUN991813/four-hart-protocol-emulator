# Timing tables: one table, three judges

A protocol rule such as "tLOW is at least 4.7 us" was written down several times in this repository, by the same author, in different forms: in the on-chip witness (`firmware/witness_i2c.pe`, its defaults in ticks) and in the cocotb models (the bus monitor and `SPEC` of `test/test_i2c.py`, the reference checker of `test/test_witness.py`). A wrong number or a misread clause could hide in any of them, and a check written twice by one person tends to agree with itself.

This page describes the other way round: the rules of one protocol at one speed are written once, in a table that cites the clause and table of the source for each rule, and three judges are generated from it:

| Judge | Generated file | Runs on | Reads |
|---|---|---|---|
| (a) witness | `firmware/gen/witness_<table>.pe` | the chip, hart 1, while it runs | the protocol pins: I2C and SPI every 4 ticks (160 ns), UART at its sample points, 1-Wire at every edge (`waitp.frz`) |
| (b) cocotb judge | `test/judges/<table>.py` | the cocotb test | the recorded pin changes, exact times |
| (c) sigrok judge | `tools/judges/sigrok_<table>.py` | the host, after the run | a VCD of the pins and the output of sigrok's protocol decoder |

The three are then given the same waveforms, hundreds of them, normal and broken, and must agree violation by violation. Where they did not, the waveform was examined and the judge that was wrong was fixed; that record is in [Disagreements found and fixed](#disagreements-found-and-fixed).

Related work, for the idea and not for code: the Corelis CAS-1000 compares measured times with "maximum and minimum values loaded from a specification file"; MBAC (Boulé and Zilic) generates hardware assertion checkers from PSL/SVA; R2U2 runs temporal-logic monitors on an FPGA. Here the checker is generated as firmware for a CPU whose instructions are pin operations, so no RTL change was needed. The results on this page ran on the 512-word RTL (the `src/` of commit `88be6aa`, the same as that of `7c40aac`); on this tree, with the `src/` of `422ec10`, `test_spec` passes 3 of 3 ([verification.md section 1](verification.md#1-rtl-simulation-cocotb)). The 1-Wire table was added later and ran on the RTL of the tree it was added to (`src/*.v` of `8c98be2`), where all four tests of `test_spec` passed, one at a time ([1-Wire](#1-wire)). [`tools/pegen.py`](pegen.md) is the opposite direction: a table of line levels that generates a transmitter.

## Table format

`spec/*.json`, one file per protocol and speed (JSON, as the `pegen` tables). Top level: `table`, `protocol` (`i2c`, `uart`, `spi`, `onewire`), `title`, `source` (the documents), `source_note` (the parts of the source that hold for every rule, and what the table chose itself), `pins` or `frame` (pins and format), `rules`.

Every rule has `id`, `code` (the witness's report code), `kind`, `src` (clause, table or figure of the source) and `text`. The kinds:

| Kind | Fields | Meaning |
|---|---|---|
| `min`, `max` | `ns`, `from`, `to`, `when`, `after`, `unless` | the interval from the latest `from` event before a `to` event to that event is at least (at most) `ns`; `when` a state that must hold at the `to` event; the `from` event must be later than the latest of each `after` event; an `unless` event between the two voids the interval |
| `order` | `events`, `forbid` | an event of `events` while the state `forbid` holds |
| `count` | `event`, `max`, `reset` | more than `max` `event`s since the latest `reset` event |
| `framing`, `stop`, `start_glitch`, `noise`, `parity` | `bits` (stop) | UART frame checks at the sample points of the frame model in the table's `source_note` |

Events and states of each protocol:

| Protocol | Events | States |
|---|---|---|
| I2C | `SCL_RISE`, `SCL_FALL`, `SDA_LOW` (SDA changes while SCL is low), `SDA_HIGH` (while SCL is high), `START`, `SR`, `STOP` | `busy` (between START and STOP), `in_byte` (1 to 8 clock pulses of the current byte done) |
| SPI | `CS_FALL`, `CS_RISE`, `SCK_EDGE`, `LATCH`, `SHIFT`, `DATA` (MOSI or MISO changes while SS is low) | `frame`, `latch_phase` (the last SCK edge latched), `sck_active` (SCK not at its CPOL level), `partial` (SCK edges of the transfer not a multiple of 16) |
| 1-Wire | `FALL`, `RISE` (every edge of DQ), `PD_FALL`, `PD_RISE` (the presence pulse: the first low that starts less than `presence_window_ns` after a reset pulse's rise), `SLOT_FALL` (every other fall: the master starts a time slot or a reset pulse), `RST_RISE` (the rise of a master low longer than `slot_low_max_ns`: a reset pulse), `SLOT_RISE` (the rise of any other master low) | none |

Changes in the same instant are ordered: an SDA change with an SCL rise is in the LOW before it (setup 0), with an SCL fall in the LOW after it; a SS fall comes first and a SS rise last; a data change comes before a latching edge and after a shifting edge; `LATCH` or `SHIFT` comes before the `SCK_EDGE` of the same edge; a 1-Wire `FALL` or `RISE` comes before its kind, so that `after: RST_RISE` leaves out the rise of a reset pulse itself.

Example (`spec/i2c_sm.json`):

```json
{"id": "tHIGH", "code": 2, "kind": "min", "ns": 4000, "from": "SCL_RISE", "to": "SCL_FALL",
 "when": "busy", "unless": ["START", "SR"], "src": "Table 11, tHIGH",
 "text": "HIGH period of the SCL clock; the HIGH in which a START or repeated START is made is tHD;STA instead"}
```

## The tables

| Table | Rules | Source |
|---|---:|---|
| `i2c_sm`, `i2c_fm`, `i2c_fmp` | 11 each | NXP UM10204 Rev. 7.0: Table 11 (Sm, Fm, Fm+ columns: tLOW, tHIGH, tSU;DAT, tHD;STA, tSU;STA, tSU;STO, tBUF, tVD;DAT maximum, fSCL), 3.1.3, 3.1.4, 3.1.5 (a STOP or repeated START inside a byte; a second SDA change in one SCL HIGH). Rev. 6.0 numbered the same table Table 10, which is the number `docs/witness.md` cites |
| `uart_8n1_115200`, `uart_8e1_230400`, `uart_8o2_460800` | 4, 5, 5 | TI TL16C550C (SLLS177I) 7.7.7, 7.7.8, Tables 7-6 and 7-7; NXP S12SCIV5 (MC9S12XDP512 chapter 11) 11.4.3, 11.4.6.3, 11.4.6.4: framing error, short stop bit, false start, noise between sample points, parity |
| `spi_mode0` to `spi_mode3` | 8 each | NXP S12SPIV4 (MC9S12XDP512 chapter 12) 12.4.3.1 to 12.4.3.3, Figures 12-11 and 12-12: tL, tT and tI of at least 1/2 SCK, the SCK half period, data setup, data changes after a latching edge, SCK not idle at a SS change, a transfer not a multiple of 16 edges |
| `onewire_std` | 9 | Maxim DS18B20 data sheet, AC Electrical Characteristics and 1-Wire signaling (Initialization Procedure: Reset and Presence Pulses; Read/Write Time Slots), with Maxim AN126 for the master's standard-speed timing (editions not recorded, as in [onewire.md](onewire.md#sources)): tRSTL at least 480 us, tPDHIGH 15 to 60 us, tPDLOW 60 to 240 us (two rules each), tRSTH at least 480 us (a slot started before the reset and presence sequence has ended), tSLOT at least 60 us, tLOW1/tLOWR at least 1 us, tREC at least 1 us |

Values the source does not give are marked in the table as the table's own choice: the quarter-bit stop allowance of the UART tables (as in `docs/witness.md`), and for SPI, which has no standards-body specification (`docs/spi.md`), the SCK limit of 100 kHz and a setup of 1/4 SCK period. 100 kHz is the speed at which the generated SPI witness can judge every rule (see the witness section).

1-Wire has one open-drain line, and the line does not show who pulls it low. `onewire_std` therefore reads the roles from the order and the length of the lows, with two values in its `frame`, both the table's own choice and written in its `source_note`: the first low that starts less than 480 us (`presence_window_ns`, the master's receive time tRSTH) after the rise of a reset pulse is the presence pulse, and a master low longer than 120 us (`slot_low_max_ns`, the longest low of a time slot: tLOW0 and tSLOT at most 120 us) is a reset pulse, so a low of 120 to 480 us is a reset pulse that is too short. A time slot is measured from its fall to the master's next fall, the only marks on the line; that is also the table's choice. Left out because the line alone cannot show them: tLOW0 at least 60 us and tLOW1 at most 15 us (a write slot looks like a read slot in which a device holds the line low for a 0), tSLOT at most 120 us (the bus may idle between slots) and the master's sample point (tRDV).

`test/test_i2c.py` now reads its `SPEC` dictionary (Table 11 minimums and tVD;DAT, used by its bus monitor and by `test_tmp102`, `test_i2c_sniff`) from the three I2C tables instead of writing the numbers out; the values are the same.

## The generator

`tools/specgen.py` (CLI, table loader, the two Python backends) and `tools/specgen_fw.py` (the witness backend):

```sh
python3 tools/specgen.py info spec/i2c_sm.json     # rules, what the witness checks, handling ticks
python3 tools/specgen.py all                       # every table -> firmware/gen, test/judges, tools/judges
python3 tools/specgen.py check                     # the committed files equal a fresh generation
```

The three backends share only the table:

- **cocotb judge.** Turns the recorded changes into one ordered event stream (the extractor of the protocol) and emits one block of code per rule, with the number, the clause and the condition written out (`if d < 4700: ...`). UART: the frame model of the table, sampled in the middle of each bit from the start edge.
- **sigrok judge.** A script that runs `sigrok-cli` with the protocol's decoder (`i2c`, `uart`, `spi`, `onewire_link` of libsigrokdecode 0.5.3, `docs/sigrok.md` says how to unpack it) on the VCD and takes the structure from it where the decoder has it: the START and STOP conditions, the UART frames and sample points, parity and framing errors, the SPI sampling edges and the decoded words, the 1-Wire reset and presence pulses. The rest (SCL falls, SDA changes in a LOW, edges between sample points, SS edges, the 1-Wire pulses that the decoder's own fixed windows leave out, counted as added) comes from the VCD. In the 1-Wire run below the decoder gave 72 of the 78 reset pulses and 59 of the 71 presence pulses. The rules are checked rule by rule with bisection over sorted event keys, not in a stream.
- **Witness.** One template per protocol, written from the hand-written witnesses (same poll loop, same 24-tick tSU;DAT window, same log, counters and FIFO reports, same data memory layout, so `test/test_witness.py` runs on a generated file). A rule is recognised by its shape (kind, events, states), not by its name, and a rule of an unknown shape is refused rather than approximated. Thresholds come from the table in ticks of 40 ns (a minimum rounded up, a maximum down) and are written into the program; the first three I2C thresholds stay host-settable at `0x18` to `0x1A` as in the hand-written witness. The 1-Wire template has no hand-written model: it catches every edge of DQ with `waitp.frz`, which stops the 16-bit timer in the tick the edge is seen, reads it whole, and then times the next interval in a short window (`waitp.to.frz`, 33 ticks for `onewire_std`: the 1 us thresholds of tLOW1 and tREC plus 8); when the window ends it restarts the timer for the long phase, loaded with 65,535 less the ticks since the edge, and handles the edge while the interval runs. A reading is therefore the whole interval to about a tick, and sums over several intervals (tSLOT, tRSTH) lose nothing. Thresholds are 16-bit immediates; a logged value is shifted down to fit a byte (units of 1 to 64 ticks, from the threshold, in the generated file's header and `units` of its `.json`).

**Handling time.** A polling witness measures an interval to its sampling only if the next change comes after it has finished with the last one. `specgen_fw.handling()` assembles the generated program and walks every path from each event handler back to the poll loop (one tick per instruction, a `waitp.to` its window, a report call the longest path of the report routine), with 0, 1 or 2 reports on the way. From that, the generator leaves out a rule whose violations it could not measure at the table's speed (the threshold less 6 ticks is shorter than the handling of the rule's `from` event), and the waveform generator spaces the edges of the waveforms meant for the witness. `specgen.py info`:

| Table | Words | Rules the witness checks | Left out | Ticks after an edge, with no report / one report |
|---|---:|---|---|---|
| `i2c_sm` | 298 | all 11 | none | SCL fall 39 / 69, SCL rise 55 / 88 (in the tSU;DAT window 54 / 89), SDA change while SCL high 52 / 83, SDA change while SCL low 91 / 126 (the window included) |
| `i2c_fm`, `i2c_fmp` | 164 | tSU;DAT, byte_break, sda_twice | the 8 other timing rules: thresholds of 7 to 63 ticks, below the 39 to 94 ticks the witness needs after the event that opens them | SCL fall 35 / 35, SCL rise 39 / 66, SDA high 36 / 64, SDA low 72 / 99 |
| `uart_8n1_115200`, `uart_8e1_230400`, `uart_8o2_460800` | 130, 142, 146 | all 4, 5, 5 | none | the UART witness waits on the line with timers, not by polling; it needs bit times of at least 50 ticks (the three tables: 217, 109, 54) |
| `spi_mode0` to `spi_mode3` | 236 each | all 8 | none | SS change 48 / 76, data change 36 / 65, latching edge 66 / 94, shifting edge 53 / 81 |
| `onewire_std` | 332 | all 9 | none | an interval of 6 to 33 ticks after an edge is timed in the short window at once; a longer one from fall 106 / 148, rise 93 / 135 (the window, then the handling); after a short interval, 120 / 162 from the edge that ended it (both edges handled) |

For 1-Wire the shortest thresholds are tLOW1 and tREC, 1 us = 25 ticks: their violations, less the 6-tick guard, all fall in the short window (from 6 ticks); the next shortest, tPDHIGH at least 15 us = 375 ticks from the reset pulse's rise, is four times the 93 ticks the witness needs after a rise (135 when the rise itself reports a short reset pulse), so the witness checks all nine rules at the table's speed. What it cannot time is two short intervals in a row (the second edge is handled with the first) and an interval between the end of the window and the handling time (it is read late, and the next one short): legal traffic has neither at AN126's values (lows of 6 us, recoveries of 10 us and more).

So the witness judges all of Standard-mode, but for Fast-mode and Fast-mode Plus only the rules whose violations it can still see: Fm and Fm+ traffic at the table's own speed is judged by the cocotb and the sigrok judges, and the witness is tried on Fm and Fm+ waveforms slowed to its handling times. This is the limit expected before the work for the short Fm+ rules at a 40 ns tick, now counted from the program instead of estimated.

## Waveforms

`tools/specwave.py` builds seeded random waveforms from a table: I2C transfers (one or two, with repeated STARTs), UART frames (2 to 5, with ±2 % baud error on half of them), SPI transfers (1 to 3, 8 or 16 bits). One in four is built clean; the others have one or two rules of the table placed on purpose (planted). Every interval is drawn on one side of its table value, never closer to it than a guard: 30 ns for the exact judges, and for waveforms meant for the witness more than its reading error (I2C 8 ticks, 10 for tLOW, tSU;STA and tSU;STO and 12 for fSCL, which add up two or more timer segments; SPI 10 ticks; UART 12 ticks from every sample point and from the end of the stop window; see the witness errors in Results). After a UART noise event the line stays still for 36 ticks in waveforms meant for the witness (F8). Waveforms meant for the witness also keep each edge at least the witness's handling time after the one before (with the reports that edge makes), except an SDA change followed by the SCL rise inside the 24-tick window. The seed is recorded with every waveform (`SPEC_SEED`, default `20261112`).

1-Wire waveforms (`onewire_std`): a reset pulse and its presence pulse (none in about one reset of seven), then 3 to 8 time slots (10 for the exact judges) of four kinds, write 0 (low 60 to 120 us), write 1 and read 1 (a low of 1 to 15 us), read 0 (a device holds the line low 15 to 45 us), and in three waveforms of ten a second reset with 1 to 3 more slots; the line is driven open drain. The guards are 30 ns for the exact judges and, for the witness, 8 ticks, 10 for tRSTH and tSLOT (sums of intervals) and around the two boundaries of the frame (120 us, 480 us). With the witness, every interval is either a planted short one (tLOW1 or tREC, 7 to 17 ticks, inside the short window, never two in a row) or at least the handling time of the edge before it (`gaps`, or `gaps_short` after a short interval, with the reports of those edges, from the generated program); `onewire_wave` refuses anything else and draws the waveform again. A waveform plants at most one of the minimum and the maximum of one time.

## Cross-check

`test/test_spec.py` (cocotb, RTL) generates the witness and the cocotb judge from each table at run time, loads the witness on hart 1, and drives the waveforms onto the protocol pins from outside, as another device would (I2C open drain). It records every pin change and judges the record with the cocotb judge. For the waveforms meant for the witness the witness is restarted before each one; afterwards its counters must equal the cocotb judge's count per code, and its log (the last 8 reports) the judge's last violations, moment by moment (reports of one moment in any order), values within 6 ticks, or for tSU;DAT the witness's "too fast to time" reading of 11 or "same sample" reading of 0 against an exact setup of at most (reading + 4) ticks. The test fails on any difference. Every record is written to `spec_<table>.jsonl`.

`tools/speccheck.py records <run dirs>` writes each record as a VCD, runs the sigrok judge on it and compares: the cocotb and the sigrok judge must give the same violations in the same order, the same code and rule, times and values within 10 ns (UART 20 ns: the cocotb judge places a sample point at a fraction of a bit, sigrok's decoder at a whole sample).

1-Wire: the witness logs a time shifted down to a unit of 1 to 64 ticks (`units` of the generated `.json`, written into each record as `wunits`), so its log value is compared with the judge's value within 6 ticks plus one unit. `speccheck.py records` also prints, for 1-Wire, how many reset and presence pulses the sigrok judge took from the decoder and how many it added from the VCD (`decoder_resets`, `added_resets`, `decoder_presence`, `added_presence`, `decoder_only`), so that whoever runs it sees how much of the structure the third-party decoder gave.

```sh
cd test; T=$PWD; R=$T/sim_build/spec_i2c; mkdir -p $R; cd $R
PYTHONPATH=$T make -B -f $T/Makefile PWD=$T SIM_BUILD=$R/build COCOTB_TEST_MODULES=test_spec COCOTB_TEST_FILTER=test_spec_i2c
SIGROK_ROOT=<unpacked packages> python3 ../../../tools/speccheck.py records .   # docs/sigrok.md
python3 tools/speccheck.py offline i2c_sm --n 20     # cocotb against sigrok without a simulation
```

For 1-Wire the same with `COCOTB_TEST_FILTER=test_spec_onewire` (run folder `spec_onewire`), then `speccheck.py records` on that folder and `speccheck.py offline onewire_std`.

## Results

Final runs of 2026-11-12 on the 512-word RTL of commit `88be6aa` (its `src/` is that of `7c40aac`), Icarus Verilog 11.0, cocotb 2.0.1, sigrok-cli 0.7.2 with libsigrokdecode 0.5.3, seed `20261112`. The I2C run used commit `ac170ab`, the SPI run `455fa54`, the UART run `17b1456`; no later commit changes the generator, template or waveforms of that protocol. Each run is one cocotb test of `test_spec` (`test_spec_i2c`, `_uart`, `_spi`), and each passed.

| Table | Waveforms | with the witness | Violations (cocotb judge) | cocotb = sigrok | witness = cocotb | all three |
|---|---:|---:|---:|---:|---:|---:|
| `i2c_sm` | 80 | 60 | 93 | 80 / 80 | 60 / 60 | 60 / 60 |
| `i2c_fm` | 60 | 30 | 75 | 60 / 60 | 30 / 30 | 30 / 30 |
| `i2c_fmp` | 60 | 30 | 73 | 60 / 60 | 30 / 30 | 30 / 30 |
| `uart_8n1_115200` | 60 | 40 | 50 | 60 / 60 | 40 / 40 | 40 / 40 |
| `uart_8e1_230400` | 60 | 40 | 59 | 60 / 60 | 40 / 40 | 40 / 40 |
| `uart_8o2_460800` | 60 | 40 | 60 | 60 / 60 | 40 / 40 | 40 / 40 |
| `spi_mode0` | 40 | 30 | 40 | 40 / 40 | 30 / 30 | 30 / 30 |
| `spi_mode1` | 40 | 30 | 38 | 40 / 40 | 30 / 30 | 30 / 30 |
| `spi_mode2` | 40 | 30 | 40 | 40 / 40 | 30 / 30 | 30 / 30 |
| `spi_mode3` | 40 | 30 | 27 | 40 / 40 | 30 / 30 | 30 / 30 |
| **total** | **540** | **360** | **555** | **540 / 540** | **360 / 360** | **360 / 360** |

"Witness = cocotb" compares the rules the witness checks (all of them except for `i2c_fm` and `i2c_fmp`, see above). Every recorded pin change equalled the generated waveform (540 of 540). The 555 violations by rule: I2C `byte_break` 67, `tVD;DAT` 32, `sda_twice` 30, `tSU;DAT` 23, `fSCL` 18, `tHIGH` 16, `tHD;STA` 14, `tBUF` 12, `tLOW` 11, `tSU;STO` 11, `tSU;STA` 7; UART `framing` 44, `noise` 37, `start_glitch` 36, `parity` 35, `stop` 17; SPI `partial_byte` 33, `t_lead` 24, `data_hold` 19, `sck_half` 18, `cpol_idle` 15, `t_trail` 15, `t_su` 14, `t_idle` 7. Every rule of each protocol was broken at least once; within single tables, `i2c_fm` has no tHIGH violation and `spi_mode2` no t_idle violation in these waveforms.

Wall time: 491 s (I2C), 712 s (UART), 594 s (SPI), three simulations at a time on the shared server; the sigrok judge over all records took a few minutes.

**How far the witness's times are off.** For each violation the witness logs its reading; against the exact value (reading minus exact, ticks of 40 ns, over the final runs):

| Table | Rules (number of readings) | Reading - exact |
|---|---|---|
| `i2c_sm` | tLOW (3), tHIGH (11), tHD;STA (6), tSU;STA (2), tSU;STO (5), tBUF (3), tVD;DAT (9), fSCL (4) | -5.25 to +1.00 (mean per rule -0.3 to -3.1) |
| `spi_mode0` to `3` | t_lead (21), t_trail (12), t_idle (3), sck_half (13), t_su (11) | -5.50 to +1.25 |

The witness reads short more often than long: each timer segment of a reading loses about a tick between `tgetl` and `tset`, and the 4-tick poll adds up to 4 more either way. This is wider than the 4 ticks of `docs/witness.md`, and it is why the waveforms keep 8 to 12 ticks between a value and its table value. tSU;DAT readings of 0 (same sample) and 11 (too fast to time) are left out, as are the UART values, which are bit positions and were equal.

Before the fixes below, the first chip runs gave: I2C 5 of 6 (the 8-waveform first run, F4), UART 113 of 120 with the first stop window (F5) and 118 of 120 after it (F8), SPI 119 of 120 (F7).

`test/test_i2c.py` with `SPEC` read from the tables: TESTS=12 PASS=12 FAIL=0 (427 s), as before. The modules that import from it were run again too: `test_witness` 3 of 3, `test_i2c_sniff` 4 of 4. `test_tmp102` (8 tests, about 87 minutes by `docs/tmp102.md`) was not run again; the one value it reads, `SPEC["Fm"]["vd_dat"]`, is 900 ns as before.

### 1-Wire

Run of 2026-11-18 on the RTL of this tree (`src/*.v` last changed in `8c98be2`), commit `d6415a3`, Icarus Verilog 11.0, cocotb 2.0.1, seed `20261112`, two simulations at a time on the shared server (load about 40 on 32 cores): `test_spec_onewire` TESTS=1 PASS=1, 1,652 s wall. The sigrok judge ran afterwards on the recorded waveforms (`speccheck.py records`, sigrok-cli 0.7.2 with libsigrokdecode 0.5.3, unpacked as in [sigrok.md](sigrok.md)), first in the coordinating session and then again from this tree.

| Table | Waveforms | with the witness | Violations (cocotb judge) | cocotb = sigrok | witness = cocotb | all three |
|---|---:|---:|---:|---:|---:|---:|
| `onewire_std` | 60 | 40 | 55 | 60 / 60 | 40 / 40 | 40 / 40 |

Every recorded pin change equalled the generated waveform (60 of 60). The 55 violations by rule: tLOW1 9, tPDLOW_max 8, tRSTL 6, tPDHIGH_min 6, tPDHIGH_max 6, tRSTH 6, tPDLOW_min 5, tREC 5, tSLOT 4: every rule broken at least once, each rule as often as it was planted, and no violation in the 15 clean waveforms. Before the chip, the generated witness ran on the instruction set simulator `tools/peiss` (clock exact, lockstep-checked against the RTL, [iss.md](iss.md)) against the generated cocotb judge on 450 more witness waveforms (seeds 1 to 3): 450 of 450 agreed, 433 violations.

Witness reading less exact value, in ticks, from the log of the final run (the logged value times its unit): tLOW1 (6 readings) -0.50 to +0.25 and tREC (4) -0.50 to 0.00, in units of one tick; the others are logged in units of 2 to 64 ticks and truncated, so they read up to one unit short: tPDHIGH_min (4, unit 2) -1.75 to 0.00, tPDHIGH_max (4, unit 16) -8.25 to -2.50, tPDLOW_min (5, unit 8) -6.25 to -1.00, tSLOT (1, unit 8) -3.00, tPDLOW_max (5, unit 64) -44.25 to -10.25, tRSTL (4, unit 64) -44.75 to -2.00, tRSTH (3, unit 64) -48.50 to -21.75. Whole readings, before the shift, were exact to within 0.75 tick in the ISS calibration (400 intervals of 6 to 2,000 ticks): both edges of an interval are caught by `waitp.frz`, so the synchroniser delay cancels, and sums of intervals add no error.

The other three tests of `test_spec` ran again on the same tree after the 1-Wire changes to the shared files (`specgen.py`, `specgen_fw.py`, `specwave.py`, `speccheck.py`, `test_spec.py`), two simulations at a time, each TESTS=1 PASS=1 with the counts of the table above: `test_spec_i2c` (`i2c_sm`, `_fm`, `_fmp`: 93, 75, 73 violations, witness = cocotb 60/60, 30/30, 30/30; 1,048 s), `test_spec_uart` (`8n1`, `8e1`, `8o2`: 50, 59, 60, 40/40 each; 1,348 s), `test_spec_spi` (modes 0 to 3: 40, 38, 40, 27, 30/30 each; 1,291 s). The generated files of the ten older tables did not change (`specgen.py check`).

## Disagreements found and fixed

In the order they were found. "Offline" is `speccheck.py offline` (cocotb against sigrok on generated waveforms, no simulation), before the first chip run; "chip" is `test_spec` on the RTL.

| # | Found | Waveform | What the judges said | Wrong judge | Cause | Fix |
|---|---|---|---|---|---|---|
| F1 | offline | `i2c_sm` seed 1 wave 10 (then 5 of 32 Sm, 12 of 32 Fm, 10 of 32 Fm+ waveforms) | cocotb: `byte_break` (a STOP after 4 clock pulses of the address byte); sigrok: nothing | sigrok judge | libsigrokdecode 0.5.3 `i2c/pd.py`, `decode()`: in states FIND ADDRESS and FIND ACK it waits only for an SCL rise (`{0: 'r'}`), so a START or STOP inside the address byte or the acknowledge clock is never reported (the decoder printed the START at sample 329, nothing for the STOP at 6103). The judge had taken the decoder's START/STOP list as complete | conditions are the decoder's plus those it does not look for, found in the VCD; the pulses of a byte come from SCL falls, not the decoder's ACK positions (a missed STOP moves them). 32 of 32 agree in each I2C table afterwards |
| F2 | offline | `uart_8e1_230400` seed 1, witness set wave 3 and wave 14 of the other set | cocotb: noise, then a parity error in a frame starting at 100,530 ns; sigrok: the noise only | sigrok judge | the table's receiver starts over after noise at the first fall once the line is high, here the falling edge of the noise pulse itself; sigrok's `uart` decoder has no notion of noise, finishes the noisy frame to its stop bit and waits for the next fall | the judge runs the decoder again on the VCD from the table's restart point. The cut VCD needs a last time stamp, without which the decoder stopped before the last frame (found in the same check) |
| F3 | offline, rule counts | `spi_mode0` to `spi_mode3`: the planted `t_su` violations | both Python judges: none, so they agreed | both Python judges | both extractors emitted `SCK_EDGE` before `LATCH` at one edge, so `after: SCK_EDGE` named the latching edge itself and no setup was ever measured. A shared convention: the two-way check cannot see it | `LATCH`/`SHIFT` before `SCK_EDGE`; the old order is kept as the planted bug `py_edge_order` (see Controls) |
| F4 | chip, first run (smoke, 8 waveforms) | `i2c_sm` seed 20261112 wave 2 | witness: `fSCL` 248 ticks; cocotb: none (shortest true period 10,240 ns = 256 ticks) | neither: the generator's guard | the witness reads a time made of two timer segments up to 8 ticks short (each segment loses about a tick between `tgetl` and `tset`, plus the 4-tick poll), more than the 4 ticks `docs/witness.md` states; the generator had kept legal values only 6 ticks above the table value | guards of 10 ticks for tLOW, tSU;STA, tSU;STO, 12 for fSCL, 8 otherwise; the witness errors measured since are in Results |
| F5 | chip | `uart_8e1_230400` seed 20261112, 6 of 40 witness waveforms (wave 10: a frame with -1.6 % baud, the next start edge 342 ns after the table's window end) | witness: short stop; cocotb and sigrok: none | witness | the stop window must end 1/4 bit after the stop sample point; the witness sets its window timer 7 ticks after it reads the stop bit (`addi`, `jz`, `cmpi`, `jnz`, `ld`, `ld`, `tsetr`), and its samples are 3 to 4 ticks late, so the window ended 280 to 360 ns late. `firmware/witness_uart.pe` has the same path (not changed here) | the template takes 6 ticks (2 stop bits: 4) off the window; the old window is the planted bug `fw_uart_window`. The generator now places every UART time against the receiver's sample points |
| F6 | chip, hand-written test | `test_witness_i2c` (`test/test_witness.py`) on the generated witness with the hand-written witness's five rules | "own hart too fast": witness `tHIGH` 67 ticks, bus 3,080 ns (77 ticks), tolerance 6 | witness (generated) | the template left 3 instructions on the START/Sr dispatch, 1 on the first fall after a START and 1 after the tSU;DAT window for rules that were absent. By the handling-time analysis that case (the chip's own master at 80-tick LOWs, a report at every edge) is outside both witnesses' range (after an SDA change in a LOW with one report they need about 102 ticks); the hand-written one read 71 to 75 and passed | the template emits nothing for an absent rule. The five rules with Sm thresholds now assemble to the same 184 words as `firmware/witness_i2c.pe`, and `test_witness_i2c` passes on it (TESTS=1 PASS=1) |
| F7 | chip | `spi_mode2` seed 20261112 wave 29 (1 of the 120 SPI witness waveforms) | cocotb and sigrok: `t_lead` and `t_su` (2,480 ns against 2,500 ns); witness: `t_lead` only | witness | with CPHA 0 the waveform sets MOSI and MISO at the SS fall, as a device does (S12SPIV4 12.4.3.2: the first bit is out as soon as SS falls), so a short tL is also a short setup of the first latching edge; the witness ignored data changes seen in the same sample as an SS change | in the SS-fall path a data change of that sample counts, 0 ticks after the fall (SPI witness 229 to 236 words); the old behaviour is the planted bug `fw_cs_data` |
| F8 | chip, after F5 | `uart_8e1_230400` seed 20261112 waves 1 and 27 (2 of 40) | cocotb and sigrok: noise, then a parity error in the frame the table's receiver starts at the noise pulse's own falling edge (wave 1: noise at 76,810 ns, next fall 77,160, parity error at 118,393); witness: the noise only | witness, recorded as a limit | the witness reports the noise first and only then waits for the line high and a fall: 30 ticks from its noise branch to `widle` by the handling analysis, so a fall within that time is not taken as a start edge | not fixed in the firmware: reporting later, inside the next start bit, does not fit in half a bit at 460,800 bit/s, and moving the reports to hart 0 is a redesign. Waveforms meant for the witness keep the line still for 36 ticks after the second change of a noise event; the limit is listed below |

1-Wire: no disagreement was found, neither in the ISS pre-check (450 witness waveforms) nor on the chip (40 of 40), nor between the cocotb and sigrok judges (60 of 60). The first run with sigrok showed one wrong assumption in the generated sigrok judge, not a disagreement: it looked for the decoder's "Presence: true" at the presence pulse's fall, but `onewire_link` starts that annotation at the reset pulse's rise (its `pd.py` writes it with `putrs`, from its `rise` mark), so all 71 presence pulses had come from the table's own classification (`decoder_presence` 0, `decoder_only` 53). The generator now matches the annotation at the reset pulse's rise, or at the presence pulse's own rise when that pulse outlasts the decoder's RSTH minimum, and also takes "Slave presence detected", the decoder's text when a low comes before its presence window ends. Rerun on the same records: the decoder gives 59 of the 71 presence pulses, `decoder_only` 0, the verdicts unchanged (60 of 60). The 12 it does not give are all planted: the 6 waveforms with a presence pulse later than 60 us (tPDHIGH_max; the decoder says "Presence: false") and the 6 with a reset pulse shorter than 480 us (tRSTL; the decoder does not call it a reset, so the reset pulse and its presence pulse are both added).

Also fixed in the waveform generator, not in a judge: legal tLOW and tHIGH drawn independently made clock periods below 1/fSCL that nobody planted (220 of the first 256 I2C violations offline); UART frames sent back to back with -2 % baud error came within 0.03 bit of the stop window end.

## Controls

**One table value changed.** A copy of `spec/i2c_sm.json` with tSU;STO at 5,000 ns instead of 4,000 ns generated a new witness and new judges (`SPEC_JUDGE_DIR`), which judged the waveforms of the real table (the same 30 witness waveforms, 37 STOPs, as the main run; their recorded edges compared equal):

| Judge | tSU;STO violations, table 4,000 ns | copy 5,000 ns |
|---|---:|---:|
| witness (generated) | 1 | 19 |
| cocotb judge (generated) | 1 | 18 |
| sigrok judge (generated) | 1 | 18 |
| `test_i2c` bus monitor (hand-written, `SPEC` from the real table) | 1 | 1 |
| `firmware/witness_i2c.pe` (hand-written) | no tSU;STO rule | no tSU;STO rule |

The three generated judges move together, 17 STOPs between 4,000 and 5,000 ns becoming violations. The 19th witness report is the one STOP exactly 5,000 ns after the SCL rise, which the witness read as 121 ticks (4,840 ns) and the exact judges, rightly, did not count (not below 5,000). The waveforms were drawn with guards around the real table's 4,000 ns, so nothing kept them away from 5,000 ns; this is the guard limit showing.

**Planted bugs in the generator.** `SPECGEN_MUTANT=<name>` plants one bug in one backend. The Python ones were judged again over the final chip records (`speccheck.py mutants`: 540 waveforms, the 360 witness records included, counted against the unchanged generator, which gave no difference); the witness ones were run on the RTL with `test_spec` (fewer waveforms, `SPEC_SCALE`).

| Planted bug | Backend | Newly differing waveforms | Caught |
|---|---|---|---|
| `cocotb_min_flip`: min rules report when the interval is at least the minimum | cocotb | 360 cocotb/sigrok, 238 witness/cocotb (I2C, SPI) | yes |
| `cocotb_parity_sense`: parity with the opposite sense | cocotb | 120 cocotb/sigrok, 78 witness/cocotb (UART) | yes |
| `cocotb_unless_ignored`: `unless` events do not void an interval | cocotb | 0 | no: the only `unless` is tHIGH across a START or Sr, and every such interval in these waveforms is long |
| `sigrok_max_as_min`: a max rule checked as a min | sigrok | 198 (I2C) | yes |
| `sigrok_cpha`: the decoder told the other CPHA | sigrok | 156 (SPI) | yes |
| `sigrok_after_ignored`: `after` events not checked | sigrok | 2 (I2C) | yes, by 2 |
| `py_edge_order`: SCK_EDGE before LATCH/SHIFT (F3), in both Python judges | cocotb and sigrok | 0 cocotb/sigrok, **11 witness/cocotb** (SPI) | **only by the witness** |
| `fw_min_flip`: min checks branch on the opposite carry | witness | `i2c_sm`, 15 waveforms: 0 agree | yes |
| `fw_max_flip`: the tVD;DAT check inverted | witness | `i2c_sm`, 15: 0 agree | yes |
| `fw_tick50`: thresholds and bit times from 50 ns ticks | witness | `spi_mode0`, 10: 9 agree | yes, by 1 |
| `fw_parity_sense` | witness | `uart_8e1_230400`, 10: 1 agrees | yes |
| `fw_cpha`: the latching edge of the other CPHA | witness | `spi_mode1`, 10: 0 agree | yes |
| `fw_cs_data`: a data change with the SS fall not seen (F7) | witness | `spi_mode2`, 30: 29 agree (the F7 waveform) | yes |
| `fw_uart_window`: the stop window of F5 | witness | `uart_8e1_230400`, 40: 40 agree | no: the final waveforms keep every start edge 12 ticks from the window end, more than that window's 7 to 9 ticks of error; the first waveform set, without that guard, found it |

12 of the 14 are caught. The one that matters most for the method is `py_edge_order`: both Python judges are wrong the same way and agree with each other on every waveform, and only the witness, a third implementation running on the chip, disagrees (in a small chip run of `spi_mode0`, 10 waveforms, no planted setup fell in it, and the run passed).

**The generated witness in the hand-written witness's test.** With the hand-written witness's five rules (`specgen.py fw spec/i2c_sm.json --only "tLOW,tHIGH,tSU;DAT,byte_break,sda_twice"`) the generator gives the same 184 words as `firmware/witness_i2c.pe` (the assembled words compared equal), and `test_witness_i2c` passes on it (`WIT_I2C_FW=<file>`: TESTS=1 PASS=1, the same counters and logs as the hand-written witness's own run). The first generated version failed that test (F6).

**1-Wire.** Three controls on the RTL, 2026-11-18, the waveforms of the real table (seed `20261112`, 60 waveforms, 40 for the witness), `NODUMP=1`:

| Control | Judges generated from | Result |
|---|---|---|
| one table value changed | a copy of `spec/onewire_std.json` with tPDLOW_min at 100 us instead of 60 us (`SPEC_JUDGE_DIR`) | the recorded edges equal those of the main run (60 of 60); tPDLOW_min violations of the cocotb judge 5 with the real table, 19 with the copy (16 of them in the witness waveforms), and the witness generated from the copy counted 16 there, as its cocotb judge; witness = cocotb 40 of 40 (334 words), TESTS=1 PASS=1, 1,152 s. The legal presence pulses of 60 to 100 us became violations for both judges together |
| the witness with one report removed | the real table, `SPECGEN_MUTANT=fw_ow_no_low_report` (the tLOW1 check makes no report) | caught: witness = cocotb on 34 of 40, the 6 that differ are exactly the 6 witness waveforms with a tLOW1 violation (counter 0 against the judge's 1, the entry missing from the log), and the test fails as it must (TESTS=1 PASS=0 FAIL=1, 330 words, 1,184 s) |
| the witness's thresholds from 50 ns ticks | the real table, `SPECGEN_MUTANT=fw_tick50` | caught: witness = cocotb on 21 of 40; in the 19 that differ the witness counts legal presence pulses as too late or too long (its tPDHIGH_max and tPDLOW_max thresholds 20 % short: 8 and 10 waveforms) and misses short ones (tPDHIGH_min 3, tPDLOW_min 1); TESTS=1 PASS=0 FAIL=1, 1,166 s |

The sigrok judge generated from the copy, run afterwards on the recorded waveforms of the copy's run: 69 violations with tPDLOW_min 19, cocotb = sigrok 60 of 60, all three 40 of 40; so all three judges move with the table.

## Limits

- **Expressiveness.** A rule is an interval between two named events with conditions, an event forbidden in a state, or a count; the UART rules are fixed frame checks. There is no general temporal logic, and the events and states are fixed per protocol in the generator. A new rule of a known kind costs only a table line for the cocotb and sigrok judges, but the witness takes it only if its template knows the shape.
- **The witness's precision and speed.** It samples every 4 ticks and reads times up to about 5 ticks short (Results). It judges every Standard-mode rule, but only tSU;DAT, `byte_break` and `sda_twice` of Fast-mode and Fast-mode Plus, and it is tried only on waveforms spaced to its handling times, which for Fm and Fm+ are slower than the tables allow. Fm and Fm+ traffic at full speed is judged by the cocotb and sigrok judges only.
- **The UART witness reports before it resynchronises (F8).** After noise it spends 30 ticks reporting before it watches the line again, so an edge within that time is not taken as the next start edge, as the table's receiver would. The waveforms for the witness keep the line still there; a line that is not still can give a different frame from the next edge on.
- **Guards.** Values closer to a table value than the guard (30 ns for the exact judges, 8 to 12 ticks for the witness) are not in the waveforms, so the judges are not compared there. The control with a changed table shows what happens on the line: a tSU;STO of exactly 5,000 ns against a limit of 5,000 ns was a violation for the witness only.
- **The sigrok judge** takes from the decoders what they report correctly and the rest from the VCD: for I2C the START/STOP conditions the decoder does not look for (F1), for UART a fresh decode where the table's receiver starts over (F2), for SPI partial words by counting edges against the decoder's words. Its independence from the cocotb judge is therefore partial: two implementations of the same table over the same VCD, one of them leaning on a third-party decoder.
- **Sources.** The SPI rules come from one controller's block description (S12SPIV4), since SPI has no standard; the SCK limit of 100 kHz and the 1/4-period setup, and the UART quarter-bit stop allowance, are the tables' own choices. The I2C tables use only UM10204 Rev. 7.0 Table 11 and 3.1.3 to 3.1.5 (no clock stretching rule, no 10-bit or Hs-mode rules, tf and tr not judged). The 1-Wire table takes its numbers from the DS18B20 data sheet's AC table and Maxim AN126, whose editions are not recorded in the repository (as for `test_onewire`), and was written without access to them on that day: the values are those `docs/onewire.md`, `docs/ds18b20.md` and `test/test_onewire.py` already use; one device's data sheet stands for the bus, and overdrive speed is not covered.
- **Hand-written files.** `firmware/witness_uart.pe` keeps the longer stop window found in F5, and `docs/witness.md` still cites UM10204 Table 10 (the Rev. 6.0 number); neither was changed here.
- **1-Wire: the decoder gives most, not all, of the structure.** The sigrok judge takes 72 of the 78 reset pulses and 59 of the 71 presence pulses from `onewire_link`; the rest, all in waveforms with a planted tRSTL or tPDHIGH_max violation, come from the table's classification of the VCD, as do every time and every slot (the decoder's 428 "Bit" annotations are counted, not used). Where the decoder starts its annotations was first assumed and then corrected from its source after the first run (Results); the judge was not run against a decoder of another version.
- **1-Wire: one line, roles inferred.** The table reads who pulls the line low from the order and the length of the lows (a presence pulse is the first low within 480 us of a reset pulse's rise; a master low longer than 120 us is a reset pulse). A device that pulls the line low at another time, or a master that idles low, is classified by those rules, not by who did it. tLOW0 at least 60 us, tLOW1 at most 15 us, tSLOT at most 120 us and tRDV are not judged at all; a write 0 held 120 to 480 us is reported as a reset pulse that is too short.
- **1-Wire witness.** Two intervals in a row shorter than its short window (33 ticks) are not both timed, and an interval between the end of the window and the handling of the edge (up to 106 ticks after a fall, 93 after a rise, more with reports) is read late and the next one short; the waveforms keep out of both. Logged values are shifted down to fit a byte (units up to 64 ticks, 2.56 us); the thresholds are compared on the whole 16-bit reading.
- **Simulation only.** The generated witnesses ran on the RTL in Icarus Verilog, not on the FPGA boards and not at gate level. On this tree `test_spec` is one of the 122 modules and 670 tests of the last full regression in [verification.md section 1](verification.md#1-rtl-simulation-cocotb), 3 of 3 passing; `test_spec_onewire` was added after that regression and is not in it.
