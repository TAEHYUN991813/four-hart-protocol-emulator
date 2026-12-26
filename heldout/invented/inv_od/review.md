# Review of the inv_od tests before the freeze

P = `tests/partner_inv_od.py`, T = `tests/test_inv_od.py`, N = `tests/node_inv_od.py`; the number is the line. "agrees" = same number, order and rule as in
the text. "2.x" and "3" point to the lists below the table.

**Result.** One fault must be repaired: the clock of the partner (P63) can fail a right chip with a Python error (2.1). Four gaps should be closed at the same
time, one or two lines each, because a wrong chip passes all 11 tests today (2.2 to 2.5). Everything else agrees with the text: no test asks for more than the
text, no limit is tighter, both examples are right, no wait is without an end.

## 1. The text against the model and the tests

### Sections 1 and 2: idea, wires

| Statement | Line | Result |
|---|---|---|
| One request frame, one answer frame; the answer is loaded beforehand | P736-742, P704-707 | agrees |
| A frame ends by count only; a missing end means that the last byte is never sent | P324, P421, N227 | agrees |
| Coded payload in a fixed 14-byte field, the header gives the used part, the rest is padding | P105-108, P736-738, N98 | agrees |
| The faulty frame that is commanded is the next answer | P739-742, N226 | agrees |
| Node holds the clock low while not ready; the partner may during an answer | P240-263, P504-511 | agrees |
| Each side only pulls a wire low or releases it | P160-164, P189-195, P221-227 | agrees |
| A released wire is high unless the other side pulls it | `read/tb_wires.v` line 7 | agrees (a matter of the bench) |
| Ready: both wires released and high | P265-272 | agrees |
| Busy: the node holds CLK low and leaves DATA released | P255-258, P274-278 | agrees; DATA may still move in the first 1 ms (5.2) |
| The sender makes the clock | P334-345 (request), P432-455 (answer) | agrees |
| Bit 0 = DATA pulled low, bit 1 = released | P339, P450, N202, N235 | agrees |

### Section 3: frame

| Statement | Line | Result |
|---|---|---|
| 16 bytes, 128 bits numbered in wire order | P113, P421 | agrees |
| Byte 1: bit 7 is 0 in a request and 1 in an answer, bits 6..4 are 000, bits 3..0 are LEN, 0 to 14 | P736, P738, N98 | agrees |
| Bytes 1 and 16 most significant bit first, bytes 2..15 least significant bit first | P113, P121, N105, N110 | agrees |
| Check = sum of bytes 1..15 modulo 255, unsigned (start value 0) | P108, P472, N95 | agrees; two special sums never occur, see 2.5 |
| The sender makes padding bytes 00 | P107, P564, N98 | agrees |
| Receivers ignore the padding values but include them in the check | T137-143, T179 | agrees |
| The check is 00 to FE, a check byte FF is always wrong | T209 (sum 3570, right check 00) | agrees |
| 02A7 (679) mod 255 = 169 = A9 | own script | right |

### Section 4: run coding

| Statement | Line | Result |
|---|---|---|
| Payload 0 to 64 bytes, at most 14 coded bytes | P102, T134-143 | agrees |
| Mark 7D; a run is a longest stretch of equal neighbours | P24, P80-82, N116-119 | agrees |
| 3 or more bytes: 7D, count, value; count 3 to 64 | P82, N119 | agrees |
| 1 or 2 bytes of another value: as they are | P82, N119 | agrees |
| 1 or 2 bytes of value 7D: 7D, count, 7D | P82, N119 | agrees; but no request has the count 2, see 2.2 |
| LEN = number of coded bytes | P736-738, N98 | agrees |
| Count and value are read by position, either may be 7D | P97, T140 (value), T204 (count) | agrees |
| Wrong: a mark with fewer than two bytes after it within LEN | P95, T200-201, T213 | agrees |
| Wrong: a count of 0 or above 64 | P98, T202-204 | agrees; but no count above 7D is sent, see 2.3 |
| Wrong: count 1 or 2 with another value than 7D | P98, T205 | agrees |
| Wrong: more than 64 decoded bytes | P102, T206-207 | agrees |
| Other codings are decoded as they stand | T142-143 | agrees |

### Section 5.1: sending a frame

| Statement | Line | Result |
|---|---|---|
| Same rules for both sides: the partner's own times | P53-56, P310 | agrees, all inside the limits |
| 1. Start mark: with CLK high the sender pulls DATA low | P313-316, P427-429, N229 | agrees |
| 2. Fall of bit 1 at 1.15 to 1.35 us after the start mark | P29, P430, N22 | agrees |
| 3. DATA set 500 to 750 ns after the fall | P30, P479, N23 | agrees |
| 4. CLK released 1.19 to 1.31 us after the fall | P31, P490, P508-511, N24 | agrees |
| 5. The receiver takes DATA at the rise | P449-450, N202 | agrees |
| 5. DATA steady from 0.4 us before the rise until 1.15 us after it | P439-441, P479; partner P56, P331 | agrees; no change is allowed outside the 500 to 750 ns of step 3 |
| 6. Next fall 1.19 to 1.31 us after the rise | P32, P451, N25 | agrees |
| 6. After a hold 1.19 to 1.75 us | P33, P453, N26 | agrees |
| 7. CLK stays released after the last bit | P466-467 | agrees |
| 7. DATA released 1.15 to 1.35 us after the last rise | P35, P458, N28 | agrees; after a held last bit P36 takes up to 1.75 us: looser than the letter, on purpose (questions.md, 6) |
| Nominal period 2.5 us | P53 | agrees |
| Receivers ignore DATA changes while CLK is high | P328-333, T238-239 | agrees (with reading 5 of questions.md) |

### Section 5.2: ready and request

| Statement | Line | Result |
|---|---|---|
| CLK low within 1 ms after power-on | P41, P233-235, T21, N19 | agrees |
| The partner makes no start in the first 1 ms | P313 | agrees |
| The node takes a command only while busy with no answer loaded | T194, T219 | agrees; seen only if the early command replaces the answer, see 3 |
| CLK released no earlier than 10 us after its pull | P42, P261, N191 | agrees |
| ... and no earlier than the node has the last command byte | P259 | agrees; compares with the moment at which the computer begins that byte, so about 5 us looser |
| ... and no later than 300 us after the later of its pull and the computer sending that byte | P43, P251, N191 | agrees; 8 us added for the byte on the link (P47) |
| The wait for a command has no limit | T87, T116 | agrees; P247 only ends a node that takes no byte for 3 ms |
| Start only after CLK was low and then high for at least 5 us | P296, P313, P411 | agrees |
| No upper limit for the start | T97 (400 us) | agrees |
| While ready only a fall of DATA with CLK high is a start | P280-293, T236 | agrees |
| The node never holds CLK during a request | P317, P189-195 | agrees |
| It checks no low or high times, only the gap | T237-239 | agrees |
| After bit 128 the partner makes no further fall | P351-353 | agrees |

### Section 5.3: answer

| Statement | Line | Result |
|---|---|---|
| Start mark 5 to 10 us after the rise of request bit 128 | P37, P429, N21 | agrees |
| CLK pulled low while DATA has not fallen: no answer | P427-428, P391-396 | agrees |
| CLK pulled low 20 to 25 us after the last rise that the node sends | P38, P468, N29 | agrees (bit 120 with F = 02) |
| The answer is used up, the node is busy and waits for a new command | P259-260, P768-770 | agrees |

### Section 5.4: hold

| Statement | Line | Result |
|---|---|---|
| The partner may delay any bit | T259 | agrees |
| It pulls CLK 200 to 600 ns after the fall and releases it 2 to 90 us after the fall | T177, T259-260, T291 | agrees |
| The node releases CLK at its normal time and waits for the rise | P508-511, P516-518 | agrees; but the wait for that rise can end in a Python error, see 2.1 |
| It gives up 100 to 120 us after the fall | P40, P533-537, N32 | agrees |
| It releases DATA, pulls CLK low and sends no more bits | P534-549, T276 | agrees |
| It reports the abort and waits for a command | P748-751, T276-278 | agrees |
| A 90 us hold is served, a 120 us hold is not | T260, T271-272 | agrees |
| The partner releases CLK and may send again when CLK is high for 5 us | P546, P313 | agrees |

### Section 6: errors in a request

| Statement | Line | Result |
|---|---|---|
| A rise up to 8 us after the one before is accepted | T237-239 (7.95 us) | agrees |
| ... after the start mark for bit 1 | P320, P342, T238 | agrees |
| Rejected when none has come for 16 us; in between either | T242-245 (no rise, or 16.5 us) | agrees; nothing decides between 16.0 and 16.5 us |
| Order: check, header, run code; the first failure counts | T214-216, N138-145 | agrees |
| Wrong header: bit 7, bits 6..4, LEN 15 | T210-211 | agrees |
| A rejected request gets no answer | P394-395 | agrees |
| CLK pulled 20 to 25 us after the last rise, or after the start mark if there was none | P376-398, N220 | agrees; after a late rise both ways of counting are accepted (questions.md, 4) |
| CLK released 20 to 30 us after that pull | P39, P405-410, N222 | agrees |
| The loaded answer is kept, no command is taken | T91, T194, T219, T246 | agrees |
| The partner waits as in 5.2 and releases DATA itself | P363-370, P401-404 | agrees |

### Section 7: computer side

| Statement | Line | Result |
|---|---|---|
| Load: 01, N, bytes. Load faulty: 02, F, N, bytes | P706, N163-169 | agrees |
| Commands sent earlier wait in the queue | T147, T176, T194 | agrees |
| A bad command gives E1, is dropped, CLK stays low, the next one is taken | P715-726, T108-117 | agrees |
| E1 codes: 01 first byte, 02 N above 64, 03 F not 01..03, 04 more than 14 coded bytes | T108-114, N176-182 | agrees; but every command with code 04 has exactly 15 coded bytes, see 2.4 |
| All N bytes are read even if N or F is bad | T109, T112-114 | agrees |
| An unknown first byte is dropped alone | T108 | agrees |
| Several things wrong: the lowest code | T113-114, N176-182 | agrees |
| A faulty answer is sent once, with exactly one fault | T291-297, P743-747 | agrees |
| F = 01: (correct check + 1) mod 255 | P739-740, T288 (FE becomes 00), N99 | agrees |
| F = 02: 120 bits, step 7 of 5.1 after bit 120 | P421, P456-458, T291 | agrees |
| F = 03: fall of bit 13 comes 3.65 to 3.85 us after the rise of bit 12 | P34, P454-455, N27, N246 | agrees |
| ... also if bit 12 was held; all 128 bits are sent | T291, P421 | agrees |
| The partner judges: no fall within 10 us, a high time above 2 us, a wrong byte 16 | P433, P471-473 | agrees; but the check in P474-475 can never fail, see 2.6 |
| An aborted faulty answer reports only the abort, the fault is not repeated | P750, T271-278 | agrees |
| Report 81, M, payload | P750 | agrees |
| Report 82, S with 00, 01 to 03, 04 | P750 | agrees |
| Report E0, C with 01 to 04 | P759, T200-216, T242-245 | agrees |
| 81 then 82, nothing between | P682 | agrees |
| ... not before the last rise or the abort | P685, P749-751 | looser than the letter: only the end of the pair is timed (questions.md, 1), and after an abort 20 us more are allowed |
| ... at most 500 us after it | P44, P669, P686 | agrees; the bench's 60 us and 8 us for each byte after the fourth are added (questions.md, 2) |
| E0 not before 8 us after the last rise (01) or the rise of bit 128, at most 500 us | P756-759 | agrees; the 8 us can hardly fail, since the computer sees a report up to 60 us late, but T238 catches a node that reports E0 01 too early |
| E1 not before the last byte of the command, at most 500 us after it | P725-726 | agrees; 8 us added for the byte on the link |
| Reports come in the order of their causes | P665, P674-687, T149-151 | agrees |
| The node keeps under 64 bytes beside the running frame | none | cannot be seen on the wires |

### Sections 8 and 9: R1 to R24, examples

R1 to R24 repeat the rules above; each of them is named by at least one check.

Examples: worked out with my own script (`work/examples.py`) from the sentences of sections 3, 4 and 7 only. Coded payloads, LEN, sums (0088, 02DF, 0168, 0302),
checks (88, E1, 69, 05 sent as 06), frame bytes, all 64 table rows with their wire order and both reports are the same in the text, in T32-51, in the partner and
in the node model.

## 2. What has to change before the freeze

### 2.1 Must change: P63, the clock of the partner (and the same line N39 of the node model)

    now:    return get_sim_time("ns")
    right:  return round(get_sim_time("ns"))

Reason: `now()` is a float. cocotb starts each later test 1 ps later (seen with Icarus and in the chip bench), so the times are not whole ns. When a hold crosses
a power of two of ns, `fall + release` can be one rounding step above `now()` at the same moment. `_wait_held` (P519-521) then goes round once more, `_at` (P198-200)
waits for 0 ps, and cocotb raises `ValueError: Timer argument time must be positive`. The test fails although the node is right.

- Shown with the unchanged test files and a right node: `test_holds` fails with this error if the loading of the program takes 10.09 ms per test (fastest node) or
  8.268 ms (slowest node). With the repair both pass 11 of 11 (`work/load_now.txt`, `work/load_with_changes.txt`).
- For a right chip this is a window of about 22 program words, somewhere between roughly 1650 and 2100 words of both cores together, depending on how fast the chip
  answers. No other size up to 8000 words is hit (`work/reach_wide.py`).
- It also hits when the times shift for another reason: tests left out or added, or a chip that fails an earlier test. That happened twice in `test_random_frames`.
- Do not repair it in `_at` alone: `_wait_held` would then go round for ever while the simulated time stands still (tried, `work/offset4.log`).

### 2.2 to 2.5 Should change at the same time: a wrong node passes all 11 tests today

| No. | Line | Change | Reason |
|---|---|---|---|
| 2.2 | T152 | request `[0xE7]` becomes `[0xE7, MARK, MARK]` | Section 4, two bytes 7D. No request ever holds `7D 02 7D`, although the docstring (T127-128) says so. A node that refuses it passes. |
| 2.3 | T203 | add `[MARK, 0x83, MARK], [MARK, 0xFF, 0x21]` | Section 4, a count above 64. Only 65 and 125 are tried. A node that cuts the count to 7 bits, or that compares it by the sign bit of an 8-bit difference, passes. |
| 2.4 | T111 | add `([0x01, 64] + [k * 5 & 0xFF for k in range(64)], 4)` | Section 7.3, E1 04. Both commands with this error have exactly 15 coded bytes. A node that counts coded bytes in 4 bits passes (16 counts as 0). |
| 2.5 | T138, T139 | last byte of the answer 0x63 becomes 0x9A, last byte of the request 0x9C becomes 0x53 | Section 3, check. No answer needs the carry of its last addition, and no right request has a sum whose two bytes add up to more than FF. A node that loses the first carry when it sends, or the second one when it receives, passes. The least urgent of the four. |

All changes of 2.1 to 2.5 together were tried in a private copy (`work/bench5`, on `tb_wires.v` without the chip): eight right nodes pass 11 of 11 (the node model and
my own node, earliest, latest, middle and random times), the self test passes 7 of 7, and all seven wrong nodes behind this table are noticed. They add 0.56 ms of
simulated time to `test_bad_commands` and 0.74 ms to `test_wrong_frames`. After the change `./run selftalk`, `./run model` and `./run null` have to be repeated.

### 2.6 May stay: P471-475

This check can never fail: P421, P442 and P470 have already decided the number of bits, the high times and the check. Nothing is lost by it.

## 3. Statements that no test checks

Besides 2.2 to 2.5:

1. 7.1, the node takes a command only while no answer is loaded. A node that reads the next command ahead into a second store passes.
2. 5.1 step 7 after a held last bit: a release of DATA between 1.35 and 1.75 us passes (questions.md, 6).
3. 6: what a node does with a rise 7.95 to 8 us after the one before, and whether it rejects between 16.0 and 16.5 us.
4. 7.3: whether report 81 waits for the last rise (questions.md, 1).
5. 7.3: the time of E1 for a bad command that waits behind a loaded answer (questions.md, 3). All 12 bad commands come before the first valid one.
6. 5.2 with 7.3: a complete short command that waits behind a long report (questions.md, 7).
7. 5.4: a command that already waits when an answer is aborted. The partner could not judge it: P548 takes a CLK that is high after the hold for an error.
8. 5.4 with 7.2: a served hold on bit 120, the last one, of an answer with F = 02. Only an abort is tried there.
9. "No limit" (5.2): the longest wait before a start is 0.4 ms, the longest pause inside a command 0.55 ms, the longest busy time 4 ms.
10. 7.3, last sentence: the memory of the node.
11. The rules for the partner alone (its start after 5 us, its limits for a hold, its judgement in 7.2). The model keeps them; no test of a chip can check them.

## 4. How it was checked

- `./run model test_inv_od`: 11 of 11, also with the latest, earliest and random times of the node model. `./run selftalk selftalk_inv_od`: 7 of 7.
  `./run null test_inv_od`: 0 of 11, as wanted.
- My own node, written from the text alone, in 24 legal variants: 23 pass all tests. The other one releases CLK later than 300 us and is refused rightly.
- 184 nodes with one bug each: 172 are noticed, 12 pass. Seven of the 12 are those of 2.2 to 2.5. Three are in list 3: the command read ahead (1), DATA released
  1.70 us after a held last bit (2), a rejection after 16.4 us (3). Two change nothing that can be seen: a count above 64 that is not refused itself still gives
  more than 64 bytes, which has the same code.
- Every time limit of 5.1, 5.3, 5.4, 6 and 7.2 is noticed 10 ns (long times: 0.1 us) outside the text on both sides, except for the two of list 3.
- No file of `t/` was changed; `./run` wrote its logs to `t/out`. My scripts and results are in `work/`.
