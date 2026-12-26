# Specification of the bus protocol "Longburst"

A **partner** sends a request frame. The **node** (the chip) answers it. The node never starts a frame.

Joined features: because the chip only answers, the fault command puts its fault into the next answer frame.

## 1. Wires and carrier

| Wire | Driven by | Read by | At rest |
|---|---|---|---|
| REQ | partner | node | released (high) |
| ANS | node | partner | released (high) |

A sender only drives its wire low or releases it.

A **burst** of n periods is n low pulses of a 36 kHz carrier. Each pulse is: drive low, then release.

Sender limits, for both sides:
- Falling edge to next falling edge inside a burst: 27.5 to 28.1 us.
- Low time of each pulse: 13.4 to 14.4 us.
- **Gap**, from the last rising edge of a burst to the first falling edge of the next burst of the same frame: 330 to 370 us. All gaps have the same nominal value, 350 us.

So after each change the sender keeps its wire steady for at least 13 us.

A receiver needs only the falling edges. A falling edge at most 40 us after the previous one belongs to the same burst. A falling edge at least 100 us after the previous one starts a new burst. Senders never make a spacing between 40 and 100 us. A burst is over when 100 us have passed after its last falling edge. Its length is the number of its falling edges. So, although senders are narrower, a good request may have up to 40 us between falling edges inside a burst and 110 us from one burst to the next. A receiver checks no gap; the next falling edge only has to come less than 1.0 ms after the last one (error 2).

## 2. Symbols

| Symbol | Sent periods | Accepted by a receiver |
|---|---|---|
| bit 0 | 12 | 10 to 14 |
| bit 1 | 24 | 22 to 26 |
| end mark | 48 | 46 to 50 |

Any other length is a wrong burst. The end mark ends the frame.

## 3. Frame

All bytes go most significant bit first, one burst per bit.

| Order | Field (request and answer alike) | Size |
|---|---|---|
| 1 | C, control | 1 byte |
| 2 | T, time count, high byte first | 2 bytes |
| 3 | D, data | 0 to 60 bytes |
| 4 | K, check | 1 byte |
| 5 | end mark | 1 burst |

So a frame has 4 to 64 bytes. The number of data bytes is the number of bytes minus 4.

**C.** In a request C is 0x00, or 0x80 for "reset the time count". Every other value is wrong. An answer repeats the C of its request.

**K.** Number the bytes before K from 0 (C is byte 0). Turn byte number i left (rotate, 8 bits) by (i mod 8) places. K is the exclusive or of all the turned bytes.

Worked example: bytes 80 FF FF 01 02. Turned by 0, 1, 2, 3, 4 places they are 80 FF FF 08 20. Their exclusive or is K = 0xA8.

## 4. Time count T

T counts whole milliseconds since the **reference event**: the last falling edge of the end mark of the latest good request with C = 0x80. Both sides count from this same edge.

- T of a frame is the whole number of ms from the reference event to the first falling edge of that frame.
- T stops at 0xFFFF and stays there.
- At power on the node's count is 0xFFFF until the first reference event.
- A request with C = 0x80 carries the partner's count from the previous reference event.
- The node does not check the T of a request. It reports it.
- The node's T may differ by 1 plus 0.1 % of the value, counted from the true time in ms or from its whole number. A value of 0xFFFF before the first reference event is exact.
- In the answer to a request with C = 0x80, T is exactly 0x0001.

## 5. Exchange and timing

The node is **idle** when it neither receives, nor answers, nor waits for quiet. Power on: the node releases ANS. It is idle at the latest 10 ms later, possibly earlier, with no answer loaded, no fault armed and T = 0xFFFF. The partner waits these 10 ms.

A request starts with a falling edge on REQ while the node is idle. A request is **good** when it has no error of section 7.

**Good request, answer loaded.** The first falling edge of the answer comes 1.2 to 1.8 ms after the last falling edge of the request's end mark. The node ignores REQ from 100 us after that request edge until 1.0 ms after the last falling edge of its answer. Then it is idle.

**Good request, no answer loaded.** The node sends nothing on ANS. It ignores REQ until 1.0 ms after the last falling edge of the request. Then it is idle.

**Wrong request.** The node sends nothing on ANS. It ignores what follows on REQ until no falling edge has come for 1.0 ms. Then it is idle and reports the error.

**Partner rules.**
- After an answer, the next request starts at least 2 ms after the answer's last falling edge.
- If no falling edge comes on ANS within 3 ms after the request's last falling edge, there is no answer. The next request then starts at least 4 ms after the request's last falling edge.
- An answer that has a wrong K, a wrong burst or no end mark (1.0 ms without a falling edge) is discarded. The partner may repeat its request under the first rule.

Whether an answer is loaded, and which fault is armed, is fixed at the first falling edge of the request.

## 6. Computer side

The node takes command bytes only while idle, each within 1.2 ms after it was sent or the node became idle; otherwise they wait in the queue. If a request starts in the middle of a command, the node keeps the part already taken and goes on when idle again. A command acts when its last byte is taken.

### Commands

| Bytes | Meaning |
|---|---|
| 41 n d1 … dn | Load answer with n data bytes, n = 0 to 60 |
| 46 k | Arm fault k, k = 0 to 3 |

**Load.** Taking the byte 41 removes any loaded answer. The new answer is loaded when the command is complete. It is used by one fault-free answer and then removed.

**Errors.** For n above 60 the node takes all n data bytes, discards them, loads nothing and replies 3F 41. For k above 3 it replies 3F 46 and leaves the armed fault as it was. Any other first byte x is taken alone and answered with 3F x.

**Faults.** A new 46 replaces the armed one.

| k | Fault in the next answer frame |
|---|---|
| 0 | none (disarms) |
| 1 | wrong check: K is sent with all 8 bits inverted |
| 2 | missing end: no end mark; the frame stops after the last bit of K |
| 3 | wrong length: the first bit of C is sent with 18 periods; all else is right |

The fault is used up by the next answer frame that the node sends. If a request gets no answer, the fault stays armed. After a faulty answer (k = 1, 2, 3) the answer stays loaded, so that the next good request gets it again, with a new C and T.

### Reports

Reports are sent whole, one after the other, in the order of their causes. Times are for the arrival of the first byte at the computer. Each later byte arrives at most 5 ms after the byte before it or after the last edge on the wires, whichever is later. The wires never wait for the computer: the answer starts 1.2 to 1.8 ms after the request also when the computer does not read. Report times hold only while it reads.

| Bytes | Meaning | Time |
|---|---|---|
| 61 n | answer loaded | 0 to 1.2 ms after C0 |
| 66 k | fault armed | 0 to 1.2 ms after C0 |
| 3F x | command error | 0 to 1.2 ms after C0 |
| 52 C TH TL n d1 … dn | good request (n data bytes) | 0.1 to 1.0 ms after the request's last falling edge |
| 4E | no answer loaded; follows the 52 report | 0.1 to 2.0 ms after the request's last falling edge |
| 53 k TH TL | answer sent with fault k and count T | 0.1 to 1.0 ms after the answer's last falling edge |
| 45 e | wrong request, error e | 1.0 to 1.5 ms after the last falling edge on REQ |

C0 is the latest of three moments: the computer has sent the last byte of the command, the node becomes idle, or the reply to the command before has arrived.

## 7. Wrong requests

| e | Error | Found |
|---|---|---|
| 1 | wrong burst length | when the burst is over, or at its 51st falling edge |
| 2 | missing end: 1.0 ms without a falling edge before an end mark | after that 1.0 ms |
| 3 | end mark after a number of bits that is not a multiple of 8 | at the end mark |
| 4 | fewer than 4 bytes, or more than 64 | at the end mark, or when a 513th bit burst is over |
| 5 | wrong K | at the end mark |
| 6 | C is neither 0x00 nor 0x80 | at the end mark |

Only one error is reported per wrong request: the first one found. Among errors found at the end mark, the lowest number wins. A wrong request leaves the loaded answer, the armed fault and the time count unchanged.

A wire that stays low gives one falling edge, hence error 1.

## 8. Testable statements

- **R1** ANS is released at power on and whenever the node sends no burst.
- **R2** The node keeps section 1's period and low times.
- **R3** Its gaps are 330 to 370 us.
- **R4** It sends 12, 24 and 48 periods for 0, 1 and end mark.
- **R5** It accepts 10 to 14, 22 to 26 and 46 to 50 periods.
- **R6** A request with a burst of 9, 15, 21, 27, 45 or 51 periods gives 45 01.
- **R7** A request without end mark gives 45 02.
- **R8** An end mark after 33 bits gives 45 03.
- **R9** 3 bytes or 65 bytes give 45 04; 4 and 64 bytes can be good.
- **R10** A wrong K gives 45 05 and no answer.
- **R11** A request with C = 0x01 and a right K gives 45 06.
- **R12** A good request is reported with its C, T and data.
- **R13** The answer starts 1.2 to 1.8 ms after the request.
- **R14** The answer carries the request's C, the loaded data and a right K.
- **R15** The answer to a request with C = 0x80 has T = 0x0001.
- **R16** Before any reference event the node's T is 0xFFFF.
- **R17** Without a loaded answer the node sends nothing and reports 52 … and 4E.
- **R18** A fault-free answer removes the loaded answer.
- **R19** Faults 1, 2, 3 change one answer as stated.
- **R20** Then the next good request gets the data fault-free.
- **R21** Command bytes sent during a frame act once idle.
- **R22** A load with n = 61 gives 3F 41 and loads nothing.

Chip tests may check an answer's T at less than example 2's distance.

## 9. Examples

Each burst is written as its number of periods.

### Example 1: first request after power on, with reset

Computer to node, and the node's replies:

- `41 02 A5 3C` gives `61 02`

Request on REQ: bytes 80 FF FF 01 02 A8

| Byte | Hex | Bits (first to last) | Burst periods |
|---|---|---|---|
| C | 80 | 10000000 | 24 12 12 12 12 12 12 12 |
| T high | FF | 11111111 | 24 24 24 24 24 24 24 24 |
| T low | FF | 11111111 | 24 24 24 24 24 24 24 24 |
| D1 | 01 | 00000001 | 12 12 12 12 12 12 12 24 |
| D2 | 02 | 00000010 | 12 12 12 12 12 12 24 12 |
| K | A8 | 10101000 | 24 12 24 12 24 12 12 12 |
| end | - | - | 48 |

The request's last falling edge is 40.77 ms after its first one (nominal times). The answer starts 1.5 ms after it.

Answer on ANS: bytes 80 00 01 A5 3C 6A

| Byte | Hex | Bits (first to last) | Burst periods |
|---|---|---|---|
| C | 80 | 10000000 | 24 12 12 12 12 12 12 12 |
| T high | 00 | 00000000 | 12 12 12 12 12 12 12 12 |
| T low | 01 | 00000001 | 12 12 12 12 12 12 12 24 |
| D1 | A5 | 10100101 | 24 12 24 12 12 24 12 24 |
| D2 | 3C | 00111100 | 12 12 24 24 24 24 12 12 |
| K | 6A | 01101010 | 12 24 24 12 24 12 24 12 |
| end | - | - | 48 |

Node to computer after the request: `52 80 FF FF 02 01 02`, then after the answer: `53 00 00 01`

The partner had no reference event yet, so it sends T = FFFF.

### Example 2: a bit of wrong length, 1234 ms after the reference event of example 1

Computer to node, and the node's replies:

- `41 01 7E` gives `61 01`
- `46 03` gives `66 03`

Request on REQ: bytes 00 04 D2 43

| Byte | Hex | Bits (first to last) | Burst periods |
|---|---|---|---|
| C | 00 | 00000000 | 12 12 12 12 12 12 12 12 |
| T high | 04 | 00000100 | 12 12 12 12 12 24 12 12 |
| T low | D2 | 11010010 | 24 24 12 24 12 12 24 12 |
| K | 43 | 01000011 | 12 24 12 12 12 12 24 24 |
| end | - | - | 48 |

The request's last falling edge is 25.39 ms after its first one (nominal times). The answer starts 1.5 ms after it.

Answer on ANS: bytes 00 04 EC 7E 48

| Byte | Hex | Bits (first to last) | Burst periods |
|---|---|---|---|
| C | 00 | 00000000 | 18 12 12 12 12 12 12 12 |
| T high | 04 | 00000100 | 12 12 12 12 12 24 12 12 |
| T low | EC | 11101100 | 24 24 24 12 24 24 12 12 |
| D1 | 7E | 01111110 | 12 24 24 24 24 24 24 12 |
| K | 48 | 01001000 | 12 24 12 12 24 12 12 12 |
| end | - | - | 48 |

Node to computer after the request: `52 00 04 D2 00`, then after the answer: `53 03 04 EC`

The request starts 1234.0 ms after the reference event. The partner discards the answer. The data 7E stays loaded and no fault is armed any more.

## Changes after the first version

- 1: Chip tests may shorten example 2's distance.
- 2: T tolerance counts from the time or its whole ms.
- 3: The node may be idle before 10 ms.
- 4: Later report bytes: at most 5 ms apart.
- 5: The answer never waits for the computer.
- 6: A queued command's reply time counts from the reply before.
- 7: The 1.0 ms limit counts between falling edges.
- 8: Receivers' spacing limits bind.
- 9: An idle node takes each command byte within 1.2 ms.
