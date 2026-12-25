<!-- English summary of the registration in this folder, written 2026-12-25 after the results; the stamped Korean original is unchanged and is the record -->
# Summary: PREREG_known_answer.md

**What was registered** (2026-12-25 00:25, time stamp 00:25:19, before the first sealed trial): the host, an STM32G474 with our own firmware, draws a bit length T (128 to 256 ticks of 6.944 ns) and a read instant S from its hardware random number generator, puts them with 12 random bytes in a 16-byte envelope and prints the SHA-256 of the envelope. The chip searches both ends of the host's sampling window without being told. The PC writes its estimate, and only then is the envelope opened. One envelope in 16, also at random, holds a false setting whose S differs by at least 24 ticks (167 ns); the judge compares with the envelope, so these must come out as "does not fit".

**The rule:** lo = RHO (S - T) + c_lo and hi = RHO S + c_hi, in chip clocks, with RHO = 50/144 (the ratio of the two crystals). The constants c_lo and c_hi are measured on 64 open settings before the first sealed trial; nothing else is fitted.

**Left out, and said so:** read instants from 28 ns before to 69 ns after the host's own SCK rise. In the development runs the rise pushes the slowly rising data wire of our setup over its threshold, so a bit sent late is still read and the late end of the window does not follow S. The second test (`../../board_known_answer_zone_c16c4d8b_20261225`) hides settings only there.

**Criteria for `KA_JUDGE AGREES`:** at least 5,000 sealed trials with at least 156 false envelopes; every seal opens and every trial is in the order seal, chip, estimate, envelope; the chip's list of the positions that work equals the host's in every trial; every true envelope has both ends within 2.5 clocks (50 ns) of the rule and no false one has; at most 0.1 % unreadable; both slopes within 1 % of 1.

**Seen before the registration:** three development runs with open settings only. The limit of 2.5 clocks was chosen after the third (4,000 trials, largest distance 1.76 clocks); a limit of 1.5 clocks, written down from the simulation alone and never registered, would have failed 4 of them.

**Verdict** (`../summary.md`): `KA_JUDGE AGREES`. 10,000 sealed trials, 9,388 of 9,388 true envelopes fit, 612 of 612 false ones do not. No addendum; one run.

**What it cannot say:** the absolute delay (the two constants come from open settings), anything about a made chip (it is an FPGA emulation), or anything about another board, host or wiring.
