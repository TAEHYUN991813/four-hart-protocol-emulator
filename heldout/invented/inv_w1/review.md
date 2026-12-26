# Review of the tests of inv_w1 before the freeze

Files: P = tests/partner_inv_w1.py, T = tests/test_inv_w1.py, N = tests/node_inv_w1.py, S = tests/selftalk_inv_w1.py, Q = questions.md.
The reviewed state is in reviewed_files.sha256. Times without a unit are in us. Finished 2026-12-26 09:27.

**Result.** Both examples are right, and no line contradicts the text. Two things have to change before the freeze, because
nodes that are wrong in their normal work pass all 14 tests: long frames (change 1) and the byte that is held when a RUN mark
follows (change 2). Six additions (a to f) are cheap and close more gaps. All of them are in proposed.diff (in tests/:
`patch -p1 < ../../review/proposed.diff`), which was tried on a copy, patched/. The tests themselves were not touched.

**What the task asks to look for**

| | Found |
|---|---|
| a test that asks for more than the text | none that matters: P:409 and P:422 want the bytes of a command to be taken within 2500 of the last sign of life, which the text does not say, but it only ends a wait |
| a wrong start value, a wrong bit order | none |
| a limit that is tighter or looser | tighter: T:317 by 0.2, covered by the 60 of P:24. Looser: P:228 by 0.03 in a joint header, P:23 by 8 where the last command byte decides, P:24-25 for the computer as in Q 4 |
| a check that can never fail | one found, T:105: P:339-353 has proved the same before (harmless) |
| a wait without an end | none, see the end of section 1 |

**What was run**

| Run | Result |
|---|---|
| examples.py: both examples and the worked check, worked out without the models | equal to the text and to the tables in T |
| compare.py: 20 000 node frames and 60 000 good and damaged received frames | P, N and my own encoder and reader agree on every one |
| `./run model test_inv_w1` | 14 of 14 pass, 285.5 ms of simulated time |
| the 14 cases on my own node (own_node.py), written from the text only; it draws every freedom of the text anew at every event | 10 seeds, 134 case runs, all pass |
| the same node with one flaw at a time, 21 flaws | 1 is noticed, **20 pass all 14 cases** (table in section 4) |
| the authors' self-talk on the patched copy | 9 of 9 pass: their node at four paces, and each of their 65 mistakes noticed under the right rule. The 14 cases take 350.1 ms instead of 285.5 |
| my node on the patched copy | without a flaw: 77 case runs, all pass. With a flaw: 17 of the 20 are noticed, the other three are in section 3 |

Two slips of mine against the rules of this computer: from 09:12:34 to 09:12:43 three simulations ran at once instead of two, and
some small commands (sleep, grep, date) did not start with taskset. Every simulation did.

## 1. Statement by statement

"Agrees" means that number, order and rule are those of the text.

### Sections 1 to 3

| Statement | Line | Verdict |
|---|---|---|
| Each side only drives W low or releases it | P:169, polled P:185-194; P:277-302; from the reset on T:419-432 | agrees |
| Released wire is high at once; 0 is low, 1 is released | read/tb.v:47; P:57-59, P:175; N:110 | agrees |
| At rest both release W | P:143, P:303-306, P:474-478 | agrees |
| Logic is 3.3 V | none | cannot be seen in a digital bench |
| The node starts every exchange, the partner never by itself | P:414-442; joins only after desk.start: T:103, T:215, T:252 | agrees |
| Partner takes an edge after 1400 of high wire as a start | none | rule for the partner; it joins only starts that P:436 found to follow 1500 |
| A partner frame is not answered | P:353, then P:436 | agrees |
| 11 bits of 26: start 0, K, 8 bits, stop 1 | P:19, P:59; N:230, N:236 | agrees |
| K = 1 is a mark, END 0x0F, RUN 0xF0 | P:20, P:63; N:66, N:77 | agrees |
| Any other mark is an error | T:293, T:311-312; N:77-78 | agrees; 8F and 70 differ from END and RUN only in the last data bit |
| Header high bit first, all others low bit first, K first | P:58-59; N:233-236 (sending), N:44 and N:49 (reading) | agrees |

### Section 4

| Statement | Line | Verdict |
|---|---|---|
| Header: P in bits 7..6, S bit 5, T bits 4..0, T unchanged | T:25, T:28-29, T:209 | agrees |
| The partner may choose any P and T | T:212, T:271, T:285 | agrees |
| Payload 0 to 64 bytes, node at most 62 | T:235-245, T:271 | the limits agree, but both ends are reached only with runs: **change 1** |
| Check: one character, K = 0, never packed | P:98, P:106; T:124-125, T:172-173; N:224 | agrees |
| Groups as long as possible; 3 to 64 as RUN, count, value; 1 and 2 byte by byte | P:78-90, P:101-106; N:216-223 | agrees |
| Check: byte i turned left by i mod 8, xor, header at 0, no marks and counts | P:66-75; N:81-85, N:211-214 | agrees |
| Worked example 0xAE | examples.py | agrees; no test uses it, none has to |
| The latest single byte is held; payload if a byte or RUN follows, check if END follows | N:66-76, N:79-85 | the model agrees; "if RUN follows" is not tested in a good frame: **change 2** |
| A receiver does not test how runs were packed | T:179-182, T:221 | agrees |

### Section 5

| Statement | Line | Verdict |
|---|---|---|
| Bit k begins at 26 x k | P:121, P:286 | agrees |
| Node: each change within 0.1 | P:21, P:228-238, P:346-350 | agrees; 0.0015 for rounding, 0.03 more where the partner's low hides the change (polled every 0.02) |
| Node: start edges 286 +-0.1 apart | P:230-231, P:267 | agrees |
| Partner: changes within 0.5, start edges 286.2 to 300 apart | T:189-195, T:269; P:276, P:286, P:315 | agrees, both ends are used |
| Joining 0.2 to 0.8 after the node, own time base, later starts by the partner rule | P:312-315, P:352; T:191-195, T:269 | agrees, both ends are used |
| A sender keeps each bit steady from 1 to 25 | P:232-238 | agrees |
| The node looks once, 12 to 14 after the bit begins, start bit included | P:121; T:198-199, T:223, T:292, T:376-389 | agrees; levels are wrong only 0.6 outside of the window (Q 8) |
| The partner looks 10 to 16 after | P:225, P:317: 13 | agrees |
| While sending: own bits, own start edge | P:362, P:371; N:240-245 | agrees |

### Sections 6 and 7

| Statement | Line | Verdict |
|---|---|---|
| A 1 sent and a 0 read in the header: lost, nothing more is driven | P:339, P:344-350, P:353 | agrees |
| Goes on reading on the time base of this character, then on the following start edges | P:352 (the node's edge is the first start edge), T:255; T:269 | agrees |
| The partner wins only with the smaller P | T:202 (all ten pairs that the node wins); T:270, T:281-285 (all six that it loses) | agrees |
| The node reports, then sends again; 4 starts; report first, then 06 | T:258-260, T:270-273, T:329; N:168, N:190 | agrees |
| The partner loses, receives, answers, may join again | T:215-226 | agrees |
| E = start edge of END + 286 | P:221; N:253 | agrees |
| Answer 100 to 1000 after E | T:92, T:108 | agrees, both ends are used |
| First falling edge after E up to E + 1100 | T:200 (10), T:368 (1099) | agrees (Q 7) |
| None by E + 1100 (1105): code 05 | T:122, T:362 | agrees; the late answer comes at 1106 (T:361) |
| A later answer is never reported | T:363-364 | agrees |
| No repeat after 05 or after a bad answer | T:125, T:347, T:367: the next frame must be the next command's | agrees |

### Section 8

| Statement | Line | Verdict |
|---|---|---|
| A: W high for 1500 without a break | P:433-436; breaks of 10: T:119, T:408-411 | agrees, but P:433 takes the last rise even if W is low at the start edge: 8 of 200 starts inside the break of T:119 pass t03 (addition a) |
| Counted from power-on at the earliest | P:145; T:86-110 | agrees (Q 1) |
| B: every command byte, last final report sent | P:434, P:437-438, P:446; T:129-154 | agrees (Q 5) |
| At most 100 after the later of A and B | P:441, P:445-447 | agrees; 8 more where the last byte decides (P:23) |
| A repeat follows the same rule | T:107, T:252, T:299 | agrees |
| 07 between 100 and 100.5 ms, for a repeat from the end of receiving | T:404-412 | agrees (Q 3) |
| 07 counted from B for a new command | none | not tested, see 3 |

### Section 9

| Statement | Line | Verdict |
|---|---|---|
| 01 at the look at END's stop bit | T:289, T:338, T:255, T:349 | agrees |
| 02 at 400 to 405 after the last start edge | T:255, T:290, T:339, T:349; 399 is no error: T:219 | agrees |
| 03 for a start bit read as 1, at that look | T:292, T:255 | agrees |
| 03 for a stop bit read as 0, at that look | T:291, T:340 | agrees |
| 04 at the stop bit of the offending character | T:255, T:349 | agrees |
| Header with K = 1; with S = 0 | T:341; T:310 | agrees |
| RUN not followed by two K = 0 characters | T:313-314 | agrees |
| Count below 3 or above 64 | T:315-316 (2 and 65) | agrees |
| More than 64 bytes; the held byte counts when a byte or RUN follows | T:317-319 | agrees; T:317 ends 0.2 before the reading of Q 2 (286.0, the value starts 286.2 later), covered by the 60 of P:24 |
| END without a held byte | T:320-321 | agrees |
| 03 before 04; at END 04 before 01 | T:293; T:320-321 | agrees |
| Stops at the first error, then only times the high wire | T:291, T:310, T:339 with P:436 | agrees |
| 08: releases W, sends nothing more, within 500 of the look | P:356-371, T:376-393 | agrees; the stop bit of END is not tried (addition d) |
| The node does not test its own start bits | none | cannot be seen: the bit is low in any case |

### Section 10

| Statement | Line | Verdict |
|---|---|---|
| `01 H N D1 ... DN`, N up to 62 | P:402-403; T:240-243 (62) | agrees |
| First byte not 01: that byte is dropped, 20 09 | T:161, T:166 | agrees; that it drops only one is not tested, because nothing ever waits behind it (addition f) |
| S = 1 or N above 62: N bytes are dropped, then 20 09 | T:162-163 | agrees; N = 63 only (addition b) |
| Nothing goes on W | T:167-168, P:436-439 | agrees |
| 10, 11, 21, 20 with H, N, unpacked payload | T:33, T:37, T:258, T:350 | agrees; in every good partner frame all bytes are equal, so the order in 11 is not tested: **change 1** |
| Exactly one final report | P:439, P:472, P:477 | agrees |
| Lost start: partner frame, 21; sent frame: answer, 20 | T:296, T:350 | agrees |
| Report between its cause and 500 later | P:457-464 | agrees; + 60 for the computer, + 30 and 9 per byte beyond four (BENCH.md, Q 4) |
| Causes of 05, 07, 06, 09 | T:122; T:412; T:260; T:165, P:411 | agrees |

### Sections 11 and 12

| Statement | Line | Verdict |
|---|---|---|
| R1 to R24 | every one is the name of a check, and S:77-103 plants at least one mistake for each (65 in all, R21 by S:133) | agrees |
| Example 1, both frames, reports | T:54-66, T:86-94 | equal to the text and to my own calculation, bit by bit |
| Example 2, joint header 00011000101, lost in bit 2, three frames, reports | T:67-83, T:97-110 | equal to the text and to my own calculation, bit by bit |

Waits: each one ends. P:409 and P:422 give up 2500 after the last sign of life; the text has no such limit, but it is long and only
ends the wait. P:425 and P:458 wait 400 and 1000 longer to tell late from missing. The loop T:408 moves on by 1500 each time. All tests
have a time-out (T:443-508), and the slowest node needs less than half of it, except 105 of 200 ms in t14.

## 2. What has to change before the freeze

**Change 1. T:230-246 (longest), with T:270-273 and T:473: no long frame character by character.**
The text wants a node to hold up to 62 bytes of its own frame for the repeat and up to 64 received bytes at the same time. No test
asks for that. The longest node frame that a test reads has 13 of 65 possible characters, the longest answer 10 of 67, the longest
partner frame that wins 7. All good partner frames hold equal bytes only (5A 5A 5A, FF FF, AB AB, 64 times 3C, 58 58), so the order in
report 11 is open. No repeat with more than two payload bytes is ever read, because in lost_starts all four starts are lost. F0 is
never sent as a payload byte, and no node frame has a run directly behind a run. Eight wrong nodes pass because of this (section 4),
among them one whose received bytes overwrite its own payload, one that keeps only 32 characters, and one that reports partner frames
backwards. If a chip cannot hold both payloads, the text has to change, and that is only possible before the freeze.
Proposal: 62 different bytes, with F0 and 0F, lose a start to 64 different bytes and are sent again while the next command waits; then
the present exchange with groups of 2, 1, 3, 4, 52. Cost 42 ms; T:473 needs limit(100), because the slowest node takes 51 ms.

**Change 2. T:179-182 (loose): no good frame has a single byte in front of a RUN mark, or a RUN mark directly behind a run.**
Section 4 says that the held byte is payload "if a single byte or RUN mark follows". The random contents never give the second case in
a good frame from the partner. A node that loses the value of this byte passes all 14 cases.
Proposal: b, then seven times a as run, run and single byte, then b b b. Cost 1 ms.

**Additions that are cheap (in proposed.diff, not required)**

| | Line | Added | Unnoticed today | Cost |
|---|---|---|---|---|
| a | P:433 | W must be high right before the start edge | some starts inside a break: the model sees an edge under its own low up to 1 late, so R2 finds most of them, under the wrong name | 0 |
| b | T:163 | N = 255 | a node that compares N as a signed number | 5.6 ms |
| c | T:338-341, T:349 | answers with S = 0, with count 0, with nothing after a RUN mark, with a first start bit that is low for 11.4 only | a node that takes S = 0 or the counts 0 and 1, waits for ever inside a run, or filters the first start bit | 12 ms |
| d | T:377 | W pulled low in the stop bit of END | a node that does not look at the last bit that it sends | 2 ms |
| e | T:281, T:293 | a partner that wins and stops after its header | a node without time-out after the joint header | 2 ms |
| f | T:169-171 | a bad byte directly in front of the good command | a node that empties its queue after 20 09 and so drops more than "that one byte" | below 0.1 ms |

## 3. Statements that no test checks

Closed by the proposals above:

- Section 4: payloads up to 64 bytes sent byte by byte; F0 as a payload byte. Section 6: the repeat of a long frame. Section 10: the
  order of the bytes in 11 (all change 1).
- Section 4: the held byte is payload if a RUN mark follows, in a good frame (change 2).
- Section 10: N from 64 to 255 (b); drops "that one byte" (f).
- Section 9: in an answer S = 0, a count of 0, silence inside a run, 03 at the first start bit (c); 08 at the stop bit of END (d); 02
  after the header of a partner frame (e).

Still open, with the reason:

- Section 8: 100 ms counted from B, for a new command on a stuck wire. A node that waits for ever there passes. own_fixed.py has the
  case (stuck_first), and both models pass it, but it costs 100 ms.
- Section 8: "the moment it finds a receive error" as the start of the 100 ms: 100 ms more as well.
- Section 9: 03 for a low stop bit in the header of a partner frame that wins. The partner cannot send it: P:309-322 does not release W
  at the end of such a header. Q 9 is the neighbouring case, a low in the node's own header.
- Section 8: a command after a long time of high wire (the longest in the tests is about 2 ms). A node whose counter wraps after 4096
  passes.
- Section 8: a break between A and the start while B is still missing.
- Section 8: a repeat while the computer has not taken the 11 or 21 (Q 6).
- Section 10: a bad command that arrives while another command runs. It needs a reading first: from when do the 500 of 20 09 count?
- Section 10: S = 1 together with N above 62. Section 9: the counts 1 and 66 to 255.
- Rules for the partner alone (1400, silence after a wrong node frame), the 3.3 V, and "does not test its own start bits", which cannot
  be seen: not a matter of these tests.

## 4. The wrong nodes that pass all 14 cases today

The 21st flaw, starts_in_a_break, is noticed today. own_node.py has one more, flushes_after_a_bad_command, which is not counted: the queue
is always empty at that moment, so it changes nothing.

| Flaw in own_node.py | What the node does | With proposed.diff |
|---|---|---|
| shared_memory | 100 bytes of memory for both payloads: long received ones overwrite its own | t07, R13 |
| next_command_spoils_a_repeat | a byte of the next command overwrites its stored payload | t07, R13 |
| frame_buffer_of_32 | keeps 32 characters of its own frame | t07, R13 |
| receive_buffer_of_16 | reports 04 for a frame with more than 16 characters after the header | t07, R12 |
| loses_order_after_8 | reports received bytes from the ninth on in reverse order | t07, R12 |
| partner_payload_backwards | reports the payload of a partner frame backwards | t07, R12 |
| f0_is_run_without_k | takes F0 with K = 0 for a RUN mark | t07, R12 |
| splits_a_run_after_a_run | splits a run that stands directly behind another run | t07, R6 |
| held_byte_lost_at_run | loses the value of the held byte when a RUN mark follows | t06, R16 |
| n_is_signed | compares N as a signed number | t05, R24 |
| flushes_after_the_report_20_09 | empties its queue after 20 09 | t05, R10 |
| answer_with_s0 | takes an answer with S = 0 | t11, R21 |
| takes_count_0_and_1 | takes the counts 0 and 1 | t11, R21 |
| no_time_out_in_a_run | waits for ever inside a run | t11, R19 |
| filters_the_first_start_bit | ignores a first start bit that is too short | t11, R20 |
| no_time_out_after_the_joint_header | waits for ever when a partner stops after a header that won | t09, R19 |
| no_look_at_the_last_stop_bit | does not look at the last bit that it sends | t13, R15 |
| no_07_at_first_start | never gives up a new command on a stuck wire | not noticed, section 3 |
| no_look_at_the_joint_stop_bit | takes a low stop bit in the header of a partner frame | not noticed, section 3 |
| high_time_wraps_at_4096 | its counter for the high wire wraps after 4096 | not noticed, section 3 |
