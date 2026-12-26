# inv_od bus protocol

## 1. Idea and joined features

A **node** (small chip) answers a **partner**: one request frame, one answer frame. The computer behind the node loads each answer beforehand.

Joined features:

- The length is fixed, so a frame ends by count only; a missing end means the last byte is never sent.
- Run coding changes the size, so coded payload sits in a fixed 14-byte field; the header gives the used part, the rest is padding.
- The chip only answers, so the faulty frame it is commanded to send is its next answer.
- The node holds the clock low while not ready; the partner may during an answer.

## 2. Wires and rest levels

Two wires, **CLK** and **DATA**, 3.3 V, open drain. Sides only pull low or release. A released wire is high unless the other side pulls it.

- **Ready** (rest): both wires released and high.
- **Busy**: the node holds CLK low, DATA released.

The **sender** of a frame makes its clock: the partner for a request, the node for an answer. A bit 0 is DATA pulled low, a bit 1 is DATA released.

## 3. Frame

Bits are numbered 1 to 128 in wire order.

| Byte | Field | Content | Bit order on the wire |
|---|---|---|---|
| 1 | header | bit 7: 0 request, 1 answer; bits 6..4: 000; bits 3..0: LEN, 0 to 14 | most significant first |
| 2..15 | payload field | LEN coded bytes, then 14 - LEN padding bytes | least significant first |
| 16 | check | sum of bytes 1..15 modulo 255 | most significant first |

The sender makes padding bytes 00. Receivers ignore their values but include them in the check. The check is 00 to FE, so a check byte FF is always wrong. Bytes are added as unsigned numbers: a sum of 02A7 (679) gives 679 mod 255 = 169 = A9.

## 4. Run coding

The **payload**, 0 to 64 bytes, is coded into at most 14. The **mark** is 7D. A run is a longest stretch of equal neighbouring payload bytes.

- A run of 3 or more bytes is coded as three bytes: 7D, count, value. The count is the run length (3 to 64).
- A run of 1 or 2 bytes of a value other than 7D is sent as it is.
- A run of 1 or 2 bytes of value 7D is coded as 7D, count (1 or 2), 7D.

Count and value are read by position, so either may be 7D.

A receiver rejects a frame as a wrong run code if: a mark has fewer than two bytes after it within LEN; a count is 0 or above 64; a count is 1 or 2 and the value is not 7D; or the decoded payload would exceed 64 bytes. Other codings, such as equal neighbouring triples, are decoded as they stand.

## 5. Timing

"Fall" and "rise" mean CLK.

### 5.1 Sending a frame (both sides, same rules)

1. **Start mark.** With CLK high, the sender pulls DATA low.
2. The sender pulls CLK low 1.15 to 1.35 us after the start mark. This is the fall of bit 1.
3. For each bit, the sender sets DATA to the bit value 500 to 750 ns after the bit's fall.
4. The sender releases CLK 1.19 to 1.31 us after that fall.
5. The receiver takes DATA at the rise. The sender keeps DATA steady from 0.4 us before the rise until 1.15 us after it.
6. The sender makes the next fall 1.19 to 1.31 us after the rise. After a hold by the partner (5.4), the node makes it 1.19 to 1.75 us after the rise.
7. After the rise of the last bit, CLK stays released. The sender releases DATA 1.15 to 1.35 us after that rise (1.15 to 1.75 us if that bit was held).

The nominal period is 2.5 us. A fall of DATA with CLK high is a start mark only while the node is ready (5.2) or, for the partner, after its request (5.3). Within a frame, receivers ignore DATA changes while CLK is high.

### 5.2 Ready and request

After power-on (the start of its program) the node releases DATA and pulls CLK low within 1 ms. The partner makes no start in the first 1 ms.

While busy with no answer loaded, the node takes a command (section 7). Once a valid command is complete, it releases CLK: no earlier than 10 us after its pull and no earlier than it has the last command byte; no later than 300 us after the latest of: its pull, the computer sending that byte, the computer having all earlier report bytes. It waits for commands without limit.

The partner may make its start mark only when it has seen CLK low and then high, and CLK has been high for at least 5 us. While ready, the node treats only a fall of DATA with CLK high as a start; other changes are ignored.

The node never holds CLK during a request and checks no low or high times, only gaps (6). After bit 128 the partner makes no further fall.

### 5.3 Answer

If the request is accepted, the node makes the answer's start mark 5 to 10 us after the rise of request bit 128, and sends the loaded answer by 5.1.

If the node pulls CLK low before DATA falls, it has rejected the request: no answer.

After the rise of the last bit that it sends in an answer, the node pulls CLK low 20 to 25 us later. The loaded answer is then used up; the node is busy.

### 5.4 Hold by the partner

During an answer the partner may delay any bit. It pulls CLK low 200 to 600 ns after that bit's fall and releases it no earlier than 2 us and no later than 90 us after that fall. The node releases CLK at its normal time, sees it still low, and waits for the rise.

If CLK is still low 100 to 120 us after the fall, the node gives up: it releases DATA, pulls CLK low, sends no more bits, reports the abort and is busy waiting for a command. So a 90 us hold is served, a 120 us hold is not. The partner drops the answer, releases CLK and, after CLK is high for 5 us, may send a new request.

## 6. Errors in a request

**Missing end.** The node accepts a rise up to 8 us after the previous one (after the start mark, for bit 1) and rejects when none has come for 16 us; in between it may do either.

After 128 bits the first failure counts, in this order: check, header (bit 7 not 0, bits 6..4 not 000, or LEN 15), run code.

After a missing end, "last rise" means the rise before the gap; later rises do not count.

For any rejected request the node does not answer. It pulls CLK low 20 to 25 us after the last rise (after the start mark, if there was no rise), and releases it 20 to 30 us after that pull. The loaded answer is kept; no command is taken. The partner then waits as in 5.2, and releases DATA itself if it gave the frame up.

## 7. Computer side

### 7.1 Commands

| Command | Bytes | Meaning |
|---|---|---|
| Load | 01, N, N payload bytes | the next answer |
| Load faulty | 02, F, N, N payload bytes | the next answer, with fault F |

The node takes a command only when busy with no answer loaded. Commands sent earlier wait in the queue; the node may fetch one byte of them early, no more.

A bad command is reported (E1) and dropped; CLK stays low. The node first reads all N bytes, even if N or F is bad. An unknown first byte is dropped alone. If several things are wrong, the lowest code is reported.

### 7.2 Faults

A faulty answer has exactly one fault:

- **F = 01, wrong check:** byte 16 is (correct check + 1) mod 255.
- **F = 02, missing end:** only bytes 1..15 (120 bits) are sent. Step 7 of 5.1 applies after bit 120.
- **F = 03, wrong bit length:** bit 12 has a high time of 3.65 to 3.85 us: the fall of bit 13 comes that long after the rise of bit 12. This also applies if bit 12 was held. All 128 bits go out.

The partner judges an answer: **missing end** if, before bit 128, no fall comes within 10 us after a rise; **wrong length** if a high time before bit 128 exceeds 2 us; **wrong check** if byte 16 does not match.

An aborted faulty answer reports only the abort; the fault is not repeated.

### 7.3 Reports

| Report bytes | Meaning |
|---|---|
| 81, M, M bytes | accepted request: its decoded payload, M = 0 to 64 |
| 82, S | end of the answer: S = 00 normal, 01/02/03 sent with that fault, 04 aborted by a long hold |
| E0, C | rejected request: C = 01 missing end, 02 wrong check, 03 bad header, 04 bad run code |
| E1, C | bad command: C = 01 unknown first byte, 02 N above 64, 03 F not 01..03, 04 coded payload above 14 bytes |

When the computer has all bytes of a report: The 500 us bind the node; time the computer takes to fetch bytes, earlier reports' included, is added.

- **81 then 82** (in this order, nothing between), timed as a pair: 81 may arrive earlier; the last byte of 82 not before the rise of the last answer bit, or the abort, and at most 500 us after it.
- **E0:** not before the node's rejection is possible (for 01, 8 us after the last rise or start mark; otherwise the rise of bit 128); at most 500 us after that last rise or start mark.
- **E1:** not before the computer sent the last byte of that command; at most 500 us after the later of that byte and the pull of CLK after which the node takes the command.

Reports are sent in cause order. Beside the running frame the node keeps only the coded fields of the request and of the loaded answer and a few counters (under 64 bytes).

## 8. Testable statements

- R1. Ready: both wires high; none is driven high.
- R2. CLK is low from 1 ms after power-on until a valid command.
- R3. CLK release follows 5.2.
- R4. A normal answer has 128 bits.
- R5. Answer times meet 5.1.
- R6. Bit orders follow section 3.
- R7. Byte 16 is the check.
- R8. Answer runs of 3 or more are coded 7D, count, value.
- R9. One or two 7D bytes are coded 7D, count, 7D.
- R10. Answer padding is 00.
- R11. The answer starts as in 5.3.
- R12. CLK is pulled after an answer as in 5.3.
- R13. A wrong check gives no answer and E0 02.
- R14. A request that stops early gives no answer and E0 01.
- R15. A bad header or run code gives E0 03 or E0 04.
- R16. A rejection keeps the loaded answer.
- R17. A 90 us hold changes no bit.
- R18. A hold over 120 us aborts the answer, report 82 04.
- R19. F = 01 makes byte 16 (correct + 1) mod 255.
- R20. F = 02 sends exactly 120 bits.
- R21. F = 03 lengthens the high time of bit 12.
- R22. A fault applies to one answer only.
- R23. An accepted request is reported as 81, then 82.
- R24. Bad commands give E1 and load nothing.

## 9. Examples

### Example 1: normal exchange

```
Computer -> node: 01 08 10 20 20 20 20 7D 55 55
Node releases CLK; the partner sends the request payload: 01 42 42
Request frame (start mark, then):
  payload coded: 01 42 42 (LEN = 3)
  sum of bytes 1..15 = 0088 (136), mod 255 = 88
  frame bytes: 03 01 42 42 00 00 00 00 00 00 00 00 00 00 00 88
  byte  value  bits    DATA in wire order
     1  03    1-  8  00000011
     2  01    9- 16  10000000
     3  42   17- 24  01000010
     4  42   25- 32  01000010
     5  00   33- 40  00000000
     6  00   41- 48  00000000
     7  00   49- 56  00000000
     8  00   57- 64  00000000
     9  00   65- 72  00000000
    10  00   73- 80  00000000
    11  00   81- 88  00000000
    12  00   89- 96  00000000
    13  00   97-104  00000000
    14  00  105-112  00000000
    15  00  113-120  00000000
    16  88  121-128  10001000
Answer frame (5 to 10 us later, start mark, then):
  payload coded: 10 7D 04 20 7D 01 7D 55 55 (LEN = 9)
  sum of bytes 1..15 = 02DF (735), mod 255 = E1
  frame bytes: 89 10 7D 04 20 7D 01 7D 55 55 00 00 00 00 00 E1
  byte  value  bits    DATA in wire order
     1  89    1-  8  10001001
     2  10    9- 16  00001000
     3  7D   17- 24  10111110
     4  04   25- 32  00100000
     5  20   33- 40  00000100
     6  7D   41- 48  10111110
     7  01   49- 56  10000000
     8  7D   57- 64  10111110
     9  55   65- 72  10101010
    10  55   73- 80  10101010
    11  00   81- 88  00000000
    12  00   89- 96  00000000
    13  00   97-104  00000000
    14  00  105-112  00000000
    15  00  113-120  00000000
    16  E1  121-128  11100001
Node -> computer: 81 03 01 42 42 82 00
```

### Example 2: answer with a wrong check (F = 01)

```
Computer -> node: 02 01 06 7D 7D 00 00 00 FF
Node releases CLK; the partner sends the request payload: A5 A5 A5 A5 A5 A5 3C
Request frame (start mark, then):
  payload coded: 7D 06 A5 3C (LEN = 4)
  sum of bytes 1..15 = 0168 (360), mod 255 = 69
  frame bytes: 04 7D 06 A5 3C 00 00 00 00 00 00 00 00 00 00 69
  byte  value  bits    DATA in wire order
     1  04    1-  8  00000100
     2  7D    9- 16  10111110
     3  06   17- 24  01100000
     4  A5   25- 32  10100101
     5  3C   33- 40  00111100
     6  00   41- 48  00000000
     7  00   49- 56  00000000
     8  00   57- 64  00000000
     9  00   65- 72  00000000
    10  00   73- 80  00000000
    11  00   81- 88  00000000
    12  00   89- 96  00000000
    13  00   97-104  00000000
    14  00  105-112  00000000
    15  00  113-120  00000000
    16  69  121-128  01101001
Answer frame (5 to 10 us later, start mark, then):
  payload coded: 7D 02 7D 7D 03 00 FF (LEN = 7)
  sum of bytes 1..15 = 0302 (770), mod 255 = 05
  frame bytes: 87 7D 02 7D 7D 03 00 FF 00 00 00 00 00 00 00 06
  byte  value  bits    DATA in wire order
     1  87    1-  8  10000111
     2  7D    9- 16  10111110
     3  02   17- 24  01000000
     4  7D   25- 32  10111110
     5  7D   33- 40  10111110
     6  03   41- 48  11000000
     7  00   49- 56  00000000
     8  FF   57- 64  11111111
     9  00   65- 72  00000000
    10  00   73- 80  00000000
    11  00   81- 88  00000000
    12  00   89- 96  00000000
    13  00   97-104  00000000
    14  00  105-112  00000000
    15  00  113-120  00000000
    16  06  121-128  00000110
Node -> computer: 81 07 A5 A5 A5 A5 A5 A5 3C 82 01
```

## Changes after the first version

- Q1: the 81/82 limits count for the pair.
- Q2: 500 us exclude computer fetching.
- Q3: E1 time may count from the pull of CLK.
- Q4: missing-end times count from before the gap.
- Q5: no new start mark inside a frame.
- Q6: held last bit: DATA release up to 1.75 us.
- Q7: CLK release also waits for earlier reports.
- Q8: power-on is the start of the program.
- Q9: one command byte may be fetched early.
- Q10: earlier reports' fetching is also added.
