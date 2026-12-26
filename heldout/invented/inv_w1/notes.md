# Notes for inv_w1

Start (date -u): 2026. 12. 26. (토) 03:19:31 UTC

Honest record: my very first command, given before I had read TASK.md, printed TASK.md and listed the names in f/ and in its
parent folder inv_w1/ (names only, no file of the parent was opened). A few of the first reading commands began with "cd" before
"taskset". The long pblock.md and tickgen.md were not read beyond their headings.
The setup of this agent had put general working rules and the index of the memory of this computer in front of me before the task. The
index names the contest, but says nothing on this chip or this protocol; I opened none of the files that it names.

## Plan (written 2026-12-26T03:29:07Z, before the first simulation)

1. Core 0 only, two harts. No Protocol Block, no capture, no launcher: a bit lasts 650 ticks, so instructions and the timer do it.
2. Hart 1 is the wire clock: it waits on W at every tick, times 1500 us of high wire with waitp.to, and sets event flag 4 (W is free
   now) and flag 5 (W was free at some time in this window). A low clears flag 4 at once, whatever hart 0 is doing with the computer.
3. Hart 0 does the rest in a row: command, packing, start, sending, reading, report. rxb and txb may stall it, W is hart 1s job then.
4. Packing and storing run byte by byte while the command comes in (two single characters turn into RUN, count when the third equal
   byte comes), so only the check, about 20 us, lies between the last byte (B) and the start. A repeat reuses the packed characters.
5. Sending: period of 325 ticks (13 us), one twait for the border of the bit, one for the look; 0 and 1 have paths of equal length.
6. Losing the header: the shift register that took every look goes on as the receive register, on the same time base.
7. Reading: waitp.to for each start edge (gives up 402 us after the last one), looks at 13 us and then every 26 us. The format is
   judged after the look at the stop bit, so 03 goes before 04.
8. The 100 ms of code 07 run in the timer of hart 0 with tpre 7, started at B or at the end of receiving, also while a report stalls.
9. May not work: waite and the event flags (no firmware used them until now, says isa3.md); a .to wait after a time-out answers at
   once; a twait after a stall would set the late flag, so every stall must be followed by a tset; 330 ticks to store a run of 64.
10. May not be decided by the tests: the computer is away for more than 100 ms after a lost start. I follow the words of Section 8.

## Log

- 2026-12-26T03:30:46Z program assembled: 307 words, petime PASS. First run of the frozen tests begins.
- 2026-12-26T03:30:46Z start of the first run of the frozen tests (out/1226T033046Z_sim_test_inv_w1.log), firmware sha256 ceff9d28959703ba...
- 2026-12-26T03:59:20Z end of that run: 14 of 14 pass. This is also the first full pass; the program was not changed in between.
- 2026-12-26T04:00:43Z four comments of firmware/inv_w1.pe corrected (402.5 us, 326 ticks, 8 ticks a byte); no instruction changed. The file of the first
  pass is out/inv_w1_first_pass.pe. The three faulty copies were made again from the corrected file. The frozen tests are run again on it.
- Extra tests (extra/test_extra_inv_w1.py), all on the chip, each run alone: x_low_across_e, x_breaks_near_the_end, x_stuck_for_a_command,
  x_free_then_low, x_away_and_stuck and x_away_and_free pass (03:34Z to 04:33Z).
- 2026-12-26T05:03Z end of the second run of the frozen tests, on the final file (out/1226T042440Z_sim_test_inv_w1.log): 14 of 14 pass.
- 2026-12-26T05:05Z t01_example_1 also passes in the four-state simulator (./run slow, out/*_slow_test_inv_w1_t01_example_1.log).
- 2026-12-26T05:26Z the three planted faults have run, see notes/faults.md: each was noticed by the test that I had named.
- 2026-12-26T05:37Z x_many_frames (12 exchanges with random groups in both directions) passes. Control of the extra tests:
  extra/control_low_at_e.pe (does not wait for a high wire at E) fails x_low_across_e, as it should.
- 2026-12-26T05:49Z second control: extra/control_away.pe (does not watch the 100 ms while the computer is away) fails x_away_and_stuck.
- 2026-12-26T06:31Z in the four-state simulator t01, t02, t04, t05, t08, t09, t10, t11 and t13 pass, each run alone on the final file.
  t03, t06, t07, t12 and t14 were not run there, for time.

## End

- **Words used:** 307 of 1024 in core 0 (296 for hart 0, 11 for hart 1). No program for core 1.
- **Harts used:** two of four, harts 0 and 1.
- **Parts of the chip used:** core 0; the timers of both harts, that of hart 0 also with the prescaler (tpre 7); event flags 4 and 5 with
  waite; the two queues to the computer; the shared SRAM (pages 1 to 3 for the packed frame and the report) and three bytes of data memory;
  P0 as an open-drain pin. Not used: the Protocol Block, the capture, the launcher, the tick generators, the CRC, the delay lines, core 1.
- **What was hard:** (1) three waits at once: 1500 us of high wire, 100 ms for code 07 and a computer that does not come. A hart has one timer,
  so the wire got a hart of its own, and the report waits with waite for "room or end of the period". (2) Losing the header: the same
  character goes on as a received one; it was enough to shift every look into the receive register while sending. (3) Finding what counts
  in the documents: waite and the event flags are described only in isa3.md; a .to wait that gave up gives up again until the timer is loaded.
  (4) Waiting: the two full runs that passed took 29 and 39 minutes; reading, plan and program together had taken 12 (03:19 to 03:31).
- **What does not work, or is not shown:** no frozen or extra test fails. Limits that I know: if W falls in the last 0.2 us or so before the start
  edge, the node starts all the same; a low shorter than about 0.1 us can be missed by the wire clock (0.2 us is tested). After the
  100 ms in which W was free but the computer was away, another 100 ms begin: my reading of a gap in the text (notes/problems.md).
  Everything here is simulation of the RTL, no real chip.
- End (date -u): 2026-12-26T06:31:33Z
- Corrected 2026-12-26T06:32:53Z, after a check of this section against the logs: the durations under (4) and the sentence under (3).
