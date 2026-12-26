# notes inv_cd (writer f)

START 2026-12-26T03:19:31Z (date -u)

Read until 2026-12-26T03:25:49Z: TASK.md, run, everything in frozen/ (of selftalk_inv_cd.py the first 150 lines), in read/ all but
tickgen.md and pblock.md (headings and first page only). Before I knew the rules I listed the names in the parent folder inv_cd/ once (ls)
and ran that ls without taskset; no file outside of f/ was opened.

## Plan (before the first simulation)
1. One hart (core 0, hart 0) does everything one after the other: command, line free, request, ready, answer, report. No second core, no
   Protocol Block: a bit has 62 instructions of time, and the text never asks for two things at once (early commands wait in the FIFO and the computer).
2. Pins: high/low on P0 = CLK, always driven; P1 = DATA only by shout.lsb.od, low and rel, so it can never be driven high (R2).
3. Timer: tset 31 and one twait per half bit: low 1240 ns, period 2480 ns. DATA is set by a counted djnz delay 16 ticks (640 ns) before the fall.
   Faults 02 and 03 are the same loop with more half bits of low: 32 x 1240 ns = 39.7 us, and 2 x 1240 ns.
4. Mixing: par with mask 48 (stages 7 and 4) and rlc, eight steps per byte in one subroutine for both directions; done while the command comes in
   and while the report goes out, never inside a frame. The whole frame (HDR, LEN, mixed payload, CHK) lies in data memory from A0 on.
5. Line free: nothing is remembered of DATA while the hart hangs in rxb or txb. After the last command byte it always waits 150 us and then asks for 51 us of
   unbroken high (waitp, then waitp.to): that is 201 us after any rise, and at most about 60 us after a DATA that was low, 500 are allowed.
6. Ready: waitp.to DATA from R + 10 to R + 110 us. Answer: shin at each fall, parity with par, status 02 before 03 kept in a register, the rest judged after S.
7. End: DATA is looked at at S + 7 us, any report starts at S + 11 us (the good one may not come before S + 10).
8. May not work: a waitp.to that gave up leaves the timer at 0, so every twait behind it needs a new tset, or the late flag fails every test.
9. May not work: edges are counted in instructions (first bit, first and stretched pulse, the seam between the bytes); eight registers are just enough.
10. May not work: 66 bytes of report through a queue of four, and a DATA that is low for less than 80 ns between the two waits of line 5 is not seen.

## Log
- 2026-12-26T03:26:41Z first run of the frozen tests started (version 1, 196 words, notes/inv_cd_v1_first_run.pe); result below.
- 2026-12-26T03:48:25Z the first run ended: 14 of 14 pass (out/1226T032641Z_sim_test_inv_cd.log). First full pass = first run, 29 minutes after the start,
  22 of them simulation. petime before it: PASS, 13 twait, none can be late.
- 2026-12-26T03:32:23Z version 2 (same behaviour, 191 words: the block "more" moved so that two jumps fall away, the line check without its waitp, the
  registers of the request loaded before the wait) with extra/test_extra_inv_cd.py: 2 of 2 pass. Measured on the chip: low 1240, period 2480, set-up 640,
  release 640, turn pulse 10280 to 10307, fault 02 39680, fault 03 2480 and 3720 ns; start 1.8 to 251 us after the line is free.
- 2026-12-26T04:20:47Z version 2 is firmware/inv_cd.pe: 14 of 14 pass (out/1226T033535Z_sim_test_inv_cd.log), petime PASS. The runs of today share core 9
  with other simulations, so one full run took 22 to 45 minutes.
- An own check outside of the chip: the eight steps of "mix", followed instruction by instruction in Python, equal section 4 for all 128 start values over 64 bytes.

## Planted faults: written 2026-12-26T03:35:51Z, before any of them ran
1. bugs/bug1_status_order.pe (the branch that keeps status 02 is a nop): several_errors_in_the_answer should notice it, in its last case (LEN C0, all three
   parity bits wrong), as "R13: the report is 03, 02 is due". No other test: only there a parity error follows a LEN above 64.
2. bugs/bug2_free_44us.pe (44 instead of 51 us of high DATA): line_not_free should notice it as R23, where DATA is high for 45 us over and over.
   No other test: everywhere else DATA has been high for longer than 50 us when the 150 us before the check are over.
3. bugs/bug3_len_64.pe (answer LEN 64 counts as too long): ends_of_the_ranges should notice it as R11, no clock after answer pulse 28. No other test:
   the next longest answer is the one of random_frames with 33 bytes.

### What happened
1. FW=bugs/bug1_status_order.pe, 03:48:36Z to 04:30:57Z (out/1226T034836Z_sim_test_inv_cd.log): 13 of 14 pass, as predicted only
   several_errors_in_the_answer fails: "R13: the report is 03, 02 is due (at 35571.580 us)".
2. FW=bugs/bug2_free_44us.pe, 04:20:58Z to 04:58:32Z (out/1226T042058Z_sim_test_inv_cd.log): 13 of 14 pass, as predicted only line_not_free fails, with R23:
   "the node changes CLK 541.50 us after the last rise: 200 us after the last rise and 50 us of high DATA have to pass before a request (at 52633.280 us)".
   Not where I had said: already the first request of the test, after the DATA that is low from power-up on, comes 45 us after DATA rose; the part with
   45 us of high over and over was not reached.
3. FW=bugs/bug3_len_64.pe, 04:31:07Z to 05:08:47Z (out/1226T043107Z_sim_test_inv_cd.log): 13 of 14 pass, as predicted only ends_of_the_ranges fails:
   "R11: answer pulse 29 of 604: no fall of CLK up to 2600 ns after the fall before (at 11064.041 us)".

## Four-state simulator (./run slow), final program
Three of the 14 tests were run in it and pass: example_1 (05:03:32Z), early_commands (05:11:25Z, all kinds of commands) and several_errors_in_the_answer
(05:28:46Z, all error reports). The other eleven ran only in the fast one (./run sim), because at the speed of these three a full slow run takes one to four hours.

## The end
- Words used: 191 of 1024 (firmware/inv_cd.pe, sha256 464e4e5aed7aaaf4...); no inv_cd_core1.pe.
- Harts used: one, hart 0 of core 0.
- Parts of the chip used: the timer (tset, twait) for every edge, waitp.to for the ready and for the free line, shout.lsb.od and shin.lsb, par / rlc / rrc
  for parity and mixing, 68 bytes of data memory (00 and A0 to E2), the two queues to the computer. Not used: Protocol Block, launcher, tick generator,
  delay lines, capture, CRC, core 1, hart 1.
- What was hard: placing the edges by counting instructions, so that the first pulse, the stretched pulses and the seam between two bytes come out like all
  others (both edges two ticks after their twait, the entry into the loop four ticks after its tset); eight registers for the mixing loop, so the fault code
  has to wait in memory; keeping 02 before 03 while the bytes still come in. The text itself left no question open, and I found no test against it
  (so there is no problems.md).
- What does not work, or is not shown:
  - A partner that pulls DATA low in the last 1.4 us before the first fall of a request (0.8 us before the first change of DATA) is not noticed any more.
  - A low of DATA shorter than one tick (40 ns) can be missed while the node waits for the free line; from 60 ns on it is seen (extra test short_lows).
  - Every request comes at least 201 us after the last byte of its command, also on a line that has been free for long. The text allows 500.
  - DATA that falls between R + 100 and R + 110 us is still taken as a ready, after that not; the text leaves this open.
  - Everything is RTL simulation, nothing ran on hardware; the 50 MHz of the bench is taken as exact.
- Rules: besides f/ I read only what the shell tool showed of my own background runs (its output files under /tmp/claude-1000) and the load of core 9 (/proc/stat, ps).
  Some one-line date, sleep and ls calls ran without the taskset prefix.
