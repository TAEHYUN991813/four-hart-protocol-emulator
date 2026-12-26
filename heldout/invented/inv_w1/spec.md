# Protocol inv_w1

The **node** is a small programmable chip with a computer behind it; the **partner** is the other side. Times are in microseconds (us); 0x marks hexadecimal.

## 1. Wire

One open-drain wire, W, connects node and partner. Each side either drives it low or releases it. Logic is 3.3 V. A released wire is high at once. At rest both sides release W. A 0 is low and a 1 is released.

## 2. Who may send

The node starts every exchange. It sends a **node frame** and the partner sends back one **answer frame**.

"The node starts" and "two senders may start together" are joined like this: the partner never starts by itself, but when it has a frame of its own (a **partner frame**) it may start it together with the start of a node frame.

The partner treats a falling edge that follows at least 1400 us of continuously high wire as the start of a node frame. It may join only such an edge. A partner frame is not answered.

## 3. Characters

A character has 11 bits of 26 us each: a start bit (0), 9 data bits and a stop bit (1). The first data bit is the mark flag K. The other 8 are a byte.

- K = 0: a byte of the frame.
- K = 1: a mark. The byte 0x0F is the END mark and 0xF0 is the RUN mark. Any other mark byte is an error.

In the header character the byte is sent most significant bit first. In all other characters (payload, count, check, marks) it is sent least significant bit first. K is always sent first.

## 4. Frame

1. **Header**, one character. Bits 7..6: priority P (0 is highest). Bit 5: sender S (0 node, 1 partner). Bits 4..0: tag T, any value, carried unchanged. A partner may choose any P and T in its frames, including answers.
2. **Payload**, 0 to 64 bytes. A node frame has at most 62.
3. **Check**, one character, K = 0. It is never packed into a run.
4. **END** mark.

**Runs.** The sender splits the payload into longest groups of equal neighbouring bytes. A group of 3 to 64 bytes is sent as three characters: RUN mark, count (K = 0, the group length), value (K = 0). A group of 1 or 2 is sent byte by byte.

**Check.** In the unpacked frame the header is at position 0, payload byte i (i = 1..n) at position i. Turn each byte left (rotate its 8 bits) by (position mod 8) places, then exclusive-or all of them. Marks and counts are not included. Worked example: header 0x85, payload 0x11 0x42: 0x85 xor 0x22 (0x11 turned by 1) xor 0x09 (0x42 turned by 2) = 0xAE.

**Reading.** After the header, a receiver holds back the latest single byte (K = 0, not a count or run value). If a single byte or RUN mark follows, the held byte is payload; if END follows, it is the check. A receiver does not test how runs were packed.

## 5. Timing

A start edge is the falling edge beginning a start bit. Bit k of a character (k = 0 is the start bit, k = 10 the stop bit) begins 26 × k after its start edge.

**Node sending.** Each change is within ±0.1 of 26 × k after that character's start edge. Each next start edge is 286 ±0.1 after the previous one.

**Partner sending.** Each change is within ±0.5 of 26 × k after that character's start edge. Each next start edge is 286.2 to 300 after the previous start edge on W.

**Joining.** A partner that joins makes its first start edge 0.2 to 0.8 after the node's start edge. It times its bits from its own start edge. All its later start edges follow the partner sending rule.

**Looking.** Senders keep each bit steady from 1 us to 25 us after the bit begins. A receiver takes its time base from each start edge it sees. The node looks at each bit, the start bit included, once, 12 to 14 after the bit begins. The partner looks 10 to 16 after. Only the level at the node's look counts. While sending, a side looks at its own bits in the same way; the node counts from its own start edge.

## 6. Two senders together

In the header character, a side that sends a 1 and reads a 0 has lost: it drives nothing more in this frame and goes on reading it as a receiver, keeping the time base of this character. Its next time bases come from the following start edges. A loss at the stop bit is also a receive error (`21 03`).

S differs, so one side always loses within the header: the partner wins only if its P is smaller than the node's.

- **Node loses:** it receives the partner frame, reports it, and sends its own frame again later (Section 8). One command allows 4 starts in total. If the node loses the fourth, it first reports what it received and then gives up with code 06.
- **Partner loses:** it answers the node frame as usual and may join any later node frame start.

## 7. Exchange and answer

Let E be the end of the stop bit of the node's END character (its start edge + 286).

The partner starts its answer with a start edge 100 to 1000 after E. It stays silent after a node frame with an error.

The node is more tolerant than the partner's rules (gaps: up to 400, Section 9). It takes the first falling edge after E, up to E + 1100, as the start of the answer. If there is none by E + 1100 (the node may decide up to E + 1105), it reports code 05 and the command is over. A later answer is ignored and never reported. The node does not repeat a node frame after code 05 or after a bad answer.

## 8. When the node starts

Let A be the moment W has been high without a break for 1500 (a low restarts the count) and B the moment the node has every command byte and has sent the previous command's final report. The start edge comes no earlier than the later of A and B, and no later than 100 after it.

A report is "sent" when its last byte is handed to the computer: the node may count the moment it queues that byte, the moment the computer takes it, or any between. An absent computer may thus delay the start. A repeat follows the same rule, B being when its `11` or `21` is sent.

Power-on is when the node's program starts. A counts from then; the node may take 50 to set up, so this first A may be up to 50 later.

If W has not been high for 1500 at any time within 100 ms (counted from B, or for a repeat from the end of receiving), the node decides code 07 at 100 ms, reports it by 100.5 ms and ends the command. "End of receiving" is the node's look at the stop bit of END, or the moment it finds a receive error.

## 9. Errors

The node stops reading a received frame at the first error:

| Code | Error | Found at |
|---|---|---|
| 01 | wrong check | the look at END's stop bit |
| 02 | missing end: no new start edge within 400 (up to 405) after the last one, before END | that time |
| 03 | a start bit looked at as 1, or a stop bit as 0 | that look |
| 04 | bad format | the look at the stop bit of the offending character |

Bad format means: the header has K = 1 or S = 0; an unknown mark; RUN not followed by two K = 0 characters; a count below 3 or above 64; the payload would exceed 64 bytes (the held byte counts once another byte or RUN follows it; a too long run may be found at its count or its value); END with no held check byte.

Code 03 goes before 04; at END, 04 goes before 01.

After an error the node ignores W except to time the high wire before its next start.

Errors on the node's own sending:

- A 1 sent and a 0 read in any character after the header: the node releases W, sends nothing more and reports code 08 within 500 of that look.
- Its own start bits are not tested.

Other codes: 06 gave up after 4 lost starts; 07 wire stuck; 09 bad command.

## 10. Computer side

**Command:** `01 H N D1 ... DN`. H is the header byte with S = 0. N is 0 to 62. D is the payload, unpacked.

**Bad command:** if the first byte is not 01, the node drops that one byte and reports `20 09`. If H has S = 1 or N is above 62, the node takes and drops the N following bytes and then reports `20 09`. Nothing goes on W.

**Reports** (payload unpacked, N from 0 to 64):

| Bytes | Meaning | Final |
|---|---|---|
| `10 H N D1 ... DN` | good answer | yes |
| `11 H N D1 ... DN` | good partner frame | no |
| `21 cc` | partner frame with error cc (01 to 04) | no |
| `20 cc` | command failed with code cc | yes |

Every command gets one final report. After `11` or `21` the node repeats its frame, or, after the fourth start, reports `20 06`.

Errors in an answer give `20 cc`.

**Report times.** The cause of a report is: for `10` and `11`, the node's look at END's stop bit; for errors, the time in Section 9; for `20 05` and `20 07`, the decision; for `20 06`, the cause of the `11` or `21` before it; for `20 09`, the later of the last dropped byte's arrival and the previous final report. The node hands all bytes of a report to the computer no earlier than the cause and no later than 500 after it. Time the computer needs to take them comes on top.

## 11. Testable statements

- R1: The node only drives W low or releases it; at rest it is released.
- R2: Node bits last 26 us, changes within ±0.1.
- R3: Node start edges in a frame are 286 ±0.1 apart.
- R4: Only the header byte is sent most significant bit first.
- R5: A node frame is header, payload, check, END.
- R6: Longest groups of 3 or more equal bytes go as RUN, count, value.
- R7: Groups of 1 or 2 go byte by byte.
- R8: The check follows Section 4.
- R9: No start without 1500 of high wire and a complete command.
- R10: Start times follow Section 8.
- R11: After reading 0 against a 1 in the header, the node drives nothing more in that frame.
- R12: A good partner frame gives `11`.
- R13: After losing, the node repeats the same frame.
- R14: The fourth lost start ends with `20 06`.
- R15: A conflict after the header gives `20 08`.
- R16: A good answer gives `10`, payload unpacked.
- R17: No start edge by E + 1100 gives `20 05`.
- R18: A wrong check gives code 01.
- R19: A missing END gives code 02.
- R20: A low stop bit gives code 03.
- R21: Each bad format gives code 04.
- R22: A wire never high long enough gives `20 07`.
- R23: A bad command gives `20 09` and nothing on W.
- R24: Every report is complete within 500 of its cause.

## 12. Examples

Characters are written as start, K, 8 bits, stop, in the order on the wire.

### Example 1: a run, then an answer

```
Computer to node: 01 85 05 11 42 42 42 42
Node frame (P=2, S=0, T=5):
 1  header   0x85  0 0 10000101 1
 2  payload  0x11  0 0 10001000 1
 3  RUN mark 0xF0  0 1 00001111 1
 4  count    0x04  0 0 00100000 1
 5  value    0x42  0 0 01000010 1
 6  check    0xD0  0 0 00001011 1
 7  END mark 0x0F  0 1 11110000 1
Answer frame, first start edge 100 to 1000 us after E:
 1  header   0xA5  0 0 10100101 1
 2  payload  0x07  0 0 11100000 1
 3  check    0xAB  0 0 11010101 1
 4  END mark 0x0F  0 1 11110000 1
Node to computer: 10 A5 01 07
```

### Example 2: the node loses the start and repeats

```
Computer to node: 01 C1 02 80 80
Joint header character (bits 0 to 10, spaces removed):
  node wants    0xC1  00110000011
  partner sends 0x62  00011000101
  on the wire         00011000101
  node loses at bit 2 and releases W
Partner frame as on the wire (P=1, S=1, T=2):
 1  header   0x62  0 0 01100010 1
 2  RUN mark 0xF0  0 1 00001111 1
 3  count    0x03  0 0 11000000 1
 4  value    0x5A  0 0 01011010 1
 5  check    0x6D  0 0 10110110 1
 6  END mark 0x0F  0 1 11110000 1
Node to computer: 11 62 03 5A 5A 5A
Node repeats after 1500 to 1600 us of high wire (P=3, S=0, T=1):
 1  header   0xC1  0 0 11000001 1
 2  payload  0x80  0 0 00000001 1
 3  payload  0x80  0 0 00000001 1
 4  check    0xC2  0 0 01000011 1
 5  END mark 0x0F  0 1 11110000 1
Answer frame (no payload):
 1  header   0xE1  0 0 11100001 1
 2  check    0xE1  0 0 10000111 1
 3  END mark 0x0F  0 1 11110000 1
Node to computer: 10 E1 00
```

## 13. Changes after the first version

- Q1: power-on defined; 50 to set up.
- Q2: too long run: count or value.
- Q3: 07 decided at 100 ms.
- Q4: 500 excludes the computer's time.
- Q5: "sent" defined.
- Q6: a repeat waits for `11`/`21`.
- Q7: node's tolerance to the partner stated.
- Q8: only the look counts.
- Q9: header stop bit gives `21 03`.
- Review: a low restarts the 1500.
- Review: cause of `20 09` defined for queued commands.
- Q10: "handed" is queued, taken or between.
