# notes, inv_t3

Start time (date -u): 2026-12-26 03:19:34 UTC

## Plan (written 2026-12-26 03:29:12 UTC, before the first simulation)

1. Core 0 only, two harts; no Protocol Block, no core 1: a bit is 40 ticks long, so plain pin instructions have enough time.
2. Hart 0 owns CLK, FRM and DO: it takes the bytes of the computer, builds the request, clocks both frames, judges the response, counts the attempts and makes the signs. One owner, so a sign can never meet a frame.
3. Edges: each one follows a twait whose period is set again at the edge before (20 ticks low, 20 high, 100 between bytes, 50 at the start, 40 at the end), so branches in between do not move an edge.
4. The hart timer also holds "FRM may fall from now on": 150 us after an FRM rise or after the 120 us call deadline, 5.4 us after a sign. Hart 0 waits for it with waite (no late flag), not with twait.
5. The tick generator of hart 0 makes the 1000 us of the signs (N = 50000 clocks): started again at every FRM rise, stopped while FRM is low, polled while hart 0 waits for a byte.
6. Check: the CRC unit with the register left aligned (0x86D0, start 0xFFF0), fed one bit at a time from bit 0; the four plus eight check bits go in after that and must leave 0.
7. Hart 1 looks at FRM and DI every 1 us: 3 to 7 low looks in a row, all with FRM high, are a sign; the same looks count the 3500 us of FRM-high time.
8. Hart 1 also hands the reports to the computer, without ever waiting: hart 0 puts whole reports with their length into a 256-byte ring (page 1); 4C goes out only between two of them.
9. A new command is read only when the ring is empty, so request, response and reports can never overwrite each other; the four bytes of the input queue wait meanwhile.
10. What may not work: the 25 ticks of a hart 1 step are nearly full (late flag); a tick of the generator during a long frame would set the late flag too; a DI pulse that ends within 1 us of an FRM fall is dropped; a report that is slow to leave delays the next command.
first run started: 2026-12-26 03:31:54 UTC
first run (started 03:31:54, version 1, 361 words): both_examples passed; stopped by me at 03:37:28 because it ran at nice 19 on a busy core (1 ms simulated per minute). ./run is called directly from now on (it sets core and nice 15 itself).

## Runs

- 03:36: while the first run went on I changed one thing (version 2, 373 words): hart 0 also stores the level of DI at each FRM fall, so that hart 1 can tell whether a pulse ended just before the fall (counts) or was cut by it (does not). This removes the 1 us gap of point 10 of the plan. No frozen test asked for it.
- second run (started 03:37:28, version 2, all 11 frozen tests in one go): 11 of 11 pass, no late flag. Finished 2026-12-26 03:50:42 UTC = time of the first full pass. Log out/1226T033728Z_sim_test_inv_t3.log. No frozen test has failed at any time.
- ./run petime (version 1): hart 1 PASS with margin 0; hart 0 UNDECIDED only because of the state budget, the 9 twaits that it reached are all in time (least margin 10 ticks).

## Planted faults: predictions, written 2026-12-26 03:50:58 UTC, before any of the copies ran

1. bugs/bug1_s_kept.pe: a reset does not return S to 0. Should be noticed by wrong_responses only (command 4: a command failed with S = 1 before), as R7. Everywhere else S is 0 already when a reset comes.
2. bugs/bug2_timer_in_frames.pe: the timer for the partner's sign goes on while FRM is low. Should be noticed by four_failures and bad_commands (many frames between the last zero of the timer and 4C), as R19: 4C too early.
3. bugs/bug3_patience.pe: the node waits only 116 us for a call. Should be noticed by times_of_the_call only (call 118.95 after the FRM rise), as R8.
- 03:50:58: one more ./run was started by mistake and killed after 1 s, before its simulator began (only the model run was going beside it, so there were never more than two). Its empty log and its temporary folder under /dev/shm/inv5_tmp are removed; to find that folder I listed the names of the inv_t3.* folders there. I did not look into any of them.
- petime for version 2, 04:00 UTC: hart 1 alone (extra/hart1_only.pe) PASS, margin 0 ticks; hart 0 without its parts that hold no twait (extra/hart0_edges.pe) PASS, all 9 twaits in time, margin 10 ticks. The whole file stays UNDECIDED (state budget).
- 04:06:28: the frozen tests on the four-state simulator (./run slow, started 03:58:52) stopped by me during both_examples: too slow on the shared core, and the planted faults need the time. It has no result.
- 04:08:03, correction: "No frozen test asked for it" (03:36, above) is not checked. Version 1 ran only both_examples (pass) before I stopped it; it never went through all tests, so I do not know whether a frozen test needs the change.
- my extra tests on the frozen node model (./run model test_more_inv_t3, 03:40 to 03:58, no chip in it): the ten sign tests and longest_with_m_and_a_stopped_computer pass. everything_1 had simulated 35 ms without an error when I stopped the simulator to free the slot; the three FAIL lines of that log come from the stop.
- 04:06:29: faulty copy 2 started beside copy 1 (03:51:40).

## Planted faults: what happened

1. bugs/bug1_s_kept.pe (03:51:40 to 04:42:55, out/1226T035140Z_sim_test_inv_t3.log): 10 of 11 pass. wrong_responses fails: "R7: S: CTL is 80, the text wants 00 (request 00 01 04 0E DE)" at 33080.88 us. As predicted: that test only, and R7.
2. bugs/bug2_timer_in_frames.pe (04:06:29 to 04:51:48, out/1226T040629Z_sim_test_inv_t3.log): 8 of 11 pass. four_failures, shortest_and_longest and bad_commands fail, all with "R19: 4C came, but the node's timer for the partner's sign is not at 3400". Predicted: four_failures and bad_commands with R19. Not predicted: shortest_and_longest, whose long frames also let the wrong timer run ahead.
- not by me: the file run was changed at 03:38:58 UTC (it now uses core 11 and nice 19). The files in frozen/ are unchanged since before the start.
3. bugs/bug3_patience.pe (04:43:16 to 05:15:46, out/1226T044316Z_sim_test_inv_t3.log): 10 of 11 pass. times_of_the_call fails: "R8: FRM has not fallen 10 after the partner's call, which came 119.0 us after the FRM rise" at 15222.63 us. As predicted: that test only, and R8.

## Control for the change from version 1 to version 2

- 05:15:58: extra/v1_inv_t3.pe on my test sign_ends_0_1 (the partner's only sign ends 0.1 us before an FRM fall). Prediction: it fails, because version 1 drops that sign and reports 4C too early. Version 2 passes the same test (out/1226T045204Z_sim_test_more_inv_t3.log).
- result: version 1 fails with "R19: 4C came, but the node's timer for the partner's sign is not at 3400" at 5535.38 us (out/1226T051558Z_sim_test_more_inv_t3_sign_ends_0_1.log). As predicted: the change mends a real fault of version 1.
- my extra tests on the chip, final program (04:52:04 to 05:26:36, out/1226T045204Z_sim_test_more_inv_t3.log): 11 of 11 pass (ten signs that end or are cut within 1.5 us of an FRM fall; 64 bytes both ways with M = 1 and a computer that stops for 9 ms).
- random tests on the chip, four rounds each (a shorter form of everything_N in extra/): seed 1 passes (12 frames, 11 ms simulated, out/1226T051931Z_sim_test_more_inv_t3_everything_1.log); seed 2 passes (6 frames, 15 ms simulated, out/1226T052643Z_sim_test_more_inv_t3_everything_2.log).
- both_examples on the four-state simulator (./run slow, finished 05:35:01, out/1226T052824Z_slow_test_inv_t3_both_examples.log): passes, with the same end time as on the fast one.

## Closing

- Program: firmware/inv_t3.pe, not changed since 03:36:36 UTC. No firmware/inv_t3_core1.pe.
- Words used: 373 of the 1024 of core 0 (hart 0: 303, hart 1: 70).
- Harts used: 2, both of core 0. Core 1 is not used.
- Parts of the chip used: the timer of each hart (tset, twait, waite, waitp.to), the tick generator of hart 0 (1000 us between signs), the CRC unit, single pin instructions (low, high, shout, shin), one level of call, page 0 of the data memory for state and the request, page 1 as a ring of reports, the host queues with their non-blocking forms.
- Not used: the Protocol Block, the capture memory, core 1.
- What was hard:
  1. Everything that runs at the same time as a frame: the timer for the partner's sign, 4C and the reports go on while hart 0 is bound to the edges. That is why hart 1 exists; its 1 us turn has no spare tick on its longest path (petime margin 0).
  2. Telling a sign of the partner from a call and from a pulse that an FRM fall cuts. One look per us cannot order two edges that are less than 1 us apart, so hart 0 has to store DI at each FRM fall. Version 1 did not and lost such a sign.
  3. The start limits of a command (at most 200 us after its last byte or the last report): the next command is read only when all reports have left, so nothing needs a second buffer.
  4. Simulation time: 80 ms of bus time take 13 to 50 minutes on this shared computer.
- What does not work: I know of nothing in the specification that fails. What I did not show:
  1. petime does not finish on the whole file (UNDECIDED, state budget). Hart 1 alone and the parts of hart 0 that hold a twait pass.
  2. A changed hart 1 has no room: one more instruction on its longest path makes it late.
  3. The random tests ran only in the short form on the chip, and only both_examples ran on the four-state simulator.
