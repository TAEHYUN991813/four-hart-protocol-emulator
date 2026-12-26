# Review of the Slowtail tests before the freeze

I read `t/spec.md`, `t/questions.md`, the four files in `t/tests` and the bench in `t/read`. I did not open `t/TASK.md`, the text of `t/run`, the firmware or the chip's source.

"spec 26" is line 26 of `spec.md`. The letter in front of a line number names the file:

- P: `tests/partner_inv_w2.py`
- N: `tests/node_inv_w2.py`
- T: `tests/test_inv_w2.py`
- S: `tests/selftalk_inv_w2.py`

## Result

- **Nothing in the tests contradicts the text.** I found no wrong start value, bit order or limit, no check that can never fail, no wait without an end, and no test that asks for more than the text (P114 has a limit of its own, but only to stop a wait).
- Both examples agree with the text, with the partner and with the node model.
- **Nothing has to change to make the tests right.** There are five gaps, though, where a node that breaks the text passes all eight tests. Part 2 has the edits that close them. Together they cost 10.7 ms of simulated time.
- Question 1 of `questions.md` (simulated time) needs an answer. I agree with the readings 2 to 10.

## What I ran

| Run | Result |
|---|---|
| `./run selftalk selftalk_inv_w2` | 57 of 57 pass |
| `./run model test_inv_w2` | 8 of 8 pass, 257.7 ms simulated |
| `./run null test_inv_w2` | 0 of 8 pass, as wanted |
| `examples.py`: my own calculation of both examples, compared with the text, P and N; also 3000 random checks and 150 random frames | 0 differences |
| The chip tests on the 49 faulty nodes of the selftalk | all 49 caught |
| The chip tests on 21 nodes at the ends of what the text allows | all pass, so no false alarm |
| The chip tests on 59 faulty nodes of my own | 29 caught, 30 pass all eight tests |
| A copy of the tests with the edits of part 2 | the 21 allowed nodes still pass; 9 of those 30 are now caught, the other 21 belong to part 3 |

The last four rows used my own small bench in `review/sim`: `tb_wires.v` with a reset wire, `wires.py`, and the models and tests unchanged. The results are in the `.txt` files there. Two of the 21 allowed nodes hold one command byte in hand during an exchange, which spec 99 forbids but nobody outside can see.

## 1. Statements and lines

### Sections 1 and 2: wires, bits, timing

| Spec | Statement | Line | Verdict |
|---|---|---|---|
| 3 | the partner starts, the node answers once | P274-312, P185-186, N62-76 | agrees |
| 11 | P2N: driven by the partner only, always, high at rest | P168, P271 (0 or 1, never released), P269-270 | agrees |
| 12, 14 | N2P: always driven by the node, high from its start and at rest | T22-29, T71-76, P174-188, P337-338, N41 | agrees |
| 18 | inverse of the bit, then the bit; rising middle change is 1 | P71-76, P216-223, N86-88, N118-123 | agrees |
| 20 | header cells 800 ns, later cells 1600 ns | P63, N122 | agrees |
| 22 | start bit 0, first visible change is its fall | P70, N50, N120 | agrees |
| 24 | return after a last bit 0 only, at the end of the cell | P77-78, P219-232, N123 | agrees |
| 26 | counted from the previous middle change, 60 ns to either side | P18, P73-76, P218-223, N130 | agrees: 60 passes, 61 is caught |
| 30-33 | 400/800, 400/1200, 800/1600, return 800 | P60-63, N122 | agrees |
| 33 | the return of a frame that ends inside the header | P78 (400 ns) | agrees with spec 24 and 30; code 0x01 either way (question 3) |
| 35 | below 600, 800, 1200 ns it is a border change | N30, N86 | agrees; the partner uses the narrower 60 ns of R2 |
| 35 | steady for 340 ns and 740 ns | P24 "narrow", T107, T220-221 | true only after a middle change. The table and R3 allow the 280 ns that the tests send (question 2) |
| 35 | no test sends changes outside the limits | P24, T221 | agrees: the closest two changes are 280 ns apart |
| 37 | end of frame after 4 us | P20, P205-208, N58, N82 | agrees |

### Section 3: frame

| Spec | Statement | Line | Verdict |
|---|---|---|---|
| 41 | least significant bit first | P57, P235, N26, N113 | agrees |
| 43-49 | kind, count low, count high, payload, check | P280, P52-53, P291-296, N75, N108-110 | agrees |
| 51 | payload is all bytes minus 4, 0 to 24 | P233, N64, N75; both ends in T87, T100, T102 | agrees |
| 53 | kinds 00, 01 and 80, 81; loaded data may be empty | P291-295, N99, N109, T56-60 | agrees |
| 55 | check: byte i rotated left by i mod 8, exclusive or | P43-49, N18-22 | agrees |
| 57 | worked example gives 0x81 | S28 | agrees |

### Section 4: count

| Spec | Statement | Line | Verdict |
|---|---|---|---|
| 61 | whole steps of 100 us, rounded down, start change to start change | P19, P246-248, P302-303, N106 | agrees |
| 61 | 65535 and more is sent as 0xFFFF | P248, P303, N106 | agrees; no test gets there |
| 61 | 0xFFFF without a zero point | P298-300, N36, N106 | agrees |
| 64 | good kind 01 moves the zero point, its own count is from the old one | P301-308, N70-72, T105 | agrees |
| 65 | the node's own count, not a copy | P296-305, T105, T233 | agrees |
| 66 | 1 step plus one thousandth | P304, T59 | agrees; "true value" is read in both ways (question 7) |
| 67 | the partner moves its zero point after a good answer only | P309 | agrees |
| 68 | both counts are reported | P310 | agrees; the same count in answer and report (question 8) |

### Section 5: exchange

| Spec | Statement | Line | Verdict |
|---|---|---|---|
| 74 | answer 8 to 20 us after the last change | P203, N74 | agrees: 8000 and 20000 pass, 7980 and 20020 are caught |
| 75 | when the node looks at P2N, 4 us of rest before a start bit | N55-60, N76 | model agrees; no test (part 3) |
| 77 | lost after 30 us, wrong check or layout discarded, no repeat | P199, P328, P231-235, P289, P185-186, P209 | agrees |
| 77 | 5 ms between requests, 10 ms before the first | P21, P244, P253 | agrees |
| 79 | data used once, taken at the start change, kept by bad frames | P291-295, T105-107, T127, T148, T169, T202-206 | agrees |

### Section 6: wrong frames

| Spec | Statement | Line | Verdict |
|---|---|---|---|
| 83 | no answer, zero point and data stay, one code | P185-186, P256, P328-330, T127, T148, T169 | agrees |
| 87 | 0x02 at the 225th data bit | P322, P330, T161-166, N89-90 | agrees (it comes at 340.4 us, as T163 says) |
| 88 | 0x05 if P2N is low at the end | T146-147, N94 | agrees |
| 89 | 0x01 below 32 data bits or not a multiple of 8 | T139-143, T229-231, N96 | agrees |
| 90, 91 | 0x03 and 0x04 | T120, T122-123, N99 | agrees |
| 93 | 0x02 without waiting, then nothing else | T163-166, P256, P330 | agrees, but only with a frame that ends high (part 2) |
| 93 | order 0x05, 0x01, 0x03, 0x04 | N94-99, T125, T147 | agrees, but three of the six pairs are not tested (part 2) |
| 95 | a start bit alone is 0x01 | T139 | agrees |

### Section 7: computer side

| Spec | Statement | Line | Verdict |
|---|---|---|---|
| 99 | the computer takes 10,000 bytes per second or more | T32-40: one every 95 us, 10,526 per second | agrees |
| 99 | it may send slowly and early | T82, T183-185 | agrees |
| 99 | commands are taken between exchanges only | T165-168, T202-207 | agrees |
| 103 | load, 0 to 24 bytes, then 0x81, N | P152-153, T81-82, N149-165 | agrees |
| 105 | old data, new data or none, never a part | T198-203 | agrees, but only for a load that stands still (part 2) |
| 109, 110 | 0xE1, 0xE0; the next byte is a new command; data stays | T84-87, N152-157 | agrees |
| 112 | an incomplete command waits | T183-188, T198-204 | agrees |
| 118-122 | the bytes of the reports | P153, P310, P330, T84-86, T167 | agrees |
| 128-131 | the times of the reports | P130-139, P149-150, P310-311, P322, P330, T167, T204, T207 | agrees; 60 us more for the bench, and a report that waits for another counts from that one (questions 6 and 10) |
| 133 | never mixed, order of their causes | P125-127 | agrees |
| 135 | at the start no data, no zero point, no report | T87, T100, P99, P256 | agrees |

### Section 8: R1 to R22

| Statement | Line that decides | Verdict |
|---|---|---|
| R1 | P174-188, P337-338, T71-76 | agrees |
| R2, R4, R5 | P213-235, in every answer | agrees; answers ending in 0 and in 1 both occur |
| R3 | T100-107 (all four corners), T220-235 (anywhere) | agrees |
| R6 | P198-204, P185-186 | agrees |
| R7 | P289 | agrees |
| R8, R9 | P291-295; T51, T57, T87, T102-107, T206 | agrees |
| R10, R11, R12 | P298-305; T51, T57, T100-107, T225-235 | agrees; the last request of T225 has the count 375, so above 255 as T215 says |
| R13 | T119-120 | agrees |
| R14, R15 | T127, T148, T169, T235 | agrees; for codes 02 to 05 only without a zero point (part 2) |
| R16 | T146-147 | agrees |
| R17 | T162, P256 for "once" | agrees |
| R18 | T142-143, T229-231: 1 to 7 bits over a multiple of 8 | agrees |
| R19 | T122-123 | agrees |
| R20 | P310, T87, T100, T192 | agrees |
| R21 | T84-87 | agrees |
| R22 | T165-168, T202-207 | agrees |

### Section 9: examples

| Statement | Line | Verdict |
|---|---|---|
| all four frames: bytes, bits, cell starts, changes, last change, first five changes | S28-37, T50-57, `examples.py` | agrees |
| start of the answers 78000 to 90000 and 52400 to 64400 | P203 | agrees |
| commands and reports, count 0x007B | T50-62, S45-50 | agrees; the test also takes 7A and 7C, as spec 66 allows |

### Checks that never fail, waits without an end

- **No empty check.** A dead node, a node that only holds N2P high and a node that only serves the computer each fail all eight tests.
- **No endless wait.** These lines set the limits: P114 (6 ms), P130 (300 us and 5 ms), P199 (30 us), P206 (400 us). The loop in T36 has no limit of its own, but the request beside it has, and its failure ends the test.
- P114 is a limit that the text does not have: it sets no time in which the node takes a command byte. Some limit is needed there. Even a node that takes its next byte only after a report of 5 ms stays inside it.

## 2. What has to change before the freeze

Nothing, if "has to" means that a test is wrong. I would still make these five edits, most important first. For each one I ran at least one node that breaks the text and passes all eight tests today, and saw it caught after the edit. `proposed/proposed.diff` has the exact lines.

| | Line | Reason | Edit | Time |
|---|---|---|---|---|
| A | T226-227 (test_random); also T198-202 | **No request starts while the node is taking command bytes.** The closest command byte is 1.4 ms before a start change. A node that misses a request just after a byte (R6), or answers with a part of a load that is under way (spec 105), passes. | Start three of the good requests 0 to 3 us after byte 2 to 18 of a 26-byte load; accept the old data or none; expect 0x81 after 0x90 | +0.4 ms |
| B | T192 | **The count is never checked while the computer is slow.** All counts in this test are 0xFFFF, so a node whose clock stands while it waits for a slow computer passes (R11). | Kind 0x01 instead of 0x00 | 0 |
| C | T143, and one frame after T147 | **Order of the codes (spec 93).** Nodes that report 0x04 before 0x01, or 0x03 or 0x04 before 0x05, pass. | T143: give the 33-bit frame kind 02 and a wrong check. New frame: 02 00 00 00 with a low end, wanted 0x05 | +5.1 ms |
| D | T161 | **"Nothing else is reported" after 0x02 (spec 93).** All frames that are too long end high. A node that adds 0x05 when the wire stays low passes. | Make the 225th bit 0 and leave out the return | +0.1 ms |
| E | T158-159 | **R14 with a zero point there.** Every frame with code 02, 03, 04 or 05 comes before any zero point exists. A node whose stored zero point is overwritten by a frame that is too long passes. | A good kind 01 request at the start of test_too_long | +5.1 ms |

The simulated time grows from 257.8 ms to 268.4 ms. If it must not grow, take A, B, D and the T143 half of C, which cost 0.5 ms together.

Question 1 needs a decision, not an edit: 39 frames with the pauses of spec 77 cannot fit into 60 ms.

## 3. Statements that no test checks

Not possible with the traffic that the text allows, or not in a reasonable time:

- Spec 75: the node does not look at P2N until 4 us after its answer, and wants 4 us of rest before a start bit. The partner always waits 5 ms.
- Spec 61: counts from 65535 upward, which takes 6.55 s. The largest count in the tests is 375, so a 9-bit count passes too.
- Spec 66: a clock error between 0.1 % and about 0.4 %. An error of 0.3 % passes, 0.5 % is caught.
- Spec 112: "without time limit" beyond the few ms of T198-204. A node that gives up after 10 ms passes.
- Spec 129, 130: a report that starts some us before the end of the frame. The computer looks only every 17 to 25 us.

Possible, but I would leave them out unless there is time to spare:

- Spec 89: frames that end after 1 to 23 data bits. Only 0, 24 and 31 are tested below 32.
- Spec 53, 91: wrong kinds other than 02 and 81 (FF comes with a wrong check). A node that ignores bits 2 to 6 of the kind passes.
- Spec 93: 0x05 before 0x01 when the length is not a multiple of 8. T147 has 0 data bits.
- R14 with a zero point there for codes 03, 04 and 05.
- R11 at the step from 255 to 256, where the two bytes of the count could be read apart.
- R8 for the last load in T206. Its report is checked, but no request reads the data back.
- Spec 12: N2P let go for a moment between two answers. P187 looks only at changes, P337 only at the end.
- R6 for a request that starts while a report is on its way.
