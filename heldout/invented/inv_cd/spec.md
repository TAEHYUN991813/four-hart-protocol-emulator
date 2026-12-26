# Protocol inv_cd

A **node** (the chip) starts every exchange with a **partner**: request frame and, if accepted, answer frame, both clocked by the node.

## 1. Wires and levels

| Wire | Driven by | At rest |
|---|---|---|
| CLK | node only, always driven high or low | high |
| DATA | either side, driven low or released, never driven high | released (high) |

"Idle" means both high. "Fall" and "rise" are CLK edges.

## 2. Clock

Each bit is one clock pulse:

* CLK low: 1250 ns +/- 100 ns.
* Fall to next fall inside a frame: 2500 ns +/- 100 ns.
* There are no gaps between bytes.

Only faults 02 and 03 differ from this.

The receiver takes DATA at the fall.

## 3. Bytes, frame, end

A byte is 9 bits: data bits 0 to 7 (**least significant first**), then parity, the exclusive or of the 8 data bits as sent, so 9 bits hold evenly many ones.

Both frames have these fields, in order:

| Field | Size | Content |
|---|---|---|
| HDR | 1 byte | bits 0 to 6: start value of the shift register; bit 7: 0 in a request, 1 in an answer |
| LEN | 1 byte | number of payload bytes, 0 to 64 |
| PAYLOAD | LEN bytes | mixed (section 4), first byte first |
| CHK | 1 byte | exclusive or of HDR, LEN and all PAYLOAD bytes as sent (mixed) |

A frame **ends** when the wires have been idle for 10 us after the last rise of the frame.

Worked check (hex): HDR=93, LEN=01, PAYLOAD=7C on the wire give CHK = 93 xor 01 xor 7C = EE. EE has six ones, so its parity bit is 0.

## 4. Mixing

A shift register has stages 1 to 7. Before each frame's first payload bit, HDR bits 0 to 6 are loaded into stages 1 to 7, in that order. For each payload bit, in wire order:

1. wire bit = data bit xor stage 7;
2. new = stage 7 xor stage 4;
3. every stage moves up by one (6 into 7, ..., 1 into 2) and new goes into stage 1.

The register runs on across payload bytes. HDR, LEN, CHK and parity are not mixed and do not step it. Start value 0 leaves the payload unchanged.

## 5. Request frame (node sends)

Let F be a bit's fall. The node sets DATA for that bit 625 ns +/- 100 ns before F (no change if the level is already right). DATA is steady at least from F - 500 ns to F + 1500 ns; the partner looks then. CLK stays high from rest until the first fall.

Let **R** be the last rise of the request. The node releases DATA at R + 625 ns +/- 100 ns (if it was low).

The partner accepts a request only if all of these hold:

* HDR bit 7 is 0 and LEN is at most 64;
* the number of clock pulses is exactly 9 x (LEN + 3);
* every parity bit and CHK are right;
* every fall-to-fall time is normal (the partner accepts 2.4 to 2.6 us and rejects 2.0 us or less, or 3.0 us or more);
* CLK was never low for 5 us or more.

Else it leaves DATA released. After a damaged frame it waits for 10 us of idle before reading a new one.

## 6. Ready signal and answer frame

For an accepted request the partner pulls DATA low ("ready") at a time from R + 15 us to R + 100 us. It never pulls it outside this range, so DATA low before R + 15 us is undefined and untested.

The node watches DATA from R + 10 us. A fall of DATA up to R + 100 us must be taken as ready. No fall by R + 120 us: no answer. (100 to 120 us is unused and untested.) A later ready is ignored; no clock.

The node's first answer fall is 5 to 20 us after DATA fell. This **turn pulse** carries no bit. The partner keeps DATA low through it. Without a fall, the partner releases DATA 50 to 60 us after pulling it.

The partner sets each answer bit 300 to 700 ns after the rise of the pulse before it (bit 0: the turn pulse). So DATA is steady from 300 ns before each bit's fall to 300 ns after the following rise; the node looks at the fall. After the rise of the last pulse the partner releases DATA, 300 to 700 ns after it, and leaves it released (also if the node stops early: at the latest 10 us after the last rise). The node keeps DATA released during the whole answer.

The node gives, timed as in section 2:

* 1 turn pulse, then
* 9 pulses for HDR, 9 for LEN, 9 x n for the payload, 9 for CHK.

n = LEN as received if it is 0 to 64, else n = 0 (so 28 pulses in all). The node uses LEN even if its parity bit is wrong. No other error stops the answer early.

Let **S** be the last rise of the answer. The node looks at DATA once between S + 5 us and S + 9.5 us. Low means missing end. A correct partner keeps DATA high from S + 700 ns to at least S + 10 us.

## 7. Errors in the answer

Only the first that applies is reported:

1. LEN above 64 (status 02);
2. a wrong parity bit in any answer byte (03);
3. CHK wrong (04);
4. HDR bit 7 is 0 (05);
5. missing end (06).

Errors carry no payload. No request is repeated.

## 8. Faulty request on command

Command 02 sends a request with one fault.

| Fault | Name | What the node does |
|---|---|---|
| 01 | wrong check | sends CHK xor 01, with the parity bit that fits the sent byte |
| 02 | missing end | after the last fall keeps CLK low for 40 us +/- 1 us instead of 1.25 us; DATA keeps the last bit. Then CLK rises; this rise is R, and DATA is released as in section 5 |
| 03 | wrong bit length | the first pulse (HDR bit 0) is low for 2500 ns +/- 100 ns, so the first fall-to-fall time is 3750 ns +/- 100 ns |

A correct partner gives no ready. The node watches DATA with the times of section 6. No ready by R + 120 us: status 07. DATA falls by R + 100 us: the node gives **no** clock and reports status 08 (the partner releases DATA by itself).

## 9. When a request may start

At power-up (start of the node's program) the node drives CLK high and releases DATA. Power-up counts as a rise: no change for 200 us.

The line is **free** when both wires have been high for 50 us unbroken and 200 us have passed since the last rise. The node starts a request (its first DATA change or fall) only when it has the whole command and the line is free. While DATA stays low it waits without limit or report.

The node takes a new command only after handing over the previous report, not waiting for its arrival. Early commands wait in order. The request starts at the latest 500 us after the last of these: the last command byte reaches the node; the previous report has fully reached the computer; the line is free.

## 10. Computer side

Commands:

| Bytes | Meaning |
|---|---|
| 01, SEED, LEN, then LEN data bytes | exchange |
| 02, FAULT, SEED, LEN, then LEN data bytes | faulty request |

SEED is 00 to 7F; HDR = SEED. LEN is 00 to 40. FAULT is 01, 02 or 03. Data is unmixed.

**Bad command:** a first byte other than 01 or 02 is taken alone and answered with status 09. With a first byte 01 or 02 but a wrong FAULT, SEED or LEN, the node still takes all fields and as many data bytes as LEN says (even above 64), then reports 09. No wire changes, and 09 ignores the line.

Before the frame, the node waits without limit for missing command bytes.

Reports (one per command):

| Bytes | Meaning | First byte reaches the computer |
|---|---|---|
| 00, LEN, LEN unmixed bytes | good answer | S + 10 us to S + 300 us |
| 01 | no answer | R + 100 us to R + 400 us |
| 02 to 06 | error of section 7 | S + 5 us to S + 300 us |
| 07 | fault sent, no ready | R + 100 us to R + 400 us |
| 08 | faulty request got ready | from the DATA fall to 300 us after it |
| 09 | bad command | from the last command byte reaching the node to 300 us after that or, if later, after the previous report reached the computer |

These are arrival times. The whole report arrives within 5 ms after its first byte.

## 11. Testable statements

* R1. Rest levels and 200 us of quiet after power-up.
* R2. The node never drives DATA high.
* R3. Request pulse times of section 2.
* R4. Request DATA times of section 5.
* R5. Least significant bit first, then even parity.
* R6. HDR = SEED; CHK is the xor of the sent bytes.
* R7. Only payload is mixed; the register restarts from HDR in every frame.
* R8. DATA left low by the last bit is released at R + 625 +/- 100 ns.
* R9. A ready in time gets a turn pulse 5 to 20 us after it.
* R10. No ready by R + 120 us: no clock, report 01.
* R11. The node clocks 1 + 9 x (n + 3) answer pulses, timed as in section 2, DATA released.
* R12. A good answer is reported as 00, LEN, unmixed payload.
* R13. Answer LEN above 64: 28 pulses, report 02.
* R14. Wrong parity: report 03, even if CHK is wrong too.
* R15. Right parity, wrong CHK: 04.
* R16. Answer HDR bit 7 = 0: 05.
* R17. DATA low at the end check: 06.
* R18. Fault 01 changes only CHK bit 0 and its parity bit.
* R19. Fault 02 holds the last pulse low 40 +/- 1 us.
* R20. Fault 03 holds the first pulse low 2500 +/- 100 ns.
* R21. After a faulty request: 07 without ready, 08 with ready, never an answer clock.
* R22. A bad command gives 09 and no wire change.
* R23. No request starts before the line is free.
* R24. Early commands run in order and none is lost.

## 12. Examples

Bits are in wire order: data bits 0 to 7, a space, parity.

### Example 1: good exchange

Computer to node: `01 5A 02 48 69`

Request, 45 pulses:

| Field | Byte on wire | Bits on wire |
|---|---|---|
| HDR | 5A | 01011010 0 |
| LEN | 02 | 01000000 1 |
| PAYLOAD 0 | 65 (data 48) | 10100110 0 |
| PAYLOAD 1 | 3D (data 69) | 10111100 1 |
| CHK | 00 | 00000000 0 |

The partner gives ready. Answer: one turn pulse (no bit), then these 36 pulses (37 in all):

| Field | Byte on wire | Bits on wire |
|---|---|---|
| HDR | 93 | 11001001 0 |
| LEN | 01 | 10000000 1 |
| PAYLOAD 0 | C1 (data A5) | 10000011 1 |
| CHK | 53 | 11001010 0 |

Node to computer: `00 01 A5`

### Example 2: request with a wrong check

Computer to node: `02 01 7F 01 00`

Request, 36 pulses (the right CHK would be 01):

| Field | Byte on wire | Bits on wire |
|---|---|---|
| HDR | 7F | 11111110 1 |
| LEN | 01 | 10000000 1 |
| PAYLOAD 0 | 7F (data 00) | 11111110 1 |
| CHK | 00 | 00000000 0 |

The partner gives no ready. There is no answer frame.

Node to computer: `07`

## Changes after the first version

* Q1: early bad command: 300 us count also from the previous report.
* Q2: report times are arrivals.
* Q3: power-up defined.
* Q4: next command after hand-over.
* Q5: early DATA low undefined.
* Q6: R11 widened.
* Review 5: 09 ignores the line.
* All: wording shortened.
