# Review of the tests of inv_fd before the freeze

Written 2026-12-26 09:18 KST. Reviewed files, with the start of their sha256: `spec.md` cc5ec7b8, `questions.md` e0995f9f,
`node_inv_fd.py` 558bce07, `partner_inv_fd.py` 3dc14b6c, `selftalk_inv_fd.py` 8e5e9870, `test_inv_fd.py` 9c418783.

**Result: nothing must change.** No test asks for more than the text. Start values, bit order, check and limits are those of the
text, both examples agree, and every wait ends. In six places the tests ask for *less* than the text and could easily ask for
it all: in five of them a wrong node passes all 14 tests, in the sixth it is caught by luck. Part 2 has a small, tried addition
for each. The first one (T95) is the one that I would not leave out.

Signs: L = line of `spec.md`, Q = entry of `questions.md`, P = `partner_inv_fd.py` (partner and judge), N = `node_inv_fd.py`
(node model), T = `test_inv_fd.py` (tests of the chip), S = `selftalk_inv_fd.py`. "Change 1" to "change 6" are in part 2.

## 1. Statement by statement

### Sections 1 to 3: wires, frame, addresses

| Text | Statement | Lines | Result |
|---|---|---|---|
| L5 | one partner, one or more nodes; the text describes one | T27-42 | agrees; a second node on ND is not simulated (part 3) |
| L9-11 | at rest SEL high, CK low, PD high; driven by the partner | P111-113, P137-139, P342, P381, T33-34 | agrees |
| L12, L14 | ND low or released only; released unless the text says low | P140-141, P153-154, P159-161, N47-48 | agrees; short high pulses: change 6 |
| L16 | a transfer lasts from SEL fall to SEL rise, 64 clocks, 8 bytes on both wires at once | P327-343, P426-444, N123-143 | agrees |
| L18 | the answer travels in the next transfer, behind the mark | P417, P495-499, N124, N140-143 | agrees |
| L22 | byte 0 first, least significant bit first | P52-61, P452, N53-57, T62, T68, T80 (bits written out) | agrees |
| L26-28 | address, six payload bytes, check; the answer has the node's own address | P45-49, P498-499, N71-73, N83 | agrees |
| L30 | sum of bytes 0 to 6 modulo 255, 00 to FE; worked example | P40-42, N50-51, T62-63, T155-164 | agrees; my own sum: 862 = 35E, check 97 = 61 |
| L32 | eight FF are never a right frame | T158 | agrees |
| L32 | 00 changed to FF is not detected | T157 | agrees with L30 ("never FF"); see remark 1 |
| L36 | A, G, M are 00 at power-up | P91, N34, T90-104 | the values agree; the test does not see a wrong G and M: **change 1** |
| L36, L42 | the first line that fits decides | P504-512, N60-66, T94, T133, T136, T139 | agrees; each overlap of two lines that can occur is used |
| L38 | x = 00: idle, no report, no answer | P504-505, N60-61, T94, T98, T136 | agrees |
| L39 | x = FF: broadcast, kind 03 | P506-507, N62-63, T97, T131, T139 | agrees |
| L40 | x = A: own, kind 01, answered | P508-509, P495-499, N64-65, T130, T133 | agrees |
| L41 | M not 00 and (x AND M) = (G AND M): group, kind 02 | P503, P510-511, N66, T123-127, T134-143 | agrees; ones in the low bits of G and M = FF: **change 3** |
| L42 | otherwise nothing | P512, N66, T126-129 | agrees |
| L44 | no answer to broadcast and group | P489-490, P495, N83, T85-86, T131, T134 | agrees |

### Section 4: times

The partner refuses times outside section 4.1 (P396-401), and T228-230 and T313-327 use both ends of each. A window of the node
includes both of its ends (P157, P162, P165).

| Text | Statement | Lines | Result |
|---|---|---|---|
| L48 | times at the wires, from the named edge | P125-133, P145-173 | agrees; each change of ND is judged with its own time |
| L54 | SEL fall to first CK rise 5 to 20 us | P29, P427 | agrees |
| L55, L56 | CK high and low 740 to 860 ns | P29, P439, P444 | agrees |
| L57 | PD changes 200 to 400 ns after the CK rise, bit 0 too | P29, P435-438 | agrees |
| L58 | last CK fall to SEL rise 2 to 20 us | P29, P337 | agrees |
| L59 | PD high 1 to 2 us after SEL rise | P30, P341-342, P380-381 | agrees |
| L60 | SEL high at least 50 us | P327 (50 us is the usual gap), P412 | agrees |
| L62 | PD steady from 300 ns before to 800 ns after CK fall; the node may look anywhere in it | N17-18, N165-167 | agrees; the partner leaves at least 340 and 940 ns |
| L68 | bit of the answer 200 to 500 ns after CK rise, bit 0 too | P446-457, N154-158 | agrees |
| L69 | ND released 3 to 4.5 us after SEL rise | P491-494, N137-139 | agrees; also for fewer than 64 clocks (Q3) |
| L70 | mark 6 to 40 us after SEL rise | P495-497, N140-142 | agrees |
| L72 | ND steady from 200 ns before to 800 ns after CK fall; taken at the fall | P441, P455-456, P477-478 | agrees |
| L74 | last bit held until the release | P455, T21-23 (bytes chosen so that it is visible) | agrees |
| L74 | no answer: ND released for the whole transfer | P418, P159-161 | agrees |
| L74 | 65th CK rise: released after 200 to 500 ns | P433, P448-450, P455, N158, T175 | agrees |

### Section 5: request and answer

| Text | Statement | Lines | Result |
|---|---|---|---|
| L78 | A, G, M and answer bytes are noted at SEL fall, for the request and its answer | P416, P467, P498-499, N68-69, N123, T245-260 | agrees |
| L78 | answer bytes 00 before the first ANSWER | P91, N34, T99-102 | agrees |
| L80, L82 | 64 clocks and own: mark | P471-474, P483, P495-497, N77-83, N140-143 | agrees |
| L83 | the partner looks from 45 us on | P490, P497 (low from 40 us to the first CK rise) | agrees |
| L84 | next SEL fall 50 to 900 us after the rise | P412, T215 (900 us), T228-238 (50 us) | agrees |
| L85 | mark until the first CK rise, then the answer | P420, P433-434, N157-158 | agrees from 40 us on; before: **change 5** |
| L86 | right check and right address | P477-478 (all eight bytes) | agrees |
| L88 | the request in an answer transfer counts; own: new mark | P487, P495-499, T131, T134, T163, T224-241 | agrees |
| L90 | not fetched: released 1000 to 1100 us after SEL rise, dropped, E4 | P383-394, N118-122, T207-220 | agrees; with a command in between: **change 2** |
| L90 | no transfer 900 to 1200 us after that rise | P394, P412 | agrees |

### Section 6: errors

| Text | Statement | Lines | Result |
|---|---|---|---|
| L96 | n not 64: E2 n, request ignored, answer lost, no A0 | P471-473, N77-78, T169-183 | agrees; n = FF cannot occur (Q1, part 3) |
| L97 | wrong check: E1, no mark | P479-481, N80-81, T148-165 | agrees |
| L98 | missing end: ND released 300 to 400 us after SEL fall, answer dropped, E3 | P354-359, N126, N145-147, T187-203 | agrees |
| L98 | CK and PD ignored until SEL is high; the rise causes nothing | P368-381, N148, T194, T196 | agrees |
| L98 | the next transfer is normal | T193, T197, T199, T201 | agrees; a second missing end right after the first: **change 4** |
| L100 | good transfers end within 200 us | P461, T176 | agrees: the longest one lasts 195.7 us. The guard in P461 stops only at 300 us; no test comes near |
| L100 | missing end: SEL low for at least 500 us | P345, P361, P377, T196 (1000 us) | agrees; no clock between 300 and 400 us (P351, P360) |
| L102 | power-up: ND released; SEL low: wait without a report | P98, P363-366, N116, T31-41, T108-116 | agrees |

### Section 7: computer side

| Text | Statement | Lines | Result |
|---|---|---|---|
| L110 | SETUP: 81; A = 00 or FF: E5 01, four bytes gone, nothing changes | P315-317, P321-322, N87-91, T268-273 | agrees |
| L111 | ANSWER: 82; the bytes stay | P318-320, N92-94, T237, T255-256 | agrees |
| L112 | other first byte c: E5 c, one byte gone | P321-322, N95, T274-277 | agrees |
| L114 | in order, only while SEL is high, only whole commands | P182-184, P195-201, N170-175, T112, T200, T277-279, T290-291 | agrees |
| L114 | a new value serves from the first SEL fall after its report | P316-320, P408-409 | agrees |
| L114 | report within 500 us of the last byte, or of SEL rise | P182-184, P224-227, P324 | agrees; +60 us, and commands in a row count from the report before (Q7): looser on purpose |
| L114 | no transfer between a command and its report | P408-409, P412 | agrees |
| L122-125 | 90, A0, E1, E2: 0 to 500 us after SEL rise | P473, P476, P481, P488 | agrees; +60 us for the way to the computer (P25, P227, Q7) |
| L126 | E3: 300 to 900 us after SEL fall | P358, P209 | agrees; upper end +60 us, lower end as in the text |
| L127 | E4: 1000 to 1600 us after SEL rise | P393, P209 | agrees; the same |
| L130 | bytes never mixed, order of the causes, A0 before 90 or E1 | P186-215, P475-488, N79-83, T163 | agrees |
| L130 | reports arrive before the next command | P266, P273, P332-333, P339-340, P374 | agrees |

### Section 8: examples

I worked out both examples with my own script (`examples.py`) and compared them with the text, with the values written in the
tests and with the waves of the model, taken at the CK falls (`examples_in_tests.py`).

| Text | Statement | Lines | Result |
|---|---|---|---|
| L138-153 | request 23 DE AD BE EF 01 02 61, its bits, the reports 81, 82, 90 01 ... | T60-66, S400-408 | agrees |
| L155-168 | idle frame, answer 23 10 32 54 76 98 BA 83, its bits, A0 | T67-71, S404-408 | agrees |
| L172-187 | (4A AND F0) = 40; request 4A 00 FF 80 01 55 AA CB, its bits, 90 02 ..., no mark | T79-86, S416-420 | agrees |

### Section 9: R1 to R22

| Statement | Lines | Result |
|---|---|---|
| R1 never high | P140-141, P153-154 | agrees; change 6 |
| R2 after power-up only broadcast | T91-98, P505-512 | agrees; **change 1** |
| R3 bit order, PD at CK fall | T57-72, P52-61, P436-443 | agrees |
| R4 200 to 500 ns | P457 | agrees |
| R5 kind 01, mark 6 to 40 us | P487-488, P495-497 | agrees |
| R6 mark until the first CK rise | P420, P434, T215 | agrees; change 5 |
| R7 answer frame, release 3 to 4.5 us | P477-478, P491-494, T68-69, T240 | agrees |
| R8 A0 | P476, T71 | agrees |
| R9 broadcast 03 | P506-507, T97, T131, T139 | agrees |
| R10 group 02 | P510-511, T76-87, T123-127, T134-140 | agrees; change 3 |
| R11 M = 00: no group | P503, T141-143 | agrees |
| R12 own before group | P508-509, T132-133 | agrees |
| R13 nothing for 00 and others | P505, P512, T94, T126-129, T136 | agrees |
| R14 E1 | P479-481, T148-165 | agrees |
| R15 E2 n | P471-473, T169-183 | agrees |
| R16 E3, ND released by 400 us | P354-359, T187-203 | agrees; change 4 |
| R17 dropped 1000 to 1100 us, E4 | P383-394, T207-220 | agrees; **change 2** |
| R18 own request in an answer transfer | P487, P495-499, T163, T224-241 | agrees |
| R19 answer bytes 00 first, then they stay | P91, T99-102, T237, T255-256 | agrees |
| R20 values of the request's SEL fall | P416, P498-499, T245-260 | agrees; left out on slow nodes (Q6, remark 3) |
| R21 a command during a transfer waits | P195-198, T112, T200, T277-279 | agrees |
| R22 refused SETUP, unknown byte | P315-322, T268-277 | agrees |

The nine entries of `questions.md`: numbers and readings are right, and the tests follow them (382 us and 196 us in Q1
worked out again: 381.66 and 195.70 us).

## 2. What has to change before the freeze

Nothing must change: no right node can fail, and no rule of the text is judged wrongly.

The additions below are advice. Each closes a gap through which a wrong node passes today. I would make 1 to 4; 5 and 6 matter
little in practice. `additions.patch` holds all six (`patch -p1` in `t/`). I have not touched the tests.

| No | Line | Change | Reason | Wrong node that passes today |
|---|---|---|---|---|
| 1 | T95 | add `0x4A` to the addresses | R2 and L36: no address of the list lies in the group 40/F0 that `test_example_2` leaves behind. A program that never clears G and M is not noticed if its memory outlives the reset (I cannot see whether the chip's does) | G and M not set at power-up; G, M = 40, F0 at power-up |
| 2 | behind T219 | own request, then `command_before_fetch(0x02, *BYTES)`, then `leave_answer()` | R17 and L90: the 1000 to 1100 us count from SEL rise. With a command in between, the drop is tested only on nodes that are too slow for R20 | a command starts the drop time again |
| 3 | behind T140 | SETUP `01 23 5B FF`, frames to 5B and 5A | L41 and L110: under the mask, bits 0, 1 and 3 of G are never 1 in any test, and M is never FF, though "G and M may be anything" | G loses bit 0, 1 or 3 (three nodes); M = FF is refused |
| 4 | behind T192 | a second `await p.missing_end()` | L98: after each missing end comes a good transfer | the second of two missing ends in a row is not noticed |
| 5 | P162 | fail if ND goes high again after the mark has begun | R6 and L85: between 6 and 40 us the judge looks only at the last level. Harmless for a partner that looks from 45 us on | the mark goes away from 20 to 25 us |
| 6 | T38, T42, T47 | note each change of `uio_oe` and `uio_out` that drives ND high | R1: while the wire is high anyway, P140 sees a driven high only if it happens to look at that moment (it looks at the partner's own edges and at least every 2 us) | none passes all tests, but a 20 ns pulse before each pull fails in only 1 of 14, a 180 ns pulse in 2 of 14 |

Tried: with the patch, each wrong node of the last column fails in the test that belongs to it, all 14 right nodes of part 5 still
pass all 14 tests, and the authors' `selftalk` passes 6 of 6 with the changed partner. The simulated time of all tests grows from
49.6 to 52.1 ms (quick node) and from 78.9 to 82.5 ms (slow node). I tried the patch on the node model only, not on the chip.

## 3. Statements that no test checks

1. **L96, n = FF, and n from 129 to 254.** 255 clocks do not fit in front of the missing end (Q1). The greatest n is 128.
2. **L78 and R20 for a command that comes during the own request itself.** A node that takes the answer values at the mark instead of
   at the SEL fall passes. L130 forbids a test to send such a command (Q5), so this cannot be closed.
3. **R20 on a node with slow reports** (request report and command report together later than 890 us): left out, with a warning (Q6).
4. **L36: any other start value.** Five of the 254 addresses are tried for A (with change 1). A = 5A at power-up is not noticed.
5. **L5 and L12: a second node.** Nobody else ever pulls ND low, so a node that is disturbed by another node's answer passes.
6. **L83, "High: there is no answer", and L86, "otherwise it discards it".** Duties of the partner; a right node never causes them.
7. **L32, 00 and FF exchanged in bytes 0 to 6.** A property of the check, nothing that a node does.
8. **L100: SEL low for 200 to 500 us.** Not used (Q2).
9. **L114: SEL falls inside a command.** The text forbids it to a test.
10. **L122 to L127: the last 60 us.** A report at 500 to 560 us (E3: 900 to 960, E4: 1600 to 1660) passes, because the bench cannot
    tell (Q7). A needless report later than 200 us after the end of a test is not seen (P253).
11. **Long pauses.** SEL is never high for longer than about 1.4 ms (quick node) or 2.3 ms (slow node), nor low for longer than
    1.2 ms. A counter that runs over later than that is not noticed. The text gives no upper limit for either.
12. **PD behind the 64th bit** (Q9) and **the wires P4 to P7** are not described in the text and not judged.

## 4. Remarks, no change of the tests needed

1. T157 wants E1 for a check byte FF in the place of 00. That is right by L30 ("never FF"). The second sentence of L32, read
   literally, also covers byte 7 and says the opposite. This belongs in `questions.md`.
2. T286-301 (the computer sleeps for 240 and 500 us, the wires keep their times) rests on Q8, not on a sentence of the text. A node
   that lets the bus wait until its report has gone fails only there. Keep it if that is wanted; the writer of the program must know it.
3. `t/run`, line 16, shows only errors and results. The warning "R20 is not checked here" (P279) is only in the log. When the
   chip passes, search the log for it; if it is there, R20 has not been tested.
4. The order P0 SEL, P1 CK, P2 PD, P3 ND (T4, T17) is a choice of the tests. The text does not name the pins.
5. These assertions cannot fail on a node, because the judge speaks first or because they test the test's own data: T63, T64, T66,
   T68, T69, T71, T81, T82, T84, T86, T102, T156, T235, T240. They do no harm: they hold the literal values of the text.

## 5. How it was checked

- `./run selftalk selftalk_inv_fd`: 6 of 6 pass. `./run model test_inv_fd`: 14 of 14 pass. `./run null test_inv_fd`: 0 of 14 pass, as
  wanted.
- 14 right nodes on the 14 tests, 196 runs, all pass: middle, fastest, slowest, three with random times inside the limits, commands
  only while SEL is high (quick and slow), PD taken 560 ns after CK rise, slow report bytes, quick wires with slow reports and the
  reverse, and two that take one command after the other as slowly as Q7 allows.
- 185 wrong nodes, among them the 42 of `selftalk`: 174 are caught by the 14 tests, 11 are not. Nine of the 11 are those of changes 1
  to 5. The other two are in part 3, items 2 and 4.
- A second judge, written from the text alone, read the recorded waves of 42 runs (3 nodes): no rule broken by the partner or by the
  node. It saw all 14 records that I had falsified on purpose.
- All waits end: `reports()` by the limits of the reports or by STUCK (P216-222), `_until` by its time, the loop in `_select` (P408) by
  the same limits, `doze` by a timer (P298).
- Everything is in `review/`: `mut/go <right|right2|wrong|wrong2|wrong3|holes> <new file.jsonl>` repeats a run, `mut/gofix2` does the
  same with the patch, `mut/show.py` and `mut/show2.py` print the results.
- Two notes: `./run` wrote three logs to `t/out`. I also searched one earlier log of the authors there, which is not on the list of
  files to read; nothing in this review comes from it.
