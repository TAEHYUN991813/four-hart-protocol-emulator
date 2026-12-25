<!-- English summary of the registration in this folder, written 2026-12-25 after the results; the stamped Korean original is unchanged and is the record -->
# Summary: PREREG_known_answer_zone.md

**What was registered** (2026-12-25 01:17, time stamp 01:19:01, before any board run of this test): the first sealed test (`../../board_known_answer_c16c4d8b_20261225`) again, with the hidden settings drawn only from the read instants that the first one left out: from 28 ns before to 69 ns after the host's own SCK rise (-8 ≤ 2S - T ≤ 20 ticks, 1,871 settings), where an ordinary SPI host reads. Host, wiring, bit, chip firmware and the course of a trial are unchanged; the document lists every line of the tools that changed.

**The questions:** does the early end of the window still follow the hidden setting there, and is it only the late end that comes late?

**Criteria for `KA_JUDGE AGREES`:** at least 4,995 sealed trials with at least 156 false envelopes; every seal opens, in order; the chip's list of the positions that work equals the host's in every trial; every true envelope has its early end within 2.5 clocks of the rule and its late end from 2.5 clocks before to 4.5 clocks after it, and no false one has; at most 0.1 % unreadable; the slope of the early end within 1 % of 1. The slope of the late end is only measured.

**Where the limit of 4.5 clocks comes from:** 260 open settings of the first test's development runs (largest 3.66 clocks). The limit first named was 4.0; it was changed before the time stamp, after looking at those runs, and the document says so.

**Registered measure:** the read instant from the early end, with the bit length taken as known, over the true envelopes; the signed mean, the mean of the absolute value and the largest are all given.

**Verdict** (`../summary.md`): `KA_JUDGE AGREES`. 5,000 sealed trials, 4,657 of 4,657 true envelopes fit, 343 of 343 false ones do not. With the limit at 4.0 clocks it would have been `DIFFERS` (two true envelopes above 4.0, largest 4.27). Two predictions not used by the judge missed: the read instant from the late end was 25.0 ns late on average (predicted 27 to 31) and 85.3 ns at most (predicted 70 to 75). No addendum; one run.

**What it cannot say:** why the late end comes late, the absolute delay, or anything about a made chip (it is an FPGA emulation) or about another board, host or wiring.
