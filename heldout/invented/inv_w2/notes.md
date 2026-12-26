# Slowtail on the chip: notes

- Start: 2026-12-26T03:19:30Z (first entry of this file; START, written by the caller, says 03:19:04Z).
- Record: my first shell command listed the names in this folder and in its parent (ls, no file opened there), before I had read the rules; it also ran without taskset, and some early commands began with cd before taskset. Every file that I opened is in this folder; besides that I looked at the load of the computer (/proc/loadavg and a list of the busiest programs by name).
- This session also had the user's general instructions and an index of memory titles in its context from the start. I opened none of the files that it names, and it says nothing about this protocol.

## Plan, written 2026-12-26T03:30:04Z, before the first simulation

1. Hart 0 = the wires (P0 in, P1 out), hart 1 = the computer and the clock. Core 1 and the Protocol Block stay unused: the shortest half cell is 10 ticks, enough for instructions.
2. Receive: after every middle change wait 560 ns (header), 800 ns (after the 24th bit) or 1160 ns (later) with the timer, read the level, then waitp.to for the opposite level. A match is the next middle change, 4 us without one is the end of the frame.
3. Check of the request on the fly with the CRC unit: polynomial 0x80, 8 data bits and one 0 bit per byte, is "exclusive or, then rotate right"; one rotation at the end puts it right.
4. Send: one grid of 10 ticks for the whole answer, two shift registers (the byte and its inverse), so every edge is exactly on the table. The answer starts about 15 us after the last middle change.
5. Clock: tick generator of hart 1, 50 us per tick, count of whole 100 us steps that stops at 0xFFFF. Half steps make the count right by one step wherever the grid lies.
6. A zero point is only known at the end of a request, so hart 1 also counts the ticks since the last start change and copies that number when hart 0 says "good, kind 1".
7. Reports of both harts go through one ring of 256 bytes in page 1 of the shared memory, so a slow computer never stops the wires and the order is the order of the causes.
8. BUSY flag from the start change to the end of the exchange: hart 1 takes no command byte while it is set, and uses a byte only if BUSY is still 0 some ticks after it was taken.
9. May not work: byte work in the header (8 instructions of 10 allowed), an answer without data while a load is half done (its check must not land in the load buffer: own 4-byte buffer), 24 bytes each way within 20 us.
10. May not work: a wire that stays low for long must not hold back commands: BUSY ends 4 us after the last change, not when the wire is high again; the late flags of both harts must stay 0.

## Runs

- First run of the frozen tests: started 2026-12-26T03:31:52Z, ended 2026-12-26T03:56:42Z: 8 of 8 pass, so the first run is also the first full pass (log out/1226T033152Z_sim_test_inv_w2.log, program sha256 d6185f68648eff22).
- After that run only one comment of the program changed (line 32; the first version is notes/first_run_inv_w2.pe). The delivered file, sha256 454a58974236c49c, was run again from 2026-12-26T05:04:24Z to 2026-12-26T05:25:18Z: 8 of 8 pass (log out/1226T050424Z_sim_test_inv_w2.log).

## Planted faults: what I expect, written 2026-12-26T03:45:10Z, before any of them has run

1. bugs/zero_at_end.pe: the count starts at the end of the exchange with the kind 1 request instead of at its start change. Must be noticed by test_counts_and_shifted_changes (R11: the first request there lasts 3.5 steps, with the answer about 4), and very likely by test_random (R11 or R12). In test_examples and test_wrong_length_and_low_end the exchange lasts only 1 to 1.5 steps, so they may or may not notice it.
2. bugs/check_in_load.pe: the answer without data is built in the load buffer, so its check overwrites the first byte of a load that is half done. Must be noticed by test_slow_and_early_computer (request 4: R8, wrong first byte) and by test_random (the first request after an interrupted load). The other six should pass.
3. bugs/late_sample.pe: the level in the header is read 720 to 760 ns after a middle change. Right for exact changes, too late for one that comes 60 ns early (740 ns). Must be noticed by test_counts_and_shifted_changes at request 2 (all changes early: no answer, R3 or R6) and by test_random. The other six use exact changes and should pass.

## Extra tests (extra/test_extra_w2.py)

- First run, log out/1226T034118Z_sim_test_extra_w2.log, program sha256 d6185f68648eff22: 5 of 6 pass. The sixth, test_load_ends_at_the_start_change, stopped at an assertion about its own arithmetic (the transfer began off the clock grid, 20 ns), before it judged the chip; it now measures the moment instead. Its next run is below.
- Second run of that test, started 2026-12-26T04:50:52Z (log out/1226T045052Z_sim_test_extra_w2_test_load_ends_at_the_start_change.log, program sha256 454a58974236c49c): passes. The last byte of a load came up to 0.9 us before or after a start change, 46 steps of 40 ns at odd phases. The earliest start change that got the new data came 540 ns after the last SCK rise; at 894 ns, the last point of the sweep, it was once still held back for the next answer, which section 7 allows. No answer had a part of a load, and none had data that came after its start change.
- Longest way to an answer (24 loaded bytes, 7 rotations of the check): answers start 14.64 to 15.47 us after the last change of the request (8 to 20 allowed), every change of the answers exactly on the table (0 ns off).
- Count: FFFF is reached and stays (the computer stops the chip and writes the two count bytes, since 6.5 s are too long to simulate). A wire low for 12 ms holds back no command. A start bit 3.9 us after a rise is ignored, one 4.4 us after it is answered. 220 random exchanges with pauses of 0.9 ms pass.

## Static deadline check (./run petime)

- UNDECIDED: 11 of the 12 twait of hart 0 are always in time, for the one before the answer the tool cannot bound two loops (rotations of the check, bytes of the answer). With both at their largest value as constants (7 and 24) it says PASS; the way there takes 237 instructions, 239 fit (PASS at a period of 238, VIOLATION at 237; the copies with the constants are extra/try/v3_*.pe, the result for the delivered file is out/petime_final.txt).
- Hart 1 has no twait. Its tick generator must be served once in 50 us; its code has 119 words and no loop inside the main loop, so one turn takes less than 4.8 us.

## Planted faults: what happened

- bugs/check_in_load.pe (log out/1226T035650Z_sim_test_inv_w2.log): 6 of 8 pass. test_slow_and_early_computer fails at request 3, "R8: ... has kind and payload 81 EE 75 F6 ..., wanted 81 CC 75 F6 ...", and test_random at request 5, "R15 or R8: ... 81 80 DF ..., wanted 81 2E DF ...": in both only the first data byte is wrong. As expected (it is request 3 of the first test, not 4).
- bugs/late_sample.pe (log out/1226T042820Z_sim_test_inv_w2.log): 0 of 8 pass. test_counts_and_shifted_changes fails at request 2 (changes early, "R3 or R6: no answer") and test_random at request 1 ("R3 or R6: no answer"), as expected. But the other six fail too, with exact changes: my expectation for them was wrong. Four of them get no answer to a good request, test_wrong_check_and_kind gets E2 01 instead of E2 03, test_too_long E2 05 instead of E2 02. Reason (calculated with extra/rx_margin.py, not measured in the chip): the program starts to wait for the next middle change only three instructions after the sample, here 840 ns after the middle change that it has noticed. So it also notices an exact change (800 ns) late, the delay adds up from bit to bit, and after a few bits a sample lies behind the next middle change: a bit is lost. With the right value the wait starts at 680 ns; the same calculation finds no wrong header up to +-100 ns (+-60 ns allowed).
- bugs/zero_at_end.pe (log out/1226T042931Z_sim_test_inv_w2.log): 3 of 8 pass. As expected, test_counts_and_shifted_changes fails at request 2 ("R11: ... has count 49, wanted 53 or one step beside it") and test_random at request 5 ("R14 or R12: ... 102, wanted 104 ..."). test_wrong_length_and_low_end, which I had left open, fails at request 11 (254, wanted 256). Two more notice it that I had not named: test_too_long (request 5: 161, wanted 164) and test_slow_and_early_computer (request 2: 50, wanted 54); their first kind 1 request is long. test_examples does not notice it: there the exchange is so short that the count stays within the step that is allowed.
- After these runs the copies got the corrected comment of line 32 too, so that each of them differs from the delivered file in exactly one line (sha256 before and after: check_in_load b21f30647235d2f3, 75ba77e009418b01; late_sample 342bfc34468f4c45, 3201dea98ad2ec0e; zero_at_end 6ed05c79d792918e, 1862730286222bf4). Each was then run again with the test that I had named for it, and it failed with the same message as before: zero_at_end with test_counts_and_shifted_changes (out/1226T052749Z_...), late_sample with the same test (out/1226T052852Z_...), check_in_load with test_slow_and_early_computer (out/1226T053007Z_...).

## The slower four-state simulator (./run slow)

- All eight frozen tests pass there too, on the delivered file (sha256 454a58974236c49c), each test in a run of its own, from 2026-12-26T04:59:13Z to 2026-12-26T06:21:46Z (logs out/*_slow_test_inv_w2_test_*.log).

## At the end

- **Words used:** 323 of the 1024 of core 0 (hart 0: 204, hart 1: 119). No program for core 1.
- **Harts used:** 2, harts 0 and 1 of core 0.
- **Parts of the chip used:** P0 as input and P1 as output; the timer of hart 0 (tset, tsetr, twait, waitp.to); shin and shout; the CRC unit of hart 0 with polynomial 0x80 for the check of the request; the tick generator for hart 1 (50 us); the shared memory (flags, frame buffers, 256 bytes in page 1 as a ring for reports); the byte queues to and from the computer. Not used: core 1, the Protocol Block, the capture, the launcher, the delay lines, the general outputs.
- **What was hard:**
  1. The zero point is known only when the request has been judged, for the longest one 0.35 ms after its start change, and hart 1 hears of it at the end of the exchange, after up to 0.7 ms. Hart 1 therefore counts half steps from every start change and takes that number over when hart 0 says that the request was good and of kind 1.
  2. A load against a start change. A byte is used one turn after it was taken, and only if no exchange has begun by then; and the answer without data needs its own four bytes, because the load buffer may be half full.
  3. The time from the end of a request to its answer: check, count, up to 24 bytes and the check of the answer take up to 237 instructions, 239 fit. The answer starts about 15 us after the last change, 20 are allowed.
  4. Seeing that the time limit after a sample is not the next middle change but three instructions before it (my third fault showed it: I had expected it to be milder).
- **What does not work, or was not shown:**
  1. No frozen test fails and I know of no rule of the specification that the program breaks. I found no contradiction between the tests and the specification, so there is no notes/problems.md.
  2. The static deadline check stays UNDECIDED for the delivered file (one twait, see above); only the copies with the largest values as constants get PASS.
  3. If the computer stops reading while more than 255 bytes of reports wait (eight of the longest ones), reports are lost without notice. Section 7 rules that out (10,000 bytes per second or more).
  4. The count follows the clock of the chip; its error is not corrected. The way to 0xFFFF was only simulated from 0xFFF0 on, a value that the computer wrote into the stopped chip, not over the whole 6.5 s.
  5. Everything is simulation of the design; nothing ran on a real chip.
