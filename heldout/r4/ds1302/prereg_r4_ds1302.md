# Preregistration: round 4, pick ds1302 (firmware session)

- Start: 2026-12-23 01:07:39 UTC (`date -u`, before the first file was opened). Limit: 8 hours.
- Test commit (`TEST_COMMIT`): `1bb02eacf22bec49e81c1f3eb7344f5c1ca476f9`.
- This text is written before any assembly or simulation run of this session.

## Documents read before this was written

| File | Read |
|---|---|
| `run` | whole |
| `read/README.md`, `read/isa3.md`, `read/peasm_header.txt`, `read/tb.v`, `read/Bench_of_test.py`, `read/Makefile` | whole |
| `read/architecture.md` | whole |
| `read/tickgen.md` | definition, interface, instructions, integration, limits |
| `read/pblock.md` | headings and register map only (the frozen test does not set `SU_OWN`, so the block is not used) |
| `read/ws2812_uart_of_test_su_chip.py` | whole |
| `source/DS1302.pdf` | text of all 13 pages |
| `frozen/test_ds1302.py`, `frozen/ds1302_model.py` | whole |

## Plan

Two harts of core 0, no Protocol Block, no timer (`twait`): every wait is on a pin, on a memory
byte or on the tick generator.

- Hart 0 is the serial interface: `waitp2 SCLK,level,CE,0` for every edge, `shin.lsb` after the
  rising edge, `shout.lsb` after the falling edge, `rel` as the first instruction after the wait
  for the rising edge or the CE fall. At the CE rise it copies the seven time bytes into a user
  buffer (data sheet p. 6 and 8). It owns the control and trickle registers and the RAM.
- Hart 1 is the clock: a 1 ms grid from the tick generator (`tfn` 50,000 clocks), a 16-bit count
  of `SECOND_MS`, BCD calendar. It is the only writer of the time registers. The next time is
  built in a second bank and shown by one store of a bank pointer, so that a copy taken by hart 0
  is all old or all new.
- A write to a time register is handed to hart 1 at the CE fall (request byte, acknowledged by
  clearing it). A write of the seconds register restarts the grid and the count.
- Undefined by the data sheet, chosen here: power-on WP = 1, CH = 1, time 01-01-00 00:00:00;
  read commands with bit 7 = 0 are not answered; clock addresses 9 to 30 read 00h.

Extra tests (`extra/test_ds1302_edge.py`), all inside what the data sheet allows:
1. CE falls between 0 and 1000 ns after an SCLK fall of a read (p. 11 gives a minimum only from
   the rising edge, tCCH), I/O off within tCDZ.
2. CE rise swept across the change of the year: the burst read is all old or all new.
3. A clock write whose CE fall is swept across the change of the year, next command after tCWH:
   the result is one of the two legal orders.
4. Bursts longer than the register file: the read goes round, the write ignores the rest;
   addresses 9 to 30.
5. Calendar: the last day of all twelve months, 28 February of all hundred years, all hours of
   both modes.
6. SCLK from DC: a pause of several seconds of the running clock inside a burst read and a burst
   write.
7. If the run time allows, one second with `SECOND_MS` = 1000.

Controls (one place of the firmware changed), with the test that must fail:

| Copy | Change | Must fail |
|---|---|---|
| `firmware/ds1302_bug_bit7.pe` | command bit 7 not looked at | `test_ds1302_extra_clocks` |
| `firmware/ds1302_bug_chain.pe` | a write of the seconds register does not restart grid and count | `test_ds1302_second` |
| `firmware/ds1302_bug_leap.pe` | February always 28 days | `test_ds1302_calendar` |
| `firmware/ds1302_bug_tear.pe` | hart 1 changes the shown bank in place instead of building the other bank | extra test 2 (sweep of the CE rise); the frozen tests may pass |

## Expected

- Expected to pass: all 12 frozen tests at the 2.0 V column. 1000 ns half periods are 25
  instructions; the pin latency of a wait (140 to 160 ns in `architecture.md`) is inside tCDD
  800 ns, tCCZ and tCDZ 280 ns.
- Expected not to work: the 5 V column (`DS1302_VCC=5V`): tCDZ and tCCZ of 70 ns are shorter than
  the input synchronizer plus one instruction. Outside the row; will be run once and reported.
- Points I am not sure of, which could cost a failed first run: whether `shout` also enables the
  pin; whether the assembler takes an expression for the high byte of `SECOND_MS`; whether `tfn`
  clears a tick that is already pending; the time hart 1 needs for the year change against tCWH +
  tCC (200 instructions) when a write falls on it.
- Expected size: 250 to 330 words, 2 harts.
- Outcome expected: pass, probability about 0.9.
