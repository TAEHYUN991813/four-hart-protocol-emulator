# Notes inv_ra (invited protocol, folder f)

- Start: 2026. 12. 26. (토) 03:19:30 UTC
- Read so far: frozen/ (all), read/ BENCH, architecture, isa3, petime, first_protocol, bench files (all); pblock and tickgen only the first pages.
- Slip: my first command (reading TASK.md) and two reading commands (first_protocol, bench files) did not start with taskset; all later ones do.
- Plan written: Sat Dec 26 03:28:14 UTC 2026

## Plan (ten lines, before the first simulation)

1. Core 0 only, two harts, no Protocol Block, launcher, capture or tick generator: the wires are slow (3 us = 75 instructions).
2. Hart 0 is the wire side: waitm.ne on P0 sees any REQ change, tset/twait time ACK and data, wrp/woe move P1 to P5 in one tick.
3. A frame ends when waitm.ne.to runs out 100.4 us after the last REQ or ACK change; the same timer then gives the 2.0 ms of ANSWER and CLOSE.
4. Raw symbols go to the frame buffer (0x20..), counted with saturation; the judging of section 6 runs once, in the 100 us after the end.
5. The answer is built whole (symbols already shifted to P2 to P5) in page 3 before the partner may fetch it; faults 1 and 2 change that image, fault 3 the ACK time of symbol 5.
6. CRC: the CRC unit of hart 0, polynomial and start value left aligned (8070, FFF0), one bit per instruction because bit 0 comes first.
7. Hart 1 is the computer side: it polls the report ring (page 1, 256 bytes, pointer wraps by itself) and rxb.nb in turn, so neither direction can block the other.
8. Shared: a two-flag lock for the ring (52, 42, 4B, 58, 46 from hart 0, 45 from hart 1), a length byte that hands the held payload over, a tagged byte for the armed fault, both sampled at the first REQ change of a push.
9. May not work: 45 must not overtake a 52 or 42 whose frame ended 1 us before the bad byte left the computer (hart 0 must take the lock within 3 us); a 64-byte frame must be judged and answered within 100 us (estimate 50 us).
10. May not work: commands that 4B or 58 sets free may count only 2 ms later (section 8, Q1); first version without it, then added in hart 1, with a test of my own.
- First simulation started: Sat Dec 26 03:31:09 UTC 2026 (487 words, hart 1 at word 402)
- Stopped it at Sat Dec 26 03:35:13 UTC 2026: it ran at nice 19 beside others on core 9 and was slow; test_example_1 had passed. Started again with ./run alone (nice 15).
- Sat Dec 26 03:45:54 UTC 2026: my extra tests on the reference model (./run model test_extra_ra): 45 order, early REQ change and answer deadline pass; test_blocked_counts_later failed there. (Corrected at 04:53:48 UTC: I had written "as expected, the model lets freed commands count at once", but the log shows a mistake of my test, its early POLL came 1.9 ms late (assert 4820.19 < 2911.2 + 500). I repaired the test before run 4 and stopped this run after four of the tests.)
- Noted at Sat Dec 26 03:52:33 UTC 2026: somebody else changed ./run at 03:38:58 UTC, it now uses core 12 and nice 19 (before: core 9, nice 15). I use it as it is.
- ./run petime firmware/inv_ra.pe (final program, 04:28:54 to 04:33:20 UTC): UNDECIDED, exit code 2. Hart 0: 4 twait reached, 4 always in time, least margin 32 ticks, but the search stopped at its limit (state-budget, 400001 states); hart 1 has no twait. The first version gave the same. By hand: between each tset and its twait there is only straight code of at most 20 instructions; the tightest place is data to ACK of symbol 5 (36 ticks, 7 instructions used).
- ./run was changed by somebody else a second time, at 06:10:15 UTC (core 9 and nice 15 again).

## Runs

| Run | Program | Started (UTC) | Ended (UTC) | Result |
|---|---|---|---|---|
| 1 | first version (notes/inv_ra_first_version.pe, 487 words) | 03:31:09 | 03:35:03, stopped by me | test_example_1 passed, then stopped to restart it at a higher priority |
| 2 | the same file | 03:35:13 | 2026-12-26 04:04:29 | **8 of 8 pass, the first full pass** (79.2 ms simulated; 29 min on a core shared with four other simulations) |
| 3 | final program (firmware/inv_ra.pe, 488 words: freed commands count 1.9 ms later, bytes of two symbols in a subroutine, fault 3 centred) | 04:05:01 | 04:50:32 | **8 of 8 pass** (79.3 ms simulated) |
| 4 | the words of the final program (its last changes were comments), my extra tests | 03:45:54 | 04:19:31, stopped by me before the second random talk | 5 of 5 finished tests pass: freed commands count 2 ms later, 45 behind 42 and 58, early REQ change ignored, answer deadline, random talk of 50 frames |
| 5 | final program, my test_measure | 05:17:58 | 05:21:32 | passes. Times on the wires (allowed): pushed ACK 4.76 to 4.96 us (3 to 8); fetched data 4.56 to 4.60 us (3 to 6), all four in the same 40 ns tick; ACK 1.52 to 1.56 us after the data (1 to 2), with the same data 6.16 us after REQ (4 to 8); fault 3 30.08 us (28 to 32); release 111.0 us after the end mark (100 to 150) |
| 6 | the reference model (./run model test_extra_ra test_blocked_counts_later, the repaired test) | 05:21:48 | 05:24:05 | fails: the model lets freed commands count at once, against section 8 (notes/problems.md); my program passes this test in run 4 |
| 7 | final program, my test_talk_2 (random talk, seed 2) | 05:24:44 | 05:49:31 | passes (60.2 ms simulated) |
| 8 | final program, four-state simulator (./run slow), test_example_1 | 05:34:58 | 05:53:18 | passes, at the same simulated time as in run 3 (8794.78 us) |
| 9 | final program, four-state simulator, test_bad_commands | 05:49:48 | 05:53:32 | passes |
| 10 | final program, four-state simulator, test_too_long_data | 05:54:25 | 06:01:17 | passes |
| 11 | final program, four-state simulator, test_slow_partner | 06:01:31 | 06:10:24 | passes |
| 12 | final program, four-state simulator, test_empty_data | 06:10:34 | 06:19:36 | passes |
| 13 | final program, four-state simulator, test_example_2 | 05:54:25 | 06:59:49, stopped by me | **no result**: the core had become too busy. It had reached 16.0 of 18.7 ms without an assertion; the FAIL in the log has no message and comes from my stopping it |

## Planted faults: what should notice them (written Sat Dec 26 04:05:12 UTC 2026, before the first of these runs)

1. bugs/inv_ra_bug_endmark.pe: the REQ change without ACK behind the last symbol does not move the end mark (the timer runs on from the last ACK).
   Expected: test_example_1, at its last frame, whose extra REQ change comes 40 us after the last ACK: R3, D0 released about 71 us after the end mark.
   test_slow_computer has an extra change after 10 us: release 100.7 us after the end mark, still right, but report 46 03 leaves 91 us after it,
   so "before its cause" is possible there, depending on when the computer looks. The other tests (changes after 2 us) should pass.
2. bugs/inv_ra_bug_five.pe: the node gives up after the fifth failed send instead of the fourth.
   Expected: test_four_failed_sends only, R15: the POLL after the fourth failure gets DATA instead of IDLE and there is no 58.
3. bugs/inv_ra_bug_n65.pe: hart 1 takes 53 41 (N = 65) as a good command.
   Expected: test_bad_commands only, R21: the 45 02 for 53 41 is missing, because the bytes behind it are taken as payload.

### What happened

| Copy | Run (UTC) | Tests that failed | Message | As expected? |
|---|---|---|---|---|
| inv_ra_bug_endmark.pe | 04:19:35 to 04:59:48 | 1 of 8: test_example_1 | R3: D0 is released less than 100 us after the end mark of fetched frame 8, IDLE S=1 E=0 | yes; test_slow_computer, which I had called possible, passed |
| inv_ra_bug_five.pe | 04:50:40 to 05:17:41 | 1 of 8: test_four_failed_sends | R18, R15: symbol 1 (H0 low) of fetched frame 16, IDLE S=0 E=1 with fault 2: D3..D0 are 0001, not 0100 | yes: DATA instead of IDLE after the fourth failure |
| inv_ra_bug_n65.pe | 04:59:59 to 05:34:47 | 1 of 8: test_bad_commands | R21, section 8: report 45 02 has not come within 2 ms, until 75515 us | yes |

## End

- **Words used**: 488 of the 1,024 of core 0 (hart 0: words 0 to 383, hart 1: words 384 to 487), all below word 512.
- **Harts used**: 2, both of core 0. No second core, no firmware/inv_ra_core1.pe.
- **Parts of the chip used**: whole-port reads, writes and output enables (rdp, wrp, woe); the pin wait with and without a time limit (waitm.ne, waitm.ne.to);
  the timer of each hart (tset, tsetr, twait; tgeth in hart 1, so that it never stands still); the CRC unit of hart 0; the shared memory (data memory for the
  variables, frame buffer and upper data memory for the received symbols, upper half of page 0 for the held payload, page 1 as report ring, page 3 for the answer); the two host queues (rxb.nb, txb.nb);
  event flag 4 once at the start. Not used: Protocol Block, launcher, capture, tick generators, core 1.
- **What was hard**:
  - The order of the reports: 45 comes from hart 1, everything else from hart 0. A 45 must not pass the reports of a frame that has just ended, hence the
    lock with two flags, where hart 0 has the right of way.
  - Which command counts for which answer (section 8 and Q1): payload and fault are sampled at the first REQ change of the push, and what 4B or 58 sets free
    counts only 1.9 ms later. The reference model does not show this rule (notes/problems.md), so it needed a test of my own.
  - Everything between two frames has to be done in the 100 us between "the frame has ended" and the earliest fetch: CRC, sum, reports and the whole answer.
  - The end mark moves with REQ changes that get no ACK.
  - The simulations: 27 to 45 minutes for one run of the frozen tests on a shared core, so a mistake would have been expensive. The first version passed at once.
- **What does not work, or is not proven**:
  - No failure is known: the frozen tests and my extra tests pass. On the four-state simulator only five of the eight
    frozen tests have passed (runs 8 to 12); test_example_2 was stopped before its end (run 13), test_four_failed_sends and test_slow_computer were not run there.
  - ./run petime gives UNDECIDED, not PASS (its search stops at the state limit); the margins of the four twait are counted by hand.
  - Freed commands count from 1.9 ms on, not exactly 2.0 ms. A command that nothing blocked counts at once, even if it was complete less than 2 ms before the
    first REQ change; the specification wants it only for later answers, but says that a tester never sends one then.
  - The report ring has 256 bytes. If the computer pauses while more than that wait, reports are lost; the specification allows one 52 and one 42 to wait.
  - Rules of this computer: three of my early reading commands had no taskset. Two temporary folders of runs that I had stopped stayed behind in
    /dev/shm/inv5_tmp; I removed exactly these two (inv_ra.WQok and inv_ra.wtuL).
