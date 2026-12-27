# Notes of the inv_fm program

Start of reading: 2026-12-27T00:14:00Z (START file says 2026-12-27T00:13:19Z)
Documents read (spec, tests, partner model, BENCH, isa3, node, architecture, pblock registers, first protocol): 2026-12-27T00:17:16Z

## Plan, written before the first simulation

1. One hart (hart 0 of core 0) and the Protocol Block of core 0; no second hart, no second core, no host settings (after reset the block belongs to hart 0).
2. The block is a clocked master with CPOL 0, CPHA 1, DIVI 3: data and CK rise together, CK falls 3 clocks later, so CK has 120 ns; CK on P1, DN on P2 (idle high), DP in on P3.
3. SEL (P0) is a pin of the hart: low, then a fixed number of ticks to the first push, so that CK rises 12 clocks after it; its rise sits on an odd clock (9 + 48(n+2)), so it needs high.h.
4. In an exchange the hart pushes byte m+2 when byte m came back; the block is the clock of this loop, so SEL rises a fixed number of ticks after byte n came.
5. Everything else is done outside the exchange: mix, check and check byte while the command comes in (frame in data memory), check, unmix and report after the end.
6. Mixing by whole bytes: the next 8 output bits are stages 15 to 8, and the 8 new bits are X ^ X>>3 ^ X>>6 with X = stages 15..8 ^ (stages 3..1 on top).
7. Check with the CRC unit: crc.lsb with the mirrored polynomial AD and start FF, one instruction a byte; the result is mirrored once by a loop.
8. Silence: tsetr 1010 us at the end of every exchange, then waite.to on "a byte from the computer"; a time-out starts a sign of life. 20 us of delay before each look, for R5.
9. The report goes out with blocking txb; while the computer is away the program waits there (section 9 allows it), the count of missing signs is one byte of data memory.
10. What may not work: the exact clock between SEL of the hart and CK of the block, the sample point (smp 1 or 2), DN at the end (didle), the start levels, a blocked report that delays a command.
First simulation (first small piece, one sign of life): 2026-12-27T00:17:38Z
First run of the frozen tests on the chip: 2026-12-27T00:18:29Z
First run of the frozen tests: 0 of 9 pass, each with "R4 broken: SEL rose 120 ns too early" (delay of 10 instead of 13 ticks, my counting).
Second run of the frozen tests, started 2026-12-27T00:19:25Z, ended 00:23:46Z: **9 of 9 pass, first full pass** (174 words, hart 0 only, SMP 1).

Sample point, measured with extra/sample.py: the node reads DP 60 to 70 ns after the rise of CK (SMP 1); DP is steady from 25 to 125 ns.

## Planted faults: what should notice them, written 2026-12-27T00:25:44Z before any of the runs

1. bugs/gap_too_short.pe, line 34: the rest after an exchange is 10 us instead of 20 us. R5 should be broken wherever a complete
   short command waits at the end of an exchange: one_wrong_bit_anywhere (all commands n = 1), every_length_and_every_delay,
   every_kind_of_wrong_frame, missing_partner (two commands in a row). Not: example_1, example_2, command_that_stops (each command
   comes after the last report). slow_computer probably not (its commands are long or wait for a report), random_traffic open.
2. bugs/mix_carry_lost.pe, line 203: the first of the eight new bits of the shift register is lost on its way to stage 8. The first
   payload byte stays right, the second is wrong if that bit is 1: R7 in every test with n of 2 and more: example_1 (start value 2A5C
   has it), every_length_and_every_delay, every_kind_of_wrong_frame, missing_partner, command_that_stops, slow_computer,
   random_traffic. Not: example_2, and not one_wrong_bit_anywhere, which has only n = 1.
3. bugs/count_kept.pe, line 147: a right frame does not set the count of missing signs of life to 0. Only missing_partner should notice
   it: the second 0xE2 does not come (R21, R22).

What happened (each run: FW=bugs/<file>.pe ./run sim test_inv_fm):

1. gap_too_short (00:25:44Z to 00:33:26Z): 7 of 9 pass. Noticed by every_kind_of_wrong_frame ("R5 broken: SEL fell 19.98 us after the
   end of the last exchange") and missing_partner ("16.10 us"), as written. My prediction was wrong for one_wrong_bit_anywhere and
   every_length_and_every_delay: they pass, because the computer of the bench needs about 32 us for four bytes and a look at the
   chip, longer than an exchange with n = 1 and the short rest; a complete command waits only after a long exchange with a short
   report, which is what every_kind_of_wrong_frame makes. random_traffic, left open, passes.
2. mix_carry_lost (00:33:26Z to 00:37:01Z): 2 of 9 pass, exactly the two that I named (example_2, one_wrong_bit_anywhere). Example_1 says
   "R7 broken: payload on the wire 1C D1 BB, wanted 1C D0 BB"; six more fail, five with R7, every_length_and_every_delay with R11
   ("report byte 4 of 8 is 6E, wanted 6F"): the same routine unmixes the partner's frame, and in that exchange (n = 7) the node's start
   value 0020 never has a 1 in the lost bit, the partner's 0040 has one after the second payload byte.
3. count_kept (00:37:01Z to 00:40:47Z): 8 of 9 pass. Only missing_partner notices it, as written: "R21 and R22 and R23 broken: report
   byte 1 of 1 is E1, wanted E2: third missing sign of life in a row". (It names the E1 of the next wrong data exchange, which came
   in the place of the missing E2.)

## Checks of my own (extra/)

- extra/step_check.py: the byte-wise shift register of the program against the bit-wise definition of section 5, all 32768 start
  values: 0 wrong (the copy mix_carry_lost: 16384 wrong).
- extra/soak.py, random traffic judged by the frozen partner: SEED=1 COUNT=60, 69 exchanges (60 data, 13 of them wrong), 631 report
  bytes, passes; SEED=2 COUNT=16 QUIET=8000, 81 exchanges with 65 signs of life (32 wrong), four times E2, passes.
- extra/look.py prints the wires of the first exchange: SEL falls 1010.9 us after the first fall of CK, SEL rises with the fall of CK at
  2100 ns, last fall of CK at 3060 ns, DN high at 3120 ns, as in the table of section 3.
- Other sample points (extra/smp0.pe, extra/smp2.pe, test every_length_and_every_delay): with SMP 0 the node reads the bit before
  (E1), with SMP 2 the test passes, but the node then reads 60 ns later than with SMP 1 (calculated), 5 ns before the earliest next bit. SMP 1 reads in the middle. The sample point
  also moves the moment at which a byte arrives, and with it SEL, so the delay before the rise of SEL has to be counted again.
- ./run slow test_inv_fm (four-state simulator, 00:41:31Z to 00:54:22Z): 9 of 9 pass, same program (sha256 814780a2...).

## End

**Times.** Start 2026-12-27T00:13:19Z (START). First simulation 00:17:38Z (one sign of life, to see the wires), first run of the frozen
tests 00:18:29Z (0 of 9), first full pass 00:23:46Z (9 of 9, run started 00:19:25Z). The program has not changed since.

**Words used.** 174 of 1024 of core 0. No firmware for core 1, no .host file. petime: NO-DEADLINE, the program has no twait.

**Harts used.** One, hart 0 of core 0.

**Parts of the chip used.**
- Protocol Block of core 0, clocked mode, owned by hart 0 after reset. Written once: PINS 23, PIN2 09, CLKC 50 (CPOL 0, CPHA 1, data
  rests high), DIVI 3, SMP 1, LEN 00, CTRL 80. In an exchange: TXD (two entries ahead) and RXD. It makes CK and DN and reads DP.
- Pin P0 (SEL) of the hart: low.h and high, one clock apart in phase, because the rise lies on an odd clock after the fall.
- CRC unit of the hart (crcpoly, crcset, crc.lsb, crcgl) with the mirrored polynomial AD, start FF.
- Timer of the hart: tsetr 25250 ticks (1010 us) at the end of every exchange, waite.to on "a byte from the computer".
- Both queues to the computer (rxb, txb). Data memory: 00 to 1A the partner's frame, 1F the count, A0 to BA the own frame.
- Not used: hart 1, core 1, frame buffer, launcher, delay lines, tick generators, stuffing, tables and edges of the block.

**What was hard.**
- The clocks between the hart and the block. SEL has to move 12 clocks before the first rise of CK and together with a fall of CK, both
  to the clock, since the grid is 20 ns and the limit 15 ns. In the parts of the pages that I read I found no number for the way from
  a push to the first edge on the pin in clocked mode (only the three clocks from a sample to RXD), so I took both from the wires. My
  first count of the delay before the rise of SEL was 3 ticks short: the only failure of the frozen tests.
- The check takes the bits of a byte the other way round than the wire: mirrored polynomial, and the result mirrored once.
- To foresee what a test notices: the planted fault gap_too_short passes two tests that I had named.

**What does not work.** Nothing that a test or I found. Limits that are left:
- While the computer takes nothing and more than four report bytes wait, the hart waits in txb: no signs of life and no exchange in
  that time (sections 7 and 9 allow it). After 3000 us the partner misses the node and its next frame brings an E3.
- Command bytes that section 9 excludes (n = 0 or above 24) are not caught; they would overrun the frames in the data memory.
- The delay before the rise of SEL is counted for SMP 1 and DIVI 3; another value of either needs a new count.
- Only simulated, without delays of pads and wires. DP has 35 ns to spare before the sample and 65 ns after it.
- Not tried: a computer that reads the data memory during an exchange (a load or store could then take one tick more and move SEL by 40 ns).
