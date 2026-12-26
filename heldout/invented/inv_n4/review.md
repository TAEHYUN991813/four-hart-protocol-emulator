# Review of the tests of Tessel-4 (inv_n4)

Reviewed on 2026-12-26, 08:08 to 09:00: `spec.md`, `questions.md`, the four files of `tests/`, the bench in `read/`. The files did not change during the review (sha256: node `ec9d7217`, partner `fff66658`, selftalk `1c87b849`, test `b4536856`).

**Result.** Numbers, orders, start values and bit orders agree with the text, and so do both examples. No right node that I tried was refused, and no wait is without an end. Four things have to change before the freeze: three late limits are looser than the text, and one half of R19 is never tried. For each of them a wrong node passes all nine tests today.

Short names: **P** = `partner_inv_n4.py`, **N** = `node_inv_n4.py`, **T** = `test_inv_n4.py`, **S** = `selftalk_inv_n4.py`, **Q** = `questions.md`. The number behind the colon is the line. "Text" is the line of `spec.md`.

## 1. Statement by statement

### Sections 1 and 2

| Text | Statement | Model or test | Verdict |
|---|---|---|---|
| 3 | Blocks of 1 to 64 bytes; each good frame is acknowledged | P:82, P:438, P:128, P:320; N:68, N:105 | agrees |
| 9 | CK: driven by the node always, low at rest | P:259 (every 10 us), P:282, P:401; T:31 | agrees; the high half is looked at up to 1.21 us only |
| 10 | D0..D3: node in a frame, partner in the answer, released at rest | P:261, P:414-417; T:30 | agrees (Q:5, a 1 has to be driven) |
| 12 | 3.3 V logic | none | cannot be tested here |
| 12 | The partner never drives CK | P:233, P:374, P:384 (D only) | agrees |
| 16 | Slot from rising edge to rising edge, first half high | P:323-349; N:129-151 | agrees |
| 16 | Every half 4.9 to 5.1 us | P:23, P:365; N:18-19 | agrees |
| 16 | The period is 10 us | none | only through the halves (9.8 to 10.2 us pass) |
| 16 | After the last slot CK stays low | P:285-287 | agrees |
| 18 | D0 is bit 0, D3 is bit 3 | P:21, P:332, P:374; N:14, N:127, N:139; T:17 | agrees |
| 18 | The receiver takes the nibble at the falling edge | P:328-332; N:149 | agrees |
| 20 | The four wires change within 60 ns | P:25, P:409-411; N:21 | agrees for changes that show on the wires |
| 22 | The node changes data 0.8 to 1.2 us after the rising edge, also for the release | P:24, P:408; not visible ones: looks at 0.79 and 1.21 us, P:328, P:392-400; N:20-21 | agrees |
| 22 | Steady until 0.8 us after the next rising edge | P:349-351, P:412 | agrees |
| 24 | The partner changes data 0.3 to 1.5 us after the rising edge | P:103, P:373-376; T:19-20, T:81, T:196 | agrees, both ends are used |
| 24 | The node reads at its own falling edge | N:149; a node that reads at 1 us fails all tests | agrees |

### Section 3

| Text | Statement | Model or test | Verdict |
|---|---|---|---|
| 28 | Two slots for each byte, bits 3..0 first, no gaps | P:437, P:451, P:365; N:64 | agrees |
| 32-36 | LEN, SEQ, CRC, payload, SUM | P:67-69; N:57-59 | agrees |
| 33, 34 | Upper bits of SEQ and CRC are 0 | P:84, P:86; S:114-115 | agrees |
| 38 | 2N+8 slots; LEN alone tells the end | P:334, P:437 | agrees |
| 40 | CRC: start 0x1F, LEN then SEQ, bit 0 first, 0x1D, not inverted, not reversed | P:52-60; N:33-39 (mirrored register, 0x17) | agrees; both equal my own code for all 65536 pairs |
| 42 | SUM modulo 255, 0xFF is never right | P:69, P:88; N:48-54; T:95-96 | agrees; all eight sums of T:95-96 are right |
| 44 | Table of 8 columns, sent by column, put back by the partner | P:63-64, P:457-459; N:42-45 | agrees for N = 1 to 64 |

### Section 4

| Text | Statement | Model or test | Verdict |
|---|---|---|---|
| 48, 50 | Slots count from 1; 2N+9 is the turn slot, release at 0.8 to 1.2 us | P:324-326, P:392-397, P:413-417 | agrees |
| 50 | Nobody reads in the turn slot | T:197-199; N:207 | agrees (Q:6) |
| 51 | Window 2N+10 to 2N+29, read at each falling edge, 0xF is "nothing yet" | P:326, P:340, P:345; N:205-207 | agrees |
| 52 | One nibble in exactly one Wk, released in the next slot | P:368-376 | agrees |
| 52 | 0x6 for SEQ 0, 0x9 for SEQ 1 | P:119-120; N:93 | agrees |
| 53 | The first value other than 0xF decides; then exactly one closing slot | P:107-113, P:338-344, P:285-287; N:207-212; T:197-199 | agrees |
| 54 | 20 times 0xF: failed, CK stops after W20 | P:345-348, P:286; N:205 | agrees |
| 56 | The partner drives nowhere else | P:368-372; broken on purpose in T:196-199 only | agrees |

### Section 5

| Text | Statement | Model or test | Verdict |
|---|---|---|---|
| 60 | An attempt is frame, turn slot, window, closing slot | P:317-353 | agrees |
| 62 | The same frame with the same SEQ, four attempts in all | P:127, P:249, P:452; N:188-191 | agrees |
| 62 | A resend starts 30 to 100 us after the last falling edge | P:26, P:273, P:294; N:22 | agrees |
| 63 | After the fourth failure: give up and report | P:132, P:300-302, P:536 | agrees |
| 64 | Sequence bit: 0 at power-up, inverts after each command with frames | P:163; N:68, N:96 | agrees |
| 66 | Not before 5 us after the last byte was received | P:28, P:509, P:635, P:637 | agrees (up to 0.6 us loose, P:509) |
| 66 | G is 30 us after a success | P:27, P:297 | agrees |
| 66 | G is 1000 us after a failure | P:27, P:301; T:130-132 | the limit agrees, but **it is tried only after four lost answers: change 4** |
| 66 | After power-up not before 1000 us | P:27, P:30, P:290; T:39 | agrees, 1 us loose (Q:1) |
| 66 | The first edge comes at most 500 us after E | P:632, P:636, P:638 | **looser than the text: change 1** |

### Section 6

| Text | Statement | Model or test | Verdict |
|---|---|---|---|
| 70 | New frame after 20 us or more of low; a cut frame is discarded | P:29, P:361-362, P:230-243; S:131-136 | agrees |
| 71 | What a good frame is | P:80-90 | agrees |
| 72 | Any other frame: silent, clocks ignored, memory unchanged | P:230-243; S:112-127 | agrees |
| 73 | Remembers the last SEQ; forgets after 500 us | P:155, P:303-304, P:463; S:140-149 | agrees |
| 74 | A good frame is always answered; a repeat is not delivered | P:460-464; S:71, S:145 | agrees |
| 76 | A failed command may have been delivered, the next is no repeat | P:624 | agrees |

### Section 7

| Text | Statement | Model or test | Verdict |
|---|---|---|---|
| 84-86 | 0x01, N, N bytes | P:532-537; N:163-175 | agrees |
| 88 | Two bytes each, in the order of the commands | P:584-591 | agrees |
| 92-94 | 10 a, 11 04, 1F x | P:536, P:543; N:98-102 | agrees |
| 96 | Unknown byte: x is that byte, only it is consumed | P:543; T:164 (all 255) | agrees |
| 97 | N = 0 or above 64: x is N, two bytes are consumed | P:543; T:156 (all 192) | agrees |
| 98 | A bad command: nothing on the wires, SEQ and G stay | P:305-307, P:542; T:129-131, T:143-149 | agrees |
| 99 | No attempt before the whole command; no limit for missing bytes | P:635-637; T:173-177 | agrees, tried up to 1.7 ms |
| 99 | Early commands wait in the queue, one is taken at a time | T:59, T:83 | agrees |
| 101 | 10 and 11: after the last falling edge of the deciding attempt | P:640 | agrees |
| 101 | 10 and 11: at most 500 us after that edge | P:641-642 | **looser than the text: change 3** (the 80 us for the way are Q:3) |
| 101 | 1F: at most 500 us after the byte was received and all earlier commands were finished | P:632, P:641-642 | **looser than the text: change 2** |

### Section 8

| Text | Statement | Where | Verdict |
|---|---|---|---|
| 105-108 | R1 to R4 | every slot of every test: P:254-263, P:365, P:403-417, P:437-446 | agree |
| 109-111 | R5 to R7 | P:449-455, P:466-488 | agree |
| 112 | R8 | P:389-390, P:407, P:413-417 | agrees |
| 113 | R9 | T:76-82, each of W1 to W20 once | agrees |
| 114-115 | R10, R11 | T:111-117, each of the 14 wrong nibbles for both SEQ | agree |
| 116-117 | R12, R13 | P:285-287, P:338-348 | agree |
| 118-119 | R14, R15 | P:273-277, P:294, P:300-302, P:474 | agree |
| 120-122 | R16 to R18 | P:536, P:163, P:483; attempts 1 to 4 all occur | agree |
| 123 | R19 | P:301; T:130-132 | **only after lost answers: change 4** |
| 124-125 | R20, R21 | T:156, T:164 | agree |
| 126 | R22 | lower limits P:290, P:297, P:637; upper limit P:638 | lower agree, **upper: change 1** |
| 127 | R23 | P:639-642 | **changes 2 and 3** |

### Section 9: both examples, worked out with my own code (`examples_by_hand.py`, `constants_check.py`)

| Text | Statement | Mine | Model and test | Verdict |
|---|---|---|---|---|
| 137 | CRC of `13 00`, sum 475 | 07, 475 = 255 + 220, DC | the same | agrees |
| 139, 141 | Table order, 23 frame bytes | the same | T:46-47, S:70 | agrees |
| 143-167 | 46 nibbles | the same | T:46-47 letter for letter | agrees |
| 169 | 46 + turn 47 + W1, W2 + W3 = slot 50 + closing 51 | 51 slots | T:63, S:71 | agrees |
| 171 | `10 01` | the same | T:64 | agrees |
| 177 | CRC of `03 01`, sum 510 | 19, 510 = 2 x 255, 00 | the same | agrees |
| 179-191 | Order, 7 frame bytes, 14 nibbles | the same | T:49, S:70 | agrees |
| 193 | 14 + turn 15 + window 16 to 35, no closing slot | 35 slots | T:63 | agrees |
| 195, 197 | W1 = slot 16, closing 17, `10 02` | 17 slots | T:63-64 | agrees |

## 2. What has to change before the freeze

### Changes 1 and 2: "received" is not "taken by the program" (P:632, P:636, P:641, Q:2)

P:632 takes as the cause the moment when the program took the byte out of the queue (`self.link.taken`). The text counts from the moment when the node *received* it (lines 66 and 101). These are two moments in the text:

- Line 99 says that early commands wait in the queue and are *taken* one at a time.
- Line 101 asks for a 1F report after the node "has both received the offending byte and finished all earlier commands". If received meant taken, the second condition would say nothing.
- The chip is the node, and by `BENCH.md` it takes four bytes before its program asks for one.

So a node that looks into its queue late can never be too late. These wrong nodes pass all nine tests:

| Node | What the text forbids |
|---|---|
| Waits the 1000 us after a failure first, then looks at the queue | `1F 00` comes 1032 us after the last falling edge and 990 us after the report before it |
| Waits the 1000 us after power-up first, then looks at the queue | `1F FF` comes 958 us after its byte |
| Idles 2 ms after every command | first edge up to 3.5 ms after E + 500 us |
| Needs 400 us for each byte that it takes | first edge up to 1.1 ms after E + 500 us |

The first two are the simplest way to write the pause in a program, so this is a likely mistake.

**Change 1 (R22):** P:636 counts from the arrival: `late = max(came + AFTER_BYTE, tries[0].earliest) + START`, with `came = self.link.entered[job.last] + 1 * US` (P:509 is about 0.6 us early).

**Change 2 (R23, 1F):** P:632 becomes `cause = max(came, before)`.

**With them:**

- `Link.taken` (P:495, P:503, P:510-512) is no longer used, and Q:2 has to be written again.
- The author's own node breaks the text at two paces. It starts up to 1095 us (slow) and 565 us (random) after E + 500 us, because N:178-185 counts the start from its own late report and N:25 takes bytes slowly. `NODE_PACE=slow` and `random`, and `every_pace` in the selftalk, will fail until the model reads its commands beside the wires. Class `Overlap` in `mut/my_mutants.py` does that and passes at every pace.

### Change 3: the report before moves the limit of 10 and 11 (P:641)

`limit = max(cause, before, self.free_at) + ...` applies `before`, the time of the previous report, to every command. The text has "finished all earlier commands" only for 1F. For 10 and 11 the cause is the last falling edge and nothing else (line 101). A node that hands over each report 450 us after the one before it passes all nine tests, although one report comes 2383 us after its last falling edge.

**Change:** `limit = max(cause, self.free_at) + REPORT + WAY`. For 1F, `before` is then already in `cause` (change 2).

### Change 4: R19 is never tried after four wrong answers (T:132-134)

The first failure has four lost answers, and the next command waits in the queue: this is tested. The second failure has four wrong answers, but the next command comes 1100 us later, when the pause is over. No other test has a failed command. The two ways to fail end differently (closing slot or none), so a program can treat them differently. These wrong nodes pass all nine tests:

- a pause of 30 us after four wrong answers;
- a pause of 1000 us that counts from the slot of the answer (990 us after the last falling edge);
- a pause that is kept only if a command waits already.

**Change:** after T:133 (`await desk.finish()`) add

```python
    desk.send([0x96], SILENT, SILENT, SILENT, SILENT)        # comes inside the pause after four wrong answers
    await desk.finish()
```

The rest of the test stays. The docstring (T:125-127) has to follow.

### The four changes together

I put them into a copy (`mut/fixed_all_tests.py`), the tests themselves are untouched. Three right nodes pass 9 of 9 (one of them at four paces, one at two). All wrong nodes named above fail with R19, R22 or R23.

### Worth doing, but not needed for the freeze

- **T:185** `assert len(pc.got) == 2` can never fail: the test holds `pc.lock` and does not fetch. What the docstring says, that the chip is full, is checked by waiting before T:184, for 2.5 ms at most, until `(await desk.look())[1]` is 4 (`mut/fixed3_tests.py`). An assertion without the wait would refuse a right node with a fast frame and slow reports.
- **T:75** N = 20 to 23, 26 to 32 and 34 to 63 are never sent, and N = 64 only with SEQ 0. A node with a wrong table order or a wrong CRC for exactly these passes. Five of the lengths from 2 to 8 could become 21, 31, 44, 54 and 63; 9 to 16 still give the last row every width.
- **N:262** has no fault for changes 1 to 4. Four more names would let the selftalk prove them.

## 3. Statements that no test checks

| Text | Statement | What passes today |
|---|---|---|
| 12 | 3.3 V logic | not digital |
| 16 | The period is 10 us; the last slot ends 4.9 to 5.1 us after its falling edge | a period of 9.8 to 10.2 us; the end of the last slot cannot be seen |
| 9 | CK is driven *always* | CK released 2 us after a rising edge (P:401 looks at 1.21 us) |
| 20 | One step of at most 60 ns, where the wires do not show it | wires at 1 released 400 ns before the wires at 0 |
| 66, 101 | The late limits for bytes that wait in the queue; the limit of 10 and 11 after a late report | changes 1 to 3 |
| 66, 123 | 1000 us after four wrong answers | change 4 |
| 99 | Missing bytes are awaited *without limit* | a node that gives up after 1.8 ms |
| 101 | At most 500 us, exactly | a report handed over 520 us after its cause (known, Q:3) |
| 32, 40, 44 | Lengths 20 to 23, 26 to 32, 34 to 63 | see T:75 above |
| 113, 115 | A right answer in W4 to W20 of a resend; a wrong nibble in W4 to W19 | not tried |
| 70-76 | Section 6 | binds the partner, not the chip; the selftalk checks the model with 25 us and 550 us, not at the limits of 20 us and 500 us |

## 4. How it was checked

- `./run selftalk`: 84 of 84 pass. `./run model` at the paces usual, fast, slow and random: 9 of 9 each. `./run null`: 0 of 9 pass, as wanted.
- `mut/` holds my own light bench. It runs the unchanged test files on a node model; the control run has the simulated times of `./run model` to within 20 ns.
- All 76 faults of N:262 were run against the nine chip tests, and each one is caught (`mut/faults.txt`).
- My own nodes are in `mut/my_mutants.py`, the results in `mut/mine1.txt`, `mine2.txt`, `strict1.txt`, `author_paces.txt`, `final1.txt` to `final4.txt`.
- Waits: P:361 ends after 20 us, P:571, P:619 and T:183 after 2.5 ms without any movement, and `wait_got` in S has its own time limits. None is without an end.
- The chip itself was not simulated with a firmware, only with the halting program of `null`.
