# inv_q1: notes

Start: Sat Dec 26 03:19:33 UTC 2026

## Plan (written Sat Dec 26 03:29:58 UTC 2026, before the first simulation)

1. Core 0 only, two harts. Hart 0 owns the five wires: it receives, judges, answers and keeps every time limit. Hart 1 owns the computer: it hands reports over and takes commands.
2. Hart 0 sleeps on the wires with waitm / waitm.ne and lets the hart timer end a wait (.to). One timer unit for all: tpre 4 = 0.64 us, so 50 us, 100 us and 2.4 ms all fit in one tset. No twait at all, so no hart can be late.
3. Output bits stay 0 for ever; a wire is pulled low with its enable bit only (woe for D0 to D3, low / rel for A): the node cannot drive high.
4. Received bytes go to page 0 of the shared SRAM in the order of the wires. At the end of a good request four column pointers put them into the report in the original order; a reply walks the loaded payload with step 4.
5. Reports go through a ring of 256 bytes (page 1). Hart 0 writes a report and then moves the write pointer; hart 1 gives the bytes to the link with txb.nb. The wires never wait for it. A report that does not fit is dropped as a whole.
6. A bad command (85) gets its own small ring with the write pointer of ring 1 as its place in the order, so the two harts need no lock.
7. Hart 1 takes a byte only while no exchange is open and no payload waits (rxb.nb after a look at two bytes in the memory).
8. The reply begins when all five wires were high for 150 us after the end of the frame and the computer has the 81, or at the latest about 440 us after t0; A low after that time is the third fault. The resend uses the same loop.
9. May not work: what tgeth/tgetl read at the end of a period, copying 64 bytes before a new frame can begin (50 us), the one level of call, the few ticks between looking at the D wires and pulling the first one.
10. May not work: hart 1 taking a byte in the moment in which hart 0 opens an exchange (its 85 must not come between 81 and 82), and A low in the pause inside the last 100 us of a frame, which I do not look at.

## Runs

- Program written and assembled (429 words) at about 03:31 UTC; `./run petime`: NO-DEADLINE for both harts, as there is no twait.
- First run of the frozen tests: started 03:31:46 UTC (log out/1226T033146Z_sim_test_inv_q1.log).
- Result of the first run: 10 of 10 frozen tests pass, ended 03:47:49 UTC (80.2 ms simulated, 958 s). First run = first full pass.
- After that, my own tests: extra/test_extra_q1.py, started 03:47:27 UTC, for the places of lines 9 and 10 of the plan that the frozen tests do not look at.
- 04:05 UTC: extra/test_measure_q1.py passes. Measured at the pins with the fastest partner: step 2 after 0.74 to 0.90 us, step 4 after 0.66 to 0.82 us, step 3 after 0.70 us, next step 1 after 0.70 to 1.38 us, from step 1 to step 1 2.40 to 3.08 us. The reply begins 253.6 us after t0 (257.2 us behind a report of 16 bytes), a resend 2975.7 us after t0. At the computer, link included: 82 after 138 us, 83 after 2850 us.
- 05:09:32 UTC: extra/test_extra_q1.py passes, 8 of 8, with the program of the first run unchanged (log out/1226T034727Z_sim_test_extra_q1.log, 149.5 ms simulated). What it adds to the frozen tests:
  - A released 438 us after t0 (the reply begins at 588 to 600 us), 455 us after t0 (fault 04, and the reply comes with the timer), and the same two cases before a resend;
  - an acknowledge before the reply has begun (`82 00`), spikes of 0.2 us on a D wire (`84 03`, and the next frame is right);
  - requests with 12 to 17 and 61 to 63 bytes, replies with 3, 4, 12 to 15 and 61 to 63 bytes, a frame of 300 bytes;
  - a computer that takes nothing: 85 and 84 stay in the order of their causes, 35 bad commands more are taken, then no byte until it takes a report; with a full ring whole reports are lost, none is broken, and the wires go on;
  - a bad command in the moment in which the node opens an exchange, 76 steps of 40 ns: its 85 comes before the 81 or after the 82, both cases seen, never between them;
  - the partner begins in the moment in which the node begins its reply, 50 steps of 20 ns: received 26 times, sent 24 times, never both.
- 05:34:22 to 05:46:30 UTC: test_example_1 also passes with the four-state simulator (`./run slow test_inv_q1 test_example_1`, log out/1226T053422Z_slow_test_inv_q1_test_example_1.log). Only this one test, as it takes 12 minutes.
- About the rules: the command tool saved two long outputs of documents of this folder, and the outputs of the background runs, in its own folders outside; I did not open these copies. At 04:11 UTC I listed the running processes once to see why the runs were slow; this showed the names of other test modules, nothing of their contents. The tool also puts the general rules of the user and an index of notes into my context by itself; I opened none of the files named there.
- The file run was replaced at 03:38:58 UTC, during my first run and not by me; the present one simulates on core 12. Every frozen test has also passed with the present one, in the runs of the planted faults that it does not notice.

## Planted faults (one changed line each)

What I expect, written Sat Dec 26 03:52:36 UTC 2026, before the first of these runs:

| File | The changed line | Test that should notice it | Message that I expect |
|---|---|---|---|
| bugs/bug1_quiet.pe | the wires are ignored for 96 us instead of 101.8 us after a fault and after the start | test_example_1 and test_doubled_wires (they pull a wire low 98 us after the others are high), no other | section 8, and R14: the node pulls A low though it has to ignore the wires |
| bugs/bug2_fifth_send.pe | a repeat after four sends is answered a fifth time | test_acknowledges_repeats_and_new_requests, no other | R17: after four sends a repeat gets no reply, but it pulls D3 low |
| bugs/bug3_second_command.pe | hart 1 takes a second command while a payload waits | test_random_frames (the only one in which the computer sends two commands at once), no other | R21: the payload of the reply is the second one, not the first |

What happened (each run is the whole frozen module, `FW=bugs/<file>.pe ./run sim test_inv_q1`):

- bug1_quiet.pe, 04:05:43 to 04:55:43 UTC, log out/1226T040543Z_sim_test_inv_q1.log: 8 pass, 2 fail, as expected. test_example_1: "section 8: after power-up the node ignores the wires until all five have been high for 100 us, but it pulls A low (seen at 2373.68 us)". test_doubled_wires: "R14: after a fault the node ignores the wires until all five have been high for 100 us, but it pulls A low (seen at 13872.30 us)".
- bug2_fifth_send.pe, 04:55:52 to 05:34:11 UTC, log out/1226T045552Z_sim_test_inv_q1.log: 9 pass, 1 fails, as expected. test_acknowledges_repeats_and_new_requests: "R17: after four sends a repeat gets no reply, but it pulls D3 low (seen at 58009.24 us)".
- bug3_second_command.pe, 05:09:44 to 05:48:34 UTC, log out/1226T050944Z_sim_test_inv_q1.log: 9 pass, 1 fails, as expected. test_random_frames: "R21: the payload of the reply on the wires is CF C1 E2 27 16 68 EC 32 D2, not 38 DC". These nine bytes are the payload of the second command in the order of the wires (I computed both payloads from the seed in the test).

All three faults were noticed by the tests that I had named, and by no other. The line FWLOAD of each log has the checksum of the copy, so the copies did run.

## End (written Sat Dec 26 05:49:46 UTC 2026)

- **Result:** 10 of 10 frozen tests pass. Start 03:19:33 UTC, end of the first full pass 03:47:49 UTC (28 minutes); it was the first run, and the program was not changed after it (sha256 a6f56356acbdcbd8...). The rest of the time went into my own tests and the planted faults. No contradiction between the specification and the tests found, so there is no notes/problems.md.
- **Words used:** 429 of 1024 (hart 0: 354, hart 1: 75).
- **Harts used:** 2 of 4, both on core 0. Hart 0 owns the wires and all times, hart 1 the computer. Core 1 is not used, there is no firmware/inv_q1_core1.pe.
- **Parts of the chip used:** the pins P0 to P4 with their enable bits only; the timer of hart 0 (unit 0.64 us) with the .to forms of waitm and waitp; the shared memory of core 0, 173 bytes of page 0 and all of page 1; the two queues to and from the computer; one event flag, once at the start. Not used: Protocol Block, launcher, tick generator, capture, twait.
- **What was hard:**
  - The begin of the reply. One loop has to look for 150 us of high wires, wait for the computer to take the 81, give way to a frame of the partner, keep the limit of 600 us and find the third fault. Hart 0 has one timer; so the loop counts the 150 us and the timer keeps the limit.
  - The order of the reports without a lock between the two harts: an 85 comes from hart 1, all others from hart 0. Each 85 waits in its own small ring with the place in the report ring that it had at its moment.
  - The moment in which an exchange opens while hart 1 takes a byte: its 85 must not come between 81 and 82. It depends on the order of the stores and on some 20 instructions between them, so I tested it in steps of 40 ns.
  - Eight registers of 8 bits and one level of call: putting the payload back into its order needs four pointers, a counter and the ring pointer at once.
- **What does not work, or is not covered:**
  - A released between about 445.5 and 450 us after t0 of the request: by the text a reply is still possible, my program reports 84 04 and sends the reply with the timer. I tested 438 us (reply) and 455 us (fault), not the times between.
  - The node does not look at A during the 100 us that end a frame: a low on A there does not make the pause longer.
  - In the wait before a reply the wires are read every 0.2 us, and about every 0.5 us while the computer has not taken the 81; a shorter low can be missed.
  - A low on a D wire at rest that is over before the node reads the wires (about half a microsecond) counts as a frame without pulses: 84 03, and a planned reply then waits for the resend timer. The specification does not say what it should be.
  - If the computer takes nothing for long, a report that does not fit into the 255 bytes of the ring is lost as a whole and without a mark, also an 81; the reply on the wires still goes out. After 31 waiting 85 the node takes no more bytes until one report is taken.
  - Only simulated, with ideal edges. No test on a real chip or with real pull-ups, and only one test with the four-state simulator.
