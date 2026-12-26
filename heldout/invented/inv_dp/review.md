# Review of the tests of inv_dp before the freeze

Reviewed on 2026-12-26 from 08:49 to 10:32 KST. Not opened: the chip's source, its firmware, `t/TASK.md`, `t/run`, `t/extra`.

Short names: **P** = tests/partner_inv_dp.py, **N** = tests/node_inv_dp.py, **T** = tests/test_inv_dp.py, **S** = tests/selftalk_inv_dp.py, **B** = read/BENCH.md. The numbers behind them are lines. "Text 24" is line 24 of spec.md, "Q5" is point 5 of questions.md.

## Result

- **Four points have to change before the freeze** (section 2). In points 1 to 3 a node that breaks the text passes all 14 tests, although the tests mean to look at that sentence. In point 4 the node model itself breaks a sentence, and no test sees it.
- Everything else that the tests check agrees with the text. No test asks for more than the text; there is no wrong start value, no wrong bit order and no wait on which a test can hang. Both examples agree level by level and byte by byte.
- Section 3 lists the statements that no test checks. For three of them a finished test is ready.
- The new tests are in `additions.py` in this folder. I changed nothing in `t`; `./run` added its logs to `t/out`.

| How it was checked | Result |
|---|---|
| `./run model test_inv_dp`, `./run selftalk selftalk_inv_dp`, `./run null test_inv_dp` | 14 of 14 pass, 4 of 4 pass, 0 of 14 pass: all three as wanted |
| Both examples and the check value, worked out from the text alone (`examples.py`) | equal to the text, to P and to N; the check values of all 4096 headers are equal in P, N and my own calculation |
| All 173 frames that the 14 tests send, read by a decoder of my own (`audit.py`) | every frame is what its test says, and its times are inside the limits of the text |
| The unchanged tests on 38 nodes that are right in unusual ways: earliest, latest and random times, other readings of Q3, Q6 and Q12, and a node of my own written from the text only (`mutants.py right`, `own_node.py`) | none is refused |
| The unchanged tests on 139 nodes that each do one thing differently from the text (`mutants.py wrong`, `mutants2.py`, `proposed2.py`) | 25 pass; the ones that matter are in sections 2 and 3 |
| N with one number, comparison or statement changed at a time (`automut.py`) | 122 of 586 changes pass. In nearly all of them the node is still right by the text; the others are in sections 2 and 3, and Q11 |
| Can every check of P that judges the node complain? A wrong node for each (`fired.py`, `fired2.py`, `after_release.py`) | yes, except P 381 (end of section 2) |

The first row ran on the simulator. The other runs used a small stand-in for cocotb (`mock/`) that executes the unchanged test files. The additions ran on both.

## 1. The text, sentence by sentence

| Text | Statement | Line of the model or test | Verdict |
|---|---|---|---|
| 5 | The node only answers, the partner starts every exchange | P 201-209, called in P 224, 227, 237, 250, 270, 318, 689; T 65-79 | agrees; for the time after an answer see point 1 |
| 5 | A side drives both wires or releases both; a released wire is high | P 172-175, 382-385; N 99-101; tb_wires.v 7, tb.v 47 | agrees |
| 7-12 | Level 1 = A high B low, level 0 = A low B high, low gap = both low, released = both high | P 18; N 15 | agrees |
| 14 | The two wires of a change move within 100 ns | node: P 295, 315-316; partner: P 94, 137-138 with T 88-89, 361 | agrees |
| 16 | At rest the partner drives level 1 | P 164, 238, 271 | agrees |
| 16 | The node releases both wires from power-on, except in its own frame | T 67-77; P 318, 689 | agrees |
| 18 | T of the node is 26 us | P 15, 329, 339; N 51 | agrees |
| 18 | T of the partner is 22.1 to 29.9 us, the same within one frame | T 13-14, 90-93, 361; P 100 | agrees |
| 24 | Low gap: partner 1.9 T to 2.1 T, node 51 to 53 us | P 104 with T 90-93, 361; P 322; N 51 | agrees |
| 25 | Mark: level 1 for one T | P 106, 324; N 51, 288 | agrees |
| 26 | Preamble 01010101, edge 0 is the fall of A, changes at k T | P 110-114, 325-329; N 176-191, 289-290 | agrees |
| 27 | The header's start bit begins 8 T after edge 0 | P 111, 119, 327-329; N 179-186, 291 | agrees |
| 28 | N = 0 to 64 payload characters | P 73-78; T 105 (64), 346 (0) | agrees |
| 29, 45 | The check is the first character after the N-th payload character | P 78, 354, 364-370; N 241, 250-254; T 210-211 | agrees |
| 31 | Character: start bit 0, 12 data bits, stop bit 1; level 1 between characters | P 64, 123-128, 335-343, 371; N 208-223, 273-277 | agrees |
| 33 | Header most significant bit first, type in bits 11..7, N in bits 6..0 | P 64, 73, 344-351; N 235-236, 283, 292 | agrees |
| 35-41 | Types 1 to 5, who sends them, their N | P 16, 593, 607-611; N 14, 237, 282-283 | agrees |
| 43 | Payload: byte in bits 7..0, 0000 above, bit 0 first; check and urgent characters in the same order | P 62-64, 344, 355-367; N 243-251, 299, 305-307 | agrees |
| 49 | Polynomial 0xE09, start 0x000, no inversion, f = bit 11 XOR b before the shift | P 50-55; N 35-41, 240, 293 | agrees |
| 51 | Input: header bit 0 first, then the payload bytes bit 0 first; no bits 11..8, no urgent characters; the check carries the final value | P 51-52, 78, 353; N 240, 248-249, 293, 308 | agrees |
| 53 | WRITE 31 A5: header 0x082, check 0x983 | T 38-39; S 75 | agrees |
| 59 | Partner: edge 0 one T after the gap, every change on its time, all within 1 us | P 106, 111, 126, 137; T 88-93 (all at the worst side), 361-362 | agrees |
| 61 | Partner's start edges 14 T to 17 T apart | P 129; T 90-93, 363 | agrees |
| 63 | Node: the same 1 us, mark 25 to 27 us, start edges 363 to 390 us apart | P 310-311, 329, 339; P 324; P 372 | agrees |
| 67 | M = edge 0 to edge 7, T = M / 7 | N 187-191; P 131-132; T 88-93 (M 1 us too long and too short) | agrees |
| 67 | New timing from every start edge | N 225-229; T 90-92 (17 T apart) | agrees |
| 67 | One look in each bit, at 0.3 T to 0.7 T | N 57, 197; T 193-196 and 249 use the numbers only for the time of the report | not checked, section 3 |
| 69 | A low gap is real after 35 us, whenever the node is not sending | N 120-121, 133-150; T 229 (30 us is none), 185, 231-237 | agrees; between E and the answer N 281 does not look, section 3 |
| 73 | E = start edge of the check + 14 T | P 130, 374; N 256, 313 | agrees |
| 76 | The partner releases at E + 26 to 100 us | P 234, 249-251; T 90-93, 364 | agrees |
| 77 | The node's low gap begins at E + 200 to 600 us | P 255-257, 319-320; N 55, 281 | agrees; E from T or from M / 7 (Q5) |
| 80 | The node releases at E + 26 to 100 us | P 375-380; N 55, 313 | agrees |
| 81 | The partner drives level 1 again at E + 200 to 600 us | P 269-271; T 91 (600), 364 | agrees |
| 83 | The partner's next low gap comes 200 us later or more | P 165, 217, 239, 272 | agrees |
| 85 | No answer: level 1 again at E + 1000 to 2000 us; after a broken frame E is its last change | P 229-239 | agrees; only 1000 us is used |
| 89 | Urgent character: directly before a payload character, 0xF00 + byte, not counted in N, never two in a row, none before the header or the check | P 62, 71-78, 355-357, 627-643; N 294-301; T 153, 160, 210-211, 261-263 | agrees |
| 91 | The node reports it without waiting for the check, also if the frame fails | P 525, 556-561; T 212-213, 216 | agrees |
| 93 | The node's urgent byte takes the first allowed place; it must if complete 200 us before a character ends | P 624-651 (the 200 us: 631); T 108-117, 155-160 | agrees |
| 93 | Otherwise it waits for the next DATA frame | P 648-651; T 152-160, 327-339 | agrees |
| 97 | Good WRITE: ACK | P 593 | agrees |
| 98 | Good ASK: DATA, or NONE if no answer is stored completely; an answer complete 200 us before E must be used | P 606-611; T 141-142, 328-331 | agrees |
| 99 | An answer is sent once, then the store is empty | P 619; T 138-140 | agrees |
| 101 | The node never repeats a frame | P 687-689; T 79 | **the wait has no effect: point 1** |
| 105 | One error code, no answer, everything ignored until the next low gap | P 229-239, 504-532, 653-674; T 209, 217-218, 249, 263, 274, 276, 306-309 | agrees |
| 109 | 01: wrong check | T 206-213 | agrees |
| 110 | 02: no start edge by 18 T to 19 T | P 22, 525; T 174-178, 214-218 | **too loose: point 3** |
| 110 | 02: low gap before the check has ended | T 181-186, 231-234, 386 | agrees |
| 111 | 03: equal wires at a look, stop bit 0, bits 11..8 neither 0000 nor 1111, two urgent characters | T 248-263, 387-399 | agrees |
| 112 | 04: type not 1 or 2, N above 64, ASK with N not 0 | T 271-276, 400-404 | agrees |
| 113 | 05: edge 0 not within 100 us | T 282-283, 307-309 | **no frame without edge 0: point 2** |
| 113 | 05: edges 1 to 7 and the header's start edge not 20 to 33 us apart; M outside 150 to 217 us | T 291-296 (18 and 35 us), 301-306 (edge missing), 297-300 (144.9 and 224 us) | agrees |
| 115 | Both wires low at a look: 35 us long is code 02, shorter is code 03 | N 199-204; T 193-196, 231-234, 251-255 | agrees |
| 117 | A start edge 17 T after the previous one is accepted | T 90-92 | agrees |
| 123-126 | The two commands | P 439-443; N 332-352 | agrees |
| 128 | Commands in order, within 100 us | P 461-477 | the order agrees; the 100 us are not checked, section 3 |
| 128 | L only into an empty store, U only when no urgent byte waits | P 465-468; T 132-139, 155-160 | agrees |
| 128 | A command that cannot be taken holds back those behind it | P 463-468, 636-638; T 132-137 (L before U) | agrees; U before L is not tested, section 3 |
| 130 | Wrong first byte: dropped, 06. L with n = 0 or above 64: both bytes dropped, 06, the rest is read as new commands | T 322-329; N 335-337, 344-345 | agrees |
| 132 | The node never waits for the computer | T 328-347 | agrees |
| 138-146 | The reports and the moments of their causes | P 390, 471, 475, 557-561, 590-591, 603-604, 617-618, 644-645, 667-668 | agrees |
| 148 | Every byte comes from its cause to 300 us after it | P 21-22, 497-502, 524-531 | agrees: 365 us = 300 + 60 (B 17) + 5 for rounding |
| 148 | Reports keep the order of their causes, the bytes of one report stay together | P 506-523 agree; N 222-223 and 255 do not | **the node model is wrong: point 4** |
| 152 | R1 | T 65-79; P 224, 227, 237, 250, 270, 318, 689 | agrees; for the time after an answer see point 1 |
| 153-155 | R2, R3, R4 | P 317-324; P 326-329, 339; P 372 | agree |
| 156-157 | R5, R6 | P 250, 255-257, 318-320; P 375-380 | agree |
| 158-159 | R7, R8 | T 90-93 | agree |
| 160-161 | R9, R10 | T 37-42, 105, 153; T 78, 92, 330 | agree |
| 162-163 | R11, R12 | T 50-59, 120-122, 137-142, 219; T 139-140 | agree |
| 164 | R13 | T 206-213 | agrees |
| 165 | R14 | T 214-218 | agrees for a frame that stops; for the limit see point 3 |
| 166-168 | R15, R16, R17 | T 231-238; T 247-249; T 273-274 | agree |
| 169-171 | R18, R19, R20 | T 37, 153; T 50-59, 154-160; T 153, 330, 346 | agree |
| 172-173 | R21, R22 | T 132-138 with P 471; T 325-326 | agree |
| 174 | R23 | P 349, 360, 365, 521; T 38-42, 54-59 | agrees |
| 182-204 | Example 1 | T 37-42; S 74-78 | agrees with my own calculation: 0x082, 0x983, 0x180, 0x6BD, all levels, all bytes |
| 208-231 | Example 2 | T 50-59; S 81-89 | agrees with my own calculation: 0x100, 0x86C, 0x203, 0xFAB, all levels, all bytes |

## 2. What has to change before the freeze

**Point 1. P 687, with T 43, 60 and 79: nobody looks whether the node repeats a frame (text 101).**

- Reason: `finish()` counts its wait from the last cause of a report. After an ACK or a NONE this cause lies before the node's frame, and that frame alone lasts more than 1000 us. So the 600 us more that T 79 asks for are always over before the wait begins.
- Measured (`repeat.py`): `finish()` lasts 0 us there, and the wires are looked at only until 200 us after the node's E. T 66 says "after an answer, which is never repeated".
- What passes all 14 tests: a node that sends its NONE again 400, 500 or 800 us after it has released the wires, its DATA again after 500 or 800 us, or its ACK again after 800 us.
- Change: P 687 to `await until(max(self.desk.latest + LATE, self.partner.free) + round(quiet * US))`, and `quiet=600` also for `end()` in T 43 (ACK) and T 60 (DATA). All of these nodes are noticed then, and 33 right nodes pass.

**Point 2. T 307-309: a frame without any edge 0 is never sent (text 113), although T 283 says "no edge 0".**

- Reason: the only frame for this limit has an edge 0, 130 us after its low gap.
- What passes all 14 tests: a node that judges the 100 us only when an edge comes, and reports nothing at all when none comes.
- Change: add a frame that ends with its low gap, `no_edge_0_at_all` in `additions.py`.

**Point 3. T 174-178 and 214-218: the limit of code 02 may lie far above 19 T (text 110, R14).**

- Reason: the limit shows only in the time of the report, which may come up to 365 us after 19 T (P 22, 525). No test sends a start edge later than 17 T.
- What passes all 14 tests: nodes that wait 20, 25 or 30 T for the next start edge. They take characters that they have to refuse.
- Change: add frames whose next start edge comes 19.5 T after the previous one; code 02 has to come and the rest has to be ignored. `start_edge_19_5_T_later` in `additions.py`.

**Point 4. N 222-223 and 255: the node model does not keep the order of the causes (text 148).**

- Reason: the cause of W, D, U, G and A is the start of the stop bit, but the model hands them over only after its look at that bit, up to 0.7 T later. A K or an E 06 whose cause lies in between goes out first.
- Why nobody sees it: the judge has the rule right (P 515-517), but no test brings a command that near. The nearest one comes 18 us after the cause of a D. A chip with the same habit can pass as well.
- Change: repair the model (for example, K and E 06 wait while a stop bit is open: `HOLD` in `last_points.py`) and add `order_at_the_stop_bit` from `additions.py`. It refuses the model as it is and passes the repaired one.

All of this was tried first:

- On the stand-in (`try_additions.py`) the additions refuse none of 33 right nodes; for point 4 these are 22 nodes with the repaired order. Each addition refuses the wrong nodes that it is made for.
- On the simulator (iverilog with tb_wires.v, `sim/run.py`) the repaired node passes all seven tests of `additions.py`, and the node model as it is fails only `order_at_the_stop_bit`. One wrong node for each of points 1 to 3 fails with the right statement.

These may stay as they are:

- P 381 can practically never complain: P 263 ends the reading 1 to 2 us after the release, and P 315 refuses everything nearer than 2 us. The fault that it names is caught by P 315 and P 207.
- S 138 compares only the beginning of the name, so "R1" would accept "R13" and "R2" would accept "R23". At present every name is right (`run_selftalk.py` compares them whole).
- P 277 and 283 wait without a limit of their own, but only in the task that ends with its test (T 119-121).

## 3. Statements that no test checks

| Text | Statement | What passes all 14 tests, or what is missing |
|---|---|---|
| 67 | The look is at 0.3 T to 0.7 T | Nodes that look at 0.15, 0.25, 0.75 or 0.85 T, and a node that rounds T to whole us, which puts its look at the stop bit up to 0.3 T off. Worth adding: `look_window`, which notices 0.15, 0.25 and 0.85 T. |
| 128 | Commands are taken within 100 us, also while the node sends | No L and no wrong byte is ever given during an ACK or a NONE; a node that takes them only after its frame passes. Worth adding: `commands_while_the_node_sends`. The 100 us show only as the 200 us of texts 93 and 98. |
| 128 | A U that cannot be taken holds back an L behind it | A node that takes this L passes; T 132-137 tests only an L before a U. Worth adding: `held_U_holds_back_L`. |
| 148 | The bytes of one report stay together | A node whose two loops write to the computer independently of each other passes. `order_at_the_stop_bit` (point 4) notices it. |
| 113 | 100 us for edge 0, exactly | Limits of 60, 80 and 125 us pass. Q12 names only the 130 us. |
| 69, 113 | The other limits, exactly | Room on both sides, as Q12 says: 30 to 42 us for the 35 us, 18 to 20.1 and 31.9 to 35 us for an edge, 144.9 to 153.7 and 210.3 to 224 us for M. |
| 110 | 18 T as the lower end of the limit | Limits of 17.2 and 17.5 T pass. The partner sends no start edge between 17 T and 18 T, so this can stay. |
| 69 | A low gap between E of a good frame and the node's answer | Not sent, and N 281 does not look at the wires there. Not in questions.md. |
| 110 | A low gap in the stop bit of the check, after the look | Not sent. The text wants 02, but G or A may be out already. Not in questions.md. |
| 69, 110 | A low gap in the mark, or less than 1.2 T behind a payload or urgent character | Not sent; the places are those of T 231-237 and, inside characters, T 386. |
| 14 | No wire moves and goes back within 100 ns | A 60 ns pulse on A in every character passes: P 295 and 300 drop it, although the message in P 316 speaks of a glitch. |
| 128 | From when on no urgent byte is waiting: start of the urgent character or cause of V | P 646 takes the cause of V. Both readings pass. Not in questions.md. |
| 85 | The partner comes back as late as E + 2000 us | Only E + 1000 us is used (P 229, 654). |
| 99 | The store is empty "whether or not the partner got it" | The partner always reads the DATA frame. |
| 91, 148 | What the partner does with an urgent byte, and the computer with bytes before an error | Nothing that the node shows. |
| | Q9, Q10, Q11 | No test, as questions.md says. |

## 4. The reviewed files (md5, the same before and after the review)

| File | md5 |
|---|---|
| tests/node_inv_dp.py | a155134eda1bc5247173d3ccdcfed83e |
| tests/partner_inv_dp.py | 03a834b6598a2579fea947f00d1a0bcc |
| tests/selftalk_inv_dp.py | e36824df5e08157eb999c05aa2446883 |
| tests/test_inv_dp.py | 3ccdf8fae3955ecdb22a5e56ddc2f655 |
| spec.md | 940ce779f060d5a415877b2cdcfa7f48 |
| questions.md | 31c1bb03510c7bac66beb24db56d7b6c |
| read/BENCH.md | cd00b7878f7036296d7ed29b5ff43579 |
| read/Bench_of_test.py | a5bbfa7836e4930cae0f5c4f081473f5 |
| read/fw_host.py | 0ff09c1b5ea4a5b7923d8818293608a0 |
| read/node.py | 85c7a21ff32b57aa1a5bd47f18b30389 |
| read/node_model.py | d26cfe9dbd9c397413932d0866e020b2 |
| read/tb.v | c97b549ac20913421a74b9afdc8c4270 |
| read/tb_wires.v | c86bd1f757cf5dd1c8952f3b3a5c2bf8 |
| read/wires.py | abbffd17d996c79b7e11194a02469aef |
