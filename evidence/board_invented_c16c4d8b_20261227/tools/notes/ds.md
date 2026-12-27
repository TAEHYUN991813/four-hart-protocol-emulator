<!-- inv_ds 상대 프로그램의 기록: 명세를 어떻게 읽었는지, 목록이 무엇을 덮는지, 첫 실행과 그 뒤에 무엇이 바뀌었는지 -->
# ds: notes of the partner's author

Written from `INTERFACE.md`, `specs/ds/spec.md`, `specs/ds/example.py`, `g474/wires.h`, `g474/console.h` (and `sim/README.md` when it came). Nothing else was read.

## 1. Files

| File | What it does |
|---|---|
| `g474/inv_ds.c` | The partner. It takes each change as a bit, tests the request while it comes in (check, H0, H1, coding), codes its own payload, and answers in the window. It watches ND and NS also while it sends |
| `lists/ds.py` | The exchanges. Its header explains the x line |
| `judge/ds.py` | The verdict. The header of `inv_ds.c` explains the r line |

## 2. Readings that I chose

| Line of the text | Open point | My reading |
|---|---|---|
| 5.2 "Otherwise the partner sends nothing" | What does a partner do with a request that breaks off? | The same as in 5.4: after 4 us without a change the frame is over; the partner sends nothing |
| 5.2 "no earlier than Z + 10 us and no later than Z + 50 us" | The partner sees Z 0 to 0.1 us late | Its answers start 10.01 to 49.87 us after the Z that it saw, so on the wires from 10.01 to 50.0 us |
| 5.2 "one at a time, at least 200 ns apart" | Which wire first? | Either; the list takes both orders. The gap is 0.23 us or more in the list; `play()` needs 0.3 us, so the smallest gap on the wires is about 0.3 us |
| 5.3 "any change on PD or PS after Z" | How soon after Z? | From about 0.35 us on, on PD or on PS: also while the node still takes its own pair low |
| 5.4 "If 4 us pass after a change" | How near to 4 us may a test go? | Gaps of 4.03 us and more (1.8 to 4 us "may be treated either way") |
| 5.3 "A change after that is not an answer" | May a late answer run into the next request? | No: 5.3 says that testers make no change before Z. The computer waits 1 ms after such a report, and the late answer starts within 0.9 ms |
| 2 "It ignores all later changes of that frame" | How long does "that frame" last? | Later changes come less than 100 us after the one before, so the node cannot have started its next request |
| 5.1 "ND and NS are never high before the first frame" | The resistors hold the wires high as long as no node drives them | Before the first request the partner waits until both are low, and counts only from there |
| 6.1, 6.3 | The microcontroller cannot see when a byte reaches the computer | The judge lays both clocks upon each other and allows 100 parts in a million between them. A request that starts later than 1010 us after 5.1 allows it, under the shift that is best for the node, is outside; so is one that starts before the end of the last report was taken (5.1; seen only when the computer is held at that moment). Single late reports (6.3) are only told (`reports_late`), since a held computer explains them; four or more, and more than half of one kind, are a fault of the node |

## 3. What the lists hold

`good`: all 128 codes, all lengths 0 to 64 and all coded lengths 0 to 13 in both directions; every third payload is one of 22 at the ends of the coding (runs of 1, 2, 3, 63 and 64, B7 once, twice, three and 64 times, 64 bytes in all, 13 coded bytes); checks 00 (with a sum that is not 0) and FE; the start of the answer in every fortieth of its span and at both ends (10.01 and 49.87 us); 16 patterns of bit times (none, random, all early, all late, in turn, ramps, blocks), up to +-7 ticks (49 ns); `play()` adds up to 6 ticks to a change; commands whole, in pieces (up to 25 ms apart), and two or three at once.

`faults`: about half of the exchanges are right. With n = 100 to 199 each of the 12 groups comes five times; from n = 200 on each of the 22 mistakes comes five times. The last value that is right and the first that is wrong come in every list.

| Group | Mistakes | The text says |
|---|---|---|
| 1 | start byte (1 to 3 of them) | 15 01 for each (6.1) |
| 2 | code 80 and above; len 41 and above (up to 255 bytes to drop) | 15 02, no frame (6.1) |
| 3 | coded above 13 (14 just does not fit) | 15 03, no frame (6.1) |
| 4 | no answer; late answer (from Z + 52.01 us to 0.9 ms) | 15 04 (5.3) |
| 5 | early answer (Z + 0.30 to 8.87 us; whole, or it stops; first on PD or on PS) | 15 05 (5.3), then quiet from its last change |
| 6 | stops short (after 1 to 127 bits; the wires go low 5.03 to 17 us later, up to 2.9 us apart); pauses (4.03 to 80 us, before bit 1, bit 127 and others) and goes on | 15 06 (5.4) |
| 7 | wrong check (FF for 00, FF, one more or less, sum modulo 256); one flipped bit; check and more wrong | 15 07 (5.5, R20) |
| 8 | wrong H0 (without the 80, other bit, next code); wrong H1 (0E to FF); header and coding wrong | 15 08 (5.5) |
| 9 | triple cut; count 00 or above 40; decoded above 64 (65, 128, 256, 257) | 15 09 (4, 5.5) |
| 10 | odd coding (equal bytes singly, counts 01 and 02, split runs); fill not 00 | a good report (4) |
| 11 | later changes (more bits, pulses, a late return) | a good report; the quiet counts from the last (2, 5.1) |
| 12 | goes on changing (34 to 58 changes, each less than 100 us after the one before, for 3 to 6 ms, on PD, on PS or on both; after an early, a short or a good answer) while the next command waits already | the report of the answer; the next request only after 100 us of quiet (5.1). Only here does the quiet alone hold the request back |

Not made, because the text leaves the reaction open: first changes at Z + 9 to 10 us and Z + 50 to 52 us, gaps of 1.8 to 4 us, changes before Z, both wires at once.

## 4. Runs

### First complete run (nothing changed before it)

- 27 Dec, 04:10:40 to 04:13:30: `ds good a101 20`, folder `sim/runs/ds_good_a101_20_1227_041040`. `INV ds good FAIL exchanges=20 right=19 ... outside=0 bit_times_ns=-76..+76 quiet_min_us=990.31`.
  All 20 requests and all 20 reports were right. Exchange 0 was called wrong only by the judge's own test of the partner ("40 ticks late").
- 27 Dec, 04:13:30 to 04:15:47: `ds faults a101 20`, folder `sim/runs/ds_faults_a101_20_1227_041330`, the same files. `INV ds faults PASS exchanges=20 right=20 ... outside=0`.

### What was changed after the first runs, and why

Each run folder holds the files with which it was made, so this list can be checked there.

| First run with it | What | Why |
|---|---|---|
| 04:16:54, `good a101 20` | judge: no lateness limit for `play()`, but the measured time from its call to its change (45 ticks or more); `inv_ds.c`: one look at ND and NS for each bit while it sends | the false alarm of the first run: the partner's side was wrong, not the chip. Only 3 to 43 ticks were left before a call of `play()` |
| 04:19:03, `faults a102 100` | list: the pattern of bit times 6 ticks wide instead of 10 | `WAVES=1` showed changes of my partner 114 ns off their right times; the text allows 100 |
| 04:34:06, `faults b303 100` with mistake 2 | judge: `faulty=` | asked for by the director |
| 04:44:41, `faults b304 200` with mistake 1 | list: group 12, early answers that begin on PS, more exact ends; judge: how late a request starts, late reports of one kind | the planted mistakes 1, 2 and 3 were not noticed by `faults b303 100`; with 2 and 3 the logs were equal to those of the clean run in every byte |
| 04:53:29, `faults b304 200` with mistake 3 | list: payloads at the ends of the coding, a pause of 4.03 us, the pattern 7 ticks wide; `inv_ds.c`: changes less than 1.4 us apart in one call of `play()` | the last value that is right and the first that is wrong, in turn |
| 05:33:21, `good b401 300` | judge: a request must not start before the end of the last report was taken (5.1) | a wrong node of my own ("it does not wait for the report") had passed both lists |

### Later runs

| Start | Run | Result |
|---|---|---|
| 04:21:12 | `good b301 300` | PASS, 300 of 300 |
| 04:28:03 | `faults b302 200` | PASS, 200 of 200, 105 of 105 mistakes handled as the text says |
| 04:44:41 | `faults b304 200` with mistake 1 | FAIL, as wanted: a pause of 4.23 us before bit 127 was accepted (5.4) |
| 04:48:57 | `faults b304 200` with mistake 2 | FAIL, as wanted: LEN above 40 gave 15 03 instead of 15 02 (6.1) |
| 04:53:29 | `faults b304 200` with mistake 3 | FAIL, as wanted: after an early answer the node took only one of its two wires low (2) |
| 05:33:21 | `good b401 300`, the last version | PASS, 300 of 300, 38949 times looked at, none outside |
| 05:40:06 | `faults b402 200`, the last version | PASS, 200 of 200, 110 of 110 mistakes handled as the text says, none of 23375 times outside |

In the waves of the last two runs (`WAVES=1`, read without any widening) the node's bits lie 0 to 9 ns before their right times, and my partner's changes 94 ns or less from theirs. 53 wrong nodes of my own, each breaking one sentence of the text, all fail with the last list `faults b402 200`; the right one passes, also when it answers late within its limits.

What only the board can show: the edges and the crosstalk between the wires, the time that my program needs on the real part, and the clocks. Both sides count 1600 ns for a bit by their own clock, and the text allows 100 ns at bit 127, so the two clocks may differ by about 490 parts in a million at most.
