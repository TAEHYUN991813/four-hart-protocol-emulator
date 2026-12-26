# Review of the tests of protocol inv_ra

**Result: no test asks for more than the text.** The two examples, the start values, the bit orders and the CRC are right, no wait is without an end, and no check of the chip is one that can never fail. Seven things should change before the freeze (part 2). Numbers 1 to 3 must: one limit is almost twice as wide as in the text, and two statements are tested so weakly that wrong nodes pass.

Lines: **p** = `t/tests/partner_inv_ra.py`, **t** = `t/tests/test_inv_ra.py`, **n** = `t/tests/node_inv_ra.py`. "Change 3" points to part 2, "question 3" to `t/questions.md`. "50 ns" means that `TOL` (p25) widens the limit by 0.05 us on each side (note a in part 2).

"Wrong node" means a node model of mine that does one thing wrong on purpose. "Passes" means that all eight tests pass with it.

## 1. Statement by statement

### Section 1, idea and wires

| Statement | Line | Result |
|---|---|---|
| The partner starts and clocks everything, the node only answers | p298, p301 | agrees |
| REQ is always driven by the partner | p243, p283, p300 | agrees |
| ACK is always driven by the node | p299 | **looser**: looked at only between frames (change 6) |
| D0..D3 are driven by the sender, else released | p329, p343, p301, p335, p340, p424, p447, p451 | agrees |
| REQ and ACK signal by changing level and keep it at rest | p281-284, p298, p452 | agrees |
| At power-up both are high, D0..D3 released | p243, p301, p303 | agrees (note d) |
| First change of the partner at least 1 ms after power-up | p235, p316 | agrees |
| A command only prepares a frame | p301 | agrees |
| Every frame ends when REQ and ACK stay still | p160, p197, p444 | agrees |
| The faulty node leaves out the two sum symbols | p100, p392-395 | agrees |

### Section 2, symbols and timing

| Statement | Line | Result |
|---|---|---|
| 4 bits, D0 least significant | p329, p425, t25 | agrees |
| Low four bits of a byte first | p61-64, p70 | agrees |
| The end mark is the last change on REQ or ACK | p344, p394, p405, p407 | agrees, word for word (question 3) |
| Ended when neither has changed for 100 us | p160, p197, p513 | agrees; an end taken after 90 us is noticed, after 95 us or 195 us not |
| Waits between frames count from the end mark | p317, p344, p381, p407, p456 | agrees |
| The four data changes lie within 60 ns, partner | p312, t19 | agrees, reaches 60 ns |
| The four data changes lie within 60 ns, node | p431 | **wrong**: allows 110 ns (change 1) |
| One ACK for each REQ change | p298, p334, p419, p445, p452 | agrees |
| A REQ change while an ACK is due is ignored | none | no test (question 8) |
| No new REQ until ACK has changed or 10 us have passed | p337, p393, p397, p406 | agrees |
| Push: data at least 1 us after the previous ACK | p312, p326-329 | agrees, the default is 1 us |
| Push: REQ at least 1 us after the data, 2 to 40 us after ACK | p311-312, p326, t19-20 | agrees, both ends are reached |
| Push: data held until ACK, the node reads in that span | p327-343 | agrees; a node that reads later is noticed |
| Push: ACK 3 to 8 us after REQ | p339 | agrees, 50 ns |
| Push: release 1 to 40 us after the last ACK | p341-343, t19-20 | agrees, both ends are reached |
| Fetch: the partner keeps D0..D3 released | p343, p375-410 | agrees |
| Fetch: REQ 2 to 40 us after the previous ACK | p380, p389, t180 | agrees, both ends are reached |
| Fetch: data 3 to 6 us after REQ | p432 | agrees, 50 ns |
| Fetch: ACK 1 to 2 us after the data | p436 | agrees, 50 ns |
| Fetch: ACK 4 to 8 us after REQ if the data stay | p438 | agrees, 50 ns |
| The partner reads after ACK, the last symbol within 40 us | p273, p400, p425 | agrees |
| The node holds the data until the next REQ or its release | p390, p404, p416-418, p449 | agrees |
| Release 100 to 150 us after the end mark | p444-451 | agrees, 50 ns |
| No ACK after the last symbol | p402-406, p445, p452, t48, t163, t180 | agrees (2, 10 and 40 us) |
| No ACK within 10 us: the partner stops, the frame is wrong | p369, p393-395, p401 | agrees |

### Section 3, frame

| Statement | Line | Result |
|---|---|---|
| Order of the fields, 9 + 2N symbols | p57-65, p83 | agrees |
| H0: TYPE, S, E, two zero bits | p57, p81 | agrees |
| LEN, then CRC 3..0, 7..4, 11..8 | p61, p78 | agrees |
| Payload byte 0 first, SUM one byte | p62-64, p70, p85 | agrees |
| TYPE numbers, senders and N | p21, p81, p88-89 | agrees |
| E is 0 from the partner | p54, p81 | agrees |
| E of a node frame is the S expected next | p180, p190 | agrees |
| CRC 0x807, start 0xFFF, bit 0 first, not inverted | p43-51, n35-42 | agrees: my own version, p and n give the same for all 65536 headers; 01 03 gives 0x964 |
| SUM modulo 255, 00 to FE, 0 if N = 0 | p60, p85, n166 | agrees; FF for 00 is tried only in a POLL, t156 (change 5) |

### Section 4, order of frames

| Statement | Line | Result |
|---|---|---|
| Start in WAIT, X = 0, no payload, no fault | p111-112 | agrees |
| In WAIT the next frame is a pushed DATA or POLL | p88, t71, t152 | agrees |
| The answer is fixed when the frame has ended: type, content | p171-191 | agrees |
| The answer is fixed when the frame has ended: fault | p187, p190 | **wrong order** (change 7); no test gets there |
| Wrong frame: NAK, S = 0 | p171-174 | agrees |
| Correct DATA: ACK with the same S | p176-178 | agrees |
| POLL with a payload held: DATA with its S | p188-190 | agrees |
| Other POLL: IDLE with its S | p182-183 | agrees |
| Fetch 200 us to 1.8 ms after the end mark | p380-381, t180 | agrees, both ends are reached |
| Answer dropped after 1.9 to 2.1 ms | p203-209, p456, t120 | agrees; seen only as "still there at 1.8 ms" (a NAK, t180) and "gone at 2.5 ms" (a DATA, t120) |
| Then no send is counted and the fault stays armed | p207-208, t119-121 | agrees |
| CLOSE after a DATA, else WAIT | p201 | agrees |
| Closing ACK with the same S, at most 1.8 ms after the DATA | p318, p358-361, t118 | agrees; wrong closing frames are meant so (question 6) |
| The closing frame is never answered | p298-301, p323, p335, p340 | agrees |
| Back to WAIT when it has ended, or after 1.9 to 2.1 ms | p168, p206, p214 | agrees; 1.9 ms is seen in the time of 58, 2.1 ms is not |
| The partner drives D0..D3 at least 200 us after an end mark | p316, p344, p407 | agrees, the default is 200 us |
| No fetch and no closing frame later than 1.8 ms | p318, p380 | agrees |
| Without fetch or closing frame no REQ change for 2.5 ms | p317, p456 | agrees |
| 10 ms between two pushed DATA | p316, p346 | agrees, also after wrong ones (question 5) |

### Section 5, sequence bit and repeats

| Statement | Line | Result |
|---|---|---|
| DATA with S = X is new: report, invert X | p179-181 | agrees |
| Otherwise a repeat, not reported | p178, p509, t92-95 | model agrees; **the test looks for 0.4 ms only** (change 2) |
| Both get ACK | p178, p180 | agrees |
| S of a new DATA is E of the latest correct node frame, start 0 | p233, p351, p369-370 | agrees |
| At most three repeats, then a POLL before new DATA | none | a duty of the partner; one repeat in t92 |
| Y starts at 0 and is S of every POLL | p232, p355, t42, t45, t119, t122, t156 | agrees |
| DATA with S = Y is new: invert Y | p371-372 | agrees |
| It closes new and repeated DATA alike | p361 | agrees; a repeated DATA cannot occur, its S always is Y |
| The node holds at most one payload | p132, p140 | agrees |
| A send is counted at the ACK for the first symbol | p199-201, p212, t114 | model agrees; **the test stops after five symbols** (change 4) |
| Correct closing ACK with the same S: 4B, payload dropped | p162, p167, p217-223 | agrees |
| A send fails: no closing frame, a wrong one, another S, partly fetched | p163-165, p206, t114-115 | agrees |
| The payload goes out at the next POLL | p188-189, t45, t116, t121, t123, t129 | agrees |
| 58 after the fourth failed send | p213-215 | agrees |
| POLL with another S than the last send: 4B and IDLE | p185-187, t162 | agrees |

### Section 6, wrong frames

| Statement | Line | Result |
|---|---|---|
| The node tests a pushed frame when it has ended | p160, p164, p173 | agrees |
| The first failing test gives the code | p73-89 | model agrees; **the tests hardly check the order** (change 3) |
| 1. Fewer than 7 symbols: 02 | p75-76, t63, t128 | agrees (1, 5 and 6 symbols) |
| 2. CRC wrong: 01 | p78-79, t64-65, t128, t161 | agrees |
| 3. TYPE, H0 bits 5 to 7, N: 02 | p80-82, t66-68, t192, t215 | agrees |
| 4. Count not 9 + 2N: 02 | p83-84, t69 | agrees; tried only with N = 0 |
| 5. SUM wrong: 03 | p85-86, t70, t118, t156, t179 | agrees |
| 6. Not allowed here, or wrong S: 04 | p87-89, t44, t71, t115, t122, t128, t152 | agrees |
| 42 and the code | p164, p173 | agrees |
| A wrong frame changes neither X nor the payload | p163-165, p171-174, t92, t156-160 | agrees |
| Every pushed symbol gets its ACK | p337-338, t215 | agrees, up to 139 symbols |
| The same errors make a fetched frame wrong | p369, p427 | agrees: every symbol is compared |

### Section 7, fault command

| Statement | Line | Result |
|---|---|---|
| Armed for the next answer, of any TYPE | p146, p190 | agrees; 5 of the 12 pairs of fault and TYPE are tried |
| A newer one replaces it | p146, t113 | agrees |
| 01: bit 0 of the first SUM symbol inverted | p98-99, t83 | agrees |
| 02: only the first 7 + 2N symbols are answered | p100, p392-395 | agrees |
| 03: ACK for symbol 5 after 28 to 32 us, data in time | p396, p429-434 | agrees, 50 ns |
| Used up at the ACK for the first symbol | p198, t114 | model agrees; **the test stops after five symbols** (change 4) |
| 46 k when the frame has ended | p197 | agrees |
| A faulty DATA counts as a send | p199-200, t121, t129 | agrees |
| A test partner may go on after 10 us | p397 | agrees |

### Section 8, computer side

| Statement | Line | Result |
|---|---|---|
| 53 N and N bytes, N = 1 to 64 | p131-141 | agrees; N = 1, 2, 3 and 64 are used |
| 46 k | p142-149 | agrees |
| 52, 4B, 58, 42, 46 and their causes | p181, p218, p214, p164, p173, p197 | agrees |
| 45 01, 45 02, 45 03, what is dropped, what is new | p134-137, p147-152, t204 | agrees |
| No report before its cause | p513 | agrees; the byte is timed when the computer has it, so a few us too early pass |
| All bytes within 2 ms | p120, p515, p520 | agrees, plus 65 us for the link and 10 us for a command byte (BENCH.md) |
| ... if the computer takes them | p490-501, p523, t154-158 | agrees with question 7 |
| Reports in the order of their causes, 42 before 58 | p164-165, p506-512, t136-137 | agrees |
| Commands in order, missing bytes without limit | p128-153, t125-127 | agrees; the pause is 2.7 ms |
| No ACK waits for a byte | t125-127, t154-157 | agrees |
| A further 53 waits for 4B or 58 | p132-133, t125, t151, t163 | agrees |
| ... and all behind it | p128-133 | no test, and see change 7 |
| A command counts after 2 ms if nothing blocks it | p317, p472, p488 | agrees (question 1) |
| No command later than that until the answer has ended | p462-463 | agrees |
| (not in the text) a byte is taken within 5 ms | p481 | a guard against an endless wait; a legal node needs at most about 2 ms, in t125 |

### Section 9, testable statements

Each one has a check and at least one wrong node that is noticed by it.

| | Line | | Line | | Line |
|---|---|---|---|---|---|
| R1 | p338-339 | R8 | p171-174 | R15 | p213-215, t124-126, t135 |
| R2 | p430-438 | R9 | p323, p335, p340 | R16 | p207-208, t119-121 |
| R3 | p444-451 | R10 | p182-183, t48 | R17 | p98-99, t83, t121 |
| R4 | p402-406, p443-452 | R11 | p188-190, t159-160 | R18 | p100, p392-395, t126, t129 |
| R5 | p179-181, t82-84, t111, t133, t155 | R12 | p162-167, t47, t165 | R19 | p434, t153 |
| R6 | p178, t92-95 (change 2) | R13 | p188-189, t45, t116 | R20 | p132, t125, t151, t163 |
| R7 | p164, p173 (change 3) | R14 | p185-187, t162 | R21 | p135, p148, p151, t204 |

### Section 10, examples

I worked out all seven frames from the rules of section 3 with my own script (`work/examples.py`): header, CRC, SUM, every symbol and its number.

| Statement | Line | Result |
|---|---|---|
| Example 1, frames 1 to 3 (CRC 229, 964, D5F; SUM 00, 24, 00) | t39, t40, t47 | text, model and my result are the same |
| The command comes long before the first frame | t41, t80, p472 | agrees, at least 2 ms |
| Example 1, report 4B after frame 3 has ended | t51, p167, p513 | agrees |
| Example 2, frames 1 to 4 (CRC 399, AA5; SUM 00, and 01 with the fault) | t81, t83, t93 | text, model and my result are the same |
| Example 2, reports 52 02 A5 5A and 46 01, then nothing | t84, t95 | agrees; "nothing" is change 2 |
| The partner discards frame 2 | p369 | agrees |
| Frame 3 at least 10 ms after frame 1 ended | p316, p346 | agrees |

## 2. What has to change before the freeze

I tried all seven on copies in `work/proposal`; the tests themselves are untouched. The copies also have note a and the two checks of part 3 that cost next to nothing. 94 legal nodes and the 36 tests of selftalk still pass with them, and the simulated time goes from 58.0 to 59.2 ms at the pace "mid". Of 216 wrong nodes the copies miss 22, the tests of today 50. `diff t/tests review/work/proposal` shows every line.

**Must**

1. **p431, the 60 ns.** `last - first <= 0.06 + TOL` is 110 ns. Nodes whose data lines change over 80 or 100 ns pass. The pins change on a grid of 20 ns (BENCH.md) and the simulator's times are exact, so nothing has to be added but rounding: `0.06 + 0.001`. No cost.
2. **t87-94 with p531, R6 "no report".** The test ends 0.4 ms after the repeat has ended, but section 8 gives a report 2 ms. A node that takes the repeat for new and reports it 0.4 to 2 ms later passes. Push three of the nineteen wrong frames after the repeat: a late 52 is then out of order (1.2 ms more). Or `finish(quiet=2000)` in t94 (1.9 ms more, 59.9 ms in all).
3. **t63-71, t118, t128, the order of the six tests of section 6.** Every wrong frame has only one thing wrong (t56), so "the first failing test gives the code" is hardly checked: 10 of 14 wrong orders pass, for example SUM before TYPE, TYPE before CRC, SUM before the count, S before CRC. Give some frames a second error that a later test would report with another code. No cost. These worked:
   - t64: unknown TYPE and wrong CRC, 01; H0 bit 6 and wrong CRC, 01. t65: 8 symbols and wrong CRC, 01.
   - t66, t67: unknown TYPE and wrong SUM, 02; H0 bit 6 and wrong SUM, 02.
   - t68: ACK with two payload bytes and wrong SUM, 02. t69: ACK with 8 symbols, 02; POLL with 10 symbols and wrong SUM, 02.
   - t70: NAK with wrong SUM, 03. t71: IDLE with one payload byte, 02.
   - t118: ACK with the wrong S and wrong SUM, 03. t128: ACK with the wrong S and wrong CRC, 01; ACK with the wrong S and 10 symbols, 02, instead of the one with 5 symbols (t132 needs exactly one 02 there).

**Should, at no cost in simulated time**

4. **t114, `count=5`.** The text counts the send, and uses the fault up, at the ACK for the first symbol. Nodes that do it at symbol 2 or 5 pass. `count=1`.
5. **t178-179, a DATA with SUM FF.** The text allows 00 to FE. A node that takes FF for 00 in a DATA passes, because t156 tries FF only in a POLL. Use a payload with the sum 0 modulo 255 here, such as 3C C3, and SUM FF.
6. **p337 and p397, "ACK: always driven by the node".** A node that lets go of ACK inside a frame whenever it is high passes. After each ACK add `assert self.bus.other(self.ACK) is not None`.
7. **p185-190, p198, p207 and n171, the fault of an answer.** `_deliver` in p187 carries out the waiting commands before p190 reads `self.fault`. So a 46 that waits behind a 53 gets into the IDLE that proves the delivery (R14). By section 4 the fault is fixed when the frame has ended, and by section 8 a blocked command does not count for this answer. None of the eight tests sends such a 46, so no result changes today; the first test that does would blame a right chip. The node model reads the fault only at the first REQ change (n171), and at the pace "slow" it already disagrees with the partner here (`work/blocked46.py`). In p: take the fault, and clear it, before p187; put it back at p207 if the answer is not fetched and no newer one is armed; drop p198. In n: a 46 that gets free after the frame has ended waits until this answer has used its fault or is dropped.

**Notes, no change needed**

- a. `TOL` widens the other limits by 50 ns: ACK after 2.96 or 8.04 us and release after 99.96 us pass. This is harmless. To be exact, use 0.001 in p25 and give the 60 ns to the node in p432 (6.06) and p436 (0.94 and 2.06); 94 legal nodes pass that.
- b. p215 passes on only the latest time of the 58 (2.1 ms) to the commands that it sets free. For a node that gives up after 1.9 ms, a 45 for a wrong command behind a waiting 53 would then come "before its cause". No test sends this (question 2); correct it if one ever does.
- c. The pin map (P0 = REQ, P1 = ACK, P2 to P5 = D0 to D3) stands only in the tests (t16, p20, n13), not in the text or the questions. The author of the chip's program has to know it.
- d. Question 10 says that the levels are looked at from 1 ms on. test_bad_commands looks 0.66 ms after the program has started (p537). The text allows it; only the sentence is not right.
- e. Little time is left below the 60 ms of t7. A legal node at its upper limits needs 76 to 77 ms with the tests of today.
- f. p525 would wait without an end if a test called `finish` between `hold` and `let_go`. No test does.
- g. The literal checks in t49, t112, t134, t160, t164, t181 and t217 can fail only if the model is wrong, because `answer` has compared the same symbols before. They are useful as a second opinion.

## 3. Statements that no test checks

A legal partner cannot show these:

- A REQ change while an ACK is due is ignored (question 8).
- The exact time-out of ANSWER, 1.9 to 2.1 ms, and the upper limit of CLOSE. Nodes with 1.85, 2.2 or 2.45 ms in ANSWER and 2.2 or 2.45 ms in CLOSE pass.
- "Without limit" for missing bytes; the tests wait 2.7 ms.
- The partner's own duties: at most three repeats, a POLL before new DATA, closing a repeated DATA.

These could be tested:

- ANSWER runs out for ACK, IDLE and NAK; only a DATA is left unfetched. A node that waits for ever with the other three passes. About 2.5 ms each.
- "And all behind it waits": a 46 behind a waiting 53. A node that lets the 46 overtake passes. Needs change 7 first.
- The symbol count of a DATA. `add=2` in t44 checks it at no cost, with 42 02 instead of 42 04 there.
- N from 4 to 63, that is LEN bits 2 to 5. A node that loses bits 4 and 5 passes. A POLL of nine symbols with LEN 10 or 20 (hex) shows it; both fit for almost nothing into the 10 ms that change 2 leaves in test_example_2.
- Frames longer than 139 symbols. A node that stops to give ACK there passes, and so would one whose counter starts again after 256 symbols. A POLL with 256 symbols too many costs about 1.8 ms.
- Seven of the twelve pairs of fault and TYPE: 01 in IDLE and NAK, 02 in ACK and NAK, 03 in DATA, ACK and IDLE.
- No false 58 after a 4B. A node that reports 58 when the closing time would have run out passes, because both tests with a closed DATA end before.
- A wrong command while a payload is held (question 2).
- Until the changes above are made: the order of the six tests, SUM FF in a DATA, "first symbol" for the send and the fault, ACK driven inside frames, and R6 after 0.4 ms.

## 4. How I checked

- `./run model test_inv_ra`: 8 of 8 pass. `./run selftalk selftalk_inv_ra`: 36 of 36. `./run null test_inv_ra`: 0 of 8, as wanted. These three wrote their logs into `t/out`; every file of mine is in `review/work`.
- A second node, written only from the text, on a small event simulator of mine that runs the unchanged tests. On Icarus with cocotb I repeated all eight tests, original and copy, with this node, and for each of changes 1 to 6 the test concerned with a wrong node: it passes today and fails with the copy.
- 134 legal nodes with random times inside the limits, and every limit at both ends: 1072 runs, none fails. A separate checker found no time or order in which the partner breaks its duties.
- 216 wrong nodes. Every one of R1 to R21 has some that are noticed, and every message names a statement or a section.
- 380 random talks (32498 frames) between the partner's rules and my node, with nothing sent behind a waiting 53: no disagreement. With all commands 23 of 40 talks disagree, 22 of them through change 7. With the copy 2 of 160 do, both through a wrong command behind a waiting 53, which question 2 leaves open.
