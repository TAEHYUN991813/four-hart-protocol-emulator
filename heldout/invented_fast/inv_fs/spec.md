# inv_fs

inv_fs joins a **node** and a **partner** by four wires. Numbers with 0x and lists of bytes such as B2 F6 are hexadecimal.

## 1. Terms and joined features

An **exchange** starts when the partner pulls the select wire low; the node only answers. In it each side sends one **frame**, both at the same time: a header, or a header and a **payload** of 1 to 16 bytes. The rise of that wire is the **end** of the exchange and of both frames. At the **start** all wires are at rest and the node's program begins to run; the partner starts with it, and neither starts again alone.

Drawn features that disagreed were joined like this:

- Both sides send signs of life, but the node only answers: one short exchange, started by the partner, carries both.
- Two frames of different length have one end and no length field: ones follow the shorter one, and since a sum modulo 255 is never 0xFF, the receiver finds it from the end backwards.
- A frame is sent again after a stated time, but the node starts no exchange: it uses the next one after that time.
- Every frame has a sequence bit, but only a frame with a payload is acknowledged and sent again.

## 2. Wires

- **SEL**, select: high at rest, low in an exchange.
- **CLK**, clock: low at rest.
- **PD**, the partner's data: high at rest.
- **ND**, the node's data: driven by the node in an exchange, otherwise released and so high.

The partner always drives SEL, CLK and PD.

## 3. An exchange on the wires

1. SEL falls. 40 to 125 ns later the node begins to drive ND, high until the first bit.
2. CLK rises for the first time 4 to 10 us after the fall of SEL and runs without a pause: period 340 ns (within 0.2 percent), 170 ns high, 170 ns low, every edge within 5 ns of its time.
3. Every rising edge begins a bit in both directions. The partner changes PD within 5 ns of it, the node changes ND 40 to 125 ns after it, perhaps more than once.
4. Both sides take the bit at the next falling edge. PD is steady from 155 ns before to 155 ns after that edge, ND from 30 ns before to 195 ns after it.
5. PD and ND keep the last bit until SEL rises, 0.4 to 2 us after the last falling edge. PD goes high with SEL, within 5 ns; the node releases ND 40 to 125 ns later; until then ND may have any level.

The partner clocks whole bytes: 19 if bit P of the node's flags (section 4) reaches it as 1, right check or not; otherwise 3+n with an own payload of n bytes, 2 without.

## 4. The frame

The fields in their order, every byte least significant bit first:

1. **Flags**, 1 byte, 0xB0+4P+2A+S:
   - bit 0, S: the sequence bit of the payload; 0 without a payload;
   - bit 1, A: the S of the last payload that the sender of this frame has taken; 1 before the first;
   - bit 2, P: 1 if a payload follows, else 0;
   - bits 7 to 3: always 10110.
2. **Header check**, 1 byte.
3. **Payload**, 1 to 16 bytes in the order of the command or report, only with P=1.
4. **Payload check**, 1 byte, only with P=1.

If CLK runs on after its last field, a side sends ones. At the end the receiver drops every 0xFF from the back of the bytes behind the header; the last byte that stays is the payload check, those before it are the payload.

## 5. The checks

**Header check:** a cyclic redundancy check over the flags byte: 8 bits, polynomial 0x23, start value 0x00, input least significant bit first, sent as it is. Set c=flags; eight times: if bit 0 of c is 1, c=(c>>1) xor 0xC4, else c=c>>1. (0xC4 is 0x23 with its bits reversed.) Bit 0 of c goes first. With flags 0xB2 c becomes 59 E8 74 3A 1D CA 65 F6, so the check is 0xF6.

**Payload check:** the sum of all payload bytes modulo 255, 0x00 to 0xFE. The sum 255 gives 0x00; payload 10 F7, sum 263, gives 0x08.

## 6. When the partner starts an exchange

- The first one 1 to 2 ms after the start, without a payload.
- After an exchange of more than 16 bits, 600 to 700 us after its end.
- After any other, 1.99 to 2.01 ms after its start; earlier if the partner has a payload to send, even one that must wait (section 7).
- But never less than 600 us after the last end.

## 7. Sequence bit, acknowledgment, sending again

These rules hold for both sides. The **own payload** is the one that a side sends, a **sending** is an exchange that carries it.

1. A side has at most one own payload under way, until it is **delivered** or has **failed**.
2. A new payload gets as S the opposite of the A in the last good header (section 9); the first one thus has S=0. After the start and after each failure a new payload waits for a new good header.
3. A good header whose A equals the S of the own payload under way acknowledges it: the payload is delivered.
4. From the end of a sending the side waits for the acknowledgment, 900 us at most. While it waits it sends P=0. The first exchange that starts after the 900 us carries the payload again, with the same S; only if it starts less than 1000 us after that end, the node may still send P=0.
5. A payload is sent again three times at most. If the fourth sending is not acknowledged in 900 us either, the payload has failed and is dropped. A sending that breaks off counts too.

## 8. Signs of life

Every good header is a sign of life of its sender; in idle time the exchanges of 2 bytes bring them every 2 ms. A side that has got no good header for 5 ms, counted from the end of the exchange with the last one or from the start, reports the other side missing, once until another good header has come (one within 5.4 ms may prevent the report). An own payload under way stays under way.

## 9. How a frame is judged

What an exchange brings counts at its end. Then each side judges the other's frame by these rules alone and reports, the node to the computer, the partner to its user:

1. The header is **wrong** if fewer than 16 bits came, its check is wrong or bits 7 to 3 of the flags are wrong. Then nothing in the frame counts: report 0xE1.
2. Otherwise it is a **good header**. If it acknowledges the own payload: report 0xA1.
3. With P=0, S and all bits behind the header, however many, are ignored.
4. With P=1 the payload is wrong if more than 152 bits came or a number that is not a multiple of 8, if fewer than 2 bytes stay after the 0xFF are dropped, or if its check is wrong. It is dropped and A stays: report 0xE2.
5. A right payload with S different from the own A is new: A becomes this S, report 0xD1. With S equal to A it has come again: no report.

**Missing end:** if SEL stays low for 100 us, the node releases ND 100 to 110 us after the fall, reports 0xE3 and waits until SEL has risen. SEL never rises 100 to 110 us after its fall. Neither frame counts, and for both sides the 900 us of a sending begin 100 us after the fall. All times run on while SEL is low.

## 10. The computer

**Command.** There is only one: n, always 0x01 to 0x10, then n payload bytes. Commands may come and be taken early. When a whole command waits and section 7 allows a new payload, the node takes it within 600 us, plus 25 us for each of its n+1 bytes. Until all n bytes have come it sends P=0. Then the payload is in the next exchange that section 7 allows; only if its last byte left the computer less than 600 us before, it may be one exchange later.

**Reports.** The cause of the first four is the end of an exchange.

- 0xA1: own payload delivered.
- 0xD1, n, n bytes: new payload from the partner.
- 0xE1: wrong header.
- 0xE2: wrong payload.
- 0xE3: missing end. Cause: SEL low for 100 us.
- 0xF1: own payload failed (the partner may have it). Cause: 900 us are over after the fourth sending.
- 0xE4: partner missing. Cause: 5 ms without a good header.

No byte of a report comes before its cause, and the last byte comes at most 400 us after it. Reports come in the order of their causes, 0xA1 first from one exchange. If the computer stops taking bytes, the node loses none; the next exchange and every latest time that began to count before the pause ended come later by the whole pause. The times of section 3, the node's earliest times and the partner's own 900 us stay.

## 11. Statements that a test can check

R1. ND is high from 125 ns after an end to the next first rising edge of CLK.

R2. In an exchange ND changes only 40 to 125 ns after a rising edge of CLK, except in R12.

R3. Node headers have a right check and 10110 in bits 7 to 3.

R4. Without a payload the node sends P=0, S=0, and ones behind the header.

R5. The node's A is 1 at first, later the S of the last payload taken.

R6. A new payload gives 0xD1, n and its bytes within 400 us after the end.

R7. A right payload with S equal to A gives no report.

R8. A payload that ends in 0xFF is reported in full.

R9. Payload sums 255 and 510 give the check 0x00 in both directions.

R10. Each kind of wrong header gives only 0xE1: A stays, nothing is acknowledged, the 5 ms run on.

R11. Each kind of wrong payload gives 0xE2: A stays, the header counts.

R12. With SEL stuck low, ND is high from 110 us and 0xE3 comes 100 to 500 us after the fall; the next exchange is normal.

R13. The node takes a command and sends its payload within the limits of section 10.

R14. The node's first payload has S=0, each later one the opposite of the A in the last good header.

R15. In an exchange that starts less than 900 us after the end of an unacknowledged sending the node sends P=0.

R16. An acknowledgment, also in an exchange that carries the payload again, gives 0xA1 once, within 400 us after the end; the payload is not sent again.

R17. If the last sending stays unacknowledged and was not the fourth, the first exchange that starts 1000 us or more after its end carries the same payload and S.

R18. 0xF1 comes 900 to 1300 us after the end of the fourth sending; there is no fifth.

R19. After the start and after each 0xF1 the node sends no payload before a new good header.

R20. 0xE4 comes 5.0 to 5.4 ms after the end of the exchange with the last good header, or after the start, once until another good header.

R21. Payloads sent in both directions at once are both taken; 0xA1 comes before 0xD1 or 0xE2.

R22. Commands sent early and reports taken late lose no byte and keep their order.

## 12. Examples

### Example 1: one byte to the node, two bytes back

Times are in us after the start. "Begins at" is the rising edge of CLK that begins the first bit of the byte; every next bit begins 0.340 later and is taken 0.170 after it begins. The bits stand in the order of the wire, the first one on the left. In a row such as 6-19 every byte is the same.

**Exchange 1: sign of life.** SEL falls at 1500.000, CLK rises for the first time at 1505.000, 16 bits follow, SEL rises at 1511.270.

```
byte   begins at  PD  bits             field              ND  bits             field
1       1505.000  B2  0 1 0 0 1 1 0 1  flags P=0 A=1 S=0  B2  0 1 0 0 1 1 0 1  flags P=0 A=1 S=0
2       1507.720  F6  0 1 1 0 1 1 1 1  header check       F6  0 1 1 0 1 1 1 1  header check
```

To the computer: nothing.

**Exchange 2: the partner sends 3C.** SEL falls at 2200.000, CLK rises for the first time at 2205.000, 32 bits follow, SEL rises at 2216.710.

```
byte   begins at  PD  bits             field              ND  bits             field
1       2205.000  B6  0 1 1 0 1 1 0 1  flags P=1 A=1 S=0  B2  0 1 0 0 1 1 0 1  flags P=0 A=1 S=0
2       2207.720  C1  1 0 0 0 0 0 1 1  header check       F6  0 1 1 0 1 1 1 1  header check
3       2210.440  3C  0 0 1 1 1 1 0 0  payload            FF  1 1 1 1 1 1 1 1  ones
4       2213.160  3C  0 0 1 1 1 1 0 0  payload check      FF  1 1 1 1 1 1 1 1  ones
```

To the computer: `D1 01 3C`, not before 2216.710 and complete by 2616.710.

**Exchange 3: the node acknowledges.** SEL falls at 2866.710, CLK rises for the first time at 2871.710, 16 bits follow, SEL rises at 2877.980.

```
byte   begins at  PD  bits             field              ND  bits             field
1       2871.710  B2  0 1 0 0 1 1 0 1  flags P=0 A=1 S=0  B0  0 0 0 0 1 1 0 1  flags P=0 A=0 S=0
2       2874.430  F6  0 1 1 0 1 1 1 1  header check       29  1 0 0 1 0 1 0 0  header check
```

To the computer: nothing.

From the computer: `02 10 F7`, last byte at 3000.000.

**Exchange 4: the node sends 10 F7 in the next sign of life.** SEL falls at 4866.710, CLK rises for the first time at 4871.710, 152 bits follow, SEL rises at 4924.220.

```
byte   begins at  PD  bits             field              ND  bits             field
1       4871.710  B2  0 1 0 0 1 1 0 1  flags P=0 A=1 S=0  B4  0 0 1 0 1 1 0 1  flags P=1 A=0 S=0
2       4874.430  F6  0 1 1 0 1 1 1 1  header check       1E  0 1 1 1 1 0 0 0  header check
3       4877.150  FF  1 1 1 1 1 1 1 1  ones               10  0 0 0 0 1 0 0 0  payload
4       4879.870  FF  1 1 1 1 1 1 1 1  ones               F7  1 1 1 0 1 1 1 1  payload
5       4882.590  FF  1 1 1 1 1 1 1 1  ones               08  0 0 0 1 0 0 0 0  payload check
6-19    4885.310  FF  1 1 1 1 1 1 1 1  ones               FF  1 1 1 1 1 1 1 1  ones
```

To the computer: nothing.

**Exchange 5: the partner acknowledges.** SEL falls at 5574.220, CLK rises for the first time at 5579.220, 16 bits follow, SEL rises at 5585.490.

```
byte   begins at  PD  bits             field              ND  bits             field
1       5579.220  B0  0 0 0 0 1 1 0 1  flags P=0 A=0 S=0  B0  0 0 0 0 1 1 0 1  flags P=0 A=0 S=0
2       5581.940  29  1 0 0 1 0 1 0 0  header check       29  1 0 0 1 0 1 0 0  header check
```

To the computer: `A1`, not before 5585.490 and complete by 5985.490.

### Example 2: both sides send at the same time

It goes on after example 1, without a new start, and is written in the same way.

From the computer: `03 5A A5 FF`, last byte at 6000.000.

**Exchange 6: the partner sends 01 FF, the node sends 5A A5 FF.** SEL falls at 7000.000, CLK rises for the first time at 7005.000, 152 bits follow, SEL rises at 7057.510.

```
byte   begins at  PD  bits             field              ND  bits             field
1       7005.000  B5  1 0 1 0 1 1 0 1  flags P=1 A=0 S=1  B5  1 0 1 0 1 1 0 1  flags P=1 A=0 S=1
2       7007.720  B5  1 0 1 0 1 1 0 1  header check       B5  1 0 1 0 1 1 0 1  header check
3       7010.440  01  1 0 0 0 0 0 0 0  payload            5A  0 1 0 1 1 0 1 0  payload
4       7013.160  FF  1 1 1 1 1 1 1 1  payload            A5  1 0 1 0 0 1 0 1  payload
5       7015.880  01  1 0 0 0 0 0 0 0  payload check      FF  1 1 1 1 1 1 1 1  payload
6       7018.600  FF  1 1 1 1 1 1 1 1  ones               00  0 0 0 0 0 0 0 0  payload check
7-19    7021.320  FF  1 1 1 1 1 1 1 1  ones               FF  1 1 1 1 1 1 1 1  ones
```

To the computer: `D1 02 01 FF`, not before 7057.510 and complete by 7457.510.

**Exchange 7: both acknowledge.** SEL falls at 7707.510, CLK rises for the first time at 7712.510, 16 bits follow, SEL rises at 7718.780.

```
byte   begins at  PD  bits             field              ND  bits             field
1       7712.510  B2  0 1 0 0 1 1 0 1  flags P=0 A=1 S=0  B2  0 1 0 0 1 1 0 1  flags P=0 A=1 S=0
2       7715.230  F6  0 1 1 0 1 1 1 1  header check       F6  0 1 1 0 1 1 1 1  header check
```

To the computer: `A1`, not before 7718.780 and complete by 8118.780.

## 13. Changes after the first version

In brackets: section and point.

- Question 1 (9.3): S does not count with P=0.
- Question 2 (3.5): ND may have any level before its release.
- Question 3 (9, missing end): SEL never rises 100 to 110 us after its fall.
- Question 4 (3.3): ND may change more than once after an edge.
- Question 5 (9, missing end): the frames of both sides are lost.
- Question 6 (6): 16 bits instead of 2 bytes, to cover broken exchanges.
- Question 7 (10): the node may take commands early.
- Question 8 (10): what a pause of the computer moves and what not.
- Question 9 (8): a good header within 5.4 ms may prevent 0xE4.
- Question 10 (9): frames that sections 6 and 7 do not allow are judged like others.
- Question 11 (9.3): any number of bits behind the header is ignored with P=0.
- Question 12 (10, R13): the latest time for taking a command.
- Question 13 (6): the partner may start earlier even if its payload must wait.
- Question 14 (10): the partner's own 900 us do not move.
- No question: to stay below 2,000 words, explanations and repetitions were left out in sections 5, 6, 7 and 9 and spaces in formulas of sections 3 and 5. No rule changed by this.
