# Review of the tests of inv_ds before the freeze

Result: **two things have to change** (part 2, items 1 and 2): a wait that has no end, and a number that has no effect. Three additions of one line each are worth making while the files are open (items 3 to 5). Everything else agrees with the text, both examples included. No test asks for more than the text, and no limit is tighter than in the text.

Short names: **P** = `t/tests/partner_inv_ds.py`, **T** = `t/tests/test_inv_ds.py`, **N** = `t/tests/node_inv_ds.py`, **Q** = `t/questions.md`. The first column is the line in `t/spec.md`. All line numbers are those of the files as they are now; nothing in `t/tests` was changed.

## 1. Statement by statement

| spec | Statement | Line of model or test | Result |
|---|---|---|---|
| 3 | The node starts every exchange; one request, one answer | P 271-272, 286; T 168 | agrees |
| 3 | A frame has 16 bytes, 128 bits | P 57-61, 224-225, 262, 269-270; N 113-115, 154 | agrees |
| 5, 40 | 13-byte field, a byte that says how much is used, the rest 00 | P 59-60; N 113-114; T 83-85 | agrees |
| 9-14 | Four wires, who drives which, all rest low | P 16, 182-183, 212-220; N 15, 38-40; T 27-41 | agrees. P0 to P3 = ND, NS, PD, PS stands only in T 4-9, not in the text |
| 16 | 3.3 V | none | cannot be seen in a simulation |
| 16 | An owner always drives, never releases | P 221-222, 242-243 (node); P 182-183, 203 (partner); T 39 | agrees |
| 20 | Each bit changes exactly one wire, never both | P 130-132, 241-246; N 126-131 | agrees |
| 20 | After the change data has the level of the bit; data changes if it differs, otherwise strobe | P 130, 258; N 126-131 | agrees |
| 22 | Every change on either wire is one bit | P 256-259; N 46-49, 158 | agrees |
| 22 | Data steady for 1200 ns after the change | follows from P 129, 251-255: changes are never nearer than 1400 ns | agrees |
| 26 | t0 = first change, bits 0 to 127 | P 125-129, 164, 169, 276; N 123-125 | agrees |
| 28 | Bit k at t0 + k x 1600 ns, +-100 ns, not adding up | P 19, 129, 169, 250-252; N 125 | agrees; the tests use both ends (T 145, 147, 152, 154, 297) |
| 29 | Both wires at the same level after bit 127; if low, nothing more | P 142, 262-263, 269-270; N 133 | agrees |
| 30 | If high: strobe low at 204800, then data low at 205600, +-100 ns; no bits | P 142-144, 169, 226-227, 253-255; N 137-141 | agrees |
| 32 | The receiver counts 128 changes and ignores later ones | P 123-124; T 149; N 154-158 | agrees (reading in Q 7) |
| 38 | H0 = code, answer = code + 80, high bit first | P 67, 75, 317-318; N 114, 118, 163, 169; T 82-94, 134 | agrees |
| 39 | H1 = N, 00 to 0D, high bit first | P 59, 67, 75; N 114, 118, 163, 169; T 83-94 | agrees |
| 40 | Field bytes low bit first | P 67, 75; N 118, 163; T 83 (no byte is its own mirror image) | agrees |
| 41, 43 | Check = sum of bytes 0 to 14 with the fill, modulo 255; FF never right | P 61; N 110-111, 167; T 94, 154, 207-209 | agrees; 3DE = 990, remainder 225 = E1 |
| 47 | Payload of 0 to 64 bytes of any value | T 91, 96, 112, 134, 148, 151 | agrees |
| 47-53 | Mark B7, triple = B7, count, value; longest runs in order; from 3 on a triple; B7 once or twice a triple; others as they are | P 18, 45-54; N 97-108; T 83-92 | agrees |
| 55 | N at most 13; the fill is not coded | T 83, 87, 113, 134 (13 are sent); T 107-112 (14, 14, 15, 14, 64, 128 are refused); N 62 | agrees |
| 57 | Decoding of the first N bytes; a value of B7 starts no triple | N 176-187; T 145, 147, 151 | agrees |
| 57 | Wrong: a triple outside N, a count of 00 or above 40, more than 64 bytes | N 183, 187; T 235-242 | agrees |
| 57 | Nothing else is wrong; the fill matters only for the check | T 145, 147, 151 | agrees |
| 65 | 5.1: the whole command has arrived | P 427, 437 | agrees |
| 66 | 5.1: the last report has reached the computer | P 431, 435, 438-439; T 266-276 | agrees; 15 us looser on purpose (Q 3) |
| 67 | 5.1: PD and PS quiet for at least 100 us | P 235, 268, 273-274; N 23, 89; T 164, 250-255 | agrees, exact |
| 69 | The request starts within 1000 us | P 431-436 | agrees; up to 6 us looser for the transfer of the last byte |
| 69 | After power-up ND and NS low first | P 214-220; T 27-41 | agrees; the limit of 1000 us is the tests' own (Q 4), a high of under 1 us is let through (T 28-29) |
| 69 | The node never waits for the computer inside a frame | T 266-276 with P 223-225, 251 | agrees |
| 69 | Each request is sent once | P 271-272, 437; T 164-168 | agrees; a node that repeats its request after an error report was noticed for each of 04 to 09, with a quick and with a slow start |
| 73 | Which request is good; no answer to another | P 280-286 | agrees; a wrong request ends the test and names the rule |
| 75 | First change of the answer at Z + 10 to Z + 50 us, with its own t0 | P 125; T 67, 71, 145, 147, 151, 154, 298 | agrees; both ends are used |
| 75 | H0 of the answer; the application chooses the payload | P 317 | agrees |
| 77 | A partner that stops: wires low 5 to 20 us after its last bit, one at a time, 200 ns apart | P 136-141; T 179, 192-195 | the model agrees; **T 195 is wrong: its `down=19.8` is never used** (item 2) |
| 81 | The node need not look before Z | no test moves PD or PS while a request runs | agrees (Q 6) |
| 83 | Any change after Z and before Z + 9 us: error 05 | T 176-181; N 24, 151-153 | agrees; a pulse that goes back is tried on PS only (item 3) |
| 84 | First change at Z + 10 to Z + 50 us: received | T 145-154, 298 | agrees |
| 85 | No change up to Z + 52 us: error 04; a later change is no answer | T 164, 165, 167; N 25, 147-149 | agrees |
| 87 | Testers avoid Z + 9 to 10 and Z + 50 to 52 us | T: 0.2, 2, 8, 8.9, 10 to 50, 52.1 and 120 are used | agrees |
| 91 | Gaps up to 1800 ns are accepted | T 152, 154 | agrees (reading in Q 1) |
| 91 | 4 us without a change before bit 127: error 06; 1.8 to 4 us is free | T 192-197; N 26, 154-156 | agrees; nothing in the free span |
| 95-99 | Order: check 07, header 08, coding 09 | N 165-174; T 207-212, 222-226, 235-242 | agrees |
| 101 | Otherwise the payload; after an error only the error | P 364-370, 416-423, 456-458 | agrees |
| 107-112 | 51, CODE 00 to 7F, LEN 00 to 40, payload | P 318; N 54-58; T 134 | agrees |
| 114 | No time limit between command bytes; an early command waits | T 107, 128, 264; P 360-361; T 296-301 | agrees |
| 116 | Wrong first byte: one byte dropped, error 01 | T 122-126 | agrees |
| 117 | CODE or LEN out of range: LEN bytes taken (up to 255), error 02, no frame | T 127-132; P 392-395; N 58-61 | agrees |
| 118 | Otherwise valid but over 13 coded bytes: error 03 after the last byte, no frame | T 106-112; N 62-63 | agrees; 02 before 03 is not tried (item 4) |
| 122 | Exactly one report for each command and each dropped byte | P 364-370, 416-423, 448-458 | agrees |
| 124 | Good report: 06, CODE without the 80, LEN, payload | P 319; T 68, 146-152; N 174 | agrees |
| 125-137 | Error report: 15, number; the nine numbers | P 24, 309-310; T 72 and all `error(n)` | agrees |
| 141 | Byte m at the computer by C + 300 us + (m - 1) x 100 us | P 448-461 (m counts from 0 there) | agrees; 60 us looser on purpose (Q 2) |
| 141 | No byte before the earliest moment | P 447, 459 | agrees |
| 145 | 01, 02, 03: arrival; C = the later of arrival and the end of the last report | P 446-447 | agrees |
| 146 | 04: Z + 50, C = Z + 52 us | P 151-152; N 149 | agrees |
| 147 | 05: the early change, for both | P 145, 153-154; N 153 | agrees |
| 148 | 06: last change + 1.8, C = last change + 4 us | P 128, 137, 155-156; N 156 | agrees |
| 149 | Good, 07, 08, 09: F, for both | P 134-135, 157; N 158 | agrees |
| 156-208 | Example 1 | T 65-68 | agrees |
| 210-262 | Example 2 | T 69-72 | agrees |
| 267-290 | R1 to R24 | P 24, 79-97, 213-274, 284, 431-461; T 39 | agrees; each number was given to at least one faulty node |
| - | How long the node may leave command bytes in the queue (no number in the text, Q 5) | P 23, 403, 406-414 | **P 411 is wrong: the wait has no end while bytes come back** (item 1) |

Both examples were worked out again from sections 2 to 6 with a script of my own (`examples.py`): bytes, sums 990, 489, 0 and 633, checks E1, EA, 00 and 7B (7C is sent), all 512 bits with their wires, the levels at the end, the reports of 25 and 2 bytes. No difference to the text, to P or to N.

## 2. What has to change before the freeze

**Must change**

1. **P 406-414 (`_taken`), line 411: a wait without an end.** `state` contains `len(self.pc.got)`, so every byte that the node sends back starts the 3000 us again. A node that is stuck in a loop and sends `15 01` for ever takes no byte, and nothing ends the wait: `test_too_long`, `test_slow_computer` and `test_random` were still running when I stopped them at 160 to 175 ms of simulated time (3 to 9 ms is normal). Only the bench's own limit (BENCH.md 23) would end it, without saying what is wrong. No byte may come at this place, because the report before it is judged already. Change: in the loop, before `await self.tick()` in line 410, add
   `await self._silent("6.2: a byte comes before the computer has sent the whole command")`
   With it the same node fails all 14 tests, `test_random` after 0.15 ms, and the message names the bytes.

2. **T 195: `stop=64, down=19.8` does not do what it says.** After 64 bits of this frame both wires are low already, so nothing goes low and 19.8 is never used. The latest return of 5.2 (20 us) is therefore never tried behind error 06, and a node that counts its 100 us of quiet from its own decision, not from the last change, passes all tests. Change: keep the step, without `down`, and add one behind it:
   `exchange(0x67, data=right, stop=64, report=error(6)),       # both wires are low: nothing moves after it`
   `exchange(0x67, data=right, stop=16, down=19.8, report=error(6)),`
   After 16 bits both wires are high; PS goes low at 19.8 us and PD at 20.0 us. **Do not replace 64 by 16**: `stop=64` is the only step after which nothing moves any more, and it alone notices a node that measures a gap only when the next change comes.

**Worth one line each while the files are open** (no error, but a faulty node passes or the message misleads)

3. **After T 181:** the same pulse on PD. 5.3 says "any change on PD or PS"; a node that misses a pulse on PD that has gone back by Z + 9 us passes today.
   `exchange(0x19, data=right, pulse=[(2, PD, 1), (8, PD, 0)], wait=25, report=error(5)),`
4. **After T 127:** a wrong CODE whose payload is too long as well. 6.1 gives 03 only to a command that is "otherwise valid"; a node that answers 03 here passes today.
   `Step([0x51, 0x80, 14, *range(14)], report=error(2)),`
5. **P 440-442 (`_request`):** add `self.partner.check()` before `return r`. After a wrong request the partner never builds its answer, so `test_short_answer` stops in P 156 with `TypeError: unsupported operand type(s) for +: 'NoneType' and 'int'` and hides the rule that was broken. The verdict (FAIL) is right all the same. 9 of the 58 nodes with random faults ran into this.

All five are in `sim/corrections.diff` (`patch -p2` in `t/tests`), exactly as they were tried on a private copy (part 4).

Seen, and harmless: P 370 (`a request is missing`) can never fail, because `run` has waited for every request before. The docstring in `selftalk_inv_ds.py` 272 says "does not look at PD", but that node looks at neither wire.

## 3. Statements that no test checks

In each of these places a faulty node passes all 14 tests as they are now (each was tried):

| spec | What is not checked | Node that passes | What would show it |
|---|---|---|---|
| 77 | the latest return (20 us) behind error 06 | counts the 100 us from its own decision | item 2 |
| 83 | an early pulse on PD that goes back | sees such a pulse on PS only | item 3 |
| 117, 118 | 02 before 03 when CODE is wrong and LEN is right | gives 03 | item 4 |
| 57 | wrong counts other than 00, 41 and FF | takes only the low seven bits of the count (81 for 01) | `[B7, 0x81, 6],` behind T 240 |
| 98 | H1 above 0D other than 0E and 8D | ignores bits 4 to 6 of H1 | `frame(0xB5, [1], n=0x71),` behind T 225 |
| 114 | pauses over 150 us before CODE, LEN and the first payload byte | gives a command up after 500 us between its first three bytes | T 264: `slow={1: 1100, 2: 1100, 3: 150, 5: 1100}` |
| 66 | the wait for the computer behind the report of a dropped command (01 to 03); the tests hold the computer only behind good reports | does not wait there | a wrong byte and the next command have to lie in the chip together, but `run` feeds only one step ahead; more than one line |

The three lines for 57, 98 and 114 are in `sim/optional.diff` (after `corrections.diff`). With them these three nodes are noticed, and seven legal nodes still pass. None of this has to hold up the freeze.

Also not checked:

- 145: the report of a dropped command while the rest of a given-up or late answer still runs. No test has a dropped command right behind 04, 05 or 06, so a node that takes no byte before PD and PS are quiet again passes; it can be late only in such a case.
- 114: a pause of more than 1100 us anywhere (not tried).

Left out on purpose, or not visible:

- 16: 3.3 V. 22: the 1200 ns by themselves (no legal frame has changes nearer than 1400 ns).
- 73: the partner's silence after a bad request; the model ends the test instead.
- 81: changes of PD and PS before Z (Q 6). 87, 91: the free spans, and an answer in which every gap has 1800 ns (Q 1).
- 141, 66, 69: the last 60, 15 and 6 us of three limits, because of the link (Q 2, Q 3).

## 4. How this was checked

- `./run selftalk selftalk_inv_ds`: 43 of 43 pass. `./run model test_inv_ds`: 14 of 14 pass. `./run null test_inv_ds`: 0 of 14 pass, as wanted; all 14 stop at R1 because nothing drives ND and NS. Outputs: `run_selftalk.txt`, `run_model.txt`, `run_null.txt`.
- `examples.py`: both examples, and 200000 random payloads and fields through my own coding, decoding and framing against P and N. No difference.
- `sim/oracle.py`, written from the text alone, works out every report from the recorded changes of the wires. In 96 steps on each of six legal nodes no expected report was wrong, the partner stayed on its grid, and no free span was used. Control: with five planted faults it noticed all five.
- The unchanged tests on 13 further legal nodes at the ends of the tolerances (start after 0 and 999.8 us, every bit 100 ns early or late, latest and earliest decisions, reports handed over at C + 300 us, 60 us for each byte, slow sampling, late power-up): all pass.
- The unchanged tests on 111 nodes with one fault each: 104 are noticed, the 7 of the table above are not. All 58 nodes with random faults are noticed as well. Of all these, only the node of item 1 makes a test run without an end.
- The corrected copy (items 1 to 5) on all 14 legal nodes and on 93 of the faulty ones: all legal nodes pass, nothing that was noticed before is lost, and the first three nodes of the table are noticed. Its self-talk still passes 43 of 43.
- The slowest legal node needs 44 ms of simulated time in `test_random` and 24 ms in `test_answer_in_time` (at most 16 ms elsewhere). I could not see the bench's limit; compare the two once.

Apart from the three `./run` calls, which wrote their usual logs to `t/out`, everything ran on my own small test bench in `sim/`. All of it used models in the place of the chip; the chip itself was not run.
