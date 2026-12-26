# inv_dp

## 1. Sides, wires, levels

The **node** (chip) only answers; the **partner** starts every exchange. A side drives both wires, A and B (3.3 V), or releases both (released = high).

|Name|A|B|
|---|---|---|
|level 1|high|low|
|level 0|low|high|
|low gap|low|low|
|released|high|high|

In a change between these, the two wires move within 100 ns of each other. At rest the partner drives level 1. The node releases both wires from power-on, except while sending its own frame.

**T** is the sender's bit time: node 26 us; partner 22.1 to 29.9 us, constant within a frame.

## 2. Frame

Both directions:

1. **Low gap.** Partner: 1.9 T to 2.1 T. Node: 51 to 53 us.
2. **Mark:** level 1 for one T.
3. **Preamble:** eight bits 0 1 0 1 0 1 0 1. Its first change (A falls) is edge 0. Changes follow at k × T after edge 0, k = 1 to 7.
4. **Header character,** start bit at 8 T after edge 0.
5. **Payload characters,** N of them, N = 0 to 64. Urgent characters (section 5) may stand among them.
6. **Check character.**

A **character**: start bit (0), 12 data bits, stop bit (1). Level 1 lasts between characters.

**Header**, 12 bits, sent most significant bit first: bits 11..7 are the type, bits 6..0 are N.

|Type|Name|Sender|N|
|---|---|---|---|
|1|WRITE|partner|0 to 64|
|2|ASK|partner|0|
|3|ACK|node|0|
|4|DATA|node|1 to 64|
|5|NONE|node|0|

**Payload character:** byte in bits 7..0, 0000 in bits 11..8. It, the urgent and the check characters are sent bit 0 first.

The first character after the N-th payload character is the check and ends the frame.

## 3. Check

12-bit cyclic redundancy check, polynomial 0xE09 (highest term left out), register starts at 0x000, no final inversion. Per input bit b: f = (register bit 11) XOR b; shift left by one, keep 12 bits; if f is 1, XOR with 0xE09.

Input: the 12 header bits, bit 0 first (although sent bit 11 first), then each payload byte's 8 bits, bit 0 first. Not bits 11..8 of payload characters, not urgent characters. The check character carries the final register.

Worked example: WRITE with bytes 31 A5 has header 0x082 and check 0x983.

## 4. Timing

Partner: edge 0 comes one T after its low gap ends, within 1 us. Preamble changes and the header's start edge are within 1 us of their times after edge 0, changes in a character within 1 us of k × T after its start edge. So a level is steady from 1 us after its bit starts until 1 us before it ends. Its next start edge comes 14 T to 17 T after the previous one.

Node: the same 1 us rules, T = 26 us. Mark 25 to 27 us; next start edge 363 to 390 us after the previous one.

A receiver takes T = M / 7, M being the time from edge 0 to edge 7 (the rise in the eighth preamble bit). It re-times on each character's start edge (A falls) and looks at both wires once per bit, 0.3 T to 0.7 T into it.

Whenever not sending, also inside a frame, the node takes both wires low for 35 us as a low gap.

E = start edge of the check character + 14 T.

After a partner frame, the partner keeps level 1 and releases from E + 26 to E + 100 us. After a good frame the node starts its low gap from E + 200 to E + 600 us.

After a node frame, the node keeps level 1 and releases from E + 26 to E + 100 us. The partner drives level 1 again from E + 200 to E + 600 us.

The partner starts its next low gap 200 us or more after driving level 1 again.

Without a node low gap by E + 1000 us the exchange failed: the partner drives level 1 again from E + 1000 to E + 2000 us and ignores any later answer. The same holds after a frame the partner broke off, E being its last change; but it does not release before the broken character's 14 T are over (then within 100 us).

For a partner frame the node may compute E and report causes with its T = M / 7, so up to 3 us early. After a good frame the partner sends no low gap until the answer ends; the node need not look for one before answering.

## 5. Urgent byte

A frame's sender may put an urgent character, value 0xF00 + byte, directly before any payload character. Never two in a row; none before the header or the check, so none when N = 0. It does not count in N.

A receiving node reports it before the check, valid even if the frame fails. A receiving partner acts on it 0 to 300 us after its stop bit starts.

A sending node puts its waiting byte at the first allowed place of a DATA frame. A byte whose `U` was allowed and complete 200 us or more before a character ends must go next if allowed there; a later one may go there or afterwards. Without an allowed place, and in ACK or NONE, it waits for the next DATA frame.

## 6. What the node does

- **Good WRITE:** answers ACK.
- **Good ASK:** answers DATA with the stored answer, or NONE if none is completely stored. An answer whose `L` was allowed and complete 200 us or more before E must be used; a later one may be.
- A stored answer is sent once. From the cause of `S` the store is empty, whether or not the partner got the frame.

A frame is **good** if preamble, header, every character and check are right. The node awaits no answer to its frames and never repeats one.

### Wrong frames

The node reports one error code, sends nothing on the wires and ignores everything until the next low gap. It must take that gap even if it begins right at the end of a bad character.

|Code|Cause|
|---|---|
|01|wrong check|
|02|missing end: no next start edge by 18 T to 19 T after the previous one, or a low gap before the check character has ended|
|03|bad character: A = B at a look, start bit not 0 or stop bit not 1 at its look, bits 11..8 of a payload position neither 0000 nor 1111, or two urgent characters in a row|
|04|bad header: type not 1 or 2, N above 64, or ASK with N not 0|
|05|bad preamble: edge 0 not within 100 us after the low gap ends; one of edges 1 to 7, or the header's start edge, not 20 to 33 us after the change before it; or M outside 150 to 217 us|

- If a look finds both wires low: low for 35 us is a low gap (02), shorter is 03.
- A partner start edge up to 17 T after the previous one must be accepted.
- A low gap in mark or preamble may be reported as 02 or 05.
- For 02 the check character has ended at the look at its stop bit.
- A character with a wrong stop bit may still give its `W`, `D` or `U` before `E 03`; a wrong header or character value gives none. A frame that is not good gives no `G` or `A`.
- The node measures roughly. Both low for 30 us or less is no low gap, 42 us or more is one. Wrong: edges 18 us or less, or 35 us or more, apart; M of 145 us or less, or 224 or more; edge 0 130 us or more after the gap. Values inside the limits above are right; in between, either verdict is allowed.

## 7. Computer side

|Bytes|Meaning|
|---|---|
|4C n b1 … bn (`L`)|store an answer of n bytes, n = 1 to 64|
|55 u (`U`)|urgent byte u waits to be sent|

The node takes commands in order, within 100 us once complete and allowed: `L` only when the answer store is empty (full until the cause of `S`), `U` only when no urgent byte waits (one waits until the cause of its `V`). A blocked command holds back all bytes behind it, bad ones too.

Error 06: a first byte other than 4C or 55 is dropped; `L` with n = 0 or above 64 drops both bytes, never waiting for the store, and what follows is read as new commands. A command or wrong byte is first in line once the one before it has been taken, and the 100 us for taking hold for a wrong byte too.

The node never waits for the computer inside a frame or before answering.

### Reports

|Bytes|Meaning|Cause (time)|
|---|---|---|
|4B (`K`)|answer stored|`L` complete and allowed|
|57 N (`W`)|a WRITE header arrived|start of the header's stop bit|
|44 b (`D`)|payload byte b|start of its stop bit|
|55 u (`U`)|urgent byte u from the partner|start of its stop bit|
|47 (`G`)|the WRITE is good|start of the check's stop bit|
|41 (`A`)|a good ASK arrived|start of the check's stop bit|
|56 (`V`)|the node's urgent byte has been sent|start of its stop bit|
|53 (`S`)|the DATA frame has been sent, store empty|start of the check's stop bit|
|45 c (`E`)|error code c|the fault is seen (for 02: the time limit passes or the low gap reaches 35 us; for 06: the bad bytes are first in line)|

Every report byte reaches the computer from its cause to 300 us after it. Reports keep the order of their causes; a report's bytes stay together. Of `S` and the `K` of an `L` that waited for the store, which share a cause, `S` goes first. Payload bytes reported before an error are not valid. While the computer takes no bytes, the node need keep only four report bytes, and that time is not counted in the 300 us, whose rest holds once it takes bytes again.

A fault is seen at the latest: 01 at E; 03 at the look that finds it (35 us later if that finds both low), for a wrong value at the stop-bit look; 04 at the header's stop-bit look; 05 270 us after edge 0, or 130 us after the low gap without edge 0. At the earliest: the first wrong bit, edge or limit (01: the check's start edge; 04: the type's first bit). The 300 us count from the latest.

## 8. Statements to test

R1: A, B released except while sending.  
R2: Node low gap 51 to 53 us, mark 25 to 27 us.  
R3: Node changes keep the 26 us grid within 1 us.  
R4: Node start edges: 363 to 390 us apart.  
R5: Answer's low gap: E + 200 to 600 us.  
R6: Node releases: own E + 26 to 100 us.  
R7: Partner T 22.1 to 29.9 us works.  
R8: Partner gaps 0 to 3 T accepted.  
R9: Good WRITE: `W N`, one `D` per byte, `G`, ACK frame.  
R10: ASK, empty store: `A`, NONE frame.  
R11: ASK, stored answer: `A`, DATA with those bytes, `S`.  
R12: Second ASK, no new `L`: NONE.  
R13: Wrong check: `E 01`, no answer.  
R14: Frame stops early: `E 02`, no answer.  
R15: Low gap inside partner frame: `E 02`; new frame handled.  
R16: Stop bit 0: `E 03`, no answer.  
R17: N above 64: `E 04`, no answer.  
R18: Urgent in WRITE: `U u` between `D` reports; N, check unaffected.  
R19: `U` before ASK, answer stored: urgent after DATA header, then `V`.  
R20: `U` leaves ACK, NONE unaltered.  
R21: Early second `L`: `K` only after first DATA frame.  
R22: `L` with n = 0 gives `E 06`.  
R23: Header MSB first; payload, urgent, check LSB first.  

## 9. Examples

Each line shows the levels in the order in which they are sent: `1` is A=1, B=0; `0` is A=0, B=1; `-` is both low. A character is shown as start bit, 12 data bits, stop bit.

### Example 1: a write with an urgent byte from the partner

Partner bit time 23.0 us. Bytes from the computer: (none)

Partner frame (WRITE, payload 31 A5, urgent 7E before byte 2):

    low gap (A=0, B=0), 2 bit times    --
    mark                               1
    preamble                           01010101
    header 0x082 (MSB first)           0 000010000010 1
    byte 1 0x31: value 0x031           0 100011000000 1
    urgent 0x7E: value 0xF7E           0 011111101111 1
    byte 2 0xA5: value 0x0A5           0 101001010000 1
    check 0x983                        0 110000011001 1

Node frame (ACK), 26 us per bit:

    low gap (A=0, B=0), 2 bit times    --
    mark                               1
    preamble                           01010101
    header 0x180 (MSB first)           0 000110000000 1
    check 0x6BD                        0 101111010110 1

Bytes to the computer: 57 02 44 31 55 7E 44 A5 47
(`W 2`, `D 31`, `U 7E`, `D A5`, `G`)

### Example 2: a question, answered with data and an urgent byte from the node

Partner bit time 29.0 us. Bytes from the computer, all of them more than 1 ms before the partner's frame: 4C 03 10 20 30 55 C4

Partner frame (ASK):

    low gap (A=0, B=0), 2 bit times    --
    mark                               1
    preamble                           01010101
    header 0x100 (MSB first)           0 000100000000 1
    check 0x86C                        0 001101100001 1

Node frame (DATA, payload 10 20 30, urgent C4 before byte 1), 26 us per bit:

    low gap (A=0, B=0), 2 bit times    --
    mark                               1
    preamble                           01010101
    header 0x203 (MSB first)           0 001000000011 1
    urgent 0xC4: value 0xFC4           0 001000111111 1
    byte 1 0x10: value 0x010           0 000010000000 1
    byte 2 0x20: value 0x020           0 000001000000 1
    byte 3 0x30: value 0x030           0 000011000000 1
    check 0xFAB                        0 110101011111 1

Bytes to the computer: 4B 41 56 53
(`K`, `A`, `V`, `S`)

## Changes after the first version

Q1: preamble low gap: 02/05.  
Q2: wrong-stop report optional.  
Q3: wrong value unreported.  
Q4: store empties at `S`.  
Q5: 3 us early allowed.  
Q6: fault moments.  
Q7: broken-character release.  
Q8: immediate low gap.  
Q9: blocked bytes.  
Q10: four report bytes.  
Q11: start bit.  
Q12: measuring tolerance.  
Review: check end.  
Review: no low gap before answer.  
Review: urgent waits until `V`.  
All: wording shortened.  
After review: `S` before a waiting `L`'s `K`.  
After review: stalled time not counted in 300 us.  
After review: first in line; 100 us for wrong bytes.
