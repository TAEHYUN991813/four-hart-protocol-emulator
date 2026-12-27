# Lamplight (inv_f2)

Lamplight joins a **partner**, which asks, and a **node**, which answers. Behind the node stands its **computer**. 0x marks hexadecimal numbers. Section 5 lists the frame kinds, section 10 the commands and reports.

## 1. Features that disagreed

- All frames have one length, but a sign of life is short: that length is short, nine bytes, and a sign of life is an ordinary frame.
- Each side sends signs of life, but the node only answers: its sign of life is the answer to the partner's, at the same interval.
- The wire takes the least significant bit first, the header check the most significant: the check is calculated from whole bytes, not in wire order.
- Groups and broadcasts can have several receivers, but a push-pull wire has one driver: only a frame with the node's own address is answered.

## 2. Wires and bits

The partner always drives DOWN (pin P0), the node always drives UP (pin P1) and never DOWN: push-pull, 3.3 V, high at rest. Until 50 us after its program starts the node may release UP, which is high then too.

A bit lasts 130 ns. A 0 is high in its first half and low in its second; a 1 is low, then high. So every bit has a change in its middle, and two equal neighbours have one more at their border. No bits are stuffed.

A frame has bits 0 to 95. Its time 0 is its first change, the middle of bit 0. The middle of bit k is at k x 130 ns, the border before it 65 ns earlier. If bit 95 is 0, the wire goes high at the end of that bit, at 12415 ns.

What | DOWN, from the partner | UP, from the node
---|---|---
Bit time | 129.74 to 130.26 ns | 130 ns
Each change | within 5 ns of its time | within 15 ns of its time; the first has no error
Each half bit is steady | except its first and last 5 ns | except its first and last 15 ns

The partner must accept the 15 ns. The node must follow the middle changes: the bit time alone may move bit 95 by 25 ns.

## 3. Frame

Both sides send this frame, every byte least significant bit first.

Bits | Field | Content
---|---|---
0 to 15 | run | 0 1 0 1 ... 0 1, one change per bit
16 to 23 | start word | 0xD8, on the wire 0 0 0 1 1 0 1 1
24 to 31 | address | the receiver's
32 to 39 | kind | section 5
40 to 55 | header check | low byte, then high byte
56 to 87 | data | d1, d2, d3, d4
88 to 95 | payload check | one byte

Header: address, kind, header check. Payload: data, payload check. Together they have the fixed length, nine bytes.

The node may miss bits 0 to 7. The start word is where the last eight bits seen equal 0xD8 for the first time; in the run they never do.

## 4. Checks

**Header check:** 11 bits over address and kind, polynomial 0x595 (without x^11). A register C of 11 bits starts at 0x7FF. The address, then the kind, go in, each from bit 7 down to bit 0. For each of these bits: x is this bit XOR bit 10 of C; C moves left by one place, bit 10 drops out, bit 0 becomes 0; if x is 1, C becomes C XOR 0x595. C is sent as it is. The low byte is bits 7 to 0 of C. The high byte has bits 10 to 8 of C as its bits 2 to 0, and 0 in its bits 7 to 3. So bit 0 of C goes first, bit 10 last, then five fill bits 0. A fill bit 1 makes the check wrong.

**Payload check:** (d1 + d2 + d3 + d4) modulo 255, so 0x00 to 0xFE; a received 0xFF is always wrong. Data 0x00 and 0xFF count the same.

Example: address 0x35, kind 0x11. C is 0x506 after the address and 0x12B after the kind, sent as 0x2B 0x01. Data 0xA1 0xB2 0xC3 0xD4: 746 modulo 255 is 236, sent as 0xEC.

## 5. Kinds and answers

Kind | Name | From | Data
---|---|---|---
0x11 | DATA | partner | four bytes for the receiver
0x22 | LIFE | both | 0x00 four times; the receiver accepts any data
0x33 | ANSWER | node | the four bytes of one LOAD
0x44 | EMPTY | node | 0x00 four times

A right frame is one without a fault of section 9. With the node's own address it gets exactly one answer: LIFE gets LIFE; DATA gets ANSWER, or EMPTY if no LOAD is ready. The node sends no other frame. All its frames carry the partner's address, 0x00.

## 6. Addresses

SETUP gives the node its own address (0x01 to 0xFE), a group value and a mask. For a right frame with address A:

1. A = own address: taken and answered.
2. Otherwise, A = 0xFF (broadcast) or (A AND mask) = (group AND mask): taken, not answered.
3. Otherwise: no answer, no report.

Taken DATA is reported with GOT, LIFE never.

## 7. Order and times

The partner starts every exchange. A frame starts with its first change and ends 65 ns after the middle of bit 95, or where fault 1 of section 9 shows. Command bytes count when they enter the node's queue, report bytes when the node hands them over.

What | Earliest | Latest
---|---|---
Partner's first frame, after the last byte of SETUP | 400 us | 1010 us
Partner's next frame, after the end of its last one or of bits without a start word | 400 us | section 8
Node's answer, after the end of the partner's frame | 10 us | 50 us
All bytes of GOT or WRONG, after the end of the frame | 0 us | 320 us
LOST, after the end of the last right frame or, if none came, the last byte of SETUP | 2400 us | 2800 us

An answer lasts 12.4 us and is over 63 us after the partner's frame, so two frames never overlap.

The node never waits for an answer. The partner counts one that has not started after 50 us as missing and repeats nothing.

## 8. Signs of life

In idle time, without DATA for the node, the partner sends LIFE to the node's own address, 990 to 1010 us after the start of its last frame to that address or, at first, after the last byte of SETUP.

Each side watches for right frames of the other, whatever their kind and address. The node's watch starts with the last byte of SETUP, and again at the end of every right frame. At 2500 us, when at least two signs of life are missing, the node reports LOST once; then the watch rests until the next right frame. If a frame ends between the two times of LOST, LOST may come before or after its report or, if the frame is right, not at all.

The partner watches with the same numbers from its first frame on, reports a missing node to its own user, and goes on with LIFE.

## 9. Wrong frames

The node tests every frame that has a start word, whatever its address. The first fault counts:

1. Length: a bit's middle change is missing 165 ns after that of the bit before (frame cut), or DOWN is not steadily high from 100 to 1000 ns after the middle of bit 95 (surplus bits or any other low).
2. Header check.
3. Payload check.
4. Kind: neither DATA nor LIFE.

A wrong frame gives one WRONG with the number of the fault, and nothing else: no answer, no GOT, no new start of the watch; a ready LOAD stays ready. Then the node ignores everything, even a right frame, until DOWN has been high for 2 us. Bits without a start word give no answer and no report.

## 10. Computer side

Bytes | Name | Meaning
---|---|---
0xC1, own address, group, mask | command SETUP | comes first, and once
0xC2, d1, d2, d3, d4 | command LOAD | data for one ANSWER
0xD1, address, d1, d2, d3, d4 | report GOT | DATA was taken; all as received
0xD2, fault | report WRONG | fault 0x01 to 0x04 of section 9
0xD3 | report LOST | the partner's signs of life are missing

No other bytes pass. Until SETUP is complete the node sends and reports nothing.

LOADs are used in order, one per ANSWER. The node takes a waiting LOAD byte within 1000 us, unless it holds a whole LOAD. A LOAD is ready if its last byte entered the node's queue at least 200 us before the first change of the DATA frame. If it came later, ANSWER and EMPTY are both right; after EMPTY it serves the next DATA. An incomplete command has no effect and holds up no frame.

An answer never waits for the computer. Reports come whole, in the order of their causes. If the computer stands still, the node keeps all report bytes. D is the time from the end of the frame whose report waits (if only LOST waits, from its earliest time) until the computer goes on. The partner's next frame and the latest times of that report, LOST and waiting bytes come D later, for LOST only until the next right frame. LOST's earliest time does not move.

## 11. Statements to test

R1. UP is high without a change from power-up on, except in the node's frames.

R2. Every node frame has the 96 bits of section 3, address 0x00, kind 0x22, 0x33 or 0x44, and right checks.

R3. Every change of a node frame is within 15 ns of its time; from 12430 ns on UP is high.

R4. Every answer starts 10 to 50 us after the end of the partner's frame.

R5. Frames with a bit time of 129.74 or 130.26 ns and changes 5 ns off are right.

R6. Right DATA to the own address with a ready LOAD gets one ANSWER with d1 to d4 in order.

R7. Right DATA to the own address without a ready LOAD gets one EMPTY.

R8. Right LIFE to the own address gets one LIFE and gives no report.

R9. Right DATA to the own address, a group address or 0xFF gives one GOT with address and data as received.

R10. A right frame to 0xFF or to a group address other than the own gets no answer and uses no LOAD.

R11. Group 0x64 with mask 0xE7 is 0x64, 0x6C, 0x74 and 0x7C, no other address.

R12. An own address that also fits the group is answered.

R13. A right frame with any other address gives no answer and no report.

R14. A frame cut between the start word and bit 95, or with a surplus byte, gives WRONG 0x01.

R15. A wrong header check, or a fill bit 1, gives WRONG 0x02.

R16. A wrong payload check, also 0xFF in place of 0x00, gives WRONG 0x03.

R17. Another kind with right checks gives WRONG 0x04.

R18. Several faults give one WRONG with the lowest number, whatever the address.

R19. A wrong frame gets no answer; the next right one is served as usual, with the same LOAD.

R20. All bytes of GOT and WRONG come 0 to 320 us after the end of the frame.

R21. LOST comes 2400 to 2800 us after the end of the last right frame, and once until the next one.

R22. Without any right frame LOST comes 2400 to 2800 us after the last byte of SETUP.

R23. LOST never comes while right frames, whatever their address, end less than 2400 us apart.

R24. Wrong frames do not put LOST off.

R25. After LOST a right frame is served as usual and starts the watch again.

R26. LOADs given early are used in order, each once.

R27. With only an incomplete LOAD, DATA gets EMPTY; once complete, the LOAD serves the next DATA.

R28. A computer that takes report bytes late gets all of them in order, and no others.

## 12. Example 1: DATA to the own address, answered with a LOAD

Times in us after the last byte of SETUP; bytes in hexadecimal digits; the first bit sent is on the left.

Time | Where | What
---|---|---
0 | computer to node | `C1 35 64 E7` SETUP: own address 35, group 64, mask E7
100 | computer to node | `C2 12 34 56 78` LOAD (its last byte)
400 | DOWN | first change of DATA, which ends at 412.415
422.415 to 462.415 | UP | first change of ANSWER, which ends 12.415 later
412.415 to 732.415 | node to computer | `D1 35 A1 B2 C3 D4` GOT

DATA on DOWN. Header check 12B, sent as 2B 01; payload check 746 modulo 255 = 236, sent as EC.

```
bits   field               hex  bits as sent     halves (H high, L low)
 0- 7  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
 8-15  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
16-23  start word          D8   0 0 0 1 1 0 1 1  HL HL HL LH LH HL LH LH
24-31  address             35   1 0 1 0 1 1 0 0  LH HL LH HL LH LH HL HL
32-39  kind                11   1 0 0 0 1 0 0 0  LH HL HL HL LH HL HL HL
40-47  header check, low   2B   1 1 0 1 0 1 0 0  LH LH HL LH HL LH HL HL
48-55  header check, high  01   1 0 0 0 0 0 0 0  LH HL HL HL HL HL HL HL
56-63  d1                  A1   1 0 0 0 0 1 0 1  LH HL HL HL HL LH HL LH
64-71  d2                  B2   0 1 0 0 1 1 0 1  HL LH HL HL LH LH HL LH
72-79  d3                  C3   1 1 0 0 0 0 1 1  LH LH HL HL HL HL LH LH
80-87  d4                  D4   0 0 1 0 1 0 1 1  HL HL LH HL LH HL LH LH
88-95  payload check       EC   0 0 1 1 0 1 1 1  HL HL LH LH HL LH LH LH
Middle changes at 0, 130, 260 and so on to 12350 ns. Border changes, in ns:
 2145  2275  2535  2925  3055  3705  3965  4355  4485  4875  5005  5265  6045  6435
 6565  6695  6825  6955  7085  7475  7605  7735  8645  8905  9295  9425  9685  9815
 9945 10205 10465 11245 11505 11765 12155 12285
```

ANSWER on UP. Header check 3AD, sent as AD 03; payload check 276 modulo 255 = 21, sent as 15.

```
bits   field               hex  bits as sent     halves (H high, L low)
 0- 7  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
 8-15  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
16-23  start word          D8   0 0 0 1 1 0 1 1  HL HL HL LH LH HL LH LH
24-31  address             00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
32-39  kind                33   1 1 0 0 1 1 0 0  LH LH HL HL LH LH HL HL
40-47  header check, low   AD   1 0 1 1 0 1 0 1  LH HL LH LH HL LH HL LH
48-55  header check, high  03   1 1 0 0 0 0 0 0  LH LH HL HL HL HL HL HL
56-63  d1                  12   0 1 0 0 1 0 0 0  HL LH HL HL LH HL HL HL
64-71  d2                  34   0 0 1 0 1 1 0 0  HL HL LH HL LH LH HL HL
72-79  d3                  56   0 1 1 0 1 0 1 0  HL LH LH HL LH HL LH HL
80-87  d4                  78   0 0 0 1 1 1 1 0  HL HL HL LH LH LH LH HL
88-95  payload check       15   1 0 1 0 1 0 0 0  LH HL LH HL LH HL HL HL
Middle changes at 0, 130, 260 and so on to 12350 ns. Border changes, in ns:
 2145  2275  2535  2925  3185  3315  3445  3575  3705  3835  3965  4225  4485  4745
 5005  5525  6175  6305  6565  6695  6825  6955  7085  7215  7605  7995  8125  8255
 8385  8905  9165  9295  9555 10335 10465 10595 10855 10985 11115 12155 12285 12415
```

## 13. Example 2: DATA to the group, signs of life, then silence

Times in us after the last byte of SETUP; bytes in hexadecimal digits; the first bit sent is on the left.

Time | Where | What
---|---|---
0 | computer to node | `C1 35 64 E7` SETUP, no LOAD
400 | DOWN | first change of DATA to 6C, a group address; it ends at 412.415 and gets no answer
412.415 to 732.415 | node to computer | `D1 6C F0 0F 80 7F` GOT
1000 | DOWN | first change of LIFE, which ends at 1012.415; then the partner falls silent
1022.415 to 1062.415 | UP | first change of LIFE; no report
3412.415 to 3812.415 | node to computer | `D3` LOST

DATA on DOWN. Header check 28E, sent as 8E 02; payload check 510 modulo 255 = 0, sent as 00.

```
bits   field               hex  bits as sent     halves (H high, L low)
 0- 7  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
 8-15  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
16-23  start word          D8   0 0 0 1 1 0 1 1  HL HL HL LH LH HL LH LH
24-31  address             6C   0 0 1 1 0 1 1 0  HL HL LH LH HL LH LH HL
32-39  kind                11   1 0 0 0 1 0 0 0  LH HL HL HL LH HL HL HL
40-47  header check, low   8E   0 1 1 1 0 0 0 1  HL LH LH LH HL HL HL LH
48-55  header check, high  02   0 1 0 0 0 0 0 0  HL LH HL HL HL HL HL HL
56-63  d1                  F0   0 0 0 0 1 1 1 1  HL HL HL HL LH LH LH LH
64-71  d2                  0F   1 1 1 1 0 0 0 0  LH LH LH LH HL HL HL HL
72-79  d3                  80   0 0 0 0 0 0 0 1  HL HL HL HL HL HL HL LH
80-87  d4                  7F   1 1 1 1 1 1 1 0  LH LH LH LH LH LH LH HL
88-95  payload check       00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
Middle changes at 0, 130, 260 and so on to 12350 ns. Border changes, in ns:
 2145  2275  2535  2925  3185  3445  3835  4355  4485  4875  5005  5135  5395  5525
 5785  5915  6565  6695  6825  6955  7085  7215  7345  7475  7605  7865  7995  8125
 8255  8385  8515  8645  8905  9035  9165  9295  9425  9555  9685  9815  9945 10075
10335 10465 10595 10725 10855 10985 11115 11375 11505 11635 11765 11895 12025 12155
12285 12415
```

LIFE on DOWN. Header check 6F5, sent as F5 06; payload check 0 modulo 255 = 0, sent as 00.

```
bits   field               hex  bits as sent     halves (H high, L low)
 0- 7  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
 8-15  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
16-23  start word          D8   0 0 0 1 1 0 1 1  HL HL HL LH LH HL LH LH
24-31  address             35   1 0 1 0 1 1 0 0  LH HL LH HL LH LH HL HL
32-39  kind                22   0 1 0 0 0 1 0 0  HL LH HL HL HL LH HL HL
40-47  header check, low   F5   1 0 1 0 1 1 1 1  LH HL LH HL LH LH LH LH
48-55  header check, high  06   0 1 1 0 0 0 0 0  HL LH LH HL HL HL HL HL
56-63  d1                  00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
64-71  d2                  00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
72-79  d3                  00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
80-87  d4                  00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
88-95  payload check       00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
Middle changes at 0, 130, 260 and so on to 12350 ns. Border changes, in ns:
 2145  2275  2535  2925  3055  3705  3965  4095  4485  4615  5005  5785  5915  6045
 6435  6695  6825  6955  7085  7215  7345  7475  7605  7735  7865  7995  8125  8255
 8385  8515  8645  8775  8905  9035  9165  9295  9425  9555  9685  9815  9945 10075
10205 10335 10465 10595 10725 10855 10985 11115 11245 11375 11505 11635 11765 11895
12025 12155 12285 12415
```

LIFE on UP. Header check 594, sent as 94 05; payload check 0 modulo 255 = 0, sent as 00.

```
bits   field               hex  bits as sent     halves (H high, L low)
 0- 7  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
 8-15  run                 AA   0 1 0 1 0 1 0 1  HL LH HL LH HL LH HL LH
16-23  start word          D8   0 0 0 1 1 0 1 1  HL HL HL LH LH HL LH LH
24-31  address             00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
32-39  kind                22   0 1 0 0 0 1 0 0  HL LH HL HL HL LH HL HL
40-47  header check, low   94   0 0 1 0 1 0 0 1  HL HL LH HL LH HL HL LH
48-55  header check, high  05   1 0 1 0 0 0 0 0  LH HL LH HL HL HL HL HL
56-63  d1                  00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
64-71  d2                  00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
72-79  d3                  00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
80-87  d4                  00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
88-95  payload check       00   0 0 0 0 0 0 0 0  HL HL HL HL HL HL HL HL
Middle changes at 0, 130, 260 and so on to 12350 ns. Border changes, in ns:
 2145  2275  2535  2925  3185  3315  3445  3575  3705  3835  3965  4095  4485  4615
 5005  5135  5265  5915  6175  6695  6825  6955  7085  7215  7345  7475  7605  7735
 7865  7995  8125  8255  8385  8515  8645  8775  8905  9035  9165  9295  9425  9555
 9685  9815  9945 10075 10205 10335 10465 10595 10725 10855 10985 11115 11245 11375
11505 11635 11765 11895 12025 12155 12285 12415
```

## 14. Changes after the first version

- Question 1, section 7: command bytes count at the node's queue, report bytes when handed over.
- Question 2, section 2: the first change of a node frame has no error.
- Question 3, section 10: a LOAD counts from the node's queue; the node takes a waiting LOAD byte within 1000 us, unless it holds a whole LOAD.
- Question 4, section 5: the receiver of LIFE accepts any data.
- Question 5, section 9: any low from 100 to 1000 ns after the middle of bit 95 is fault 1.
- Question 6, section 9: before 2 us of high even a right frame is ignored.
- Question 7, section 10: what D is and which times it moves.
- Question 8, section 2: the node drives UP from 50 us after its program starts, and never DOWN.
- Question 9, section 7: the 400 us also follow bits without a start word.
- Review, part 4, section 10: for LOST, D counts only until the next right frame.
- Coordinator, section 2: DOWN is pin P0, UP is pin P1.
