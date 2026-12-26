# Review of the tests of "Longburst" (inv_cb) before the freeze

**Result.** Every number, order and rule that the model and the tests use agrees with the text. Start values and bit order are
right, no test asks for more than the text, and no wait is without an end. What has to change before the freeze is in part 2:
the time of the tests, one rule of section 7 that is checked only in part, and some entries in `questions.md` and in the
answer of the coordinator.
Part 4 has a plan that holds both limits of the coordinator: three tests, 888 ms together, 380 ms the longest.

How it was checked:

- I calculated both examples and the worked example with a script of my own. All bytes, burst tables and times agree with the text
  and with the tables of the model.
- The unchanged test files also ran on a small event kernel of mine, which is much faster than the simulator. It gives the same
  time as the table in `questions.md` for all eight tests. One test ran with `./run model` as well: it passed with the same time.
- 207 wrong nodes (the node model with one thing wrong) stood in the place of the chip. The present tests notice 186 of them; the
  other 21 are in part 3.
- 21 right nodes stood there as well, slow ones, quick ones and random ones inside the limits of the text. All of them pass.
- The scripts and their results are in `review/work`: `numbers.py` for the examples, `steps.py` for the times, `mutants.py` for the
  wrong nodes, `legal.py` for the right ones.

Short names: **P** `tests/partner_inv_cb.py`, **T** `tests/test_inv_cb.py`, **N** `tests/node_inv_cb.py`,
**S** `tests/selftalk_inv_cb.py`, each with line numbers. "Text 21" is line 21 of `spec.md`.

## 1. Statement by statement

### Introduction and section 1, wires and carrier

| Text | Statement | Line | Result |
|---|---|---|---|
| 3 | The node never starts a frame | P 107, 129 (ANS moves only when an answer is due), P 201 (no report without a cause) | agrees |
| 5 | The fault command puts the fault into the next answer | P 216-218, 311; T 84-86; N 130 | agrees |
| 11-14 | REQ is driven by the partner, ANS by the node, both high at rest | P 19, 91, 103, 107; N 16, 48 | agrees |
| 16 | A sender only drives low or releases | P 105, 126 (node), P 275, 278 (partner) | agrees |
| 18 | A burst of n periods is n low pulses | P 270-279, 140 | agrees |
| 21 | 27.5 to 28.1 us from fall to fall | P 138; T 65-66 | agrees |
| 22 | Low for 13.4 to 14.4 us | P 124; T 65-66 | agrees |
| 23 | Gap 330 to 370 us, from the last rising to the next falling edge, nominal 350 us | P 133, 287, 21; T 65-66 | agrees. A gap above about 385 us fails too, but with the name R14, R19 or R20 instead of R3 (P 152, see part 2) |
| 25 | At least 13 us steady after each change | follows from the two rows above: 27.5 - 14.4 = 13.1 | agrees |
| 27 | Up to 40 us: same burst. From 100 us: new burst | P 22, 132; T 72 (39 and 110 us) | agrees (question 8) |
| 27 | A burst is over after 100 us; its length is the number of falling edges | P 23, 155, 140; N 114-117 | agrees |
| 27 | No check of gaps below 1.0 ms | T 72 (950 us between two falling edges) | agrees (question 7) |

### Sections 2 and 3, symbols and frame

| Text | Statement | Line | Result |
|---|---|---|---|
| 33-35 | 12, 24 and 48 periods are sent | P 67, 299 (partner), P 381-384, 398 (node); N 213-217 | agrees |
| 33-35 | 10 to 14, 22 to 26, 46 to 50 are accepted | T 65-66, 72: each of the 15 lengths occurs; N 132 | agrees |
| 37 | Any other length is wrong | T 119-120: 1, 9, 15, 21, 27, 45, 51, 268 | agrees; 18, 36, 40 are not tried |
| 37 | The end mark ends the frame | T 124-126, 175 | agrees |
| 41 | Most significant bit first | P 70, 387; N 150, 213; tables P 31-38 | agrees |
| 43-49 | Order C, T high, T low, D, K, end mark | P 62-64, 70, 409-429 | agrees |
| 47, 51 | 0 to 60 data bytes, 4 to 64 bytes, n = bytes - 4 | P 310, 320; T 169 (4 bytes), 179 (64 bytes) | agrees |
| 53 | C is 00 or 80, every other value is wrong | T 138 (01, 81), 139 (40 with a wrong K) | agrees |
| 53 | The answer repeats C | P 412 | agrees |
| 55 | K: start 0, byte i turned left by i mod 8, exclusive or | P 54-59, 429; N 32-36 | agrees |
| 57 | Worked example, K = A8 | own calculation A8; same bytes as example 1 (P 31-32) | agrees |

### Section 4, time count

| Text | Statement | Line | Result |
|---|---|---|---|
| 61 | Counts from the last falling edge of the end mark of the latest good request with C = 80 | P 315-317; N 172-174 | agrees |
| 63 | Up to the first falling edge of the frame, whole ms | P 268, 308 (request), 368, 421 (answer) | agrees |
| 64 | Stops at FFFF | P 268 for the partner's own count | agrees; not tested on the node, and P 423 has no upper end (part 2) |
| 65 | FFFF at power on | P 77, 418; T 86; N 195 | agrees |
| 66 | A request with C = 80 carries the count of the event before | P 308 comes before 317 | agrees |
| 67 | The node reports the T of a request without a check | P 310; random values in T 56, 68, 72, 86, 93, 94 | agrees |
| 68 | 1 ms plus 0.1 % | P 422-423; the whole ms -1, 0 and +1 pass, -2 and +2 fail | agrees, both readings of question 2 pass |
| 69 | T = 0001 in the answer to C = 80 | P 416; N 198 | agrees |
| 71 | A wrong request never resets the count | T 138-144 | agrees for errors 5 and 6; errors 1 to 4: see part 2, change 2 |

### Section 5, exchange and timing

| Text | Statement | Line | Result |
|---|---|---|---|
| 75 | Idle 10 ms after power on, nothing loaded, no fault | P 25, 77, 80; T 44-47, 68 (first request at 10.0 ms) | agrees (question 3) |
| 79 | The answer starts 1.2 to 1.8 ms after the request | P 364, 369 | agrees; the upper limit is 1.801 ms (part 2) |
| 79 | REQ is ignored from 100 us after the request until 1.0 ms after the answer | P 347-357: bursts from 164 us after the request to 0.9 ms after the answer; T 93 | agrees |
| 81 | No answer loaded: nothing on ANS, REQ ignored for 1.0 ms | P 129, 324-327, 353; T 105 | agrees |
| 83 | Wrong request: nothing on ANS, quiet for 1.0 ms, then the report | P 434-449; T 119-121 (more bursts after the wrong one) | agrees; a wait of only 0.6 ms is not noticed (part 3) |
| 86-87 | Next request 2 ms after an answer, 4 ms after a request without one | P 337, 327, 449 | agrees |
| 88 | A missing end mark shows after 1.0 ms | P 24, 391 | agrees |
| 90 | Answer and fault are fixed at the first falling edge | P 311; T 88-92; N 130 | agrees |

### Section 6, computer side

| Text | Statement | Line | Result |
|---|---|---|---|
| 94 | Commands wait while the node is not idle | P 178, 256-262; T 88-92 | agrees (question 6) |
| 94 | A part of a command is kept over a request | P 245-254; T 103-106 | agrees (question 9) |
| 94 | A command acts when its last byte is taken | P 206-219 | agrees |
| 100-101 | 41 with n = 0 to 60, 46 with k = 0 to 3 | P 210, 216; T 89 (n = 0), 178 (n = 60), 83, 84, 90, 108 | agrees |
| 103 | 41 removes the loaded answer; it serves one fault-free answer | P 209-215, 405; T 157-159, 56 | agrees |
| 105 | n above 60: all n bytes are taken, 3F 41, nothing loaded | P 213-215; T 157 (61), 158 (255) | agrees |
| 105 | k above 3: 3F 46, the armed fault stays | P 219; T 85-86, 155 | agrees |
| 105 | Any other byte x: 3F x, taken alone | P 219; T 153 | agrees |
| 107 | A new 46 replaces the fault | P 217; T 83-86 | agrees |
| 111-114 | Fault 1 inverts K, 2 has no end mark, 3 has 18 periods in the first bit | P 429, 390-393, 377-380 | agrees |
| 116 | Used up by the next answer; stays armed without one; the answer stays loaded after a fault | P 401-406; T 86-94, 135-144, 193 | agrees |
| 120 | Reports are whole and in the order of their causes | P 189-203, 256-262 | agrees. "5 ms for each further byte" (P 27, 194) is not in the text (question 4) |
| 124-126 | 61, 66, 3F: 0 to 1.2 ms after C0 | P 242-243, 258-262 | agrees, see the note |
| 127-128 | 52: 0.1 to 1.0 ms; then 4E: 0.1 to 2.0 ms | P 323-326 | agrees, see the note |
| 129 | 53: 0.1 to 1.0 ms after the answer | P 335 | agrees, see the note |
| 130 | 45: 1.0 to 1.5 ms after the last falling edge | P 445 | agrees, see the note |

Note: the text counts at the computer, and the partner allows 60 us more at every upper limit (P 26, 176, 186). BENCH.md, line 17,
asks for that. It is looser than the text and does no harm.

### Section 7, wrong requests

| Text | Statement | Line | Result |
|---|---|---|---|
| 138 | 1: wrong burst length, at the latest at the 51st edge | T 119-121 | agrees |
| 139 | 2: 1.0 ms without a falling edge before the end mark | T 123, 177; N 110 | agrees |
| 140 | 3: the number of bits is not a multiple of 8 | T 124, 175 | agrees |
| 141 | 4: fewer than 4 or more than 64 bytes | T 125, 126, 173, 180; N 147 | agrees; without an end mark (513 bits) only in S 117 |
| 142-143 | 5: wrong K, 6: wrong C | T 138 | agrees |
| 145 | Only the first error, the lowest number at the end mark | T 124 (3 before 4), 126 (4 before 5, 6), 139 (5 before 6); P 201 | agrees |
| 145 | Loaded answer, fault and count stay as they are | T 135-144, only for errors 5 and 6 | **not checked for errors 1 to 4** (part 2, change 2) |
| 147 | A wire that stays low is error 1 | T 122; P 438-448 | agrees |

### Section 8, where each numbered statement is checked

| | Line | | Line |
|---|---|---|---|
| R1 | P 105-108, 126-130; T 44-47 | R12 | P 310, 323-325, 334 |
| R2 | P 124, 138, 159 | R13 | P 364, 369; T 109 |
| R3 | P 133 | R14 | P 412, 425, 429 |
| R4 | P 381-384, 398, 157 | R15 | P 416; T 51, 92, 93 |
| R5 | T 65-73 | R16 | P 418; T 86, 109 |
| R6 | T 119-120 | R17 | P 324-326; T 56 |
| R7 | T 123, 177 | R18 | T 56 |
| R8 | T 124, 175 | R19 | P 377-399, 429; T 86, 93, 144, 186 |
| R9 | T 125, 126, 169-180 | R20 | T 92, 94, 193 |
| R10 | T 138 | R21 | P 178, 256-262; T 88-92, 103-106 |
| R11 | T 138 | R22 | T 157-159 |

For each of them at least one wrong node was noticed by the test, so none of these checks is empty.

### Section 9, examples

| Text | Statement | Own calculation | Tests | Result |
|---|---|---|---|---|
| 184-196 | Request 80 FF FF 01 02 A8, last falling edge after 40.77 ms | K = A8, 40.772 ms | T 48-51; S 77-82 | agrees |
| 198-210 | Answer 80 00 01 A5 3C 6A, reports 52 .. and 53 00 00 01 | K = 6A, T = 1 | T 52-55; S 81-83 | agrees |
| 221-231 | Request 00 04 D2 43, last falling edge after 25.39 ms | K = 43, 1234 = 04D2, 25.394 ms | T 183-186; S 88-93 | agrees |
| 233-246 | Answer 00 04 EC 7E 48 with 18 periods first, reports, 7E stays loaded | starts 1260.89 ms after the event, T = 04EC, K = 48 | T 187-193; S 92-95 | agrees |

Four checks can never fail: T 54, 55, 190 and 192 compare bursts and reports that the partner has compared before. They guard
the partner itself and may stay.

## 2. What has to change before the freeze

| | Line | Change | Reason |
|---|---|---|---|
| 1 | T 41-195 | Shorten the tests to 900 ms in all and 400 ms for the longest one: plan A of part 4 | Limits of the coordinator. Now it is 2433 ms and 1399 ms |
| 2 | T 117-126, 171-180 | Show that errors 1 to 4 leave the loaded answer, the armed fault and the time count as they are: send these wrong requests with C = 80 while an answer is loaded and a fault is armed, and let an answered request follow | Text 71 and 145. Only errors 5 and 6 are checked in this way (T 135-144). After errors 1 to 4 no test looks at the answer or the fault, and at the count only with C = 00. Twelve wrong nodes pass because of this. Both plans of part 4 do it, and it costs no time |
| 3 | T 183-193 | When example 2 leaves the tests of the chip, one answer has to start 258 ms or more after its reference event | Without it the largest count is 009D = 157 ms (T 144), and a node with a count of 8 bits passes |
| 4 | `ANSWER_coordinator.md` 10 | Write "64 bytes, 60 of them data" instead of "64 data bytes" | A frame with 64 data bytes has 68 bytes, and that is error 4 (text 47, 51, 141). T 179 has it right |
| 5 | `questions.md` 4, 5, 8 | The coordinator has to say yes or no | The tests use a reading that the text does not spell out: 5 ms for the later bytes of a report (P 27), an answer that does not wait for the computer (T 109), 39 and 110 us from one falling edge to the next (T 72). Plan A needs a yes to question 8; line 27 of the text says the same |
| 6 | `questions.md`, end | New table of times, and the list of what is no longer tested on the chip | The coordinator asks for it. The list is at the end of part 4 |

The readings of questions 2, 3, 6, 7 and 9 do not contradict the text and do not make a test stricter.

Small things that the freeze does not need:

| Line | Change | Reason |
|---|---|---|
| P 152 | 1000 instead of 371 | A gap that is much too long then fails as R3 and not as "stops after 1 of 48 bits". Tried with gaps of 388 to 950 us; a missing end mark is still noticed |
| T 119 | Send one of the rows with `gap=930` | Then a node that waits for only 0.6 ms of quiet after an error (text 83) is noticed. `[15, 48]` with this gap costs 0.6 ms |
| P 423 | Limit both sides of the comparison to FFFF | A right node would fail above 65.5 s. No test goes there |
| P 364, 369 | 1800 instead of 1801 | 1 us looser than the text |
| P 26, 176, 186 | Name the 60 us in `questions.md` | Every upper limit of a report is looser than the text by this time (BENCH.md, line 17) |
| T 65-66 | Send 27.5 us together with 14.4 us low once | The shortest high time of a sender, 13.1 us, does not occur |

## 3. Statements that no test checks

All numbered statements R1 to R22 are checked. These sentences of the text are not, or only in part:

| Text | Statement | What passes all present tests |
|---|---|---|
| 145 | Errors 1 to 4 leave the loaded answer and the armed fault | 8 wrong nodes: each of the errors 1 to 4 removes the answer, or disarms the fault |
| 71, 145 | Errors 1 to 4 do not reset the count | 4 wrong nodes: error 1 resets it; errors 2, 3 and 4 reset it when C is 80 |
| 83 | 1.0 ms of quiet after a wrong request | A node that waits for only 0.6 ms |
| 37 | Any other length is wrong | Nodes that take 18 for a 0 or a 1, 36 for a 1 or an end mark, 40 for an end mark |
| 53 | Any other C is wrong | A node that takes C = 40 for a good one (T 139 sends it only with a wrong K) |
| 61 | The count starts at the last falling edge of the end mark | A node that starts at the first falling edge of the end mark, 1.3 ms earlier. The tolerance of T hides it, so no test can see it |
| 103 | The byte 41 removes the loaded answer | A node that removes it only with the last byte of the load (question 9) |
| 64 | T stops at FFFF | Not tried: it takes 65.5 s |
| 141 | Error 4 at the 513th bit | Only in the self-talk (S 117) |
| 27 | 40 and 100 us exactly | 39 and 110 us are used (T 72) |
| 94, 124 | A command right before a request | Every test waits for the reply before the next request starts |

## 4. Shorter tests

The limits: 900 ms for all tests of the chip, 400 ms for the longest one. Now: 2432.6 ms and 1398.8 ms.

**Plan A, the one that I propose: three tests, 887.8 ms, the longest one 380.0 ms.** Every numbered statement is still checked at
least once. Only R19 and R20 lose a part. `partner_inv_cb.py` stays as it is. A running draft is `review/work/plan_a.py`. It is there
for the numbers and does not replace the tests. It ran on my event kernel only, not with `./run`.

What saves the time:

- Three tests need three resets instead of eight. The commands go into waiting times: the 10 ms after power on and the 4 ms after
  a wrong request.
- The request of 64 bytes finds nothing loaded, so there is no answer of 60 bytes. It still shows R9, R12, R17 and R22.
- Long requests and most wrong ones have 110 us from the last falling edge of a burst to the first one of the next. A receiver has
  to accept that (text 27), but no correct sender does it. T 72 does the same today. **This needs a yes to question 8.**
- One reference event is enough: the wrong requests stand between it and the answer that shows T, the fault and the loaded answer.
- T has one or two ones, and the data of the long requests have a one in every fifth byte only. A one lasts 0.33 ms longer than a
  zero. With 16 random bits in every T the plan needs 910 to 918 ms (five seeds tried).

### The three tests

| Test | ms | Steps in their order |
|---|---|---|
| `example_1` | 143.2 | `46 03`, `46 00`, `41 02 A5 3C`, example 1 byte by byte. Request without an answer: 14, 26 and 50 periods, 28.1 us, 14.4 us low, noise on REQ. `41 00`. Wrong requests [15, 48] with a gap of 930 us, [12, 45], [51]; between them the bytes `40 42 45 3F`. REQ stays low for 1.6 ms |
| `longest_request` | 364.6 | `41 3C` with 60 bytes, `41 3D` with 61 bytes, `46 03`, `46 02`. Request of 64 bytes, no answer due; `41 01 x` comes during it. Wrong requests: 3 bytes with C = 80 and a wrong K (39 us inside the bursts), C = 81 with a wrong K; between them `46 04` from a slow computer. Request with 11, 13, 23, 25 and 47 periods: fault 2, T = FFFF. Request while the computer does not read: the same data without fault |
| `too_long_request` | 380.0 | [21] 10 ms after power on. `00 47 61 FF`, `46 FF`, `41 81` with 129 bytes, `46 01`. [9] in the middle of the load `41 00`. Request with C = 80, noise during the answer: fault 1, T = 1; `46 03` comes during it. Wrong requests: 65 bytes, [27], 4 bytes without end mark, 33 bits with a wrong K (the whole frames with C = 80), C = 01 with a right K. Last request: fault 3, T = 308 |

### Every step, what it saves and what it costs

"Now" and "then" are ms of simulated time with the node model.

| Present test | Step | Now | Then | Saved | Which statement loses a check |
|---|---|---|---|---|---|
| `example_1` | Example 1, with `46 03` and `46 00` before it | 90.7 | 90.9 | -0.2 | none |
| | Request without an answer: gives the longest bursts at the same time | 29.4 | 28.1 | 1.3 | none |
| | End | 2.3 | 1.5 | 0.8 | none |
| `accepted_lengths` | Dropped. All 15 lengths and the limits of a sender go into requests that stay | 147.5 | 0 | 147.5 | none, R5 stays complete |
| `faults_1_and_2..` | Power on and commands | 10.4 | 0.2 | 10.2 | none |
| | Fault 1: answer without data, to the request with C = 80 | 65.2 | 54.9 | 10.3 | none |
| | Answer with the old data after fault 1: dropped | 73.9 | 0 | 73.9 | **R19** "once" and **R20** for fault 1. Text 61: the latest of two reference events |
| | Fault 2: one data byte, other bursts | 53.2 | 61.2 | -8.0 | none |
| | Answer after fault 2: takes over the slow computer | 54.1 | 59.3 | -5.2 | none |
| | End | 2.3 | 0 | 2.3 | none |
| `load_across..` | Request in the middle of a load: now a wrong one, [9] | 37.9 | 1.4 | 36.5 | none (R21). No good request comes in the middle of a load any more |
| | `46 03`, `46 00`: go to `example_1` | 0.2 | 0 | 0.2 | none |
| | Slow computer: goes to the answer after fault 2 | 89.0 | 0 | 89.0 | none (R13) |
| | End | 1.5 | 0 | 1.5 | none |
| `wrong_bursts..` | Power on, load | 10.1 | 0.2 | 9.9 | none |
| | The six lengths of R6, with fewer bursts before them | 34.6 | 34.1 | 0.5 | none |
| | One falling edge: the same as REQ that stays low | 4.0 | 0 | 4.0 | none |
| | Burst of 268 periods: dropped | 11.4 | 0 | 11.4 | none with a number. Text 138: a node that counts periods in 8 bits |
| | REQ stays low for 1.6 instead of 3 ms | 5.9 | 4.5 | 1.4 | none |
| | Short forms of R7, R8 and R9: dropped, the whole frames stay | 26.0 | 0 | 26.0 | none. Text 140, 141: an end mark alone or after one bit |
| | End | 1.5 | 0 | 1.5 | none |
| `wrong_check..` | Power on, reference event without an answer, load | 39.9 | 0 | 39.9 | none with a number. Text 61: a reference event without an answer |
| | R10: closer bursts, C = 81 (so 5 still comes before 6) | 29.7 | 17.3 | 12.4 | none |
| | R11: closer bursts | 32.1 | 18.0 | 14.1 | none |
| | C = 81 with a right K, C = 40 with a wrong one: dropped | 62.4 | 0 | 62.4 | none with a number. Text 53: C = 81 |
| | Answer with fault 3 and T: no data byte, quicker bursts | 64.9 | 52.9 | 12.0 | none |
| | End | 2.4 | 2.3 | 0.1 | none |
| `command_errors` | Unknown bytes: go into waiting times | 10.8 | 0.8 | 10.0 | none |
| | Slow computer: 1.5 ms between two bytes of `46 04` | 4.1 | 1.6 | 2.5 | none |
| | `41 3D` with 61 bytes | 1.5 | 1.4 | 0.1 | none (R22) |
| | Load with n = 129 instead of 255 | 5.7 | 3.0 | 2.7 | none with a number. Text 105: n = 255 |
| | Request after the refused load: the one of 64 bytes does it | 27.0 | 0 | 27.0 | none (R22) |
| | End | 2.2 | 0 | 2.2 | none |
| `frame_sizes..` | Power on, reference event | 39.0 | 0 | 39.0 | none |
| | 3 bytes: closer bursts | 23.6 | 19.2 | 4.4 | none (R9) |
| | 33 bits: closer bursts | 32.0 | 18.6 | 13.4 | none (R8) |
| | No end mark: closer bursts | 27.1 | 16.7 | 10.4 | none (R7) |
| | Load of 60 bytes: now with the power on in it | 1.5 | 11.4 | -9.9 | none |
| | 64 bytes: closer bursts, fewer ones | 366.1 | 190.4 | 175.7 | none (R9, R12) |
| | Answer of 60 bytes: dropped | 371.1 | 1.1 | 370.0 | none with a number (R14 stays with 0, 1 and 2 data bytes). Text 55 and 100: longer answers, and K over more than 8 bytes of an answer |
| | 65 bytes: closer bursts, fewer ones | 374.3 | 195.3 | 179.0 | none (R9) |
| | Example 2 and the request after it: dropped (coordinator) | 161.7 | 0 | 161.7 | **R19** "once" and **R20** for fault 3. Text 68: T at 1261 ms |
| | End | 2.4 | 1.5 | 0.9 | none |
| **Sum** | | **2432.6** | **887.8** | **1544.8** | |

Where plan A checks each statement: R1 to R5 and R12 to R14 in all three tests; R6 in `example_1` and `too_long_request`; R7, R8 and
R11 in `too_long_request`; R10 and R16 in `longest_request`; R15 in `example_1` and `too_long_request`; R17 in `example_1` and
`longest_request`; R18 in `example_1`; R9, R21 and R22 in the two long tests; R19 in the two long tests (fault 2 in the first one,
1 and 3 in the second); R20 after fault 2 in `longest_request`, and in `too_long_request` that the answer stays loaded after fault 1.
There are twelve requests with random contents, six of them good; the coordinator asks for ten random frames.

### How sure the limits are

| Node | All tests | Longest test |
|---|---|---|
| node model | 887.8 | 380.0 |
| the quickest node that the text allows | 878.0 | 377.6 |
| the slowest node that the text allows | 914.7 | 391.8 |

One more step makes 900 ms hold for every right node: send the last two requests of `longest_request` with 110 us from burst to burst
as well (`review/work/plan_a_close.py`). It saves 14.9 ms: 872.9 ms with the node model, 899.8 ms with the slowest node. Of the 207 wrong
nodes this variant notices the same ones as plan A.

If only the node model counts, plan A leaves 12 ms. One of these fits: the burst of 268 periods (11.5 ms), or n = 255 (2.8 ms) together
with the end mark alone (5.4 ms).

One thing is new for the node in plan A, and the text asks for it: after the request of 64 bytes the 52 report has 65 bytes, and
the 4E after it has to come within 2.0 ms (text 128). The link needs about 0.5 ms for these bytes.

### What plan A no longer notices, and what it notices in addition

Of the 207 wrong nodes the present tests miss 21, plan A misses 28.

- Lost (20): a count in 8 bits (268 periods); an end mark alone or after one bit; C = 81 taken as 80; a K that is wrong when more than
  8 bytes stand before it, or an answer that is wrong after 5, 8, 32 or 40 data bytes; T that wraps at 1000, or runs 0.5 % too fast or
  0.3 % wrong; T from the first of two reference events; a reference event without an answer that does not count; error 6 with C = 81
  that resets T; fault 1 or 3 that stays armed; an answer that is lost after fault 3.
- New (13): errors 1 to 4 that remove the answer or disarm the fault (8); errors 1 to 4 that reset T (4); 0.6 ms of quiet instead of 1.0 ms.

### Plan B, if the answer to question 8 is no

Three tests, 883.4 ms (143.2, 381.7 and 358.5); 910.6 ms with the slowest node. The draft is `review/work/plan_b.py`. Every whole frame
except one keeps the period, the low time and the gap of a sender. Then the request of 64 bytes alone takes 312 ms, and there is no room
for the one of 65 bytes: together they need 612 ms or more. So **R9 loses 65 bytes**, and the self-talk is the only place for it (S 59, 116).

- `example_1` as in plan A.
- `longest_request`: loads of 60 and 61 bytes, `46 03`, request with C = 80 without an answer (reference event), `41 00`, request of 64 bytes
  with fault 3 and T = 317 in its answer.
- `exchange`: [21], the wrong commands, a load of 7 bytes with [9] in the middle, fault 1 with 7 data bytes, errors 6, 4, 1, 2, 3 and 5, fault 2,
  and the same data without fault for a computer that does not read.

It misses 29 of the 207 wrong nodes. Against plan A it loses 65 bytes (R9), the answer that stays loaded after fault 1 (R20), and a
request without an answer that resets T; it gains K over more than 8 bytes of an answer and a reference event without an answer.
The one request that is not at a sender's pace is the one that T 72 has today. If the answer to question 8 is no, it has to go as
well, from the present tests and from plan B.

### For `questions.md`: no longer tested on the chip, because of the limit on simulated time (plan A)

- Example 2 at its true distance, and a T above 0.31 s. A clock that is 0.5 % too fast passes. Example 2 stays in the self-talk.
- Answers with more than 2 data bytes. The self-talk has none with more than 3 either: add a request of 64 bytes with an answer of 60
  data bytes there, it costs no time of the chip.
- 64 and 65 bytes at the pace of a real sender; they come with 110 us from burst to burst.
- That faults 1 and 3 are used up by one answer, and the answer after fault 3.
- A reference event without an answer, and the later one of two reference events.
- C = 81 with a right K, a burst of 268 periods, an end mark alone or after one bit, a request of one byte, a load with n = 255.
- A good request in the middle of a load; a wrong one is tested there.
