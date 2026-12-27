# Review of the tests of Tiltpair (inv_fp) before the freeze

**Result: nothing in the tests contradicts the text, no test asks for more than the text, and nothing has to change for
correctness.** Two events should be added before the freeze, because a realistic mistake against R23 gets through all nine
tests. `questions.md` should gain one point. Both added events were tried in a copy (section 2).

Reviewed files (SHA-256, first 16 digits): spec.md 9791dc744fd6b79b, questions.md 2b29c4e17c434a2e,
node_inv_fp.py cc62de11108459cb, partner_inv_fp.py e4a4bef4babf924c, selftalk_inv_fp.py 6555139494b96189,
test_inv_fp.py fe4b95ed7e1817e0.

Short names: **text n** = line n of `t/spec.md`; **P** = `t/tests/partner_inv_fp.py`; **N** = `t/tests/node_inv_fp.py`;
**T** = `t/tests/test_inv_fp.py`. "Question n" is point n of `t/questions.md`. Events are counted as in the failure messages.

## 1. The text, statement by statement

| Text | Statement | Line | Result |
|---|---|---|---|
| 5 | a request brings 8 bytes to the computer, an answer 8 bytes from it | P:319, 506; T:89 | agrees |
| 9 | between frames nobody drives the wires; released = both high | P:32, 513–519 | agrees |
| 10 | the restart clears the sequence bit | P:347–354 | agrees |
| 11 | the partner repeats the request, the node repeats its answer | P:323–333 | agrees |
| 12 | an answer carries bytes given before its request, or says that there are none | P:279–281, 500–508 | agrees |
| 18–21 | one: P high, N low; zero: P low, N high; rest: both high; restart: both low | P:32, 35, 400 | agrees |
| 23 | the sender drives both wires from the start to the end of its frame | partner P:381–389; node P:432, 453–454 | agrees (question 6) |
| 23 | outside frames and restarts nobody drives them | P:456–459, 513–519; from the reset on T:51–56 | agrees |
| 27 | 150 ns; the start is the fall of P; bit k begins at k x 150 ns, stuffed bits counted | P:28, 426, 431, 439, 384 | agrees |
| 29 | the node changes within 15 ns | P:29, 442–446 | agrees: 15.000 ns passes, 16 ns fails |
| 30 | partner bit time 149.7 to 150.3 ns, constant in a frame | P:125–128 | agrees (measured 149.700 to 150.300 ns) |
| 30 | partner changes within 5 ns; up to 46 ns in a frame | P:130–149 | agrees (measured at most 5.0 ns; 152 x 0.3 = 45.6 ns) |
| 32 | steady from 15 ns (node) or 5 ns (partner) on; a bit is read only there | P:442, 142–144 | agrees; see change 3 |
| 34 | release within the same limits; the rise of the low wire is the end of the frame | P:381–396, 442–448, 460 | agrees |
| 38–46 | order of the fields, highest bit first; run of 24 bits; 0x27 | P:34, 70–84, 467–470; N:19, 210–223 | agrees |
| 42 | kinds 0xF0/F1, 0xA0/A1, 0x50/51 | P:89, 114, 488; N:181, 212 | agrees |
| 48 | 13 bytes after the start word | P:485 | agrees |
| 48 | the node only passes the tag on; tag and payload of an empty answer are 0x00 | P:319, 506; P:89, 502 | agrees |
| 50 | the first two equal bits begin the start word | N:119–128; T:251 | agrees |
| 50 | the node may miss 8 bits of the run and need not check the others | no test damages a run before a right start word | agrees |
| 52 | an opposite bit after seven equal ones, counted from the start word on, as the first of the next ones | P:79–84, 471–482; N:130–146, 215–223 | agrees |
| 52 | also after the last bit of the payload check | P:483; T:190–204, 213–214 | agrees |
| 52 | at most 16 stuffed bits; 136 to 152 bits; 20.4 to 22.8 us | T:41–44 | agrees; exact limits: requests 137 to 152 bits, full answers 136 to 151, empty answers 147 and 148 |
| 56 | register of 11 bits from 0x000, compared with its highest bit, shifted left, xor 0x5F3 | P:49–57; N:162–168 | agrees for all 65,536 headers |
| 56 | five zero bits, then 11 bits, highest first; the receiver compares all 16 | P:76, 490; N:178; T:138–144 | agrees |
| 58 | sum of the payload modulo 255, never 0xFF | P:60–62, 492; N:170–175; T:156, 171–183 | agrees |
| 60 | example: 0x336, 0x2B5, 02 B5; 0x3C0, C3 | T:85–87 | agrees |
| 64 | a new request has the other bit; the first one after power-on or a restart has 0 | T:85, 86, 109; bit 1 in T:121, 125 | agrees (question 5) |
| 65 | the same sequence bit in the answer | P:498 | agrees |
| 65 | the answer starts 10 to 20 us after the end, whatever the computer does | P:434; T:121 | agrees: 9.99 and 20.01 us fail |
| 65 | it ends at most 43 us after the end | P:461 | agrees |
| 66 | when the partner takes an answer as an acknowledgement | – | a rule for the partner, no chip test |
| 67 | the same bits again after 500 to 600 us, three times at most | P:30; T:93 (600 us), T:105–107 | agrees |
| 68 | then a restart after 500 to 600 us | T:108 | agrees |
| 70 | at least 500 us after power-on, a request or a restart | P:215–216, 320, 351, 396; T:58 | agrees (measured minimum 500.000 us) |
| 70 | a new request has no latest time | – | not tested, see section 3 |
| 74 | new: the other bit; reported and answered with a load, or empty | P:278, 311–321 | agrees |
| 75 | repeat: the same answer bit for bit, no report, no load used | P:323–333; T:105–107, 112–114 | agrees |
| 76 | after power-on and a restart the next good request is new, whatever its bit | P:219, 352; T:109, 121, 125 | agrees |
| 78 | no load at power-on | T:121 | agrees |
| 82 | restart: both low for 20 us, each change within 5 ns; the rise is its end | P:350, 398–403; T:108 | agrees |
| 84 | both low for 10 us or more is a restart: forgets bit and answer, keeps an unused load, 0xB0 | P:352–353; T:123 (10.000 us), T:124 (100 us), T:109, 125 | agrees |
| 84 | both low for 5 us or less is ignored | P:356–363; T:105 (5.000, 1 and 0.2 us) | agrees |
| 88 | a wrong request gets no answer | P:335–340, 513–519 | agrees |
| 88 | it changes nothing: sequence bit, last answer, load | T:149, 163, 164, 179, 183, 199, 204, 224, 228 | agrees, but not shown for 0xE3 and only partly for 0xE2: changes 1 and 2 |
| 88 | one byte, the first that fits | P:338; T:145, 147, 181 | agrees (question 1) |
| 90 | eight equal bits in a row | T:192, 197, 203 | agrees |
| 90 | both wires equal for a whole bit time inside the frame | T:212, 214, 219, 222, 226 | agrees; reading of "whole bit time": change 3 |
| 90 | a wire low for the whole bit time after the last bit | T:147, 181, 198, 200, 201 | agrees; same reading: change 3 |
| 91 | wrong header check, or a kind other than 0xF0 and 0xF1 | T:138–146, 158–161 | agrees |
| 92 | wrong payload check | T:173, 177 | agrees |
| 94 | no whole start word: no answer and no report | P:342–345; T:236–252 | agrees (question 2) |
| 96 | a new frame only after 2 us of rest; their beginning is the end of the wrong frame | P:386–395; T:226 (1.5 us) | agrees (question 3) |
| 100 | a load is a tag and 8 payload bytes; one is held, others wait; used in order, once each | P:89; N:212, 237; T:102–109 | agrees |
| 102 | counts if its last byte came 500 us before the start of the request | P:279–281 | agrees |
| 102 | does not count if that byte comes after the end | P:296–303; T:112 | agrees |
| 102 | in between, both are right | P:307 keeps every test out of this time | not tested, see section 3 |
| 102 | a part of a load never counts and waits for its other bytes | T:111–114, 249–253 | agrees; waiting through other events: section 3 |
| 106–109 | reports 0x61, 0x60, 0xE1 to 0xE3, 0xB0 with their contents | P:319, 338, 353 | agrees |
| 111 | a report comes 0 to 300 us after the end of its cause | P:31, 522, 534 | 370 us at the computer: 300 us plus 70 us for the transfer, which the bench gives as up to 60 us. 10 us looser than the text, no change needed |
| 111 | a computer that takes bytes late loses nothing; later times count that much later | P:286–288, 315–320; T:121 | agrees |
| 115–171 | R1 to R29 | the map in T:6–14 | agrees with the rows above; R23 see changes 1 and 2 |
| 173–230 | example 1: fields, k, hex, bits, ends, line of bits, reports, times | T:27–32, 85–90 | agrees with my own calculation, both models and the constants |
| 232–289 | example 2, with the repeat | T:33–39, 86–95 | agrees, same check |

No start value and no bit order is wrong. No check is without effect: the checks that a wrong node cannot trip
(T:87, 90, 92, 95, P:278, 307, 325, 509) only guard the script and the constants. Every wait ends: 2 ms for a load (P:262),
45 us for an answer (P:410–419); the draws with a condition (`like`) end with the fixed seeds.

## 2. What has to change before the freeze

Nothing has to change because it is wrong. These three points should be done:

**1. `wrong_payload_check`, after T:178: a new request with a wrong payload check.** Reason: R23 and text 88 for 0xE3 are not
shown. T:177 is a copy with the same sequence bit, and T:181 is reported as 0xE1. A node that takes over the sequence bit,
builds the new answer or spends the load before it has checked the payload check, for example because it prepares the
answer while the payload is still coming in, passes all nine tests (four such nodes tried). Lines to add:

```python
    frame = source.request(1)
    await p.wrong(Frame(frame.kind, frame.tag, frame.payload, total=frame.total ^ 0x20).bits, 0xE3, "R18",
                  "a new request with one wrong bit in the payload check", **source.way())
```

The repeat at T:179 then shows that the sequence bit and the answer stay, and T:183 that the load stays.

**2. `wrong_header_check`, after T:143 (after the loop): a repeat of the last good request.** Reason: the same for 0xE2 from
the header check. The events after T:143 show that the sequence bit and the load stay, but not that the last answer stays:
a node that builds the new answer before it has judged the header check passes all nine tests. Line to add:

```python
    await p.repeat(LONGEST, **source.way())
```

Both changes were tried together in a copy of the test file. All 20 right nodes at the edges of the text pass both changed
tests, all four nodes of point 1 and the node of point 2 are now noticed, and my own receiver of the text agrees with
every event of the changed copy.

**3. `questions.md`, two corrections.**
- If points 1 and 2 are added, point 1 of `questions.md` has to name event 10 instead of event 9 and event 9 instead of
  event 8 of `wrong_header_check`, and event 6 instead of event 5 of `wrong_payload_check`.
- A new point is missing. Text 90, "for a whole bit time" and "for the whole bit time after the last bit": a length of at
  least 149.7 ns, or the steady part of the bit? With changes 5 ns off, a bit of the partner lasts from 139.7 to
  160.3 ns on the wires. The tests take the steady part, as text 32 says that a bit is read only there; this is right by
  the text, but a reader who takes the words as a length fails three events: `equal_wires` event 4 (both wires low for
  140.2 ns) and `eight_equal_bits_missing_end` events 4 and 6 (P, then N, low for 148.7 ns after the last bit). With the
  lines of point 1, event 6 of `wrong_payload_check` (P low for 144.8 ns) depends on it, too, as the extra draws move the
  ways of the later events.

Harmless, no change needed: T:18 says that all pauses but one are 500 us. Two are 740 us (the partner waits for the load
before the first request) and one is 505.5 us. The restart after the slow computer comes after 820 us, as text 111 demands.

## 3. Statements that no test checks

A node that breaks one of these statements passes all nine tests; for points 10 to 12 this follows from reading the tests,
no node was tried. Points 1 (for a part of a load), 2 and 6 (for 0x70) were tried in a second copy, `sim/test_patched.py`:
eight right nodes pass, and nodes that break them are noticed. They are optional.

1. Text 102, "it waits for its other bytes", text 84 and 88: a part of a load, or a second load in the queue, survives a
   restart, a wrong frame, a wrong start word, a short low and a repeat. Only a new request with an empty answer is shown
   (T:112–114).
2. Text 70, "a new request has no latest time": the longest pause before a request is 740 us. A node that forgets
   everything or stops after some ms of rest is not noticed.
3. Text 102, "in between, both are right": a load whose last byte comes between 500 us before the start and the end of a
   request may count for it or not, but must not get lost. No load comes in this time.
4. Text 96: a rest between 1.5 us and 2 us inside a broken frame. Only 1.5 us is tried (T:226).
5. Text 90: both wires low in the place of a stuffed zero.
6. Text 91: kinds with one wrong bit in the upper half (0xE0, 0xD0, 0xB0, 0x70), and 0xF4. T:158 has 0xF2, 0xF8, 0xA1, 0x50.
7. Text 56 and 58: single wrong bits of the checks other than the five leading zeros, 0x0001 and 0x0100 of the header check,
   and 0x10 of the payload check (with change 1 also 0x20). 0x0010 of the header check and 0x08 of the payload check are
   only tried with a missing end, where the report is 0xE1 anyway.
8. Text 94: a start word with only its bit 0x20, 0x08, 0x04 or 0x02 wrong. Tried are 0x37, seven bits of 0x27, equal wires
   in two of its bits, and two ones in place of its first two zeros.
9. Text 111: the 300 us. A report up to about 340 us after the end passes, because the bench needs up to 60 us for a byte.
10. Text 111, a slow computer, with a one-byte report (0xE1 to 0xE3, 0xB0) or with a full answer. T:121 has it with the
    empty answer to a new request only; the self-talk has it with a load.
11. Text 82: a restart as the first event after power-on or directly after a wrong frame. (Inside a frame, question 9, the
    text does not allow one.)
12. Text 66 (what the partner takes as an acknowledgement) and text 50 (the node may miss eight bits of the run) are a rule
    for the partner and a permission; a chip test cannot check them.

## 4. How this was checked

- Both examples were computed with a script written only from the text and compared with the text, both models and the
  constants of the tests: no difference. Five deliberately damaged copies of the text were all noticed.
- 20,000 random frames, 20,000 payload sums and all 65,536 headers: my rules, the partner and the node model agree.
- All 64 frames of the tests (31 good, 33 wrong or without a start word) were judged by my own receiver of the text: it
  agrees with what each event expects. The drive times of the partner were measured: pauses, bit times, offsets, restarts
  and short lows are as in the text.
- `./run selftalk selftalk_inv_fp`: 64 of 64 pass. `./run model test_inv_fp`: 9 of 9 pass. `./run null test_inv_fp`: 0 of 9
  pass, as wanted.
- 20 right nodes at the edges of the text (answers after 10 and 20 us, every change 15 ns early or late, slow reports, loads
  taken late and more) pass all nine tests, so no test asks for more than the text.
- 248 nodes made wrong on purpose, 52 of them from the self-talk: 196 are noticed. Of the other 52, two turned out to be right
  or without effect, six are wrong only in a way that no event allowed by the text can show, one (it flips its sequence bit
  after every 0xE2) is artificial, and 43 are behind changes 1 and 2 and section 3.
- The events that `questions.md` names for questions 1 to 5 are exactly the ones that change with the other reading.

My scripts and the copy with changes 1 and 2 (`sim/test_min.py`) are in `review/work`. The tests were not changed.
