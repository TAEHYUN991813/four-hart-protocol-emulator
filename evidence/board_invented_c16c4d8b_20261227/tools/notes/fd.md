<!-- inv_fd 상대 프로그램의 기록: 명세를 어떻게 읽었는지, 목록이 무엇을 덮는지, 첫 실행과 그 뒤에 무엇이 바뀌었는지 -->
# fd: notes of the partner's author

Written from `INTERFACE.md`, `specs/fd/spec.md`, `specs/fd/example.py`, `g474/wires.h`, `g474/console.h` and `sim/README.md`. Nothing else was read.

## 1. Files

| File | What it does |
|---|---|
| `g474/inv_fd.c` | The partner. It makes the edges of SEL, and PD after a transfer, with `play()`. The clocks follow fixed times (first CK rise + k * 1600 ns), either with exact CK high and PD times, or while it looks at ND all the time CK is high. It takes ND right after every CK fall, and notes every change of ND between the clocks and in the pauses with its time |
| `lists/fd.py` | The transfers and the computer's steps. Its header explains the x line |
| `judge/fd.py` | The verdict. The header of `inv_fd.c` explains the r line |

One exchange is one transfer (SEL falling to SEL rising) with what follows from it, or one mistake of the computer (which has no transfer).

## 2. Readings that I chose

| Line of the text | Open point | My reading |
|---|---|---|
| 1 "Pins: SEL P0, CK P1, PD P2, ND P3" | `INTERFACE.md` section 3 wires them otherwise | The wiring of `INTERFACE.md`: ND = W0, CK = W1, PD = W2, SEL = W3 |
| 6 "If SEL is low then, it waits, without any report" | How can a test make this? | My program holds SEL low from its start until the command `new`; the chip starts in this time. The first three transfers come before any SETUP (R2) |
| 7.2 "while at most one 90 and one A0 report wait" | Do E1, E2 and E3 count as well? | Only the 90 reports are kept apart: a request that brings a 90 begins 400 us or more after the SEL rise of another one that did, so that the first has left within its 500 us. The short reports may come behind a waiting 90 |
| 7.1 "A test starts no transfer between sending a command and receiving its report", R21 "A command sent during a transfer" | Which transfer lasts long enough? | Only a missing end: SEL stays low for 9 to 11 ms, the command is sent after its E3, and the next transfer comes after the report |
| 5, R20 "even if a command changes them before it is fetched" | The report of the command must come before 900 us | The computer sends the command as soon as it has the 90; SEL falls after 850 to 895 us. If the computer was slow, the command waits for SEL (7.1) and the answer is still the old one, so the test holds in both cases. The order of the command's report and A0 is free (7.2) |
| 6 "makes no CK edge from 300 to 400 us after SEL fall" | How many clocks may come before and after? | Any number: up to 184 clocks (the last ends 299 us after SEL fell), and up to 64 more from 400.2 us on. The 65th CK rise lets ND go here too (4.2) |
| 6 "The next transfer is normal" | How soon? | After the shortest pause, 50 us (4.1), even while the E3 or a 90 report still waits |
| 4.2 "ND takes a bit 200 to 500 ns after the CK rise" | ND rises through a resistor | A bit that goes low must be seen at 0.64 us at the latest (one look, 0 to 97 ns late); a bit that goes high is only taken at the CK fall. No bit may change before 0.15 us |
| 5 step 2 "looks at ND at any time from 45 us after" | | My program watches ND without a break from the SEL rise on; the judge wants the mark between 6 and 40 us |

## 3. What the lists hold

Every range of the text is used up to its ends in turn, less 50 ns where an edge of the partner may be late: SEL fall to CK 5.08 to 19.93 us, CK fall to SEL rise 2.05 to 19.95 us, PD high 1.05 to 1.95 us, pauses from 50.05 us, the fetch of an answer 50.05 to 899.9 us after the request, the next transfer 1200.1 us after an answer that nobody took, SEL low up to 199.9 us (121 clocks) and from 500.1 us (missing end).

CK: two kinds. Exact clocks have a period of 1600 ns, CK high for 114 to 117 ticks (`play()` adds up to 6: high and low 743 to 854 ns), PD 45 to 51 ticks after the CK rise. With looks at ND, CK is high and low for 107 to 123 ticks, PD changes 0.21 to 0.32 us after the CK rise.

`good`: own requests with the answer fetched by an idle frame (six bytes 00, or any), by a request to another node (one bit away from A, equal to G, or one masked bit away from the group), by a broadcast, a group request or the next own request (chains of 3 and 4); values changed between a request and its answer (R20); addresses to which several lines of section 3 fit; broadcasts and group requests; A = 01 and FE, M = 00, FF, 80, 01 and any; checks 00 (sums 0, 255 to 1785) and FE; answers before the first ANSWER (R19); commands whole, in two pieces with 1, 2 or 8 ms between them, and in any order.

`faults`: about half of the exchanges are right. With n = 100 or more every mistake comes at least five times.

| Mistake | How | The text says |
|---|---|---|
| wrong check | FF for 00, one more or less, sum modulo 256, one flipped bit, any; PD left high | E1, no mark (6) |
| answer, wrong check | the same in the transfer that fetches an answer | the answer, A0, then E1 (6, 7.2) |
| too few clocks | 0, 1, 8, 63, any | E2 n (6) |
| too many clocks | 65, 66, 72, 121, any; the right frame comes first, or last | E2 n (6) |
| answer, too few clocks | 0, 1, 63, any | the last bit (or the mark) stays until 3 to 4.5 us after SEL rise; E2 n, no A0, no repeat (4.2, 6) |
| answer, too many clocks | 65, 66, 121, any | the 65th CK rise lets ND go; E2 n, no A0 (4.2, 6) |
| missing end | 0, 63, 64, 184 or any clocks, then often a whole right frame from 400 us on; sometimes a command while SEL is low; sometimes a broadcast 50 us later | E3, nothing else; the command after SEL rise (6, R21) |
| answer, missing end | the same while an answer is sent | ND let go 300 to 400 us after SEL fall, E3, no A0 (6) |
| answer not taken | no transfer, or the next one 1200.1 us and more after the request | ND let go after 1000 to 1100 us, E4 (5) |
| SETUP with 00 or FF | all four bytes discarded; the next stories bring no SETUP until a request has shown the old values | E5 01 (7.1) |
| unknown command | one to three bytes, sometimes with a right command right behind them | E5 c for each (7.1) |

Not made, because the text leaves the reaction open or forbids it to the partner: SEL low for 200 to 500 us, CK edges 300 to 400 us after SEL fall, a transfer 900 to 1200 us after a marked request, a transfer between a command and its report.

## 4. The judge

- ND at every CK fall must be the answer (or let go); every change of ND outside the clocks must be one that the text wants, at its time: mark, release, release after E3 or E4. Upper limits are widened by 0.13 us (a look comes up to 14 ticks after the change, SEL up to 4 ticks after its time), a rising edge by 0.2 us more.
- The reports are laid beside the right ones in their order. Their times: the two clocks have no common zero, so the judge takes the smallest shift with which no report comes before its cause. A few late reports are only told (`reports_late`), since a held computer explains them; four or more, and more than half of one kind, are a fault of the node.
- A line with `PARTNER:` says that my own program did not keep its times.
- `faulty=a/b`: b exchanges with a wanted mistake, a of them went as the text says.

## 5. Runs

### First complete run (nothing changed before it)

- 27 Dec, 04:58:51 to 04:59:36: `fd good a201 20`, folder `sim/runs/fd_good_a201_20_1227_045851`. `INV fd good PASS exchanges=20 right=20 ... outside=0 mark_us=19.83..19.92 release_us=3.85..3.92`.
- 27 Dec, 04:59:36 to 05:00:20: `fd faults a201 20`, folder `sim/runs/fd_faults_a201_20_1227_045936`, the same files. `INV fd faults PASS exchanges=20 right=20 faulty=10/10 ... outside=0 release_e4_us=1050.23`.

### What was changed after the first runs, and why

Each run folder holds the files with which it was made, so this list can be checked there.

| First run with it | What | Why |
|---|---|---|
| 05:03:54, `faults c302 200` | list: CK high 113 to 117 ticks instead of 111 to 119, PD at most 51 instead of 53 | `WAVES=1` showed that my partner broke the text: CK low 729 ns and high 875 ns (740 to 860 are allowed), PD 410 ns after the CK rise (400). `play()` is up to 6 ticks late, not 4. The chip answered rightly all the same |
| 05:03:54, the same run | list: the exact ends of all ranges in turn, addresses that several lines of section 3 fit, a transfer 50 us after a missing end, 121 and 184 clocks, a right command right behind a wrong one; `inv_fd.c`: up to 184 clocks; judge: how long SEL was low; one and more commands in a row are counted apart | the director's advice after the planted mistakes of ds. A command that comes while SEL is low had never been tested before: the line of the list had the long time in the wrong place (PD high 9 ms late, SEL low only 0.7 ms) |
| 05:12:25, `faults c303 200` with mistake 1 | list: CK high 114 to 117 ticks, SEL fall to CK 5.08 to 19.93 us | in the run of 05:03:54 CK was low for 861 and 862 ns in 18 places (860 are allowed): my partner's side. No reaction of the chip to it |
| 05:28:00, `faults c302 200` | list: a chain of three transfers and a change of values between request and answer (once by SETUP, once by ANSWER) in every list of 100 and more | two wrong nodes of my own ("no mark after an answer transfer", "the answer has the newest address") passed the list `faults c302 200` and failed only in `good` |
| 05:40:19, `good c301 300`; the last version: 05:44:26, `faults c302 200` | `inv_fd.c`: less work between two clocks. Each clock has one byte in memory; what to send is ready in it before the first transfer, what came is written into the same byte. List: one comment | no run had failed. I compiled the program for the core of the microcontroller (with a stand-in for `wires_g474.h`) and counted cycles: the loop with looks at ND had 8 ticks left before the next CK rise, or was 5 ticks late with other compiler settings, and `play()` was called about 55 ticks ahead (45 are needed). Now about 35 ticks are left, and `play()` is called about 70 ticks ahead. These are counts, not measurements. With a made-up clock the old and the new program made the same changes at the same times for four lists |

### The change after the second board run (27 Dec, 09:24 to 09:41)

Only `g474/inv_fd.c` was changed (md5 before `3797af4c...`, after `4b04685b...`). The text, `lists/fd.py` and `judge/fd.py` with its limits are the same as at 06:12.

Why: the second board run failed. The harness author told me the numbers: `good 9677b0cc 20` 0 of 20 right, `faults a318b3bf 20` 4 of 20 right. My program called `play()` only 13 to 23 ticks before the change (45 are needed), and CK was high and low for 116 to 137 ticks in the rows with looks (106 to 124 are allowed). So this was the partner's side, not the chip. The calls of `wires.h` and my own code cost more on the microcontroller than the simulation had charged until then, and in the loop with looks this cost was added to every CK half.

What:

- Both clock loops follow fixed times that are counted from the first CK rise. What the program needs between two changes does not add up any more.
- They wait in the loop itself with `now()`, not with `wait_to()`, `wait_change()` or `play()`. In the last 16 ticks before a change they look at the clock every 5 ticks.
- `lead` in the r line now also holds the time that was left before each CK rise of the exact clocks (45 or more, as for `play()`).
- The early look comes right after the CK rise, the last look 79 ticks after the wanted time of the CK rise.
- ND is watched until 210 ticks before the first CK rise (150 before): the first clock of the exact rows was the one with the shortest lead.

How it was tuned: with the simulation of the harness author that runs the real machine code and counts its clocks (`sim/run.sh` in the working copy `k3`, since 09:30). The first version (09:31:10, `good 9677b0cc 20`) failed there with `lead` 27 and CK 106 to 134; the version of 09:36 broke the text once in the waves (last CK fall to SEL rise 20034 ns, 20000 are allowed; the judge did not see it). The last version passes both lists of the second board run there (runs of 09:39:49 and 09:40:25): `lead` 79, CK 112 to 120 ticks, and no edge of either side outside the text in the waves.

Then the harness author refined that simulation until it showed the board's times for the old program (he told me: `lead` 14 against 13 on the board, CK 115 to 135 against 116 to 137). In it, with `RISE=108,160 SEEN=60,120` and the last version (folders in the working copy `k3`, `sim/runs/`):

| Start | Run | Result |
|---|---|---|
| 09:43:18 | `good d601 300` | PASS, 300 of 300, none of 3196 times outside, `lead` 80, CK 111 to 120 |
| 09:50:55 | `faults d602 200` | PASS, 200 of 200, 100 of 100 mistakes handled as the text says, none of 1279 times outside, `lead` 80, CK 111 to 120 |

In the waves of these two runs, read without any widening, one edge is outside the text, and it is mine: PD goes high 2007 ns after SEL rise in exchange 33 of the good run (1 to 2 us are allowed). The list asks for 1950 ns, and `play()` can put two entries up to 8 ticks further apart than asked. The judge does not look at this edge. I left it. CK is high and low for 763 to 841 ns, PD changes 291 to 375 ns after the CK rise. The node takes a bit 340 to 380 ns after the CK rise.

With my own model of the node (functions with about the cost of the board) the last version passes six lists of 20 to 300, and all 56 wrong nodes of my own fail with the list `faults c302 200`.

### Later runs

| Start | Run | Result |
|---|---|---|
| 05:03:54 | `faults c302 200`, an older list | PASS, 200 of 200 |
| 05:12:25 | `faults c303 200` with mistake 1 | FAIL, as wanted: the 65th CK rise did not let ND go (4.2). Mistakes 2 and 3 were not run by me (the director's word); the harness runs them with the last files |
| 05:19:23 | `good c301 300`, program and list before the last change | PASS, 300 of 300 |
| 05:28:00 | `faults c302 200`, the program before the last change | PASS, 200 of 200 |
| 05:44:26 | `faults c302 200`, the last version | PASS, 200 of 200, 100 of 100 mistakes handled as the text says, none of 1285 times outside |
| 05:51:23, 05:52:07 | `good a201 20` and `faults a201 20` with `RISE=200` (wires that rise in 200 ns), the last version | PASS, 20 of 20 each |
| 05:53:04 | `good c301 300`, the last version | PASS, 300 of 300, none of 3325 times outside |

In the working copy `k3` the folders `fd_good_d501_300_1227_094140` and `fd_faults_d502_200_1227_094141` hold runs that I stopped because the simulation had been refined. `fd_faults_d602_200_1227_094318` is the list of 09:50:55 on another PC; nothing had come back from it after 13 minutes, so I stopped waiting for it and ran the same list here.

Three folders hold runs that I stopped before their end, because the files had changed or the run was not needed any more: `fd_good_c301_300_1227_051100`, `fd_faults_c303_200_2_1227_051809`, `fd_good_c301_300_1227_054019`. They say nothing about the chip.

In the waves of the runs of 05:44:26 and 05:53:04 (`WAVES=1`, read without any widening) no edge of either side is outside the text: the node marks 19.80 to 19.84 us after SEL rise, takes a bit 340 to 380 ns after the CK rise, lets ND go 3.72 to 3.76 us after SEL rise, 350.1 us after SEL fall at a missing end and 1050.0 us after the request if nobody took the answer; my CK is high and low for 743 to 855 ns. 56 wrong nodes of my own, each breaking one sentence of the text, all fail with the last list `faults c302 200`; the right one passes.

What only the board can show: whether the node drives ND high (R1; the simulation would tell a clash, the partner sees only a high wire), how fast ND rises (a bit that goes high is only taken at the CK fall), the edges and the crosstalk, the time that my program needs on the real part (`partner_lead_ticks` 45 or more and `partner_ck_ticks` 106 to 124 in the judge's line say that it is quick enough).
