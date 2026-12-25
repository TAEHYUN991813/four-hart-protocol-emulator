# Result: round 4, pick ds1302 (firmware session)

**Outcome: pass.** All 12 frozen tests of `test_ds1302.py` pass, with the first version of the
firmware and without a change to it afterwards.

| Item | Value |
|---|---|
| Start | 2026-12-23 01:07:39 UTC |
| Preregistration committed (`320a4c16`) | 01:11:12 UTC |
| First simulation (`test_ds1302_figure4`, pass) | 01:13:30 UTC |
| First pass of all 12 frozen tests, one run | ended 01:44:07 UTC, 36 min after the start (30 min of it simulation) |
| Test commit | `1bb02eacf22bec49e81c1f3eb7344f5c1ca476f9` |
| Firmware | `firmware/ds1302.pe`, MD5 `06b69961432dd4ee4af8634ee9b1a3c4`, commit `2d57c0de` |
| All boundary tests and controls finished | 03:33 UTC |
| Size | 324 words of 1024, 2 harts of core 0; no Protocol Block, no timer wait; hart 1's tick generator |

Everything below is RTL simulation (Icarus, cocotb) at 50 MHz. No gate-level run, no board.

## Frozen tests (2.0 V column, one run, log `1223T011404Z_test_ds1302.log`)

| Test | Verdict | Worst tCDD (max 800 ns) | Worst tCCZ, tCDZ (max 280 ns) |
|---|---|---|---|
| `test_ds1302_figure4` | pass | 368 | 108 |
| `test_ds1302_registers` | pass | 460 | 120 |
| `test_ds1302_ram` | pass | 378 | 120 |
| `test_ds1302_write_protect` | pass | 440 | 111 |
| `test_ds1302_clock_burst` | pass | 460 | 120 |
| `test_ds1302_ram_burst` | pass | 361 | 112 |
| `test_ds1302_extra_clocks` | pass | 431 | 120 |
| `test_ds1302_ce` | pass | 371 | 120 |
| `test_ds1302_slow_clock` | pass | 376 | 116 |
| `test_ds1302_second` (second of 2 ms) | pass | 259 | 119 |
| `test_ds1302_calendar` (second of 3 ms) | pass | 234 | 114 |
| `test_ds1302_judge` | pass | 451 | 116 |

The waveform of `test_ds1302_judge` (`./run dump`) read with the sigrok `spi` decoder and the
settings given in `ds1302_model.py` gives the 48 expected bytes in order. This was done by this
session; it does not replace the judge's own run.

## Boundary tests (`extra/test_ds1302_edge.py`, not frozen, written by this session)

| Test | What is at the end of the allowed range | Verdict |
|---|---|---|
| `test_ds1302_edge_ce_fall` | CE falls 0 to 999 ns after an SCLK fall of a read (25 times); I/O off within tCDZ | pass, worst 120 ns |
| `test_ds1302_edge_long_bursts` | bursts longer than 8 and 31 bytes, writes and reads at clock addresses 9 to 30 | pass, worst tCDD 470 ns |
| `test_ds1302_edge_pause` | 2.3 and 3.4 seconds without an SCLK edge inside a burst read, a burst write and behind a write, clock running | pass |
| `test_ds1302_edge_read_over_change` | CE rise swept in 160 ns steps from -1.0 to +8.9 us around the change of the year, 63 reads | pass, each read all old or all new; new time from 4.92 us after the second on |
| `test_ds1302_edge_write_over_change` | CE fall of a write swept over the same change, next CE rise after tCWH, 44 year writes, 44 bursts, 11 writes of the seconds | pass; year write before the change 8 times, after it 36 times |
| `test_ds1302_edge_months` | last two days of twelve months, all 24 hours in both modes, 72 cases | pass |
| `test_ds1302_edge_years` | 28 February of all hundred years, 5 leap days, 10 year ends, 115 cases | pass |
| `test_ds1302_edge_count_1000` | `SECOND_MS` = 1000 on `firmware/ds1302_tick10us.pe` (grid of 10 us instead of 1 ms) | pass |

`SECOND_MS` is 1 in the tests with a running clock except the last one.

## Controls: one line of the firmware changed

| Copy | Change | Test named before the run | Result |
|---|---|---|---|
| `ds1302_bug_bit7.pe` | command bit 7 not looked at | `test_ds1302_extra_clocks` | fails: the refused writes show in the clock burst |
| `ds1302_bug_chain.pe` | a single write of the seconds does not reset the chain | `test_ds1302_second` | fails: the second ends early, 00 instead of 59 |
| `ds1302_bug_leap.pe` | February always 28 days | `test_ds1302_calendar` | fails: 1 March instead of 29 February 24 |
| `ds1302_bug_tear.pe` | the shown bank is changed in place | `test_ds1302_edge_read_over_change` | fails: a read that is neither the old nor the new time |

`ds1302_bug_tear.pe` was not run against the frozen tests.

## Against the preregistration

- Expected to pass, passed: 12 of 12. Expected size 250 to 330 words: 324.
- Expected not to work: the 5 V column. Run once with `DS1302_VCC=5V`, `test_ds1302_figure4`:
  fails ("the device drives I/O while the host sends"). It is outside the row and does not
  count.
- `shout` does enable the pin. The assembler takes sums only, no high byte: hart 1 loads
  `SECOND_MS` with `tset` and reads it back with `tgeth` and `tgetl`. Whether `tfn` clears a
  pending tick was not found out; the firmware drops one after `tfn` in either case.

## Choices the data sheet leaves open

Power-on WP = 1, CH = 1, time 01-01-00 00:00:00; a read command with bit 7 = 0 is not answered;
clock addresses 9 to 30 read 00h; bits that Table 3 (p. 9) prints as 0 in the time registers are
stored as written, only bits 0 to 6 of the control register are forced to 0 (p. 7); illogical
dates (p. 6: "undefined operation") are not refused.

## Not done

- One real second (`SECOND_MS` = 1000 with the 1 ms grid, `DS1302_SECOND_MS=1000`): at about
  50 us of simulation per second of run time it takes more than five hours per second. The
  count of 1000 is covered by the scaled copy, the 1 ms grid by the frozen tests with 2 and 3 ms.
- Accuracy over a long time. The rate is that of the chip's clock (no crystal of 32.768 kHz);
  the new second shows about 5 us after its nominal time, not added up.
- Trickle charger, supply switching and battery operation: the register is stored, nothing else.
- The 5 V column, see above. Gate level, SDF and board.

## Files

Read: the files of the work folder listed in the preregistration, and this session's own logs in
`out/`. Two error messages of `./run asm` showed lines 87 and 373 of `peasm.py` in their
traceback; the file was not opened. System tools used on the work folder's files: `pdftotext`,
`fst2vcd`, `sigrok-cli`, `python3`. There is no `failures_r4_ds1302.md`: no frozen or boundary
test failed, and nothing in the frozen tests was found to contradict the data sheet.
