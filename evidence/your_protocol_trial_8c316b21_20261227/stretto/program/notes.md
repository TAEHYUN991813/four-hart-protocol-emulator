# Stretto on the chip: notes

| Time | What |
|---|---|
| 2026-12-27 08:17:05 | start |
| 08:29:11 | first single test (`test_examples`): failed, the first note came 90 ns early |
| 08:30:19 | first run of all tests to their end: 0 of 10. The answer was set 240 ns earlier still on purpose (330 ns early in all), to read the time of the first note at several phases of t0 |
| 08:33:33 | next run of all tests: 10 of 10, the first time that all passed |
| 08:46:41 | last run, with the final `program.pe`: 10 of 10 |

## Ten lines

1. Core 0 alone, 248 words, two harts, no `program.host`. Hart 0 is the computer side and the receiver: it takes the command, reads the S wires once for each place, checks, reports.
2. Hart 1 alone drives A0 to A3: the call, then each note 7.5 steps after its place. They meet in memory (a ring with one entry for each place, the own bytes) and in one event flag.
3. Both harts find t0 for themselves and run the tick generator with 75 clocks, because a step is 37.5 ticks.
4. At the second silent place hart 0 puts the check byte over own byte L + 1. Hart 1 takes it as any other own byte and knows nothing about the end.
5. Hard: the check of the answer is K(b) x 5^L + D(L) mod 251 and L is known late. Tables of 5x and 64x (64 = 5^7) give it in at most 53 ticks; D(L) is worked out before the call.
6. Margin there: 9.5 ticks by count. With 8 ticks more in hart 0 a subject of 27 bytes still passes, with 12 more its first check digit is wrong.
7. The error of a note is -30 to +29 ns of the 80 allowed, measured at 40 phases of t0. `wrp.h` was needed to centre it. The simulation has no delay of pads and wires.
8. Longest place: 30 of 37 ticks in hart 0, 27 in hart 1 (counted). `petime` says PASS, but it sees only the one `twait` of hart 1 and not the `twait.f`; for those stands the late flag, which every test reads.
9. The next command is taken only 32 us after the end of a subject, so that it cannot overwrite own bytes that are still being sent. The node never calls while it still has more than four bytes of a report.
10. Nothing is known not to work. A command with n = 0 or above 20 is not caught; the text excludes it. No contradiction between text and tests was found, so there is no `problems.md`.

`lab/` has my measurements: a copy of `run` and of `frozen/` with other tests (every length 1 to 32, 144 random frames of three other seeds, the phases, the margin), judged by the same `partner.py`. `frozen/` itself is unchanged.

## Plan before the first line of code
1. Core 0 alone. Hart 0: computer, receiver of the S wires, checks, reports. Hart 1: the only one that drives A0 to A3, call and answer.
2. Both harts see t0 for themselves (waitm.ne) and run a grid of 75 clocks (tfn, twait.f), because 1.5 us is 37.5 ticks.
3. Hart 0 samples S once for each place, about 0.2 us after it: changed = old XOR new, a table gives digit, none, end or chord.
4. It writes one entry for each place into a ring of 16 bytes. Hart 1 reads the entry of place g 6.5 steps after it and changes the wire at 7.5.
5. Own bytes lie in memory before the call. At the end of the subject hart 0 puts the check byte over the own byte that hart 1 takes next, so hart 1 need not know about the end.
6. Checks: K = 5K + b mod 251 with a table of 5x. Answer: K(b) x 5^L + D(L), with D(L) worked out before the call, 5^L by tables of 5x and 64x (64 = 5^7).
7. What may not work: the time from the second silent place to the first check digit (2.4 steps, about 90 instructions for both harts together).
8. What may not work: 37 instructions for a place, when the fourth digit fills a byte.
9. What may not work: the next command must not overwrite own bytes that hart 1 still sends, so hart 0 waits for the end of the frame first.
10. Late flags: stop the tick generator (tfn 0) as soon as a frame is over.
