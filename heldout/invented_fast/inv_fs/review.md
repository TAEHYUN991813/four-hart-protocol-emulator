# Review of the tests of inv_fs before the freeze

Read: `t/spec.md`, `t/questions.md`, `t/tests/*.py`, `t/read/*`. Line numbers: `P` = tests/partner_inv_fs.py, `N` = tests/node_inv_fs.py,
`T` = tests/test_inv_fs.py, `S` = tests/selftalk_inv_fs.py, `Q` = the number in questions.md. The text is quoted by section.

## 0. Both examples, worked out by an own script

`work/examples_check.py` computes both examples from the rules of sections 3 to 7 alone (long division for the header check, own times, own
frames, own reports) and compares every number, bit, field name and report with section 12, and then the tables EXAMPLES and ROWS (P509-519),
`header_check` for all 256 bytes (P30-35), HEADER_CHECK (N16), `payload_check` (P38-40) and `folded_sum` (N51-57) with it.
Result: **no difference**, neither to the text nor to the models.

`./run model test_inv_fs` on the files of 08:59: 8 of 8 pass (out/1227T001614Z_model_test_inv_fs.log).

## 1. Statement by statement

| Text | Line | Judgement |
|---|---|---|
| **1** four wires; the pins | P11, T3 | agrees (P0 SEL, P1 CLK, P2 PD, P3 ND, the order of section 2) |
| 1 an exchange starts with the fall of SEL, both frames run at the same time | P111-122 | agrees |
| 1 the rise of SEL is the end of the exchange and of both frames | P125-127, P442-466 | agrees: every cause is `e.end`, the time of the rise |
| 1 at the start all wires are at rest, the program begins to run, the partner starts with it | T36-48, P97-98 | agrees: rest levels 1 us after the reset, long before the program; time 0 is 50 us before `start_node` returns, so it is never before the start of the program |
| 1 neither starts again alone | - | nothing to test |
| **2** SEL high, CLK low, PD high at rest | T40, P97 | agrees |
| 2 ND is driven only in an exchange, otherwise released | P148-157 | agrees (looked at at every edge, just before and behind every limit and every 487 ns) |
| 2 the partner always drives SEL, CLK, PD | P145-147 | agrees: the node may not drive them |
| **3.1** ND driven 40 to 125 ns after the fall, high until the first bit | P14, P149, P167, P181 | agrees |
| 3.2 first rise of CLK 4 to 10 us after the fall | P103, T73, T96-99, T215 | agrees: 4, 5 and 10 us are used, both ends |
| 3.2 period 340 ns within 0.2 percent, 170/170, edges within 5 ns | P116-121, T97-99 | agrees: 339.32 ns (only over the 16 bits of one exchange) and 340.68 ns (over 152 bits), edges off by +5/-5 and -4/+4 |
| 3.3 PD changes within 5 ns of the rise, ND 40 to 125 ns after it | P119, P183 | agrees |
| 3.4 both sides take the bit at the fall of CLK | P121-122, N121-122 | agrees; the constants PD_STEADY, ND_STEADY, FIRST_RISE, SEL_HOLD, HALF ... (P15-25) are used nowhere, they are only a list |
| 3.5 last bit kept until SEL rises 0.4 to 2 us after the last fall; PD high within 5 ns; ND released 40 to 125 ns later | P125-126, P153, P183 | agrees: 0.4, 1 and 2 us are used |
| 3 the partner clocks 19 bytes if the node's P reaches it as 1, right check or not, else 3+n or 2 | P124, P112 | agrees (`got[2]` is bit 2 of the flags, least significant bit first) |
| **4** flags 0xB0+4P+2A+S, S=0 without a payload, 10110 in bits 7 to 3 | P43-46, P54-56, N144 | agrees |
| 4 A is 1 before the first payload, then the S of the last payload taken | P201, P351, N91 | agrees, the start value too |
| 4 every byte least significant bit first; the order of the fields | P80-87, N60-65 | agrees (written twice in different ways) |
| 4 a side sends ones behind its last field; the 0xFF are dropped from the back; the last byte that stays is the check | P118, P424, P59-64, N172-174 | agrees |
| **5** header check: 0x23, start 0x00, least significant bit first, 0xC4 | P30-35, N16 | agrees, see 0 |
| 5 payload check: sum modulo 255, 255 gives 0x00, 10 F7 gives 0x08 | P38-40, N51-57 | agrees, see 0 |
| **6** the first exchange 1 to 2 ms after the start | T43, T85, P220 | agrees: 1.0 ms in seven tests, 1.5 ms in the examples |
| 6 the first exchange is without a payload | P202, P247; T140, T214 | the model agrees; T140 and T214 put P=1 with a wrong payload into exchange 1. Section 9 judges every frame, so the node's answer is fixed (Q10). No change needed |
| 6 always 600 us or more after the last end | T47, P223, P227 | agrees: 600.0 us measured as the shortest gap |
| 6 after more than 2 bytes 600 to 700 us after the end | P222-223 | agrees: 600, in the examples 650 |
| 6 after 2 bytes 1.99 to 2.01 ms after the start, earlier with a payload to send | P224-227, S83-92 | agrees; whenever a plan starts earlier the partner has a payload in its queue (Q13) |
| **7.1** one own payload under way at a time | P247, P410-413, N202-204 | agrees |
| 7.2 S is the opposite of the A in the last good header; first S=0 | P248, P414, N141 | agrees |
| 7.2 after the start and after each failure wait for a new good header | P202, P270, P384, P409, N92, N191 | agrees |
| 7.3 a good header with A equal to S acknowledges, also late | P280-281, P458-460, N168-170 | agrees |
| 7.4 P=0 for 900 us from the end of the sending, then again with the same S; P=0 still allowed under 1000 us | P249, P407-408, N143 | agrees: may from 900 on, must from 1000 on |
| 7.5 four sendings, then 900 us, then failed and dropped | P268-270, P382-384, N189-191 | agrees |
| 7.5 a sending that breaks off counts too | P254, P440, N151-154 | agrees |
| **8** 0xE4 5 ms after the end with the last good header or after the start, once until another good header | P271-273, P385-387, N193-195 | agrees, the start value (the start) too |
| 8 an own payload under way stays under way | P385-387 | agrees: nothing is dropped; given_up wants 0xF1 behind 0xE4 |
| **9.1** wrong header: under 16 bits, wrong check, bits 7 to 3; nothing counts; 0xE1 | P54, P453-454, N159-164 | agrees |
| 9.2 0xA1 for an acknowledgment | P458-460 | agrees |
| 9.3 with P=0 everything behind the header is ignored | P57-58; T73, T96 | agrees: 13 odd bits and 240 more bits are ignored (Q11) |
| 9.4 the four ways of a wrong payload; A stays; 0xE2 | P59-63, P461-462, N172-176 | agrees |
| 9.5 new: A becomes S, 0xD1; the same S: no report | P463-466, N177-181 | agrees |
| 9 missing end: ND released 100 to 110 us after the fall, 0xE3, nothing counts, the 900 us begin 100 us after the fall | P27, P149-151, P440, P446-449, N128-135 | agrees |
| 9 all times run on while SEL is low | T196-198, T158 | agrees: 0xE4 has to come while SEL is low; the 900 us run on in missing_end |
| **10** command n, then n bytes, n from 1 to 16 | P309-312 | agrees |
| 10 the node takes the next command when the payload before is delivered or has failed | P389-397 | agrees; the text has no number, the limit of 600 us + 25 us a byte is generous (Q12) |
| 10 P=0 until all bytes have come; then the next exchange that section 7 allows, one later if under 600 us | P413-415 | agrees |
| 10 causes of the reports; no byte before the cause, the last one 400 us after it at most | P374-377, P486-487 | agrees; 60 us more for the way to the computer (BENCH.md), so 460 us are accepted |
| 10 order of the causes, 0xA1 first | P458-466, P470 | agrees |
| 10 a late computer: nothing lost, every later time moves | P321-326, P370-376 | agrees (Q8) |
| **R1** ND high from 125 ns after an end to the first rise of CLK | P153, P181-182 | agrees |
| R2 ND changes only 40 to 125 ns after a rise, except in R12 | P179-184 | agrees |
| R3 right check and 10110 in the node's headers | P423-428 | agrees |
| R4 without a payload P=0, S=0, ones behind the header | P423-430 | agrees |
| R5 A is 1 at first, then the S of the last payload taken | P351, P428, P464 | agrees |
| R6 0xD1, n and the bytes within 400 us after the end | P376, P465-466 | agrees (460 us with the bench's 60) |
| R7 S equal to A: no report | P463, P501; T204-222 | agrees |
| R8 a payload with 0xFF at its end is reported in full | P465; T100, examples | agrees |
| R9 sums 255 and 510 in both directions | P434, P465; T100-103 | agrees: 11x15 FF = 510 and FF = 255 to the node, 01..0F 87 = 255 and FF FF = 510 from it |
| R10 every kind of wrong header gives only 0xE1, nothing counts | P453-454; T118-121, T177-180, T196-198 | agrees: 0, 8 and 15 bits, three wrong checks, each of the bits 3 to 7, 00 00, FF FF |
| R11 every kind of wrong payload gives 0xE2, A stays, the header counts | P459-462; T140-143, T181, T214 | agrees: one byte left, none left, no byte at all, wrong check, 160 and 41 bits |
| R12 SEL stuck low: ND high from 110 us, 0xE3 100 to 500 us after the fall, next exchange normal | P151, P446-449; T158, T196-198 | agrees |
| R13 a whole command 600 us or more before: the payload is in the exchange | P413-415; T159 | agrees: a payload is demanded from 600 us on and not before |
| R14 S=0 first, then the opposite of the A in the last good header | P414, P428 | agrees |
| R15 P=0 in an exchange that starts less than 900 us after the end of an unacknowledged sending | P407; T177 | the model has 900; the test only reaches **888.5 us**, see "What has to change" |
| R16 an acknowledgment gives 0xA1 once within 400 us, the payload is not sent again | P419-420, P458-460; T120-126 | agrees |
| R17 the first exchange 1000 us or more after the end carries the same payload and S | P408, P422; T158 | agrees: reached at 1000.1 us |
| R18 0xF1 900 to 1300 us after the fourth sending, no fifth | P382-384, P419-421; T175-184 | agrees |
| R19 no payload before a new good header, after the start and after each 0xF1 | P384, P409-410; T180-182, T195-201 | agrees |
| R20 0xE4 5.0 to 5.4 ms after the last good header or the start, once | P385-387, P455-456; T177-184, T196-198 | agrees |
| R21 both payloads taken, 0xA1 before 0xD1 or 0xE2 | P458-466, P470, P499; T98-103, T141 | agrees |
| R22 early commands and reports taken late lose nothing and keep their order | P321-326, P375, P432; T137-138, T221 | agrees |
| **12** both examples | P509-566 | agrees bit by bit, see 0 |

## 2. What has to change before the freeze

No test asks for more than the text, no start value and no bit order is wrong, and every wait has an end: all loops count exchanges of the
partner, which goes on whatever the node does. I found no check that can never fail: the author's 26 wrong nodes are all noticed; that the node
must not drive SEL, CLK and PD (P145-147) I have only read. One limit is looser than in the text:

1. **T177, `dict(gap=888.5, pd=wrong(0x12))` -> `gap=899`** (R15, section 7 point 4). Exchange 3 of given_up is the only one that comes close to
   the 900 us, and it stops 11.5 us short of them. The sending before it lasts 11.27 us, so a node that counts the 900 us from the FALL of SEL
   is at 899.77 us and still sends P=0. Such a node passes all eight tests (run: all 8 tests pass). 899 us is just as legal here: the exchange before has 2
   bytes and the partner has a payload in its queue. T14 and T168 say "888 us" and have to follow.

Three more changes cost no simulated time and close holes that the list in T18-24 does not name. I advise to take them, because they cannot be
added after the freeze:

2. **T116-125, wrong_headers** (R13, R14, section 7 point 2). In no test does a wrong header come between the last good header and the first
   sending of a new payload. So two likely mistakes stay unseen: a node that waits for a new good header after every wrong one (run: all 8 tests pass), and
   a node that takes the A of a wrong header for the S of its next payload (run: all 8 tests pass). Way: give the second command with `keep=1`, call
   `referee.go_on()` when exchange 6 has begun (as in slow_computer, with `first=4000` in the plan of T121), and `link.plan(6, gap=650)`, so
   that exchange 7 has to carry the payload with S=1. "A wrong check that would acknowledge" stays tested by T179-180.
3. **T143, `instead(odd, 1)` -> `instead(odd, 0)`** (R11, section 9 point 4). In all wrong payloads S is new (T131 says so), so a node that
   sends 0xE2 only for a new S passes (run: all 8 tests pass). Exchanges 3 and 5 still have a new S for "A stays".
4. **T177, `LONG` -> `dict(LONG, pd=lambda right: EMPTY)`** (R11 "the header counts", section 8). Nothing shows that the header of a frame
   with a wrong payload is a sign of life: a node that leaves it out of its 5 ms passes (run: all 8 tests pass). As the last good header before 0xE4 it is
   looked at. LONG with P=0 stays in missing_end (T157).

**Checked in a copy** with all four changes (work/fix/test_inv_fs.py, the three changed tests): the author's default, slow and quick nodes
and my own node pass 3 of 3 each. Every wrong node named above is noticed now:
1 by R15 in exchange 3 of given_up, 2 by R13 and by R14 in exchange 7 of wrong_headers, 3 by R11 in wrong_payloads, 4 by R20 in given_up (0xE4 too early).
T109-111, T131, T166-170 and the table in T9-24 have to follow the changes.

Words only: questions.md, 7, says that "an acknowledgment that comes just before the 900 us are over has to count" is tested. It is not: the
header that ends 899 us after the fourth sending (T180) does not acknowledge, as T20 says rightly.

## 3. Statements that no test checks

T18-24 names these itself, and I agree with the list: the payload after a failure whose predecessor the partner has taken (R14, R19), an
acknowledgment after the fourth sending (R16), SEL stuck low while its 900 us run out (R18), a second 0xE4 (R20), some lengths in one direction.

Not named there:

| Statement | What stays unseen |
|---|---|
| R15 between 888.5 and 900 us | change 1 |
| 7.2, R13, R14 behind a wrong header | change 2 |
| 9.4, R11 with S equal to A | change 3 |
| 8, R11: the header of a wrong payload is a sign of life | change 4 |
| 9.5 "the next header acknowledges it again" | slow_computer ends with the exchange that brings the payload again; a node that flips its A then passes (run: all 8 tests pass). A fourth exchange there costs 0.66 ms |
| 7.2, R13 behind a missing end | a node that waits for a new good header after a missing end (run: all 8 tests pass) |
| 7.2, 8: after 0xE4 a new payload does not have to wait | from reading only, not run |
| 7.5: an exchange that has begun when the 900 us after the fourth sending run out | its header comes after the failure, so it acknowledges nothing (from reading only, not run) |
| 9: the 900 us after a missing end begin 100 us after the fall | only the late side is looked at (R17 at 1000.1 us); a node that begins at the fall (from reading only, not run) |
| R18, the early side: a good header that does not acknowledge does not end the 900 us | from reading only, not run |
| 7.5: a sending with a missing end counts as one of the four | not run |
| 2: ND in the first 50 us after the start of the program | the watcher begins 50 us after it (T46-47) |
| 3.5: the level of ND between the rise of SEL and its release; 9: a good header 5.0 to 5.4 ms after the last one; 4: flags B1 and B3 | left out on purpose (Q2, Q9, Q1) |
| 6 to 9 for the partner's own side | only in selftalk (S102-148), not on the chip; that is the right place |

## 4. What was run

All on the files of 08:59 and on spec.md of 05:32. The text has been made clearer since; the author compares the tests with the new one.

- `./run model test_inv_fs`: 8 of 8 pass. `./run selftalk selftalk_inv_fs`: 21 of 21 pass. `./run null test_inv_fs`: 8 of 8 fail, as wanted.
- The author's 26 wrong nodes, each with the test and the statement that N21-48 names for it: 26 of 26 are noticed as named (work/logs/mistakes.txt).
- A monitor of my own on SEL, CLK and PD in all eight tests: 50 exchanges, nothing outside sections 3 and 6. Measured: first rise 4.0 to 10.0 us,
  mean period 340.00 to 340.68 ns, high 160 to 177.7, low 161.7 to 180, PD at most 5 ns from the rise and steady 155 ns before and 157.7 ns
  after the fall, hold 0.4 to 2.0 us, never less than 600.0 us between two exchanges, first exchange 1000 or 1500 us after the start.
- A node of my own, written from the text alone (work/bench/mynode.py), with the free times in the middle, at the low ends, at the high ends,
  mixed, and with commands taken late: 8 of 8 pass each time. So a right node is not turned away. One more variant of mine was stopped by R6, rightly: it
  gave 0xA1 only 400 us after the end, and the 17 bytes of 0xD1 behind it came too late.
- The same node with one rule broken at a time: 7 nodes, 7 of them pass all 8 tests: again from fall, wrong header waits, a of wrong header, e2 only if new, a flips on repeat, e2 no life, stuck waits (work/logs/wrong.txt).
- My first run of the node for change 1 waited 950 us from the fall, which the text allows after a short sending, so it proved nothing; the line in
  work/logs/wrong.txt is the run with exactly 900 us.
- Not confirmed: random free times inside the ranges, glitches of ND inside its window (Q4), and the wrong nodes that section 3 marks as not run.
