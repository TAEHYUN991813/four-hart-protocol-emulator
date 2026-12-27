# Tessel-4

A node sends blocks of 1 to 64 bytes to a partner over a clock and four data wires. The partner acknowledges each good frame.

## 1. Wires and rest levels

| Wire | Driven by | At rest |
|---|---|---|
| CK | node, always | driven low |
| D0..D3 | node while sending a frame; partner while acknowledging | released (high) by both |

All levels are 3.3 V logic. The partner never drives CK. These rest levels hold from 50 us after power-up (section 5). Before that CK, once low, does not rise, and D0..D3 are not driven low.

## 2. Slots and timing

A **slot** starts at a rising edge of CK and ends at the next rising edge. CK is high for the first half and low for the second half. Inside an attempt (section 5) every high time and every low time is 5.0 us, within 4.9 to 5.1 us. The period, nominally 10 us, has no tolerance of its own. The last slot of an attempt ends 4.9 to 5.1 us after its falling edge; CK then simply stays low.

Each slot carries one nibble: D0 is its bit 0, D3 its bit 3. The receiver takes D0..D3 at the falling edge of CK of that slot.

The four data wires are changed in one step (spread at most 60 ns), which counts as one change. All four changes lie inside the times given below.

**Node sending.** The node makes any data change, including its release, 0.8 to 1.2 us after the rising edge of the slot. So the data is steady from 1.2 us after that rising edge until 0.8 us after the next one. The partner reads at the falling edge. From its change in slot 1 until its release the node drives all four wires, a 1 as high.

**Partner sending.** The partner makes any data change, including its release, 0.3 to 1.5 us after the rising edge of the slot. So the data is steady from 1.5 us after that rising edge until 0.3 us after the next one. The node reads at its own falling edge.

## 3. Frame

Bytes follow each other without gaps. Each byte takes two slots: first bits 3..0, then bits 7..4. So the least significant bit goes first.

| Order | Field | Bytes | Content |
|---|---|---|---|
| 1 | LEN | 1 | number of payload bytes N, 1 to 64 |
| 2 | SEQ | 1 | bit 0 = sequence bit, bits 7..1 = 0 |
| 3 | CRC | 1 | bits 4..0 = CRC of LEN and SEQ, bits 7..5 = 0 |
| 4 | payload | N | in table order |
| 5 | SUM | 1 | sum of the N payload bytes, modulo 255 |

The frame therefore has 2N+8 slots. LEN alone tells where it ends.

**CRC.** A 5-bit register r starts at 0x1F. Feed the 16 bits of LEN then SEQ, each byte bit 0 first. For each bit b: let f = b XOR (bit 4 of r); set r = (r shifted left by 1) AND 0x1F; if f = 1, set r = r XOR 0x1D. The final r is the CRC, with no inversion and no reversal.

**SUM.** Add the payload bytes as unsigned numbers and take the remainder after division by 255. The result is 0x00 to 0xFE; 0xFF is never right.

**Table order.** Number the payload bytes 0 to N-1 as the computer gave them. Write them into a table of 8 columns, row by row; the last row may be short. Send column 0 from top to bottom, then column 1, and so on to column 7, skipping empty cells. That is: for c = 0..7, send bytes c, c+8, c+16, ... while the index is below N. The partner puts them back in the original order.

## 4. Acknowledgement

Slots are counted from 1, the first slot of the frame.

- Slot 2N+9 is the **turn slot**. The node releases D0..D3 in it (at the usual 0.8 to 1.2 us). The partner does not drive. Nobody reads.
- Slots 2N+10 to 2N+29 are the **window**, W1 to W20. The node keeps CK running and reads D0..D3 at each falling edge. The value 0xF means "nothing yet".
- A partner that received a good frame drives the answer nibble during exactly one slot Wk, k from 1 to 20: it drives it from the time given in section 2 in Wk and releases in the following slot, also by section 2. The answer nibble is **0x6** if SEQ bit 0 was 0, and **0x9** if it was 1.
- The first window value other than 0xF decides. If it is the answer nibble for the frame just sent, the attempt succeeded; any other value means it failed. In both cases the node runs exactly one more slot (the **closing slot**, in which the partner releases) and then stops CK low.
- If all 20 window values are 0xF, the attempt failed. The node stops CK low after W20; there is no closing slot.

The partner never drives outside the slot Wk and the release that follows it. If a partner breaks these rules, the node still ignores the turn slot, everything after the first window value other than 0xF, and everything after W20.

## 5. Attempts, resending, sequence bit

An **attempt** is one transmission: frame, turn slot, window, and closing slot if any.

- After a failed attempt the node sends the same frame again, with the same SEQ. It resends three times, four attempts in all, and never gives up earlier. The first rising edge of a resend comes 30 to 100 us after the last falling edge of the failed attempt.
- After the fourth failed attempt the node gives up and reports failure.
- The node's sequence bit is 0 after power-up. It inverts after each command that put frames on the wires, whether it succeeded or failed.

**Start of a command's first attempt.** Let E be the later of: 5 us after the node has received the last byte of the command; and G after the last falling edge of CK of the previous attempt. G is 30 us if the previous command succeeded, and 1000 us if it failed. After power-up, E is also no earlier than 1000 us after power-up (this replaces G). Power-up is the moment the node's program starts. A byte is received when it enters the node's input queue, whether or not the program has taken it. The first rising edge comes between E and E + 500 us.

## 6. The partner

- When CK has been low for 20 us or more, the next rising edge is slot 1 of a new frame; the first rising edge after power-up is slot 1 too. A frame cut short by such a pause is discarded, without an answer.
- A frame is **good** if LEN is 1 to 64, SEQ is 0x00 or 0x01, the CRC byte equals the computed CRC (with bits 7..5 = 0), and SUM equals the computed sum.
- On any other frame the partner never drives the wires, and ignores all further clocks until CK has been low for 20 us or more. It changes nothing in its memory.
- The partner remembers the SEQ bit of the last frame it delivered. It remembers nothing after power-up, and it forgets when CK has been low for 500 us or more.
- A good frame is always answered. Its payload is delivered if nothing is remembered or SEQ differs from the remembered bit. Otherwise it is a repeat: answered but not delivered.

A frame reported as failed may still have been delivered (all answers lost).

## 7. Computer side

One command:

| Byte | Meaning |
|---|---|
| 0x01 | send a block |
| N | 1 to 64 |
| N bytes | payload, byte 0 first |

Reports are two bytes each, in the order of the commands:

| Bytes | Meaning |
|---|---|
| 0x10, a | acknowledged in attempt a (1 to 4) |
| 0x11, 0x04 | failed: four attempts without the right answer |
| 0x1F, x | bad command; x is the offending byte |

- A first byte other than 0x01 is bad: x is that byte, and only that byte is consumed.
- After 0x01, an N of 0 or above 64 is bad: x is N, and only these two bytes are consumed.
- A bad command puts nothing on the wires and changes neither the sequence bit nor the value of G. The next byte starts a new command.
- The node starts no attempt until it has the whole command. It waits for missing bytes without limit. Commands sent early wait in the queue and are taken one at a time.

**Report times.** For 0x10 and 0x11 the cause is the last falling edge of CK of the deciding attempt. For 0x1F it is the moment the node has both received the offending byte and finished all earlier commands. A command is finished when its report has reached the computer. The node sends both report bytes after the cause and at most 500 us after it; the way to the computer is not counted. A 0x1F report may also be sent while the report before it still waits in the node's output queue.

No report is lost or reordered. While the computer does not fetch, report times count from when it fetches again. A complete command starts in time. If a stopped computer kept the node waiting with a ready report, the start may also be up to 500 us after that report reached the computer.

## 8. Testable statements

- R1. At rest CK is driven low and D0..D3 are released.
- R2. Every CK high and low time within an attempt is 4.9 to 5.1 us.
- R3. The node changes data only 0.8 to 1.2 us after a rising edge of CK.
- R4. Each byte is sent low nibble first, D0 carrying the lowest bit.
- R5. The header is LEN, SEQ, CRC, with the CRC of section 3.
- R6. The payload is sent in 8-column table order.
- R7. SUM is the payload sum modulo 255.
- R8. The node releases D0..D3 in slot 2N+9 and keeps them released to the end of the attempt.
- R9. An answer in any of W1 to W20 is accepted.
- R10. The right answer is 0x6 for SEQ 0 and 0x9 for SEQ 1.
- R11. A wrong nibble in the window fails the attempt.
- R12. Exactly one closing slot follows the first value other than 0xF.
- R13. With no answer, CK stops after W20.
- R14. A resend repeats the frame unchanged and starts 30 to 100 us after the failed attempt.
- R15. No command gets more than four attempts.
- R16. After success the report is 0x10 and the number of the attempt.
- R17. After four failures the report is 0x11 0x04.
- R18. The sequence bit starts at 0 and inverts after each command that sent frames.
- R19. After a failed command the next attempt starts at least 1000 us after the last falling edge.
- R20. N = 0 or N above 64 gives 0x1F N and no activity on the wires.
- R21. An unknown command byte gives 0x1F and that byte.
- R22. The first attempt of a command starts within the times of section 5.
- R23. Reports are sent within 500 us of their cause.

## 9. Examples

Both follow power-up, one after the other. In the frame tables each nibble is written D3 D2 D1 D0; slots go from left to right and top to bottom.

### Example 1: 19 bytes, acknowledged at once in the third window slot

Computer to node: `01 13 10 11 12 13 14 15 16 17 18 19 1A 1B 1C 1D 1E 1F 20 21 22`

CRC over `13 00` = `07`. Payload sum = 475, modulo 255 = `DC`.

Table order of byte numbers: 0 8 16 1 9 17 2 10 18 3 11 4 12 5 13 6 14 7 15.

Frame bytes on the wires: `13 00 07 10 18 20 11 19 21 12 1A 22 13 1B 14 1C 15 1D 16 1E 17 1F DC`

| Slots | Field | Byte | first slot | second slot |
|---|---|---|---|---|
| 1-2 | LEN | 13 | 0011 | 0001 |
| 3-4 | SEQ | 00 | 0000 | 0000 |
| 5-6 | CRC | 07 | 0111 | 0000 |
| 7-8 | P0 | 10 | 0000 | 0001 |
| 9-10 | P8 | 18 | 1000 | 0001 |
| 11-12 | P16 | 20 | 0000 | 0010 |
| 13-14 | P1 | 11 | 0001 | 0001 |
| 15-16 | P9 | 19 | 1001 | 0001 |
| 17-18 | P17 | 21 | 0001 | 0010 |
| 19-20 | P2 | 12 | 0010 | 0001 |
| 21-22 | P10 | 1A | 1010 | 0001 |
| 23-24 | P18 | 22 | 0010 | 0010 |
| 25-26 | P3 | 13 | 0011 | 0001 |
| 27-28 | P11 | 1B | 1011 | 0001 |
| 29-30 | P4 | 14 | 0100 | 0001 |
| 31-32 | P12 | 1C | 1100 | 0001 |
| 33-34 | P5 | 15 | 0101 | 0001 |
| 35-36 | P13 | 1D | 1101 | 0001 |
| 37-38 | P6 | 16 | 0110 | 0001 |
| 39-40 | P14 | 1E | 1110 | 0001 |
| 41-42 | P7 | 17 | 0111 | 0001 |
| 43-44 | P15 | 1F | 1111 | 0001 |
| 45-46 | SUM | DC | 1100 | 1101 |

Attempt 1: the 46 slots above; slot 47 released (1111); slots 48-49 read 1111; slot 50 (W3) the partner drives 0110 (0x6); slot 51 closing, 1111 after the release. Then CK stays low.

Node to computer: `10 01`

### Example 2: 3 bytes, first answer missing

Computer to node: `01 03 FF 80 7F`

CRC over `03 01` = `19`. Payload sum = 510, modulo 255 = `00`.

Table order of byte numbers: 0 1 2.

Frame bytes on the wires: `03 01 19 FF 80 7F 00`

| Slots | Field | Byte | first slot | second slot |
|---|---|---|---|---|
| 1-2 | LEN | 03 | 0011 | 0000 |
| 3-4 | SEQ | 01 | 0001 | 0000 |
| 5-6 | CRC | 19 | 1001 | 0001 |
| 7-8 | P0 | FF | 1111 | 1111 |
| 9-10 | P1 | 80 | 0000 | 1000 |
| 11-12 | P2 | 7F | 1111 | 0111 |
| 13-14 | SUM | 00 | 0000 | 0000 |

Attempt 1: the 14 slots above; slot 15 released (1111); window slots 16-35 all 1111. No closing slot; CK stays low. The attempt failed.

Attempt 2: the 14 slots above; slot 15 released (1111); slot 16 (W1) the partner drives 1001 (0x9); slot 17 closing, 1111 after the release. Then CK stays low.

Node to computer: `10 02`

## Changes after the first version

- Q1: Power-up is the program start.
- Q2: A byte is received when it enters the input queue.
- Q3: The 500 us excludes the way to the computer (also R23).
- Q4: A command is finished when its report has arrived.
- Q5: The node drives ones high.
- Q6: The node's reading rules hold against a faulty partner.
- Q7: Added what happens to report times when reports are not fetched.
- Q8: Rest levels hold from 50 us after power-up.
- Q9: Always four attempts before giving up.
- Q10: The data spread lies inside the change times.
- Q11: A 0x1F report may queue behind a report not yet fetched.
- Q12: A start delayed by a waiting report has a latest time; only after the computer had stopped fetching.
- Q13: The period has no tolerance of its own.
