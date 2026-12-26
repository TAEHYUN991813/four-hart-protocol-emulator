# Protocol inv_t3: SlotCall

## 1. Joins

A good response frame acknowledges the request frame. Where drawn features disagree:

- Bytes go on the wire most significant bit first, but the check takes each byte least significant bit first.
- Only the node starts exchanges, so the partner's sign of life is a bare pulse that starts nothing.
- One sequence bit cannot stay in step after the node gives up, so a reset frame precedes the next data frame.

## 2. Wires

| Wire | Driven by | How | At rest |
|---|---|---|---|
| CLK | node | high or low | high |
| FRM (frame) | node | high or low | high |
| DO (node to partner) | node | high or low | high |
| DI (partner to node) | partner | low or released | released (high) |

Logic is 3.3 V. Times without a unit are in us.

## 3. Slots and bit timing

The clock period is 1.6 us. Each byte has one 16 us slot: eight clock periods, then two periods with CLK high. Both frames use:

| Event | Time |
|---|---|
| FRM fall to first CLK fall | 2.0, limits 1.8 to 2.2 |
| CLK low, each pulse | 800 ns, limits 700 to 900 ns |
| CLK high between two pulses of one byte | 800 ns, limits 700 to 900 ns |
| CLK high from the 8th rise of a byte to the 1st fall of the next | 4.0, limits 3.8 to 4.2 |
| Last CLK rise of the frame to FRM rise | 1.6, limits 1.5 to 1.7 |

A slot has no limit of its own.

The receiver takes each bit at the CLK rise, most significant bit first.

**Request, on DO.** The node sets DO to the next bit 200 to 400 ns after each CLK fall and holds it until the next bit. After the last CLK rise of the frame, DO goes high 700 to 900 ns after that rise. The partner looks at DO from 200 ns before to 200 ns after each CLK rise. The node ignores DI during the request. DO stays high during a response.

**Response, on DI.** The partner pulls DI low (0) or releases it (1) 200 to 500 ns after each CLK fall and holds it until the next fall. It releases DI 200 to 1000 ns after FRM rises. The node looks at DI from 100 ns before to 100 ns after each CLK rise.

## 4. The call: from request to response

1. The partner pulls DI low (the call) 5 to 100 after the FRM rise of a correct request, or not at all. DI low at that rise, or falling less than 5 after it, may count as a call or not.
2. The node pulls FRM low 4 to 10 after the call's fall and clocks as in section 3.
3. The partner holds DI low until the first CLK fall, then drives bit 7 of the first byte. With no CLK fall 20 after the call began, it releases DI (by 21).
4. A fall up to 119 after the request's FRM rise is in time. With none by 121, the attempt has failed and FRM stays high. In between, either.

## 5. Frame

Request and response have the same layout, one byte per slot:

| Slot | Field | Content |
|---|---|---|
| 0 | CTL | bit 7: S, sequence bit. Bit 6: Z, reset frame. Bit 5: M, partner missed the node's sign. Bits 4 to 0: zero |
| 1 | LEN | payload bytes, 0 to 64; tells where the frame ends |
| 2 to LEN+1 | payload | in the order given |
| LEN+2 | CHK high | bits 7 to 4 zero; bits 3 to 0 are check bits 11 to 8 |
| LEN+3 | CHK low | check bits 7 to 0 |

In a request M is 0. A reset frame has CTL = 40 hex and LEN = 0. A data frame has Z = 0. A response repeats the S and Z of its request. The response to a reset frame has LEN = 0.

## 6. Check

A 12-bit cyclic redundancy check over CTL, LEN and payload:

- polynomial 0x86D (x^12 not written), register starts at 0xFFF;
- bytes in frame order, bit 0 first;
- for each bit b: t = (register bit 11) XOR b; shift left, keep 12 bits; if t is 1, XOR with 0x86D;
- no final reversal or inversion.

Worked example: the bytes 00 02 48 69 give the value 0x4A8, sent as 04 A8.

## 7. Exchanges, sequence bit and resending

**Node state.** The node has a flag "in step", false at power-up, and a sequence bit S.

**Start.** A command's first FRM fall comes no earlier than the arrival of its last byte, the end of the previous command's last attempt, 100 after the previous FRM rise and 5 after the end of a node sign. It comes no later than 200 after the latest of: that arrival, 100 after the previous FRM rise, and the arrival of every report still due.

**Reset.** If "in step" is false, the node first sends a reset frame. After its good response the node sets "in step" and S = 0; the data frame's FRM fall comes 100 to 300 after that response's FRM rise. If all attempts of the reset fail, the command is dropped.

**Attempts.** Each frame is sent at most four times, with identical bytes. An attempt fails at moment F: the section 4 deadline if no call came, or the FRM rise of a wrong response. The next attempt's FRM fall comes 100 to 200 after F.

**Judging a response**, in this order:

1. LEN above 64: the node stops after slot 1, raising FRM with the usual end timing. Cause 03.
2. Check value wrong, including CHK high bits 7 to 4 not zero: cause 02.
3. S or Z differ from the request, bits 4 to 0 not zero, or a reset response with LEN not 0: cause 03.

No call is cause 01.

**Success.** After a good response to a data frame, S is inverted. After a frame's fourth failed attempt, the node sets "in step" to false and reports that attempt's cause.

**Partner rules.** The partner judges a request at its FRM rise. It does not call and changes nothing if: LEN is above 64; the check or CHK high bits 7 to 4 are wrong; CTL bits 5 to 0 are not zero; a reset has S = 1 or LEN not 0; FRM rose before the 8th CLK rise of the last slot; FRM is still low 10 after that rise, or another CLK fall came; or CLK stayed high over 20 inside the frame. For a correct request:

- **Reset frame:** forget the remembered S; send a reset response.
- **Data frame with the remembered S:** a repeat. Send the stored response again, byte for byte, and hand nothing on.
- **Other data frame:** hand the payload to the application once, remember S, store and send a response with up to 64 of its bytes.

At power-up the partner remembers no S.

## 8. Signs of life

A sign is a low pulse of 4.0 (limits 3.6 to 4.4) wholly inside an FRM-high time, on DO from the node and DI from the partner. A receiver must count 3.6 to 4.4 and must not count below 2 or above 8.

**Node.** An exchange runs from a command's first FRM fall until its last attempt ends. While none is running, a sign starts 1000 (limits 950 to 1050) after the later of the last FRM rise and the start of the node's previous sign. Power-up, when the node's program starts, takes the place of both. A sign due while a complete command waits may go first, or the frame may, dropping the sign. An incomplete command does not stop signs.

**Partner.** A sign starts 500 (450 to 550) after the latest FRM rise or end of a node sign. If neither has happened since the partner's previous sign, the next one starts 1000 (950 to 1050) after that sign's start; this also applies from power-up. The partner starts no sign while FRM is low.

**Missing sign.** Each side has a timer that advances only while FRM is high. It starts at zero at power-up.

- Node: the timer returns to zero at the end of each counted partner sign and at the FRM rise of each good response. When it reaches 3500 (3400 to 3600), the node reports 4C.
- Partner: the timer returns to zero at the end of each counted node sign and at the FRM rise of each correct request. When it reaches 3500 (3400 to 3600), the partner notes a miss. The next response it newly builds (also a reset response) has M = 1, and the note is then cleared. A repeated response keeps its old M.

Each timer reports once; it can report again only after it has returned to zero. Exchanges go on as usual.

## 9. Computer side

**Command** (only one):

| Bytes | Meaning |
|---|---|
| 53, n, then n bytes | send these n bytes (0 to 64) to the partner |

If n is above 64, the node discards the n bytes and reports 42. A first byte other than 53 is discarded alone and reported with 42. Neither touches the wires.

**Reports:**

| Bytes | Meaning | Cause moment |
|---|---|---|
| 52, n, then n bytes | success; the response payload | FRM rise of the good data response |
| 46, c | command failed; c = 01, 02 or 03 | F of the fourth attempt |
| 4D | a good response had M = 1 | FRM rise of that response |
| 4C | partner's sign is missing | the node's timer reaches 3500 |
| 42 | bad command | arrival of the last byte of the bad command |

The node hands over each whole report within 1000 after its cause; the way to the computer comes on top. While the computer does not read, the 1000 wait; signs and timers go on, and exchanges may. A report's bytes stay together. Reports other than 4C come in cause order, 4D before its response's 52. When an exchange's 52 or 46 and a 42 have the same cause moment, the 52 or 46 goes first. A successful reset is otherwise not reported.

A byte has arrived when it reaches the chip. The node may take bytes at any speed that keeps section 7's start limits. The node takes commands one by one in the order they came, and a bad command's cause is no earlier than the end of the exchange of the command before it.

## 10. Examples

### Example 1: first command after power-up

Computer to node: `53 02 48 69`. The node is not in step, so it resets first.

Reset request, on DO, 4 slots:

```
slot  field     hex  bits (first sent at left)
0     CTL       40   0 1 0 0 0 0 0 0
1     LEN       00   0 0 0 0 0 0 0 0
2     CHK high  07   0 0 0 0 0 1 1 1
3     CHK low   48   0 1 0 0 1 0 0 0
```

The partner calls. The node pulls FRM low and clocks:

Reset response, on DI, 4 slots:

```
slot  field     hex  bits (first sent at left)
0     CTL       40   0 1 0 0 0 0 0 0
1     LEN       00   0 0 0 0 0 0 0 0
2     CHK high  07   0 0 0 0 0 1 1 1
3     CHK low   48   0 1 0 0 1 0 0 0
```

The node is now in step with S = 0 and, 100 to 300 later, sends:

Data request, on DO, 6 slots:

```
slot  field     hex  bits (first sent at left)
0     CTL       00   0 0 0 0 0 0 0 0
1     LEN       02   0 0 0 0 0 0 1 0
2     data 0    48   0 1 0 0 1 0 0 0
3     data 1    69   0 1 1 0 1 0 0 1
4     CHK high  04   0 0 0 0 0 1 0 0
5     CHK low   A8   1 0 1 0 1 0 0 0
```

The partner hands `48 69` to its application, which answers `4F 4B`. It calls:

Data response, on DI, 6 slots:

```
slot  field     hex  bits (first sent at left)
0     CTL       00   0 0 0 0 0 0 0 0
1     LEN       02   0 0 0 0 0 0 1 0
2     data 0    4F   0 1 0 0 1 1 1 1
3     data 1    4B   0 1 0 0 1 0 1 1
4     CHK high  08   0 0 0 0 1 0 0 0
5     CHK low   08   0 0 0 0 1 0 0 0
```

Node to computer: `52 02 4F 4B`. S becomes 1.

### Example 2: a damaged response, and a missed sign

This follows example 1. The partner has noted that the node's sign was missing. Computer to node: `53 01 A5`.

Request, on DO, 5 slots:

```
slot  field     hex  bits (first sent at left)
0     CTL       80   1 0 0 0 0 0 0 0
1     LEN       01   0 0 0 0 0 0 0 1
2     data 0    A5   1 0 1 0 0 1 0 1
3     CHK high  0C   0 0 0 0 1 1 0 0
4     CHK low   B5   1 0 1 1 0 1 0 1
```

The partner calls and sends its response, but noise changes one bit of slot 2 (`3C` arrives as `38`). What the node reads:

Damaged response, on DI, 5 slots:

```
slot  field     hex  bits (first sent at left)
0     CTL       A0   1 0 1 0 0 0 0 0
1     LEN       01   0 0 0 0 0 0 0 1
2     data 0    38   0 0 1 1 1 0 0 0
3     CHK high  03   0 0 0 0 0 0 1 1
4     CHK low   AD   1 0 1 0 1 1 0 1
```

The check over `A0 01 38` is 0x2B6, not 0x3AD, so this is cause 02. 100 to 200 after that FRM rise the node sends the same request again:

Repeated request, on DO, 5 slots:

```
slot  field     hex  bits (first sent at left)
0     CTL       80   1 0 0 0 0 0 0 0
1     LEN       01   0 0 0 0 0 0 0 1
2     data 0    A5   1 0 1 0 0 1 0 1
3     CHK high  0C   0 0 0 0 1 1 0 0
4     CHK low   B5   1 0 1 1 0 1 0 1
```

The partner sees S = 1 again: it hands nothing on, calls, and repeats its stored response:

Response, on DI, 5 slots:

```
slot  field     hex  bits (first sent at left)
0     CTL       A0   1 0 1 0 0 0 0 0
1     LEN       01   0 0 0 0 0 0 0 1
2     data 0    3C   0 0 1 1 1 1 0 0
3     CHK high  03   0 0 0 0 0 0 1 1
4     CHK low   AD   1 0 1 0 1 1 0 1
```

Node to computer: `4D`, then `52 01 3C`. S becomes 0.

## 11. Testable statements

- R1: At rest CLK, FRM and DO are high, DI released.
- R2: Both frames meet the timing of section 3.
- R3: Each byte takes a 16 us slot, high bit first.
- R4: A frame has LEN+4 slots.
- R5: The check matches section 6.
- R6: After power-up a reset frame precedes the first data.
- R7: S is 0 after a reset and alternates per success.
- R8: FRM falls 4 to 10 after a timely call.
- R9: Without a call, resending starts 100 to 200 after the deadline.
- R10: A wrong check brings an identical request.
- R11: No frame is sent over four times.
- R12: Four failures give 46 and the fourth cause.
- R13: The command after a failure starts with a reset.
- R14: LEN above 64 ends the response after two slots, cause 03.
- R15: A wrong S or Z is cause 03.
- R16: Success gives 52, n, payload.
- R17: n above 64 gives 42 and no frame.
- R18: An idle node pulses DO every 1000.
- R19: With DI silent and no commands, 4C comes once, 3400 to 4600 after the timer's last zero.
- R20: M = 1 gives 4D before 52.
- R21: A repeated data frame is delivered once and answered identically.
- R22: A wrong request gets no call.

## Changes after the first version

- 1: No slot limit.
- 2: DO high in responses.
- 3: Commands await the last attempt.
- 4: Power-up defined.
- 5: Arrival and waiting commands defined.
- 6: Report time pauses.
- 7: Link time excluded.
- 8: Report order.
- 9: Byte speed.
- 10: Early call optional.
- 11: Sign or frame first.
- Section 9: commands are taken in order; a bad command's cause waits for the preceding exchange.
- Section 9: at the same cause moment, 52 or 46 goes before 42.
