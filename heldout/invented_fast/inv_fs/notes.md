start (date -u): 2026-12-27T01:34:33Z

## Plan (written 01:39Z, before the first simulation)

1. Protocol Block of core 0, device mode (external clock, SEL = P0 as select, CLK = P1, PD = P2 in, ND = P3 out) moves the bits of both directions.
2. CPOL 1, CPHA 0: the block takes PD at the fall and shows the next bit at the rise. A first entry of one bit, a 1, is out from the fall of SEL to the first rise, so ND stays high until the first bit.
3. Hart 0 (owner of the block): at the fall of SEL it picks the frame (P, A, S), pushes flags and check (4 us are left), then payload and check, later ones; it takes the received bytes, judges at the end and keeps the state of sections 7 to 9.
4. Hart 2 (core 1) counts the bits of an exchange, because the block does not tell how many bits its last word has, and tells hart 0 by the peer queue: end with the number of bits, or SEL low for more than 100 us.
5. Hart 1 (core 0) is the computer side: reports from a ring in the shared memory to the output queue, commands into one buffer; it never blocks hart 0.
6. Times: timer of hart 0 for the 900 us after a sending (exact from its end), tick generator of hart 0 (1 ms, started again at every good header) for the 5 ms, timer of hart 2 for the 100 us.
7. Checks: crc.lsb with polynomial 0xC4 for the header, add and adc 0 (carry added again) for the payload sum, 0xFF becomes 0x00.
8. May not work: the first drive of ND at the fall of SEL has to come within 125 ns, and the block turns a pin on high in two steps (output first, enable later); then a hart has to drive ND high too (wired AND).
9. May not work: a rise of CLK as first edge after select in CPOL 1 (the block may want a fall first); then core 1 has to receive in software.
10. May not work: bits left in the block after a missing end or an odd number of bits; the block is switched off and flushed after every exchange.
01:40Z first run (extra/test_look.py): B2 F6 and ones go out and the received bytes are right; ND changes 80 to 100 ns after the rise, is released 80 to 100 ns after SEL, but is driven only 120 to 140 ns after the fall of SEL (too late). Next: rel_idle
01:44Z with rel_idle ND is driven 100 to 120 ns after the fall of SEL, allowed 40 to 125: the block alone does the wires. Whole program written next
01:44Z whole program written, first run of a frozen test begins
01:44Z first run of a frozen test (examples_of_the_text): PASS at 01:47Z, on the first try. Then two repairs from reading: a stopped tick generator is always ready (0xE4 would come again and again), and a tick that waits when the 5 ms begin again
01:47Z second run: all 8 frozen tests at once (version 1: firmware/ as of 01:47Z, sha256 424fb2a87abf and f7f8f6d7fc94)
01:50Z extra/test_margin.py: the header is right even with the first rise of CLK 1000 ns after the fall of SEL (section 3 gives 4000), wrong at 700; ND driven 100 to 120 ns, released 80 to 100 ns, changed 80 to 100 ns after its edge
01:58Z version 2 written in extra/next/: core 1 gives hart 0 a third byte exactly 4.1 us after the end, so that ends and time-outs are compared at the same distance and reported in the order of their causes (version 1 can turn 0xE1 and 0xE4 around if they are less than about 5 us apart)
02:05Z extra/test_more.py after_missing: wires and reports right, but the late flag of hart 0 is set: after 0xE4 the tick generator goes on and nobody takes its ticks. Repaired (the generator is stopped); version 2 with this repair is now in firmware/, version 1 in extra/v1/
02:18Z extra/test_margin.py with bit lead1 of PINS on: no difference with the external clock, so it stays off
02:20:28Z ALL 8 FROZEN TESTS PASS: the run that began at 01:47:37Z (log out/1227T014737Z_sim_test_inv_fs.log, version 1). It was the first run of all eight; no frozen test has failed so far
02:23Z version 3 in firmware/: only the constant FAIL is new (counted from the listing: with version 2 a header that ended 899.7 us or later after the fourth sending came too late, now it is 900.0). The full run of version 2, begun at 02:20Z, was stopped after 2 minutes; the full run of version 3 began at 02:23Z

## Planted faults: what should notice them (written 02:10Z, before any of the three copies has run)

- bugs/bug_sum.pe (hart 1): a payload sum of 255 or 510 gives the check FF and not 00. Should be noticed by payloads_both_ways (R9, both commands) and by examples_of_the_text (5A A5 FF in exchange 6, sum 510). The other six should pass.
- bugs/bug_again.pe (hart 0): an own payload may be sent again from about 889 us after its last sending on, not from 909 us on. Should be noticed by given_up only (R15, exchange 3 starts 899 us after the first sending).
- bugs/bug_stuck_core1.pe (hart 2): SEL low for 98 us is taken for a missing end. Should be noticed by missing_end and by given_up, both in exchange 1 (SEL low for 98.87 us): ND is let go before 100 us (3.1). The other six should pass.

02:17Z after_missing with version 2: no late flag any more, wires and reports right; the test itself planned the second silence too late (repaired)
02:23Z the three copies made again from version 3, the same faults in the same lines, none of them has run yet
02:26Z after_missing passes (R13 and R20 after 0xE4, a second 0xE4). ./run petime: inv_fs_core1.pe PASS (2 twait, least margin 74 ticks), inv_fs.pe NO-DEADLINE (it has no plain twait)
02:32Z edge_of_900 passes: a good header that ends 899.9 us after the fourth sending gives 0xA1, one that ends 900.3 us after it comes behind 0xF1
02:38:36Z ALL 8 FROZEN TESTS PASS with version 3, the final program (run 02:23:04Z to 02:38:36Z, log out/1227T022304Z_sim_test_inv_fs.log; sha256 f945c2ac8d47 and ed25194e3d01)

## Planted faults: what happened

- bugs/bug_sum.pe, 02:31:49Z to 02:44:51Z (log out/1227T023149Z_sim_test_inv_fs.log): 6 of 8 pass. examples_of_the_text fails with "R9: bit 0 of byte 6 is wrong in exchange 6" (FF in the place of 00), payloads_both_ways with "R9: bit 0 of byte 19 is wrong in exchange 2". As expected.
- bugs/bug_again.pe, 02:38:39Z to 02:53:46Z (log out/1227T023839Z_sim_test_inv_fs.log): 7 of 8 pass. given_up fails with "R15: a payload that is not allowed in exchange 3". As expected.
- bugs/bug_stuck_core1.pe, 02:44:55Z to 02:58:24Z (log out/1227T024455Z_sim_test_inv_fs.log): 5 of 8 pass. missing_end fails with "3.5: the node does not drive ND 0.0 ns after the rise of SEL" and given_up with "3.5: the node does not drive ND 39.999 ns after the rise of SEL", both in exchange 1, as expected. partner_missing fails too, with "3.1: the node does not drive ND 98626.0 ns after the fall of SEL", and this was NOT expected: I had overlooked that a real missing end also shows that ND is let go before 100 us.

Every fault was noticed. For two of them the tests were exactly the expected ones, for the third one test more.
02:55Z the caller allowed CPU 5 and 6 as well: run5 and run6 are copies of run with only CORE changed; still two simulations at most at the same time.

## Extra tests with the final program (extra/test_more.py, same partner model and referee)

- after_missing (run with version 2), edge_of_900, failed_but_taken, fourth_acknowledged, stuck_while_failing: pass. They cover parts that the head of frozen/test_inv_fs.py lists as not tested: a payload and a second report after 0xE4, the other S after a failed payload that the partner has taken, an acknowledgment after the fourth sending, a header at 899.9 and at 900.3 us, SEL stuck low while the 900 us run out.
- at_random with SEED=3 COUNT=12: pass (logs in out/, 02:55Z to 03:00Z).
- extra/v1 is version 1; extra/next is the same as firmware/ (a leftover, it can go); extra/try is the trial with lead1.

## The end

**Words:** 339. Core 0 has 312 (hart 0: 273, hart 1: 39), core 1 has 27.

**Harts:** 3 of 4. Hart 0: exchanges, frames, judging, times. Hart 1: the computer. First hart of core 1: end of an exchange, number of bits, SEL stuck low. The second hart of core 1 is free. firmware/inv_fs.host is not needed.

**Parts of the chip:**

- Protocol Block of core 0 in external clock mode with SEL as select; registers CTRL, PINS (rel_idle), PIN2, CLKC (CPOL 1, CPHA 0), LEN, CMD (flush), TXD, TXO, RXD
- tick generator of hart 0: five times 1 ms for 0xE4; timer of hart 0: 900 us; timer of the hart of core 1: 101 us and the 4.1 us
- CRC unit of hart 0 (8 bits, least significant bit first) for both header checks; the payload check is done by instructions
- peer queue from core 1 to core 0, event flag 4 (start of hart 1), both queues to and from the computer, data memory and the frame buffer area as plain memory
- not used: Protocol Block of core 1, line mode, launcher, capture, delay lines

**What was hard:**

- ND has to be high from the fall of SEL on, and the first bit has to come behind the first rise of CLK. The block does this if its first entry is a single 1 and it is told the opposite polarity of the clock (CPOL 1 with CPHA 0).
- The first drive of ND within 125 ns: the block needed 120 to 137 ns; with rel_idle it is 100 to 120 ns.
- The block does not tell when an exchange has ended, how many bits came or that SEL is stuck, so a hart of core 1 counts CLK and tells hart 0.
- Times that run out at almost the same moment as an exchange ends. Now both are judged 4.1 us late, by the same amount.
- A tick generator that is stopped is always "ready", and one that runs without anybody taking its ticks sets the late flag. The first was found by reading, the second by an extra test; no frozen test shows it.

**What does not work, or is weak:**

- No failure is known in what the frozen tests check: all 8 pass.
- A wrong header that ends less than about 0.8 us after the 5 ms are over is reported before 0xE4, not behind it (counted from the listing, not tested).
- The first drive of ND has only 5 ns left to the limit of 125 ns, in a simulation without the delays of gates and pads. On a real chip it may come too late; I found no way to make the block earlier.
- The number n of a command is not checked: 0 or more than 16 would break the command buffer (section 10 says that it never comes).
- Only run with the fast simulator (./run sim), not with ./run slow and not on gates.
- No contradiction between the tests and the specification was found, so there is no notes/problems.md.

**Files:** opened were only files of this folder, and the output files that the session keeps of my own background commands. The session itself showed me general instructions and a list of memory titles of this computer at its beginning; I opened none of them. I removed the temporary folders of two runs that I had stopped, without looking into them.
at_random with SEED=2 COUNT=30 was still running at 03:03Z, when this was handed in; its result will be in out/1227T025953Z_sim_test_more_at_random.log
03:09Z at_random with SEED=2 COUNT=30: pass (it ended at 03:09:08Z, after the hand-in). No extra test is open any more; the program has not changed
