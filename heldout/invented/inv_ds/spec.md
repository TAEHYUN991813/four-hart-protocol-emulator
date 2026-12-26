# inv_ds: specification

inv_ds is a question and answer bus between a **node** and a **partner**. The node starts every exchange: it sends one request frame, and the partner sends one answer frame. Every frame is 16 bytes (128 bits).

How drawn features were joined: the frame keeps its fixed length, and run-length coded payload goes into a 13-byte payload field together with a byte that says how much of the field is used, the rest being filled with 00.

## 1. Wires

| Wire | Driven by | Meaning | At rest |
|---|---|---|---|
| ND | node | data, node to partner | low |
| NS | node | strobe, node to partner | low |
| PD | partner | data, partner to node | low |
| PS | partner | strobe, partner to node | low |

On the node these are pins P0 to P3, in this order. Levels are 3.3 V logic. Each owner always drives its wire high or low and never releases it.

## 2. Bits

For every bit exactly one of the sender's two wires changes, never both. After the change the data wire has the level of the bit. So the data wire changes if its level differs from the new bit; otherwise the strobe wire changes.

The receiver takes every change on either wire as one new bit, whose value is the data wire's level. The sender keeps the data wire steady until at least 1200 ns after the change; the receiver may look at any time in that span.

### Times inside a frame (both sides)

t0 is the time of the sender's first change in the frame. Bits are numbered 0 to 127.

- Change of bit k: t0 + k × 1600 ns, each within ±100 ns.
- After bit 127 both wires of the sender are at the same level. If both are low, the sender does nothing more.
- If both are high, the sender takes the strobe wire low at t0 + 204800 ns (±100 ns) and then the data wire low at t0 + 205600 ns (±100 ns). These two changes are not bits.

A receiver counts exactly 128 changes. It ignores all later changes of that frame, even ones no sender should make; they still break the quiet of 5.1.

## 3. Frame

| Byte | Name | Content | Bit order on the wire |
|---|---|---|---|
| 0 | H0 | request: the code, 00 to 7F; answer: the request's code plus 80 | most significant first |
| 1 | H1 | N, the number of used bytes in the payload field, 00 to 0D | most significant first |
| 2 to 14 | field | N bytes of coded payload, then 13 − N bytes of 00 | least significant first |
| 15 | check | see below | most significant first |

**Check:** add bytes 0 to 14 as unsigned numbers, including the fill bytes, and take the remainder modulo 255. The result is 00 to FE; FF is never correct. For example, in the request of example 1 bytes 0 to 14 add to hexadecimal 3DE (990), and 990 modulo 255 = 225 = hexadecimal E1.

## 4. Payload coding

The payload is 0 to 64 bytes of any value. It is coded before it goes into the field. The mark is the byte B7. A triple is: B7, count, value. It stands for "value, count times".

The sender splits the payload into longest runs of equal bytes and codes each run, in order:

- A run of 3 or more bytes: one triple, with the run length as count.
- A run of 1 or 2 bytes of value B7: one triple, with count 01 or 02 and value B7.
- A run of 1 or 2 bytes of any other value: the bytes themselves.

N, the coded length, must not exceed 13. Fill bytes are not coded.

The receiver decodes the first N field bytes from the left. A byte B7 starts a triple, and the next two bytes are its count and value (a value of B7 does not start a new triple). Any other byte stands for itself. Coding is **wrong** if a triple does not fit inside the N bytes, a count is 00 or more than 40 (64), or the decoded length is more than 64. Nothing else is wrong: three equal bytes sent singly, or a triple with count 01, are accepted. Fill byte values matter only for the check.

## 5. The exchange

### 5.1 When the node starts a request

A request's first change waits until all of these are true:

- the whole command has arrived at the node;
- the last byte of the previous report, if any, has reached the computer;
- PD and PS have not changed for at least 100 us.

It sends that change no later than 1000 us after the last of these became true. It may start up to 15 us before a tester sees that last report byte arrive. After power-up ND and NS are never high before the first frame, and are driven low within 1000 us of the node's start. The node never waits for the computer inside a frame. Each request is sent once.

### 5.2 What the partner does

A request is good if the check is right, H0 is 00 to 7F, H1 is 00 to 0D and the coding is right. Otherwise the partner sends nothing.

To a good request the partner sends one answer. Let Z be the time of the change of bit 127 of the request. The first change of the answer is **no earlier than Z + 10 us and no later than Z + 50 us**. The answer follows section 2, with its own t0, and sections 3 and 4. Its H0 is the request's H0 plus 80. The partner's application chooses its payload.

If a partner stops inside a frame, it takes PD and PS low no earlier than 5 us and no later than 20 us after its last bit, one at a time, at least 200 ns apart.

### 5.3 What the node does with the answer window

The node need not look at PD and PS before Z, except for the 100 us rule; it may notice a change there or not, and testers make none.

- **Early:** any change on PD or PS after Z and before Z + 9 us gives error 05.
- **In time:** if the first change comes from Z + 10 us to Z + 50 us, the node must receive the answer.
- **Missing:** if there is no change up to Z + 52 us, the node gives error 04. A change after that is not an answer.

A first change between Z + 9 and Z + 10 us, or between Z + 50 and Z + 52 us, may be treated either way. Testers avoid these spans.

### 5.4 A short answer

The node must receive an answer whose changes keep the times of section 2, so with gaps of 1400 to 1800 ns; it need not receive one that leaves them. If 4 us pass after a change with no next change, and fewer than 128 bits have arrived, the node gives error 06. Gaps between 1800 ns and 4 us may be treated either way.

After error 05 or 06 the node ignores the rest of that frame, if the partner goes on. The 100 us of quiet count from its last change.

### 5.5 Judging a complete answer

After 128 bits the node tests in this order and reports the first failure:

1. The check is wrong: error 07.
2. H0 is not the request's code plus 80, or H1 is more than 0D: error 08.
3. The coding is wrong: error 09.

Otherwise it reports the decoded payload; after an error, only the error.

## 6. Computer side

### 6.1 Command

| Byte | Content |
|---|---|
| 1 | 51 |
| 2 | CODE, 00 to 7F |
| 3 | LEN, 00 to 40 (0 to 64) |
| 4 and on | LEN payload bytes |

Command bytes have no time limit between them. An early next command waits in the queue. While command bytes wait there, 3000 us never pass without the node taking one, giving a report byte or changing a wire.

- If the node expects the first byte of a command and gets a byte other than 51, it drops that one byte and reports error 01.
- If CODE is more than 7F or LEN is more than 40, the node still takes LEN payload bytes (up to 255), drops the command and reports error 02. No frame is sent.
- An otherwise valid command whose coded payload exceeds 13 bytes gives error 03 after its last byte; no frame is sent.

### 6.2 Reports

Each command and each byte dropped with error 01 gives one report.

- Good answer: 06, CODE, LEN, then LEN decoded payload bytes. CODE is the command's CODE (without the added 80). LEN is 00 to 40.
- Error: 15, then the error number.

| Error | Meaning |
|---|---|
| 01 | byte is not the start of a command |
| 02 | CODE or LEN out of range |
| 03 | coded payload too long |
| 04 | no answer in the window |
| 05 | answer too early |
| 06 | answer ends too soon |
| 07 | wrong check |
| 08 | wrong header |
| 09 | wrong coding |

### 6.3 Report times

Byte number m of a report (the first is 1) reaches the computer no later than C + 300 us + (m − 1) × 100 us. No byte is sent before the earliest moment in this table. A byte reaches the computer when the computer has it; a tester that looks late allows 60 us more. While the computer takes no bytes, no limit of 6.1 or 6.3 runs, and C is no earlier than the moment it takes them again. F is the time of the change of bit 127 of the answer.

| Report | Earliest moment | C |
|---|---|---|
| 01, 02, 03 | the last byte concerned has arrived at the node | the later of: that arrival; the previous report's last byte reaching the computer |
| 04 | Z + 50 us | Z + 52 us |
| 05 | the early change | the early change |
| 06 | last change + 1.8 us | last change + 4 us |
| good, 07, 08, 09 | F | F |

## 7. Examples

Each line gives byte number, name, value, bits as sent, and the wire changing for each bit (D = data, S = strobe). Pairs start low.

<!--EXAMPLES-->
### Example 1: a good exchange

Bytes from the computer (13): `51 21 0A 01 02 05 05 05 05 05 B7 C0 C0`

Request frame: `21 0A 01 02 B7 05 05 B7 01 B7 C0 C0 00 00 00 E1`
Sum of bytes 0 to 14 = 990; modulo 255 = 225 = E1.

```
 0 H0    21  00100001  SSDDSSSD
 1 H1    0A  00001010  DSSSDDDD
 2 field 01  10000000  DDSSSSSS
 3 field 02  01000000  SDDSSSSS
 4 field B7  11101101  DSSDDSDD
 5 field 05  10100000  SDDDSSSS
 6 field 05  10100000  DDDDSSSS
 7 field B7  11101101  DSSDDSDD
 8 field 01  10000000  SDSSSSSS
 9 field B7  11101101  DSSDDSDD
10 field C0  00000011  DSSSSSDS
11 field C0  00000011  DSSSSSDS
12 field 00  00000000  DSSSSSSS
13 field 00  00000000  SSSSSSSS
14 field 00  00000000  SSSSSSSS
15 check E1  11100001  DSSDSSSD
Both wires are high after bit 127: strobe falls at 204800 ns, data at 205600 ns.
```

The answer's first change comes at Z + 25 us, and its payload is 22 bytes.

Answer frame: `A1 05 B7 14 00 3C 3C 00 00 00 00 00 00 00 00 EA`
Sum of bytes 0 to 14 = 489; modulo 255 = 234 = EA.

```
 0 H0    A1  10100001  DDDDSSSD
 1 H1    05  00000101  DSSSSDDD
 2 field B7  11101101  SSSDDSDD
 3 field 14  00101000  DSDDDDSS
 4 field 00  00000000  SSSSSSSS
 5 field 3C  00111100  SSDSSSDS
 6 field 3C  00111100  SSDSSSDS
 7 field 00  00000000  SSSSSSSS
 8 field 00  00000000  SSSSSSSS
 9 field 00  00000000  SSSSSSSS
10 field 00  00000000  SSSSSSSS
11 field 00  00000000  SSSSSSSS
12 field 00  00000000  SSSSSSSS
13 field 00  00000000  SSSSSSSS
14 field 00  00000000  SSSSSSSS
15 check EA  11101010  DSSDDDDD
Both wires are low after bit 127: no further change.
```

Bytes to the computer (25): `06 21 16 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 3C 3C`

### Example 2: empty request, answer with a wrong check

Bytes from the computer (3): `51 00 00`

Request frame: `00 00 00 00 00 00 00 00 00 00 00 00 00 00 00 00`
Sum of bytes 0 to 14 = 0; modulo 255 = 0 = 00.

```
 0 H0    00  00000000  SSSSSSSS
 1 H1    00  00000000  SSSSSSSS
 2 field 00  00000000  SSSSSSSS
 3 field 00  00000000  SSSSSSSS
 4 field 00  00000000  SSSSSSSS
 5 field 00  00000000  SSSSSSSS
 6 field 00  00000000  SSSSSSSS
 7 field 00  00000000  SSSSSSSS
 8 field 00  00000000  SSSSSSSS
 9 field 00  00000000  SSSSSSSS
10 field 00  00000000  SSSSSSSS
11 field 00  00000000  SSSSSSSS
12 field 00  00000000  SSSSSSSS
13 field 00  00000000  SSSSSSSS
14 field 00  00000000  SSSSSSSS
15 check 00  00000000  SSSSSSSS
Both wires are low after bit 127: no further change.
```

The answer's first change comes at Z + 12 us, and its payload is 64 bytes. The partner makes a fault: the right check is 7B, it sends 7C.

Answer frame: `80 03 B7 40 FF 00 00 00 00 00 00 00 00 00 00 7C`
Sum of bytes 0 to 14 = 633; modulo 255 = 123 = 7B.

```
 0 H0    80  10000000  DDSSSSSS
 1 H1    03  00000011  SSSSSSDS
 2 field B7  11101101  SSSDDSDD
 3 field 40  00000010  DSSSSSDD
 4 field FF  11111111  DSSSSSSS
 5 field 00  00000000  DSSSSSSS
 6 field 00  00000000  SSSSSSSS
 7 field 00  00000000  SSSSSSSS
 8 field 00  00000000  SSSSSSSS
 9 field 00  00000000  SSSSSSSS
10 field 00  00000000  SSSSSSSS
11 field 00  00000000  SSSSSSSS
12 field 00  00000000  SSSSSSSS
13 field 00  00000000  SSSSSSSS
14 field 00  00000000  SSSSSSSS
15 check 7C  01111100  SDSSSSDS
Both wires are low after bit 127: no further change.
```

Bytes to the computer (2): `15 07`
<!--END-->

## 8. Testable statements

- R1: All four wires rest low and are never released.
- R2: Each bit changes one wire; data then equals the bit.
- R3: Bit k changes k × 1600 ± 100 ns after bit 0.
- R4: A pair left high returns as section 2 says.
- R5: A frame has 128 bits.
- R6: Field bytes go low bit first, others high bit first.
- R7: Check = sum of bytes 0 to 14 modulo 255.
- R8: H1 is the coded length; unused field bytes are 00.
- R9: Runs of 3 or more become triples.
- R10: One or two B7 bytes become a triple.
- R11: Coded length above 13 gives 15 03, no frame.
- R12: CODE or LEN out of range gives 15 02, no frame.
- R13: A wrong start byte gives 15 01.
- R14: No request before 100 us of quiet.
- R15: A request starts within 1000 us of 5.1 being met.
- R16: An answer starting at Z + 10 to 50 us is received.
- R17: No change up to Z + 52 us gives 15 04.
- R18: A change after Z and before Z + 9 us gives 15 05.
- R19: A 4 us gap in an answer gives 15 06.
- R20: A wrong check gives 15 07, whatever else is wrong.
- R21: A wrong H0 or H1 gives 15 08.
- R22: A wrong coding gives 15 09.
- R23: A good answer gives 06, CODE, LEN, payload.
- R24: Report bytes keep the times of 6.3.

## Changes after the first version

- 1: 5.4: only on-time answers required.
- 2: 6.3: arrival, tester slack, held computer.
- 3: 5.1: 15 us early.
- 4: 5.1: power-up levels.
- 5: 6.1: waiting bytes.
- 6: 5.3, R18: before Z.
- 7: 2: extra changes.
- 8: 5.4: after errors.
- Review: 1: pin names.
