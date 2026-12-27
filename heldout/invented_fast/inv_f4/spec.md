# Quadrille (protocol inv_f4)

Quadrille joins a **node** and one **partner**. The node starts every exchange: it sends a *node frame*, then opens an *answer frame* in which the partner acknowledges. 0x marks hexadecimal numbers, us means microseconds.

## 1. Wires

| Wire | Driven by | At rest |
|---|---|---|
| CK, clock | node, always | low |
| FR, frame wire | node, always | high |
| D0, D1, D2, D3, data | node in a node frame, partner in an answer frame, otherwise nobody | released, so high |

Pins of the node: P0 CK, P1 FR, P2 to P5 D0 to D3; P6 and P7 do not matter.

A frame begins when FR falls and ends when FR rises; no field tells its length. The partner ignores CK while FR is high. High is 1, low is 0.

At power-on all wires are released. Within 100 us after its program starts the node drives CK low and FR high; then it is ready. For all limits this moment counts as the end of a frame, and commands that already wait count as sent then. Before this moment FR stays high and D0 to D3 stay released.

## 2. Times inside a frame

The clock period is 140 ns and carries one nibble (four bits) on D0 to D3. Data change when CK rises; the receiver takes them when CK falls. A frame of N bytes has the nibbles k = 0 to 2N-1. Times count from the fall of FR, in both kinds of frame:

- CK rises for nibble k at 140 + 140 x k ns.
- CK falls for nibble k at 210 + 140 x k ns.
- FR rises at 140 + 280 x N ns.

The node makes each change, data included, within 15 ns of its time.

**Node frame.** The node puts nibble k on the data wires at the time given for that rise of CK, and releases them at the time given for the rise of FR. Before nibble 0 they are high. A high data wire may be driven or released. Each nibble is steady from 40 ns before to 40 ns after the fall of CK at which the partner takes it.

**Answer frame.** The node keeps the data wires released. The partner puts nibble k on them 5 to 25 ns after CK rises for it, and releases them 5 to 25 ns after FR rises, finished or not. Each nibble is steady from 25 ns after CK rises until CK rises again, the last one until FR rises. The node takes it when CK falls.

## 3. Fields

The fields of a frame, in this order:

    Kind (1 byte), Count (2 bytes), Payload (1 to 32 bytes, only in DATA), Check (2 bytes)

| Frame | Sent by | Kind | Length N |
|---|---|---|---|
| ZERO | node | 0x60 (S = 0) | 5 |
| DATA, n payload bytes | node | 0x30+S | 5+n |
| ACK | partner | 0x50+S | 5 |

S, bit 0 of Kind, is the sequence bit. Count and Check go low byte first, the payload in the order of the command, with any values. The least significant bit goes first: bits 0 to 3 of a byte go on D0 to D3, in this order, in its first clock period, bits 4 to 7 in its second.

## 4. Check

The Check covers Kind, Count and Payload in the order of sending. It is a cyclic redundancy check of 16 bits with polynomial 0x1651 (x^16+x^12+x^10+x^9+x^6+x^4+1) and start value 0xFFFF. It takes each byte least significant bit first:

    R = 0xFFFF
    for each bit b: if (R xor b) is odd, R = (R >> 1) xor 0x8A68, else R = R >> 1

0x8A68 is 0x1651 with its 16 bits in reverse order. The field Check is R with every bit inverted, sent low byte first, each byte least significant bit first.

Example: the bytes 0x31 0x02 0x01 0xA7 take R from 0xFFFF to 0xA6D1, 0xAB69, 0xE5CB and 0xA4E2. Inverted this is 0x5B1D; 0x1D and then 0x5B are sent.

## 5. Exchange

The node opens every frame, so two frames never overlap and no answer comes before the node can take it; between frames FR is high for 20 us or more.

1. The node waits until it has every byte of a command, then sends the node frame.
2. After every node frame it opens one answer frame of 5 bytes.
3. A frame is good for the partner if its Check is right and its Kind and length are those of ZERO or DATA. The frame after a good one is its answer frame: there it always sends ACK, with the S of the good one. A bad frame changes nothing in the partner: it leaves the data wires released in the next frame and judges that one in the same way.
4. An answer is good if its Check is right and its Kind is 0x50+S, with the S of the node frame. This acknowledges the node frame, and the node reports it.

| After | begins | Earliest | Latest |
|---|---|---|---|
| last byte of a command of b bytes is sent | node frame | 0 us, and 20 us after the last end of a frame | 200 us + b x 10 us |
| end of a node frame | answer frame | 20 us | 40 us |
| end of one of the first three bad answers | repeat | 20 us | 100 us |
| end of a good or of the fourth bad answer | report | first byte 0 us | last byte 230 us |

All limits in us count from real edges, plus or minus 30 ns. A byte is sent when its transfer ends; for the earliest time, when it begins. A report byte counts when it enters the node's output queue. In line 1 the latest time counts from the moment when the computer has taken the report before, if that is later. The next node frame may start before the report is complete. Report bytes that the computer takes late are kept, and later limits of lines 1 and 4 count from the moment when they are taken.

## 6. Bad answers and repeats

Every other answer is bad:

- its Check is wrong;
- its Check is right, but it has the other S or another Kind;
- it does not come: the node reads ones, so Kind is 0xFF;
- it starts one or more nibbles late: its first nibble reads 1111, which fits no Kind.

Then the node frame was not acknowledged in the stated time, which ends with the answer frame, at most 42 us after the end of the node frame. The node sends it again, three times at most. After the fourth bad answer it gives up, reports that and goes on with the next command.

No byte of a bad answer reaches the computer. A missing end cannot happen, as the node drives FR in both kinds of frame.

## 7. Sequence bit

S is 0 in a ZERO frame. A DATA command uses the opposite of the S of the command before, whatever the result of that one; the first after power-on uses 1. A repeat keeps Kind and payload.

The partner remembers the S of the last good node frame, at power-on 0. A good DATA frame with the same S is a repeat whose answer was lost: the partner acknowledges it and drops its payload. It obeys every good ZERO frame.

After a give-up the partner may hold either S and could drop the next DATA frame as a repeat. The computer should then send ZERO until one is acknowledged.

## 8. Count of time

Each side has a counter T of whole microseconds. It is 65535 at power-on, runs on through frames and waits, stops at 65535 and never wraps. The end of a ZERO frame sets it to 0: in the node after each ZERO frame that it sends, with or without a good answer; in the partner after each good one.

Count is the T of the sender at the fall of FR. So a ZERO frame still carries the time from before it, and a repeat has a new Count.

Until the first ZERO frame has ended, Count is 65535. Later let v be the whole microseconds from the end of the last ZERO frame to the fall of FR: Count is from v-10 to v+1, where 65535 stands for every higher value.

So 65535 means 65535 us or more, or unknown. No side judges the Count of the other; the node only reports that of a good answer.

## 9. Computer side

Commands:

- ZERO: 0x00.
- DATA: n (1 to 32), then n payload bytes.

The computer sends no other first byte. It may send commands early; they wait and are carried out in order.

Reports, exactly one for every command, in order, and nothing else:

- Acknowledged: number of repeats (0 to 3), then Count of the good answer, low byte first.
- Given up: 0xEE, 0x00, 0x00.

## 10. How the features were joined

- The node drives FR in answer frames too and learns no length from it, so an ACK always has 5 bytes.
- The partner must acknowledge in a stated time but cannot start a frame, so the node opens the answer frame, and its end is the stated time.
- A frame sent again should be the same, but every frame carries the time, so a repeat keeps only Kind and payload.

## 11. Statements for tests

R1. Between frames FR is high and CK low, for 20 us or more, from the moment when the node is ready.

R2. A frame of N bytes has exactly 2N clock periods; CK and FR change within 15 ns of their times.

R3. In a node frame D0 to D3 change and are released within 15 ns of their times.

R4. The node never drives D0 to D3 in an answer frame or between frames.

R5. Command 0x00 gives a ZERO frame: Kind 0x60, 5 bytes.

R6. Command n gives a DATA frame: Kind 0x30+S, 5+n bytes, payload in order, for n = 1 and n = 32 too.

R7. The Check of every node frame is right.

R8. A node frame starts after the last byte of its command is sent, within the limits of section 5.

R9. Exactly one answer frame, of 5 bytes, starts 20 to 40 us after the end of every node frame.

R10. After a good answer no repeat follows; the report is the number of repeats and the Count of the answer as it came.

R11. If the data wires stay released in an answer frame, a repeat starts 20 to 100 us after its end.

R12. The same follows a late answer.

R13. The same follows an answer with one bit inverted or one that breaks off.

R14. The same follows an answer with a right Check but the other S or another Kind.

R15. A repeat keeps Kind and payload.

R16. After four bad answers no frame follows for this command; the report is 0xEE 0x00 0x00.

R17. S is 1 in the first DATA command after power-on or after ZERO and changes with each further one, also after a give-up.

R18. Until the first ZERO frame has ended, every node frame has the Count 65535.

R19. Later every node frame, repeats too, has a Count from v-10 to v+1 (section 8).

R20. A ZERO frame without a good answer sets T to 0 too.

R21. From 65545 us after the end of the last ZERO frame on, Count is 65535.

R22. A report begins after the end of the last answer frame and is complete at most 230 us after it.

R23. Commands sent early are carried out in order, each with one report.

R24. If the computer takes reports late, no byte is lost.

## 12. Examples

Both were printed by `example.py`. Bytes are hexadecimal, times are microseconds after the first command was sent. Rows D3 to D0 show the wires when CK falls for nibble k. The Counts are exact; others within section 8, with their Checks, are right too.

### Example 1: ZERO

```text
Computer to node: 00, last byte sent at 0.00

Node frame: 60 | FF FF | E2 89
FR falls at 100.00, CK first rises at 100.14, CK last falls at 101.47, FR rises at 101.54
k        0  1  2  3  4  5  6  7  8  9
nibble   0  6  F  F  F  F  2  E  9  8
D3       0  0  1  1  1  1  0  1  1  1
D2       0  1  1  1  1  1  0  1  0  0
D1       0  1  1  1  1  1  1  1  0  0
D0       0  0  1  1  1  1  0  0  1  0

Answer frame, ACK: 50 | 1E 00 | 71 15
FR falls at 132.04, CK first rises at 132.18, CK last falls at 133.51, FR rises at 133.58
k        0  1  2  3  4  5  6  7  8  9
nibble   0  5  E  1  0  0  1  7  5  1
D3       0  0  1  0  0  0  0  0  0  0
D2       0  1  1  0  0  0  0  1  1  0
D1       0  0  1  0  0  0  0  1  0  0
D0       0  1  0  1  0  0  1  1  1  1

Node to computer: 00 1E 00, from 133.58 to 363.58
```

### Example 2: DATA, first try lost

The first node frame is bad for the partner, so it stays silent.

```text
Computer to node: 03 12 34 56, last byte sent at 1000.00

Node frame: 31 | E8 03 | 12 34 56 | 51 E5
FR falls at 1102.00, CK first rises at 1102.14, CK last falls at 1104.31, FR rises at 1104.38
k        0  1  2  3  4  5  6  7  8  9 10 11 12 13 14 15
nibble   1  3  8  E  3  0  2  1  4  3  6  5  1  5  5  E
D3       0  0  1  1  0  0  0  0  0  0  0  0  0  0  0  1
D2       0  0  0  1  0  0  0  0  1  0  1  1  0  1  1  1
D1       0  1  0  1  1  0  1  0  0  1  1  0  0  0  0  1
D0       1  1  0  0  1  0  0  1  0  1  0  1  1  1  1  0

Answer frame, data wires released: FF | FF FF | FF FF
FR falls at 1134.88, CK first rises at 1135.02, CK last falls at 1136.35, FR rises at 1136.42
k        0  1  2  3  4  5  6  7  8  9
nibble   F  F  F  F  F  F  F  F  F  F
D3       1  1  1  1  1  1  1  1  1  1
D2       1  1  1  1  1  1  1  1  1  1
D1       1  1  1  1  1  1  1  1  1  1
D0       1  1  1  1  1  1  1  1  1  1

Node frame, repeat 1: 31 | 3C 04 | 12 34 56 | 8C 4B
FR falls at 1186.42, CK first rises at 1186.56, CK last falls at 1188.73, FR rises at 1188.80
k        0  1  2  3  4  5  6  7  8  9 10 11 12 13 14 15
nibble   1  3  C  3  4  0  2  1  4  3  6  5  C  8  B  4
D3       0  0  1  0  0  0  0  0  0  0  0  0  1  1  1  0
D2       0  0  1  0  1  0  0  0  1  0  1  1  1  0  0  1
D1       0  1  0  1  0  0  1  0  0  1  1  0  0  0  1  0
D0       1  1  0  1  0  0  0  1  0  1  0  1  0  0  1  0

Answer frame, ACK: 51 | 5D 04 | 78 34
FR falls at 1219.30, CK first rises at 1219.44, CK last falls at 1220.77, FR rises at 1220.84
k        0  1  2  3  4  5  6  7  8  9
nibble   1  5  D  5  4  0  8  7  4  3
D3       0  0  1  0  0  0  1  0  0  0
D2       0  1  1  1  1  0  0  1  1  0
D1       0  0  0  0  0  0  0  1  0  1
D0       1  1  1  1  0  0  0  1  0  1

Node to computer: 01 5D 04, from 1220.84 to 1450.84
```

## 13. Changes after the first version

- Question 1: section 2, the data wires before nibble 0.
- Question 2: section 2, a high data wire may be released.
- Question 3: section 1, the wires before the node is ready.
- Question 4: section 5, real edges and their tolerance.
- Question 5: section 5, when a byte is sent.
- Question 6: sections 5 and 9, the next node frame before the report is complete, reports in order.
- Question 7: section 5, late report bytes move only lines 1 and 4.
- Question 8: R13, an answer that breaks off.
- Question 10: section 5, when a report byte counts.
- Question 11: section 1, the pins.
