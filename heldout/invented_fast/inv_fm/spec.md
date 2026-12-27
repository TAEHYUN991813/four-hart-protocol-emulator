# TWINSTROKE (inv_fm)

TWINSTROKE joins a **node** and one **partner** with four wires. The node starts every **exchange**. In it each side sends one **frame**, both at the same time and of the same length. n is the number of payload bytes in each frame: 1 to 24 in a **data exchange**, 0 in a **sign of life**. Numbers with 0x and all listed bytes are hexadecimal. Bit 0 is the least significant bit. "xor" is exclusive or.

## 1. How disagreeing features were joined

1. Both directions run at the same time and no field gives the length; so that the partner can send its check last, the select wire marks the end one byte early: the byte that begins after its rise is the check, the last byte, in both directions.
2. Only the node starts exchanges, but each side sends signs of life: both travel in one short exchange that the node starts.
3. The wires carry the most significant bit first, but the check takes the least significant bit first: it is computed byte by byte, not along the wire.
4. The start value has 15 bits, but a field has whole bytes: the spare header bit carries the partner's report of missing signs of life.

## 2. Wires

Wire (pin) | Use | Driven by | At rest
---|---|---|---
SEL (P0) | select | node | high
CK (P1) | clock | node | low
DN (P2) | data from the node | node | high
DP (P3) | data from the partner | partner during its frame, else released | high

P4 to P7 are unused. Before its start the node releases its wires (high). 0 to 100 us after its start it drives the rest levels, in any order, and releases no wire later; the first fall of CK counts as the end of an exchange. The partner ignores CK outside of exchanges.

## 3. Times of an exchange

CK has a period of 120 ns, without pauses. The bits of a frame are numbered k = 0 to 8(n+3)-1 in the order of the wire. The node makes only these changes, each within 15 ns of its time after the fall of SEL:

Time in ns | Change
---|---
0 | SEL falls, the exchange begins
240+120k | CK rises, DN takes the value of bit k
300+120k | CK falls
180+960(n+2) | SEL rises, together with the last fall of CK before the check
180+960(n+3) | last fall of CK, the **end of the exchange**
240+960(n+3) | DN goes back to high

The next fall of SEL comes at least 20 us after the end of an exchange.

The partner puts bit k of its frame on DP 5 to 25 ns after the rise of CK in bit k and keeps it until the next rise. Before its first bit DP is released, and again 75 to 85 ns after the last fall of CK.

- The partner takes DN at every fall of CK, also while SEL is high. DN is steady from 30 ns before to 30 ns after it.
- The node takes DP at every fall of CK. DP is steady from 25 ns after the rise of CK to the next rise, in the last bit to 75 ns after the fall.
- The partner looks at SEL at every rise of CK that begins a byte, from the third byte on (k=16, 24, ...). Low: a payload byte begins. High: the check begins. SEL is steady from 30 ns before to 800 ns after it.

## 4. Frame

Both frames have these fields, in this order:

Field | Bytes | Content
---|---|---
header | 2 | bit 15: loss flag; bits 14 to 0: start value of the shift register
payload | n | mixed, section 5
check | 1 | section 6

The header goes high byte first, every byte bit 7 first, so the loss flag is the first bit.

The node's loss flag is always 0; for the partner's see section 7. Every start value from 0 to 0x7FFF is allowed. The node's comes from the computer; in a sign of life it is 0. The partner does not know the kind of exchange yet and always sends a start value of its own choice. Its payload, too, is its own choice, no answer to the node's.

## 5. Mixing

Each frame has its own shift register of 15 stages. Before the first payload bit, stage 15 holds bit 14 of the start value of this frame, stage 14 bit 13, ..., stage 1 bit 0. For every payload bit, in the order of the wire:

1. Bit on the wire = payload bit xor stage 15.
2. New bit = stage 15 xor stage 3.
3. All stages move up at once (14 to 15, ..., 1 to 2), and the new bit goes into stage 1.

The receiver does the same with the start value that it got; this gives the payload back. Header and check are not mixed. The start value 0 leaves the payload unchanged. The output of the register repeats after 63 bits at most; this is intended. A damaged start value shows only in the check, which covers the header.

## 6. Check

The check is 8 bits wide and fills one byte. It covers header and payload as they are on the wire, after mixing, in the order of sending. A register C of 8 bits starts at 0xFF in every frame. Each covered byte gives its bit 0 first, its bit 7 last. For each such bit b:

1. f = (bit 7 of C) xor b.
2. C moves left by one place; bit 0 becomes 0, the old bit 7 is lost.
3. If f = 1, C becomes C xor 0xB5.

C after the last covered byte is the check, not inverted, not mirrored, sent bit 7 first. The receiver computes C itself and compares.

Worked example: the bytes 12 34 change C from FF to C0, then to 20, the check. The check of 31 32 33 34 35 36 37 38 39 is F4.

## 7. Signs of life

**When.** While no byte of a new command has come, the node starts a sign of life at least 1000 us after the end of the last exchange, and at most 1100 us after the later of this end and the moment when the computer took the last report byte. While report bytes wait for the computer, signs of life may pause or go on; the 1000 us always hold. From the first byte of a command until the end of its exchange it starts none, however late the other bytes come; only within 20 us after this byte one may still start.

**Partner missing.** A wrong partner frame (section 8) in a sign of life counts as missing. The node counts these from 0 at its start. When the count reaches 3, it reports 0xE2; the count then stays at 3 without further reports. A right partner frame in any exchange sets the count to 0; a wrong one in a data exchange does not change it.

**Node missing.** The partner sends the loss flag 1 if, at the fall of SEL, more than 3000 us have passed since the end of the last right node frame (before the first one: since its own start), otherwise 0. The node reports 0xE3 for every right partner frame with loss flag 1, even if it was never silent.

## 8. Wrong frames

A partner frame is wrong if its check is wrong. The node knows no other error: it ends every exchange itself, so no end can be missing, and an answer that does not come or comes late shows only in the check. A silent partner leaves DP high; a frame of ones has a wrong check for every n up to 24 (for 29 it would be right, so n ends at 24).

The node uses nothing of a wrong frame, not even the loss flag. In a data exchange it reports 0xE1 and does not repeat the exchange. The partner drops a wrong node frame as if it had not come, without telling the node.

## 9. Computer side

The only command makes one data exchange:

Byte | Content
---|---
1 | n, 0x01 to 0x18
2, 3 | start value, high byte first; bit 7 of byte 2 is 0
4 to n+3 | payload before mixing, in the order of sending

The computer never sends other values. Commands are served in order. An exchange starts after the last byte of its command, at most 200+10(n+3) us after the latest of three moments: this byte came, the last exchange ended, the computer took the last report byte. A byte has come or is taken when its transfer is over. The node takes each command byte at most 3000 us after the latest of its three moments.

Report | Cause
---|---
n, then the partner's n payload bytes, unmixed, in order | right partner frame in a data exchange
0xE1 | wrong partner frame in a data exchange
0xE2 | partner missing
0xE3 | node missing; before the data report of the same exchange

All r report bytes that an exchange causes come 0 to 200+10r us after its end, plus the time that report bytes wait for the computer; none is lost. The next exchange need not wait for them.

## 10. Statements that a test can check

R1. 0 to 100 us after the node's start CK goes low; SEL and DN stay high.

R2. CK makes 8(n+3) periods per exchange, each edge within 15 ns of its time in section 3, and is low otherwise.

R3. DN changes only with a rise of CK and goes back to high at 240+960(n+3) ns, within 15 ns.

R4. SEL rises at 180+960(n+2) ns, within 15 ns; eight periods of CK follow.

R5. SEL falls at least 20 us after the end of the last exchange, also when a command waits.

R6. The node's header in a data exchange is bytes 2 and 3 of the command, bit 7 first.

R7. The node's payload is mixed as in section 5; the register starts anew in every frame.

R8. The node's check is as in section 6, sent bit 7 first.

R9. R6 to R11 hold for every n from 1 to 24 and every start value from 0 to 0x7FFF.

R10. The node takes the right bits for every delay of DP from 5 to 25 ns.

R11. A right partner frame with loss flag 0 in a data exchange gives exactly n and the n bytes, unmixed with the partner's start value.

R12. One wrong bit anywhere in the partner's frame, or a silent partner, gives exactly 0xE1 in a data exchange, and no repetition.

R13. After 0xE1 the next command works as usual.

R14. A data exchange starts at most 200+10(n+3) us after the latest moment of section 9.

R15. All r report bytes of an exchange come 0 to 200+10r us after its end, plus waiting for the computer.

R16. Commands sent early are served in order, each with one exchange.

R17. Without a command, a sign of life starts 1000 to 1100 us after the end of the last exchange; after a report the 1100 us count from its last byte.

R18. The node's sign of life is 00 00 3C.

R19. While a command stops for 5000 us after its first byte, no sign of life starts later than 20 us after this byte.

R20. A right sign of life with loss flag 0 gives no report.

R21. Of the missing signs of life only the third gives 0xE2, the others nothing.

R22. After a right partner frame in any exchange it takes three missing ones again.

R23. A wrong partner frame in a data exchange does not change this count.

R24. After 0xE2 the signs of life go on as in R17.

R25. Loss flag 1 in a right partner frame gives 0xE3, in a data exchange before the data report.

R26. Loss flag 1 in a wrong partner frame gives no 0xE3.

R27. If the computer takes report bytes late, all still come, in order.

## 11. Example 1: data exchange with n = 3

```
From the computer:    03 2A 5C 48 69 21
SEL falls at most 260 us after the last of these bytes if nothing else goes on.
The partner chooses:  loss flag 0, start value 0x51C3, payload 52 75 6E

                        node              partner
payload                 48 69 21          52 75 6E
output of the register  54 B9 9A          A3 87 B1
payload on the wire     1C D0 BB          F1 F2 DF
C after each byte       F1 19 ED E9 7F    7A 02 7D AB 9C

The frame, bits in the order of the wire from left to right:

byte  field    k          CK rises first at  SEL then  DN             DP
1     header   0 to 7         240 ns         low       2A  00101010   51  01010001
2     header   8 to 15       1200 ns         low       5C  01011100   C3  11000011
3     payload  16 to 23      2160 ns         low       1C  00011100   F1  11110001
4     payload  24 to 31      3120 ns         low       D0  11010000   F2  11110010
5     payload  32 to 39      4080 ns         low       BB  10111011   DF  11011111
6     check    40 to 47      5040 ns         high      7F  01111111   9C  10011100

SEL falls at 0 ns and rises at 4980 ns. CK falls for the last time at 5940 ns.
DN is high from 6000 ns on. The partner releases DP 75 to 85 ns after the last fall of CK.
To the computer:      03 52 75 6E, 0 to 240 us after the last fall of CK
```

## 12. Example 2: sign of life after a silence of the node

```
The node starts and drives CK low. The partner has already been on for 10000 us.
From the computer:    nothing. So SEL falls 1000 to 1100 us after this fall of CK.
The partner chooses:  start value 0x1234. Its loss flag is 1: more than 3000 us without a node frame.

                        node              partner
frame                   00 00 3C          92 34 3F
C after each byte       66 3C             75 3F

 k  field   CK rises  CK falls  SEL at the rise  DN  DP
 0  header    240 ns    300 ns  low               0   1
 1  header    360 ns    420 ns  low               0   0
 2  header    480 ns    540 ns  low               0   0
 3  header    600 ns    660 ns  low               0   1
 4  header    720 ns    780 ns  low               0   0
 5  header    840 ns    900 ns  low               0   0
 6  header    960 ns   1020 ns  low               0   1
 7  header   1080 ns   1140 ns  low               0   0
 8  header   1200 ns   1260 ns  low               0   0
 9  header   1320 ns   1380 ns  low               0   0
10  header   1440 ns   1500 ns  low               0   1
11  header   1560 ns   1620 ns  low               0   1
12  header   1680 ns   1740 ns  low               0   0
13  header   1800 ns   1860 ns  low               0   1
14  header   1920 ns   1980 ns  low               0   0
15  header   2040 ns   2100 ns  low               0   0
16  check    2160 ns   2220 ns  high              0   0
17  check    2280 ns   2340 ns  high              0   0
18  check    2400 ns   2460 ns  high              1   1
19  check    2520 ns   2580 ns  high              1   1
20  check    2640 ns   2700 ns  high              1   1
21  check    2760 ns   2820 ns  high              1   1
22  check    2880 ns   2940 ns  high              0   1
23  check    3000 ns   3060 ns  high              0   1

SEL falls at 0 ns and rises at 2100 ns. CK falls for the last time at 3060 ns.
DN is high from 3120 ns on. The partner releases DP 75 to 85 ns after the last fall of CK.
To the computer:      E3, 0 to 210 us after the last fall of CK
```

## 13. Changes after the first version

- Question 1: section 2, rest levels in any order; later the node releases no wire.
- Question 2: section 9 and R15, the time that report bytes wait for the computer is added to their limit.
- Question 3: section 9, a byte has come or is taken when its transfer is over.
- Question 4: section 7, 0xE3 also if the node was never silent.
- Question 5: section 7, signs of life may pause or go on while report bytes wait for the computer.
- Question 6: section 9, the node takes each command byte within 3000 us.
- Question 7: sections 2 and 3, DP is released before its first bit.
- Question 8: section 2, the wires are on P0 to P3; P4 to P7 are unused.
