# Protocol inv_ra

## 1. Idea and wires

The **partner** clocks everything; the **node** only answers. Frames are **pushed** to the node or **fetched** from it.

- REQ: always driven by the partner.
- ACK: always driven by the node.
- D0..D3: driven by the sender of the running frame, else released (high).
- Node pins: P0 REQ, P1 ACK, P2-P5 D0-D3.

REQ and ACK signal by any level change and keep their last level at rest. From 1 ms after power-up ACK is driven high and D0..D3 released (before that, ACK may do anything); REQ starts high. The partner makes its first change at least 1 ms after power-up.

Disagreements are joined so:

- The node only answers, yet sends on command and repeats: a command only prepares a frame, which the partner fetches.
- The partner paces fetched frames, yet every frame ends by idle wires.
- A missing end would look normal: the node omits the two sum symbols LEN promises.

## 2. Symbols and timing

A symbol is 4 bits, D0 lowest; bytes go low symbol first.

The **end mark** of a frame is its last change on REQ or ACK, even a REQ change that gets no ACK. The frame has **ended** when neither has changed for 100 us. Waits between frames count from the end mark.

The four data changes of one symbol lie within 60 ns and count as one.

The node toggles ACK once per accepted REQ change. It ignores a REQ change that comes while an ACK is still due (tests make none). The partner does not toggle REQ again until ACK has changed, or 10 us have passed without it.

**Push**, per symbol:

1. The partner sets D0..D3 at least 1 us after the previous ACK change.
2. It toggles REQ at least 1 us after setting them and, except for the first symbol, 2 to 40 us after the previous ACK change.
3. It holds D0..D3 from 1 us before REQ until ACK changes. The node reads them in that span.
4. The node toggles ACK 3 to 8 us after REQ.

The partner releases D0..D3 1 to 40 us after the last ACK change.

**Fetch**, per symbol; the partner keeps D0..D3 released:

1. The partner toggles REQ, after the first symbol 2 to 40 us after the previous ACK change.
2. The node sets D0..D3 3 to 6 us after REQ.
3. It toggles ACK 1 to 2 us after that (4 to 8 us after REQ if the data stay the same).
4. The partner reads D0..D3 after ACK and before its next REQ change, for the last symbol within 40 us. The node holds them until the next REQ change or its release.

The node releases D0..D3 100 to 150 us after the end mark. A REQ change after the last symbol of the frame gets no ACK.

If ACK has not changed 10 us after REQ, the partner stops the frame and treats it as wrong.

## 3. Frame

Fields in order, 9 + 2N symbols:

- H0, 2 symbols: bits 0-3 TYPE, bit 4 S, bit 5 E, bits 6-7 zero.
- LEN, 2: N, number of payload bytes.
- CRC, 3: bits 3..0, then 7..4, then 11..8.
- payload, 2N: byte 0 first.
- SUM, 2: one byte.

TYPE (sender, N): 1 DATA (both, 1 to 64), 2 POLL (partner, 0), 3 ACK (both, 0), 4 IDLE (node, 0), 5 NAK (node, 0).

**S** is the sequence bit. **E** is 0 from the partner; from the node, the S expected in the next new DATA.

**CRC** covers H0 and LEN: 12 bits, polynomial 0x807, register starts at 0xFFF. Take H0 then LEN, bit 0 first. Per input bit: f = register bit 11 XOR input bit; shift the register left by one, keeping 12 bits; if f is 1, XOR it with 0x807. The register is sent unmodified. Example: header bytes 01 03 give 0x964.

**SUM** is the sum of the payload bytes modulo 255 (0x00 to 0xFE); 0 if N = 0.

## 4. Order of frames

**WAIT** (start state; X = 0, no payload, no fault). The next frame is a pushed DATA or POLL. When it has ended, the node fixes its answer (type, content, fault) and goes to ANSWER:

- wrong in any way: NAK, S=0;
- correct DATA: ACK with the same S;
- correct POLL while a payload is held (exception in 5): DATA with the POLL's S;
- other correct POLL: IDLE with the POLL's S.

**ANSWER.** The partner fetches that frame. Its first REQ change comes 200 us to 1.8 ms after the pushed frame's end mark. If none has come by 2 ms (1.9 to 2.1 ms), the node drops the answer and returns to WAIT; no send is counted and an armed fault stays armed. When a fetched frame has ended, the node goes to CLOSE if it was DATA, else to WAIT.

**CLOSE.** The partner, only if it got the DATA correct, pushes an ACK with the same S. Its first REQ change comes at most 1.8 ms after the DATA frame's end mark. This closing frame is never answered. The node returns to WAIT when it has ended, or, if none has begun, 1.9 to 2.1 ms after the DATA frame's end mark.

More partner limits:

- The partner drives D0..D3 for a push no sooner than 200 us after the previous end mark.
- No fetched or closing frame begins later than 1.8 ms. A partner that skips a fetch or closing frame makes no REQ change until 2.5 ms after its end mark.
- A pushed DATA starts 10 ms or more after the previous one ended; every pushed frame of TYPE 1, right or wrong, counts.

## 5. Sequence bit and repeats

**Partner to node.** The node keeps a bit X, start 0. A correct DATA with S = X is new: the node reports the payload and inverts X. Otherwise it is a repeat and not reported. Both get ACK.

A new payload's S is the E of the latest correct node frame (start 0). Without a correct ACK with that S, the partner pushes it again, at most three times, then gives up and takes E from a POLL's answer.

**Node to partner.** The partner keeps a bit Y, start 0, and puts it in S of every POLL. A correct DATA with S = Y is new: it takes the payload and inverts Y. It closes new and repeated DATA alike.

The node holds at most one payload. A **send** is counted at the ACK change for the first symbol of its DATA frame. It succeeds when the closing frame is a correct ACK with the same S: the node reports 4B and drops the payload.

A send fails if no closing frame begins in time, or it is wrong or has another S, even after a partial fetch. The payload stays for the next POLL. After the fourth failed send (first plus three repeats) the node reports 58 and drops it.

The node judges only what it receives, even if the partner got the DATA: a test partner may close wrongly and poll with the same S.

A correct POLL whose S differs from that of the last send of the held payload proves delivery: the node reports 4B, drops the payload and answers IDLE.

## 6. Wrong frames

The node tests a pushed frame when it has ended; the first failing test gives the code:

1. fewer than 7 symbols: 02
2. CRC wrong: 01
3. unknown TYPE, H0 bit 5, 6 or 7 set, or N wrong for the TYPE: 02
4. symbol count not 9 + 2N: 02
5. SUM wrong: 03
6. TYPE not allowed here (WAIT: DATA, POLL; CLOSE: ACK), or closing ACK with the wrong S: 04

The node reports 42 and the code. A wrong frame changes neither X nor the payload, but in CLOSE the send fails. The node acknowledges every pushed symbol.

A fetched frame is wrong on the same CRC, field, count and SUM errors, or a late ACK.

## 7. Fault command

Command 46 k arms a fault for the next fixed answer, of any TYPE. A newer one replaces it.

- k = 01, wrong check: bit 0 of the first SUM symbol is inverted.
- k = 02, missing end: the node answers only the first 7 + 2N symbols.
- k = 03, wrong length: for symbol 5 (first CRC symbol) ACK comes 28 to 32 us after REQ; data timing is normal.

The fault is used up at the ACK for the first symbol of that frame, even if the fetch stops before the faulty place. When the frame has ended, the node reports 46 k. A faulty DATA counts as a send. A test partner may ignore its 10 us rule to fetch all of a fault 03 frame.

## 8. Computer side

Commands:

- 53 N, then N bytes (N = 1 to 64): hold this payload for sending.
- 46 k (k = 01 to 03): arm fault k.

Reports and causes:

- 52 N, then N bytes: new payload; its frame has ended.
- 4B: payload delivered; the closing frame or POLL has ended.
- 58: payload given up; the closing frame has ended or its time ran out.
- 42 code: wrong pushed frame; it has ended.
- 46 k: faulty frame sent; it has ended.
- 45 01: unknown first command byte; that byte is dropped.
- 45 02: N is 0 or above 64; the bytes 53 N are dropped.
- 45 03: bad k; both bytes are dropped.

Later bytes are new commands.

No report precedes its cause. Its bytes arrive at most 2 ms after the cause (for 45, after the offending byte was sent or, if the command waited, after the 4B or 58 that freed it). If the computer pauses, each waiting byte arrives within 2 ms after the pause or after the byte before it; a tester lets at most one 52 and one 42 report wait. Reports keep cause order; 42 precedes a 58 caused by the same frame.

The node takes commands in order, waits for bytes without limit, but never delays an ACK for one. While it holds a payload, a further 53 command, even a bad one, and all behind it, waits until 4B or 58. A command counts for an answer if sent completely at least 2 ms before the first REQ change of the pushed frame and nothing blocked it during those 2 ms; else it counts only for later answers. A tester sends none later until the answer ends.

## 9. Testable statements

- R1. Pushed ACK: 3-8 us.
- R2. Fetched data: 3-6 us; ACK 1-2 us later.
- R3. Fetched data released 100-150 us after end mark.
- R4. No ACK after last symbol.
- R5. New DATA: one 52; ACK, E inverted.
- R6. Repeat: ACK, no report.
- R7. Wrong push: 42, code.
- R8. Wrong in WAIT: NAK.
- R9. Closing: no answer.
- R10. POLL, nothing held: IDLE.
- R11. POLL, payload held: DATA, same S (but R14).
- R12. Matching closing ACK: 4B.
- R13. Unclosed payload returns at next POLL.
- R14. Other-S POLL after a send: 4B, IDLE.
- R15. Four failures: 58, then IDLE.
- R16. Unfetched answer: no send.
- R17. Fault 01 serves one frame: wrong SUM.
- R18. Fault 02 serves one frame: two symbols short.
- R19. Fault 03 serves one frame: fifth ACK 28-32 us.
- R20. Second 53 waits for 4B or 58.
- R21. Bad commands: 45, code.

## 10. Examples

### Example 1: the node delivers three bytes

Computer to node, long before the poll: `53 03 11 22 F0`

**Frame 1, partner pushes POLL, S=0**

Header 02 00, CRC 0x229, payload none, sum of payload 0 mod 255 = 0x00.

```
no  field      D3 D2 D1 D0
 1  H0 low      0  0  1  0
 2  H0 high     0  0  0  0
 3  LEN low     0  0  0  0
 4  LEN high    0  0  0  0
 5  CRC 3..0    1  0  0  1
 6  CRC 7..4    0  0  1  0
 7  CRC 11..8   0  0  1  0
 8  SUM low     0  0  0  0
 9  SUM high    0  0  0  0
```

**Frame 2, partner fetches DATA, S=0, E=0**

Header 01 03, CRC 0x964, payload 11 22 F0, sum of payload 291 mod 255 = 0x24.

```
no  field      D3 D2 D1 D0
 1  H0 low      0  0  0  1
 2  H0 high     0  0  0  0
 3  LEN low     0  0  1  1
 4  LEN high    0  0  0  0
 5  CRC 3..0    0  1  0  0
 6  CRC 7..4    0  1  1  0
 7  CRC 11..8   1  0  0  1
 8  P0 low      0  0  0  1
 9  P0 high     0  0  0  1
10  P1 low      0  0  1  0
11  P1 high     0  0  1  0
12  P2 low      0  0  0  0
13  P2 high     1  1  1  1
14  SUM low     0  1  0  0
15  SUM high    0  0  1  0
```

**Frame 3, partner pushes ACK, S=0 (closing frame)**

Header 03 00, CRC 0xD5F, payload none, sum of payload 0 mod 255 = 0x00.

```
no  field      D3 D2 D1 D0
 1  H0 low      0  0  1  1
 2  H0 high     0  0  0  0
 3  LEN low     0  0  0  0
 4  LEN high    0  0  0  0
 5  CRC 3..0    1  1  1  1
 6  CRC 7..4    0  1  0  1
 7  CRC 11..8   1  1  0  1
 8  SUM low     0  0  0  0
 9  SUM high    0  0  0  0
```

Node to computer, after frame 3 has ended: `4B`

### Example 2: a faulted ACK, then the repeat

Computer to node, long before frame 1: `46 01`

**Frame 1, partner pushes DATA, S=0**

Header 01 02, CRC 0x399, payload A5 5A, sum of payload 255 mod 255 = 0x00.

```
no  field      D3 D2 D1 D0
 1  H0 low      0  0  0  1
 2  H0 high     0  0  0  0
 3  LEN low     0  0  1  0
 4  LEN high    0  0  0  0
 5  CRC 3..0    1  0  0  1
 6  CRC 7..4    1  0  0  1
 7  CRC 11..8   0  0  1  1
 8  P0 low      0  1  0  1
 9  P0 high     1  0  1  0
10  P1 low      1  0  1  0
11  P1 high     0  1  0  1
12  SUM low     0  0  0  0
13  SUM high    0  0  0  0
```

Node to computer, after frame 1 has ended: `52 02 A5 5A`

**Frame 2, partner fetches ACK, S=0, E=1, with the fault**

Header 23 00, CRC 0xAA5, payload none, sum of payload 0 mod 255 = 0x00.
Armed fault 1: bit 0 of symbol SUM low is inverted, so the sum on the wires is 0x01.

```
no  field      D3 D2 D1 D0
 1  H0 low      0  0  1  1
 2  H0 high     0  0  1  0
 3  LEN low     0  0  0  0
 4  LEN high    0  0  0  0
 5  CRC 3..0    0  1  0  1
 6  CRC 7..4    1  0  1  0
 7  CRC 11..8   1  0  1  0
 8  SUM low     0  0  0  1
 9  SUM high    0  0  0  0
```

Node to computer, after frame 2 has ended: `46 01`

The partner discards frame 2. It starts frame 3 at least 10 ms after frame 1 ended.

**Frame 3, partner pushes DATA again, S=0**

Header 01 02, CRC 0x399, payload A5 5A, sum of payload 255 mod 255 = 0x00.

```
no  field      D3 D2 D1 D0
 1  H0 low      0  0  0  1
 2  H0 high     0  0  0  0
 3  LEN low     0  0  1  0
 4  LEN high    0  0  0  0
 5  CRC 3..0    1  0  0  1
 6  CRC 7..4    1  0  0  1
 7  CRC 11..8   0  0  1  1
 8  P0 low      0  1  0  1
 9  P0 high     1  0  1  0
10  P1 low      1  0  1  0
11  P1 high     0  1  0  1
12  SUM low     0  0  0  0
13  SUM high    0  0  0  0
```

**Frame 4, partner fetches ACK, S=0, E=1**

Header 23 00, CRC 0xAA5, payload none, sum of payload 0 mod 255 = 0x00.

```
no  field      D3 D2 D1 D0
 1  H0 low      0  0  1  1
 2  H0 high     0  0  1  0
 3  LEN low     0  0  0  0
 4  LEN high    0  0  0  0
 5  CRC 3..0    0  1  0  1
 6  CRC 7..4    1  0  1  0
 7  CRC 11..8   1  0  1  0
 8  SUM low     0  0  0  0
 9  SUM high    0  0  0  0
```

Node to computer for frames 3 and 4: nothing, since the payload is a repeat.

## 11. Changes after the first version

- Q1: a command blocked in the 2 ms counts only later.
- Q2: a bad 53 waits too; 45 deadline after waiting.
- Q3: unanswered REQ changes move the end mark.
- Q4: R16 says unfetched, not late.
- Q5: every pushed TYPE 1 counts for 10 ms.
- Q6: the node judges only what it receives.
- Q7: report deadline after a computer pause.
- Q8: tests make no early REQ change.
- Q9: fault used up by a partial fetch; R17-R19 reworded.
- Q10: levels hold from 1 ms.
- Review note c: node pins named.
- All: some sentences shortened, meaning unchanged.
