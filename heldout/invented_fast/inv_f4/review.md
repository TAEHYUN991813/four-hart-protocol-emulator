# Review of the tests of Quadrille (inv_f4) before the freeze

Written 2026-12-27 07:36, for the files of `t/tests` as of 06:38 (unchanged during the review).

Short names: **P** = partner_inv_f4.py, **T** = test_inv_f4.py, **N** = node_inv_f4.py, **S** = selftalk_inv_f4.py; the number after it is the line. "spec 67" is line 67 of `t/spec.md`.

**Result.** Both examples and every number, order and start value of the text agree with the model. No limit is tighter than in the text (one reading in questions.md is, see spec 72), every wait ends, and no check is without effect. Two things have to change: a program that breaks R17 after a given-up ZERO passes all 11 tests (change 1), and R19 above about 5.4 ms is not covered by the 11 tests, although the header says that only R21 is missing (change 2). Change 3 is a comment.

## 0. What was done

- Both examples and the example of section 4 were computed with an own script from the text only (`review/work/examples.py`; the Check in two forms, shifting right with 0x8A68 and shifting left with 0x1651): 64 comparisons with the tables of the text (bytes, nibbles, rows D3 to D0, times), no difference. `frame()` and `nibbles()` of the model give the same as the own code for the frames of the examples and for 20000 random ones. S40-56 compares the model with the bytes, nibbles and times of the text and passes.
- `./run`: selftalk 81 of 81 pass; model 11 of 11 pass (31.7 ms simulated); null 0 of 11 pass (each fails with R1, as it must); `R21=1 ./run model test_inv_f4 count_stops` passes, so the variable reaches the test.
- The unchanged test_inv_f4.py on a copy of the bench without a clock (`review/work/sim`, results in `review/work/results.tsv`), with other nodes in the place of the chip:
  - 17 nodes that keep to the text (the 9 paces of N68-80, 8 of my own at the ends of the limits) pass all 11 tests.
  - The 66 faults of N120-188 (without `ignores_bit_*`) are all noticed by the tests of the chip too, not only by the scenes of the selftalk. All 40 inverted bits of an answer arrive at the node.
  - Of 84 nodes of my own that break the text 73 are noticed. The other 11 are the reason for the changes and for the list in section 3.
  - Each of R1 to R24 is broken by at least one of these nodes, and a test names it (R21 only in count_stops).
  - 46 of the 47 checks of the partner were seen to fire. The last one (P556) has the same limit as P593, which fires first except in the 1 us between two calls of check().
  - 13 nodes that stop somewhere (never ready, no answer frame, FR stuck low, no repeat, repeats without an end, no report, no more bytes taken): every test ends, at the latest after 2.8 ms.

These runs use models. No program for the chip was seen or run, except the one of `./run null` that only halts.

## 1. The text against the model and the tests

| spec | Statement | Line | Verdict |
|---|---|---|---|
| 5 | the node starts every exchange: node frame, then answer frame | P325, P497 | agrees |
| 9, 10 | CK low and FR high at rest, always driven by the node | P311-315, P429-432 | agrees |
| 11 | D0 to D3: node in a node frame, partner in an answer frame, otherwise nobody | P307-309, P450-453, P476-479 | agrees |
| 13 | a frame is the time while FR is low; no field tells its length | P323-332, P401 | agrees |
| 13 | the partner ignores CK while FR is high; high is 1 | P271; P391, P428 | agrees |
| 15 | at power-on all wires are released | P172-179, P307-309 | agrees for D0 to D3 and FR; CK before "ready" is not judged (section 3) |
| 15 | CK low and FR high within 100 us after the start | P296-297, P567-568 | looser: a node that is ready after 102.5 us passes (2 us of SPARE, 1 us between two checks); harmless |
| 15 | this moment counts as the end of a frame; waiting commands count as sent then | P297, P341, P375 | agrees |
| 19 | 140 ns for a nibble; k = 0 to 2N-1; data change when CK rises, are taken when CK falls | P438, P442-446, P427-428, P380-383 | agrees |
| 21-23 | 140 + 140 k, 210 + 140 k, 140 + 280 N ns from the fall of FR | P442, P401-402, P436 | agrees |
| 25 | every change within 15 ns | P23, P436, P444, P474, P478 | agrees (15.01 for rounding) |
| 27 | nibble k at the rise of CK, release at the rise of FR | P468-479 | agrees; a wire released for a one is accepted (questions 2) |
| 27 | steady from 40 ns before to 40 ns after the fall of CK | none needed | follows: (210-15) - (140+15) = 40 and (280-15) - (210+15) = 40 |
| 29 | the node keeps the data wires released | P450-453 | agrees |
| 29 | the partner puts a nibble 5 to 25 ns after CK rises, releases 5 to 25 ns after FR rises, finished or not | P76, P382-391, P399-400 | agrees |
| 29 | steady from 25 ns after CK rises until CK rises again; taken when CK falls | P385-391; T110-114 | agrees: nodes that read 25.5 ns after the rise or just before the next one pass; those that read 20 ns after it or 10 ns after the next one are noticed |
| 35 | Kind, Count, Payload, Check: 1, 2, 1 to 32, 2 bytes | P50-52, P486 | agrees |
| 39-41 | Kinds 0x60, 0x30+S, 0x50+S; 5, 5+n, 5 bytes | P20, P140-141, P454, P516-519 | agrees |
| 43 | S is bit 0 of Kind; low byte first; payload in order, any values | P51-52, P485, P520 | agrees |
| 43 | least significant bit first: bits 0 to 3 on D0 to D3, then bits 4 to 7 | P56, P391, P428 | agrees |
| 47-52 | Check over Kind, Count, Payload; 0x1651, start 0xFFFF, 0x8A68, inverted, low byte first | P41-52 | agrees |
| 54 | the example of section 4 | S42 | agrees, computed |
| 58 | FR high for 20 us or more between frames | P341-343 | agrees, 30 ns looser (questions 4) |
| 60 | the node waits for every byte of a command | P353-354 | agrees; a start is accepted from the moment when the transfer of the last byte begins, 5 us early (questions 5) |
| 61 | one answer frame of 5 bytes after every node frame | P454, P497, P505, P578-580 | agrees |
| 62 | when a node frame is good; ACK with its S; a bad frame changes nothing, the wires stay released | P481, P486-497; S60-85 | agrees |
| 63 | when an answer is good | P78-82 (asserted for every planned answer), P458-461 | agrees |
| 67 | node frame 0 us, and 20 us after the last frame, to 200 us + b x 10 us; b counts the first byte too | P341, P353-359, P370-375, P586 | agrees; latest is 2 us looser |
| 68 | answer frame 20 to 40 us | P341, P345, P579 | agrees, 30 ns looser |
| 69 | repeat 20 to 100 us, after the first three bad answers | P341, P351, P458, P582 | agrees, 30 ns looser |
| 70 | report: first byte 0 us, last byte 230 us | P233-236, P546-550, P555-561, P591 | looser: report_times lets a report pass that is complete after 245 us and notices one after 250 us (one look at the queue takes 12 us); the other tests allow 292 us at the computer. Said in questions 10 |
| 72 | the latest start counts from the moment when the report before was taken | P373-375 | agrees |
| 72 | late report bytes are kept; later limits count from the moment when they are taken | P560-561, P215, T237 | agrees, with one reading that is stricter than the letter: questions 7 does not move the limits inside an exchange. It matters only for a node that already runs the next exchange while a report byte is held up (slow_computer). Keep it, it is written down |
| 78-81 | the four kinds of bad answers | P89-116; T118-164, T182-186 | agrees; all 40 single bits, each single bit of Kind with a right Check, 1 to 9 nibbles late |
| 83 | at most 42 us; three repeats; then give up, report, next command | P458-463, T118-127 | agrees: 40 + 1.54 + 0.015 us |
| 85 | no byte of a bad answer reaches the computer | P546-554 | agrees |
| 89 | S = 0 in ZERO; DATA takes the opposite of the command before, whatever its result; first is 1 | P187 | the model agrees; **the tests do not show it after a given-up ZERO: change 1** |
| 89 | a repeat keeps Kind and payload | P515-521 | agrees |
| 91 | what the partner remembers, obeys and drops | P162, P485-492; S56, S169 | agrees |
| 93 | after a give-up the computer should send ZERO | T201-202 | agrees (advice to the computer, no rule for the node) |
| 97 | T is 65535 at power-on, whole us, runs on through frames and waits | P393-395, P524-534; T195-199, T228-237 | agrees, tried up to 5.4 ms (**change 2**) |
| 97 | T stops at 65535 and never wraps | P531-532; S89-100; T243-258 | agrees, **only with R21=1: change 2** |
| 97 | the end of a ZERO frame sets T to 0: node after each, partner after each good one | P498-499; P488-489 | agrees |
| 99 | Count is T at the fall of FR; a repeat has a new Count | P530; P347 | agrees |
| 101 | 65535 until the first ZERO frame has ended; then v-10 to v+1, 65535 for every higher value | P526-532 | agrees, v is taken with 30 ns of tolerance |
| 103 | the node only reports the Count of a good answer | P461; T110-114 (0, 65535) | agrees |
| 109-112 | commands 0x00 and n with n bytes; early commands wait, in order | P136, P511-513; T182-186 | agrees; all 73 commands of the tests are legal |
| 114-117 | one report for every command: repeats, Count low byte first; or EE 00 00 | P461, P543-556 | agrees |
| 122 | an ACK always has 5 bytes, the node opens the answer frame | P454 | agrees |
| 127-173 | R1 to R24 | as above | they repeat the statements above; the numbers in the messages of the partner fit the text |
| 181-203 | example 1 | T88-96, S31-32 | agrees, computed |
| 207-248 | example 2 | T91-102, S33-36 | agrees, computed |

The text does not say which of P0 to P5 is which wire. The order CK, FR, D0 to D3 stands only in T4 and P17; questions.md could say it too.

## 2. What has to change before the freeze

1. **test_inv_f4.py, line 123 (no_answer): a DATA command must come before the ZERO command that is given up.**
   Section 7 says "the opposite of the S of the command before, whatever the result of that one", and R17 says that S is 1 after ZERO. In the 11 tests only one DATA command follows a given-up ZERO (T124), and that ZERO is the first command after power-on, so S was 0 anyway. The other given-up ZERO (T201) is followed by a second ZERO (T202). A program that sets S to 0 only when the ZERO is acknowledged **passes all 11 tests**. If the partner did get that ZERO and only its answers were lost, the next DATA with S = 0 counts as a repeat, is acknowledged and dropped: the payload is lost and the report looks good. Insert before line 123:

       p.send([1, 0x6E])                                                           # S = 1

   Tried on a copy: that program now fails in no_answer ("R17 broken: Kind is 0x30 instead of 0x31"); the right nodes normal and brisk pass all 11 tests, slow and fast the changed ones. It costs 0.17 ms.
   To keep the selftalk complete, also tried: in N173 `"given_up_zero_keeps_s": ("R17", dict(keep_s=lambda s, zero, good, before: before if zero and not good else s)),` and in S147 `"given_up_zero_keeps_s": [([1, 0x5A],), ([0], silent(), silent(), silent(), silent()), ([1, 0x81],)],`.

2. **test_inv_f4.py, lines 7-8 and 23-24 (and questions.md 9): R19 above about 5 ms is not checked either, not only R21.**
   In the 11 tests the largest time from a ZERO frame to a later node frame is 5403 us (at the pace of the examples). A T of 13 bits passes all 11 tests, and one of 14 or 15 bits must pass too, as it differs even later; so does a T that runs 0.02 % fast. `R21=1 ... count_stops` notices 13 bits, 15 bits, 0.02 % fast, 0.1 % slow and a wrap at 65536, and passes the normal, the slowest and the fastest right node. So the header has to name both statements, and the rules of the freeze have to say that this run must pass for every program. Without it T can be wrong over 90 % of its range with every test green.

3. **test_inv_f4.py, lines 107-108 or 112-113 (lengths): the words or two numbers.** "Changes every wire with every nibble" is not true for the Counts 0xA55A and 0x5AA5: their middle nibbles are equal (5 5 and A A). 0x5A5A in both lines does it; tried on the copy, right nodes pass.

**To decide, not an error in a test:** the header gives all tests together 40 ms. A right program with the pace of the examples needs 31.7 ms, the slowest one that the text allows 61.7 ms, the fastest 21.4 ms. `./run model` does not stop at 40 ms. If the run on the chip or a rule of the freeze does, a slow program that is right cannot pass. random_frames is the largest part (18.7 of the 61.7 ms).

## 3. Statements that no test checks

- R17 for a DATA command after a given-up ZERO that followed S = 1 (change 1).
- R21, and R19 from about 5.4 ms on: only with R21=1, and there only near 65.3 and 65.7 ms.
- R19 where T carries into its high byte: none of the 106 node frames after a ZERO frame begins within 1 us of a multiple of 256 us (at the pace of the examples). A T whose two bytes are read 1 us apart passes all tests. With another program it is chance, so a program that keeps T in two bytes has to be read for this.
- Section 1: the 20 us after "ready", and commands that already wait then. The bench starts the computer 50 us after the program, so this is tried only on a program that needs more than about 50 us to get ready.
- Section 1: CK before "ready" (a node that first drives it high passes), and what CK and FR do before the program starts.
- The last part of some limits: ready up to 102.5 us, a node frame up to 2 us late, a report complete up to about 245 us or begun up to 12 to 25 us too early.
- R24 for the report of a given-up command (slow_computer has only good answers).
- R6 for payloads of 10, 12 to 16 and 18 to 31 bytes.
- Section 2, "the node takes it when CK falls": from outside only the window in which the nibble is steady can be seen.
- The rules for the partner (sections 5, 7, 8) are checked in the selftalk only; the chip has no part in them.
- P6 and P7 (questions 11).
