# Review of the Lamplight tests (inv_f2) before the freeze

**Result.** Apart from three comments, nothing in the tests is wrong. There is no wrong start value, no wrong bit order, no limit that is tighter than in the text (one documented exception, see part 4) and no wait without an end. Both examples agree bit by bit. All ten right nodes that I tried pass, also the slowest and the fastest that the text allows.

The tests do let some nodes pass that break a sentence of the text. Four places in `test_inv_f2.py` should change for that reason before the freeze (part 2). `proposal.diff` has these changes. With them all right nodes still pass, and the eight tests take 39.2 ms of simulated time instead of 38.2 ms.

Read for this review: `t/spec.md`, `t/questions.md`, the bench in `t/read` and the four files in `t/tests`. No file of the tests was changed; `./run` added its own three logs to `t/out`. The line numbers belong to `test_inv_f2.py` of 06:45 (sha256 8f926fed...) and `partner_inv_f2.py` of 06:16 (38b520ad...).

- **P** is `tests/partner_inv_f2.py`, the partner model that judges everything.
- **T** is `tests/test_inv_f2.py`, the eight tests of the chip.
- **N** is `tests/node_inv_f2.py`, the author's node model. It has its own copies of the numbers (lines 12, 33-48, 52, 71-75, 112-114, 129-130, 136, 147-153, 163, 169-178, 186-202), and all of them agree with the text too.

## Added after 08:05

The author changed the tests until 08:23 and the text at 08:18. This part is about these files: `test_inv_f2.py` of 08:23 (sha256 41ecf1f7), `partner_inv_f2.py` of 08:20 (0fb3afd2) and `spec.md` of 08:18 (de18c78e). T here means that newer file. All other parts are about the files of 06:45. At 08:29 the test file was saved once more (6b9d9a10): only `checks_and_kinds` has two frames in another place, so the line numbers and the gap below are the same.

**One gap is still open: no frame that is right except for too many bits comes while a LOST is awaited.**

- Text: section 9, fault 1 and "no new start of the watch"; R24.
- Reason: in `silence` every frame with too many bits has a second fault as well (T 177, 187, 188), and in `long_frames` no LOST is due. So a node passes that starts its watch at bit 95 of a right frame and looks only afterwards whether DOWN stays high. This is a likely mistake, because the frame ends 65 ns after the middle of bit 95, but the surplus may show up to 1000 ns after it. The node passed all eight tests of 06:45, of `proposal.diff` and of the current file. I had missed it before.
- Change: move T 187 up, in front of T 180, and put this line in its old place:
  `await wrong(1, frame(other, LIFE) + bits_of(0x00), "a surplus byte 00", "R14")`
  Such a node then reports LOST 1.65 ms too late, whatever its usual time is. This costs 0.4 ms, about 42.7 ms in all.

**One order could be better.** The cut frame of T 158 is the first frame after SETUP. A node that starts its watch at a cut frame is therefore only 0.41 ms late. It is noticed if it reports LOST at 2500 us (tried), but not if it does so before 2452 us, because 2860 us are allowed. Exchange T 158 and T 161; fault 2 loses nothing, as T 185 and 186 test it too. This costs nothing. The files of 06:45 and my `proposal.diff` did not notice this node at all, so the author's version is the better one.

I worked out both changes by hand and did not run them, because the processor time was needed.

**What I tried with the newer files**

- 13 right nodes pass all eight tests. They ran with the file of 08:17, whose code differs only in one seed (17 instead of 18 in `checks_and_kinds`).
- 21 of the 22 gaps of part 5 are closed. The last one, a start word later than bit 23, is in the list of `questions.md`.
- Of the 79 other mistakes that one of the changed tests had noticed first, I ran 11 again, and all were noticed. Then I stopped.
- I read the newer text against the model: the new rules agree with it. The examples again show no difference. Not tried: a node that takes a LOAD byte only after almost 1000 us, which section 10 now allows. By reading I found nothing that would refuse it.
- `questions.md` says that "no fault may put off a LOST that follows an earlier one". T 184-188 try this for the faults 1 and 2 only; 3 and 4 come before the first LOST.

Since 08:06 I also corrected some wording in parts 1 to 5. None of it changes a test.

## 1. The text, sentence by sentence

The first column is the line of `spec.md`.

| Text | Statement | Where it is used | Result |
|---|---|---|---|
| | **1. Features that disagreed** | | |
| 7 | One frame length, nine bytes after the start word | P 80, 111 | agrees |
| 8 | Both sides send signs of life, the node only as an answer | P 315-318, 475-503 | agrees |
| 8 | ... at the same interval | T 125 only | not checked, part 3 |
| 9 | Least significant bit first on the wire; header check from whole bytes, most significant bit first | P 70, 55-57 | agrees |
| 10 | Only a frame with the node's own address is answered | P 407, 451, 453 | agrees |
| | **2. Wires and bits** | | |
| 14 | The partner always drives DOWN | P 225, 425; the node must not: P 208-209 | agrees |
| 14 | The node always drives UP, high at rest | P 210-215, 315-318 | agrees, from 50 us after the start of its program (question 8) |
| 14 | Push-pull, 3.3 V | P 212-215 for push-pull | agrees; the voltage cannot be checked here |
| 14 | Until its program runs the node releases UP, which is high | P 189-200, from the end of the reset on (T 71) | the level agrees; driving UP high too early is not reported, which does no harm |
| 16 | A bit lasts 130 ns; 0 is high, then low; 1 is low, then high | P 27, 95, 116, 139-144 | agrees |
| 16 | A change in every middle, one more between equal neighbours, no stuffing | P 95-98, 141, 160 | agrees |
| 18 | Bits 0 to 95; time 0 is the middle of bit 0; middle of bit k at k x 130 ns, its border 65 ns earlier | P 95, 132, 155 | agrees |
| 18 | If bit 95 is 0, the wire goes high at 12415 ns | P 99-100 | agrees |
| 22 | Bit time on DOWN 129.74 to 130.26 ns | P 36 | agrees, both ends are sent |
| 22 | Bit time on UP 130 ns | P 35, 155 | agrees |
| 23 | Changes on DOWN within 5 ns | P 86-92 | agrees, -5 and +5 ns in six patterns |
| 23 | Changes on UP within 15 ns | P 157; T 112, 127 | agrees: 15.000 ns passes and 15.001 ns does not, at each of 137 changes |
| 24 | Half bits are steady except for 5 and 15 ns at their ends | P 156-161 | agrees; the number of changes has to be right too, as the text speaks of one change |
| 26 | The partner must accept the 15 ns | P 157 | agrees |
| 26 | The bit time alone may move bit 95 by 25 ns | P 36, 95 | agrees: 95 x 0.26 = 24.7 ns |
| | **3. Frame** | | |
| 34-35 | Run 0 1 ... 0 1, start word D8 sent as 0 0 0 1 1 0 1 1 | P 30, 80, 146-147 | agrees |
| 36-40 | Address, kind, header check (low byte, high byte), d1 to d4, payload check | P 80, 124, 145 | agrees |
| 42 | Header and payload are nine bytes | P 111 (72 bits) | agrees |
| 44 | The node may miss bits 0 to 7 | nothing asks for them | agrees: nodes that miss 5 and 8 bits pass |
| 44 | The start word is where the last eight bits are D8 for the first time | P 110-118 | agrees; no frame has D8 later than bit 23, part 3 |
| | **4. Checks** | | |
| 48 | Start value 7FF, polynomial 595; address, then kind, bit 7 first; XOR with bit 10; shift | P 54-61, N 33-39 | agrees: both are equal to my own calculation for all 65536 pairs |
| 48 | C is sent as it is, low byte first, bits 10 to 8 in the high byte, five fill bits 0 | P 79-80, 125 | agrees |
| 48 | A fill bit 1 makes the check wrong | P 125; T 152, 170, 172-174 | agrees, each of the five bits is tried alone |
| 50 | Payload check is the sum modulo 255; FF is always wrong | P 65, 126; T 207, 272 | agrees |
| 52 | 506, 12B, sent 2B 01; 746 modulo 255 = 236, sent EC | T 28 | agrees |
| | **5. Kinds and answers** | | |
| 58-61 | Kinds 11, 22, 33, 44 | P 28, 126, 149 | agrees |
| 59, 61 | Data of LIFE and EMPTY are 00; the receiver of LIFE ignores them | P 499-500; T 273 | agrees (question 4) |
| 60 | ANSWER has the four bytes of one LOAD | P 492-498 | agrees |
| 63 | Own address: exactly one answer; LIFE for LIFE; ANSWER for DATA, or EMPTY if no LOAD is ready; no other frame | P 453, 490-503, 315 | agrees |
| 63 | All frames of the node carry the address 00 | P 148 | agrees |
| | **6. Addresses** | | |
| 67 | Own address 01 to FE, group, mask | T 141 (FE), T 205 (01) | agrees, both ends are used |
| 69 | Own address: taken and answered | P 407, 449, 453 | agrees |
| 70 | FF, or (A AND mask) = (group AND mask): taken, not answered | P 408, 451 | agrees; group value with bits outside the mask T 141, mask 00 T 286 |
| 71 | Otherwise no answer and no report | P 451-452 | agrees |
| 73 | GOT for taken DATA, never for LIFE | P 449-452 | agrees |
| | **7. Order and times** | | |
| 77 | A frame starts with its first change and ends 65 ns after the middle of bit 95, or where fault 1 shows | P 114, 123, 127, 426 | agrees |
| 81 | First frame 400 to 1010 us after SETUP | P 281, 417; T 291 | agrees, measured 400.0 to 1004.0 us |
| 82 | Next frame 400 us after the end of the last one | P 427, 417 | agrees, measured never less than 400.0 us, also after the last change of a wrong waveform |
| 83 | Answer after 10 to 50 us | P 477, 481 | agrees, 20 ns looser (question 1) |
| 84 | GOT and WRONG after 0 to 320 us | P 331, 333, 342, 468 | agrees, 60 us looser at the end (question 1); the 0 us can hardly be missed, part 4 |
| 85 | LOST after 2400 to 2800 us, counted from SETUP if no right frame came | P 280, 346, 357, 359 | agrees, 60 us looser (question 1) |
| 87 | An answer lasts 12.4 us and is over 63 us after the frame | P 484-488 | agrees |
| 89 | An answer that has not started after 50 us is missing; nothing is repeated | P 477-478 | agrees |
| 89 | The node never waits for an answer | none | nothing that a test could see, part 3 |
| | **8. Signs of life** | | |
| 93 | LIFE 990 to 1010 us after the last frame to the node or after SETUP | T 125 (1000 us after SETUP) | agrees; the rhythm is not checked, part 3 |
| 95 | Right frames count whatever their kind and address | P 448 | the model agrees; **no test needs LIFE to another address: change 4** |
| 95 | The watch starts with the last byte of SETUP | P 280; T 141 (220 us of pause before that byte) | agrees |
| 95 | ... and again at the end of every right frame | P 448 | agrees |
| 95 | At 2500 us, when at least two signs of life are missing | P 346, 357, 359, with the limits of section 7 | agrees: the second one is due 2032 us after the start of the last frame at the latest |
| 95 | LOST once, then the watch rests until the next right frame | P 353-354, 363 | agrees |
| 95 | Frame end between the two times: LOST before or after the report, or not at all if the frame is right | P 361, 444; T 156-159 | agrees |
| 97 | The partner watches with the same numbers and goes on with LIFE | none | the partner's own duty, part 3 |
| | **9. Wrong frames** | | |
| 101 | Every frame with a start word is tested, whatever its address | P 104-127, which never looks at the address | the model agrees; **the tests leave out two cases: change 1** |
| 101 | The first fault counts | P 113, 121, 125-126; T 149-174 | agrees, every pair of faults occurs |
| 103 | Fault 1: a middle change is missing after 165 ns | P 112-114 | agrees |
| 103 | Fault 1: DOWN is not steadily high from 100 to 1000 ns after bit 95 | P 120-123; T 241 (900 ns) | agrees, both ends included |
| 104-106 | Faults 2, 3 and 4 | P 125-126 | agrees |
| 108 | One WRONG, no answer, no GOT | P 439-442 | agrees |
| 108 | No new start of the watch | only right frames reach P 448 | the model agrees; **the tests leave out faults 3 and 4 while the watch runs: change 1** |
| 108 | A ready LOAD stays ready | P 498 alone takes a LOAD away; T 213-224, 267-276 | agrees |
| 108 | The node ignores everything until DOWN was high for 2 us | T 149, T 222 (1.9 us) | agrees after fault 1, part 3 for the others |
| 108 | Bits without a start word: no answer, no report | P 437-438; T 153, 217, 219, 242, 244 | agrees |
| | **10. Computer side** | | |
| 114-118 | C1 own group mask, C2 d1 to d4, D1 address d1 to d4, D2 fault, D3 | P 31, 272-276, 287, 441, 450, 323 | agrees |
| 120 | No other bytes; nothing before SETUP is complete | P 325-330; P 242, 265, 355 | agrees |
| 122 | LOADs in order, each for one ANSWER, the others wait | P 493-498; T 207-224 | agrees |
| 122 | Ready if the last byte was in the queue 200 us before the DATA frame | P 293, 416, 473; T 248-250 | agrees, measured 206.6 us |
| 122 | If it came later, ANSWER and EMPTY are both right | P 494, 501 | agrees, no test uses it |
| 122 | An incomplete command has no effect and holds up no frame | P 494; T 237-249 | agrees for frames; **the watch is left out: change 3** |
| 124 | An answer never waits for the computer | P 481; T 290-292 | agrees |
| 124 | Reports whole, in the order of their causes | P 323, 329, 361 | agrees |
| 124 | Slow computer: nothing is lost, everything comes D later | P 296-307; T 163-166, 290-293 | agrees (question 7) |
| | **11. Statements to test** | | |
| 128 | R1 | P 189-200, 213-215, 315-318, 503 | agrees, from the end of the reset on |
| 130-134 | R2, R3, R4 | P 144-154; P 137, 155-161; P 477, 481 | agrees |
| 136 | R5 | P 36, 395 | agrees, in every frame that `send()` sends without a style |
| 138-140 | R6, R7 | P 474, 492-502; T 110, 176, 207-224, 246 | agrees |
| 142-146 | R8, R9, R10 | P 449-452, 490; T 125, 190, 196, 273 | agrees |
| 148 | R11 | T 187, 190-191 | agrees: all four addresses, and one stranger for each bit of the mask |
| 150 | R12 | T 234, 246, 250 | agrees, for DATA only, part 3 |
| 152 | R13 | P 451-452; T 191 | agrees |
| 154 | R14 | T 149-151, 154-157, 213-223, 240-241 | **no cut inside the header: change 2** |
| 156 | R15 | T 152, 170, 172-174, 267-268 | agrees |
| 158 | R16 | T 168, 270, 272 | **never with LIFE: change 1** |
| 160 | R17 | T 171, 274-275 | **never to a node outside the group: change 1** |
| 162-166 | R18, R19, R20 | T 149-174; T 213-224, 240-246, 267-276; P 331-345 | agrees |
| 168 | R21 | P 353-360; T 128, 166, 175 | agrees; judged loosely after an earlier LOST, part 3 |
| 170 | R22 | T 141-160 | agrees |
| 172 | R23 | T 192-196, 293 | agrees except for change 4 |
| 174 | R24 | T 149-157, 168-175 | **faults 3 and 4 are missing before the first LOST: change 1** |
| 176-182 | R25, R26, R27, R28 | T 163-166; T 176, 207-224; T 237-250; T 163-166, 290-292 | agrees |
| | **12. Example 1** | | |
| 196-238 | Header checks 12B and 3AD, payload checks EC and 15, all bits, halves and changes | T 28-35, 110-115 | agrees with my own calculation, with `frame()` and with `wave()`: no difference |
| 188-194 | 0, 400, 412.415, 422.415 to 462.415, 412.415 to 732.415 us | T 110; P 281, 468, 481 | agrees; the LOAD is complete after 114 us instead of 100 us, which changes nothing |
| | **13. Example 2** | | |
| 253-322 | Header checks 28E, 6F5 and 594, payload checks 00, all bits, halves and changes | T 36-50, 123-130 | agrees, no difference |
| 244-251 | 400, 412.415, 1000, 1012.415, 1022.415 to 1062.415, 3412.415 to 3812.415 us | T 123, 125, 128; P 357-359 | agrees |

## 2. What has to change before the freeze

After the freeze nobody can close these gaps. For each of them I built a node with the named mistake: it passes all eight tests as they are, and it is noticed with `proposal.diff`.

**Change 1. T 150 and 151 (`silence`): send fault 3 and fault 4 while the watch still runs.**

- Text: section 9, "The node tests every frame that has a start word, whatever its address" and "no new start of the watch"; R16, R17, R24.
- Reason: the frames before the first LOST have the faults 1, 1, 1, 2, none and 1. Fault 4 goes only to the own address and to FF (T 171, 274, 275). No LIFE ever has a wrong payload check (T 168, 270, 272).
- These nodes pass today: one that starts its running watch again at a frame with fault 3 or 4 (after fault 3 it is noticed only if it also wakes a resting watch); one that looks at the kind only when the frame is meant for it; one that does not test the payload check of LIFE. They are likely mistakes, because a program tends to sort by address or kind first.
- Change: `frame(other, LIFE, pay=0x40)` with fault 3 and `frame(other, EMPTY)` with fault 4 take the places of T 150 and 151. The two old frames move behind T 174, so nothing is lost. This costs 0.7 ms.

**Change 2. T 215 (`cut_frames`): cut one frame inside the header.**

- Text: R14, "A frame cut between the start word and bit 95"; R19. The docstring in T 202 promises cuts "from every state of the node".
- Reason: the cuts come after the bits 22, 23, 60, 61 and 94. None lies in bits 24 to 55, while 60 and 61 test the same state twice.
- These nodes pass today: one that gives no WRONG for a cut in the header; one that does not set its header check back after such a cut, and so refuses the next right frame.
- Change: `[:61]` becomes `[:45]`, cut after bit 44. This costs nothing.

**Change 3. T 143 (`silence`): an incomplete LOAD behind the complete one.**

- Text: section 10, "An incomplete command has no effect and holds up no frame."
- Reason: `long_frames` shows that frames and reports go on while a LOAD is incomplete, but no LOST is due there. A node whose watch stands still while it waits for the rest of a LOAD passes today.
- Change: add `p.load(*data(4), only=3)`. This costs nothing.

**Change 4. T 293 (`slow_computer`): let a LIFE to another address keep LOST away.**

- Text: section 8, "Each side watches for right frames of the other, whatever their kind and address"; R23.
- Reason: LIFE to other addresses (T 190, 191) always stands between DATA frames 412 us apart, so it never matters. A node for which it does not count passes today.
- Change: LIFE to `own ^ 0x80` ends 2398 us after the last frame, and the DATA follows it. This costs 0.4 ms.

**Comments and docstrings only**

- T 208: the bytes C2 C1 D8 A1 have the sum 764, not 254. The check FE is right.
- T 8-9: the waveforms sent with `play()` (T 156, 222, 239-245) have 130 ns and exact changes, not the ends of the bit time.
- T 13, 136-139 and 282-284 have to follow the changes above. T 202 becomes true with change 2.

## 3. Statements that no test checks

**Not possible here, or the partner's own duty:** 3.3 V; UP during the reset itself (R1 says "from power-up on"); the partner's LIFE every 990 to 1010 us, its own watch and its report to its user; that it repeats nothing; that the node never waits for an answer.

**Left out on purpose and listed in `questions.md`; I agree with each:** frames before SETUP is complete; a run with wrong bits; a middle change 141 to 165 ns after the one before; a low later than 1000 ns after bit 95; a frame 2 to 400 us after a wrong one; a right frame that ends between the two times of LOST; a LOAD that came less than 200 us before DATA, and that it then serves the next DATA.

**Not checked and not listed there:**

- The limits of a LOST that follows an earlier LOST (R21, R25). In `silence` the computer stands still until 2.6 ms after the frame, so nobody sees a LOST that is too early, and D moves the latest time to about 5.5 ms. Nodes whose watch then lasts 500, 2000 or 4500 us pass, and so do nodes that only DATA or only their own frames wake up. Option: after T 175 `await p.send(frame(other, LIFE))` and `await p.lost()`. I tried it on top of the proposal: all right nodes pass and these five mistakes are noticed. It costs about 3 ms, so the decision is yours.
- That faults 1, 2 and 4 do not wake a resting watch. T 169 and 175 wait long enough for the first frame only, the one with fault 3.
- LOST while two or more complete LOADs wait, and more than five LOADs at once.
- R12 with LIFE: an own address that fits the group only gets DATA.
- The 2 us of high after faults 2, 3 and 4.
- A start word that comes later than bit 23, and a start word that is wrong only in its bit 1, 2, 5 or 6.
- Single wrong bits 0-4, 6-8 and 10 of the header check and 0-6 of the payload check. Bits 5, 9, 11-15 and 7 are tried. This is a sample, which is enough.
- R11, "no other address", with seven strangers and not with all.
- Anything that shows only after more than 10 ms, such as a counter that overflows.

## 4. Limits that differ, and checks that can hardly fail

- **Looser than the text:** the answer by 20 ns (P 481); the latest times of reports and LOST by 60 us (P 33). Both are in `questions.md`. Not in there: the earliest times 0 us and 2400 us are judged when the byte reaches the computer, so a report may leave the program some 5 to 60 us too early (P 331, 357). For GOT and WRONG this means that the 0 us is hardly checked at all: a node that hands over D1 already 7 us before the end of every right DATA frame that it takes passed `addresses` in 37 runs. Only `long_frames` notices it, because there its D1 is out before the surplus byte comes. The bench cannot do better.
- **More than the text:** the node has to take a waiting byte within 1000 us (P 263, question 3). The text has no such limit, but without it a LOAD might never be ready.
- **Two readings that are not in `questions.md`:** the extra time D of LOST ends with the next right frame (P 448); no test depends on it, but the option in part 3 would. A change sooner than 97.5 ns after a middle change counts as a border change (P 112); no frame comes near that limit.
- **Checks that no node can fail:** T 114-115, 129-130, 112 and 127 repeat what P has already judged; they still compare the model with the tables of the text, which is useful. P 387-388 guards only the test itself. P 332 can hardly fail, as just said; called by hand it works. Every other check of P was seen to fail with a wrong node or a wrong waveform.
- **Waits:** all of them end. P 263 gives up after 1000 us, P 346 ends `lost()`, P 477 ends the wait for an answer, and each test stops after 60 ms of simulated time.

## 5. How this was checked

- `examples.py`: both examples worked out from the text alone, then compared with the text, T 28-50, `frame()`, `wave()` and `verdict()`: 0 differences.
- `offline.py`, `offline2.log`: 3900 waveforms stay within 5 ns; `verdict()` gives the same as my own decoder for 1500 rows of bits; the limits of fault 1, of the 15 ns and of the times of reports are exact.
- `h/node_rev.py`: a second node, written from the text without N. It passes all eight tests with its defaults and in six settings at the limits of the text (slowest, fastest, three random ones, one that rarely looks into the queue). N passes with its defaults, slowest and fastest.
- `mistakes.tsv`: 178 nodes with one mistake each. The tests notice 134. Of the other 44, 20 ignore one single bit of the start word or a check, 2 are late by less than the 60 us that the bench needs, and 22 are gaps. The changes of part 2 close 11 of the 22, and the option in part 3 closes 5 more. One late LOST (2840 us, also inside the 60 us) is noticed only by chance, and no longer with the proposal. A GOT that begins 330 us or more after the frame is noticed; one that begins after 320 us is not.
- `./run model test_inv_f2`: 8 of 8 pass. `./run null test_inv_f2`: 8 of 8 fail, as wanted. `./run selftalk selftalk_inv_f2`: 17 of 17, as wanted.
