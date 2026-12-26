# Questions about the text of inv_cd, and the readings that the tests use

The second version of the text answers all six questions. The tests follow it; none is open.

1. **Report 09 of a bad command that came early (section 10).** The 300 us count from its last byte or, if later, from the arrival
   of the report before it. That was the reading before; nothing changed.
2. **Report times (section 10)** are arrivals at the computer. *Changed:* the tests had allowed 60 us more for the way through the
   bench. Now every limit is compared with `pc.got.at` as it stands, also the 5 ms for the whole report. A program has to hand
   over its reports early enough: a byte needs up to 60 us to `pc.got` (BENCH.md).
   One exception: in `slow_computer` the test itself keeps the computer from fetching anything until S + 600 us, so no node can
   be in time. There the first byte may come up to 60 us after the computer goes on.
3. **Power-up (section 9)** is the start of the node's program and counts as a rise. That was the reading before. The tests still
   allow 1 us of doubt, because the bench does not show the start to the clock.
4. **The next command (section 9)** is taken after the report before it has been handed over, not after its arrival. That was the
   reading before, but the limit in the tests was 40 us looser than that. *Changed*, see change 4 of the review.
5. **DATA low before R + 15 us (section 6)** is undefined and untested. No test does it, and none pulls DATA low from R + 100 to
   R + 120 us.
6. **R11** now covers the clock times of the answer and "DATA released". *Changed:* in an answer with LEN above 64 these faults are
   called R11 as well; R13 stays for the number of its pulses and for its report.

# The review

All that it asks for agrees with the text and is done: changes 1 to 5, R22 no longer stays behind after a bad command, waits of
1.4 and 1.5 ms for "without limit", and a wrong node in the self-talk for each of the new limits.

Statements that no test had checked and that are checked now: 03 against 05, 03 against 06 and 04 against 06 in one answer; faults
02 and 03 with more than one data byte (`early_commands`); a bad command with two wrong fields (FAULT with SEED, FAULT with LEN);
LEN 17 in a request and LEN 33 in an answer; reports that arrive too late by less than 60 us; DATA driven high or CLK let go for a
single clock, in every test, by the changes of the chip's outputs.

Left as it is, with the reason:

* **"The node looks at DATA once" after S.** A second look shows only if DATA changes between S + 5 and S + 9.5 us. Then the report
  00 and the error 06 are both right, as the text leaves the moment of the look open. So no test can tell one look from two.
* **What the partner does by itself** (it rejects wrong periods and long lows, waits for 10 us of idle, releases DATA when the node
  stops). No program of the chip can break it.
* **DATA low before R + 15 us and between R + 100 and R + 120 us.** The text calls it untested.
* **"Without limit" beyond 1.5 ms, and the other lengths between 5 and 63.** Each more would cost 1 to 3 ms of the 60 ms.
* **02 against 04, 05 or 06 alone.** 02 is checked against 03 alone and against all the others at once. Only a node without a
  fixed order of its checks could still be wrong there. The three pairs would cost 1.1 ms more.
* **P:385** (the node does not take the bytes of an early command while it waits for ready) cannot fail in the chip tests, as the
  review says. It does no harm.
