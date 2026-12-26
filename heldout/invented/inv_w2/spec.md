# Slowtail: a two-wire request and answer protocol

The **partner** starts every exchange with a request; the **node** (the chip) returns one answer. The **computer** behind the node loads the answer data and receives reports.

Numbers written 0x.. are hexadecimal.

## 1. Wires

| Wire | Driven by | Level at rest |
|---|---|---|
| P2N | partner, always (push-pull) | high |
| N2P | node, always (push-pull) | high |

Both use 3.3 V logic. No wire is ever released.

## 2. Bits and their timing

A bit occupies a **cell**. In the first half of the cell the wire has the inverse of the bit; in the second half it has the bit. So every cell has a **middle change**: rising means 1, falling means 0. Neighbouring cells may also need a change at their border.

Header cells last 800 ns. All later cells (payload and check) last 1600 ns. This joins "800 ns per bit" with "payload at another speed"; faster would leave no margin above 200 ns.

A frame starts with a **start bit** of value 0, in an 800 ns cell. So the first visible change of a frame is its falling middle change. The data bits follow with no gap.

If the last bit is 0, the sender makes one more rising change, the **return**, exactly at the end of its cell. If it is 1, there is none.

Change times for both sides, from the sender's previous middle change, ±60 ns:

| Where | Border change or return | Next middle change |
|---|---|---|
| inside the header (start bit included) | 400 ns | 800 ns |
| from the last header bit to the first later bit | 400 ns | 1200 ns |
| inside payload and check | 800 ns | 1600 ns |
| after the last cell | 400 ns after a header cell, else 800 ns (return) | none |

The receiver tells the two kinds apart by time since the last middle change. A change sooner than 600 ns (header), 800 ns (first bit after the header) or 1200 ns (later) is a border change or return and carries no data; a later one is the next middle change. After a middle change the receiver finds the level steady for at least 340 ns in the header and 740 ns afterwards. No test sends changes inside a frame outside these limits.

**End of frame:** the wire of the frame has not changed for 4 us. A faulty sender that left it low raises it no sooner than 100 us after its last change.

## 3. Frame

Both directions use this layout. Every byte goes least significant bit first.

| Order | Field | Bytes | Speed |
|---|---|---|---|
| 1 | start bit 0 | (1 bit) | 800 ns |
| 2 | kind | 1 | 800 ns |
| 3 | count, low byte then high byte | 2 | 800 ns |
| 4 | payload | 0 to 24 | 1600 ns |
| 5 | check | 1 | 1600 ns |

The payload length is the number of bytes after the start bit, minus 4. The 24-byte limit keeps the node's stored bytes below 64.

Kind of a request: 0x00 (ordinary) or 0x01 (reset the count). Kind of an answer: 0x80 (no data was loaded; payload empty) or 0x81 (the payload is the loaded data, which may be empty). Any other request kind is wrong.

**Check:** number the bytes before the check from 0 (kind is 0, count low is 1, count high is 2, first payload byte is 3). Rotate byte number i left, within 8 bits, by the remainder of i divided by 8. The check is the exclusive or of all rotated bytes.

Worked example: bytes 0x01 0xFF 0xFF 0x10. Rotated by 0, 1, 2, 3 places they are 0x01, 0xFF, 0xFF, 0x80. The check is 0x81.

## 4. The count

The count is a 16-bit number of whole 100 us steps (rounded down) from the zero point to the start change (first falling change) of the request of the running exchange. Values from 65535 (0xFFFF) upward are sent as 0xFFFF and stay there until a reset. With no zero point yet, the count is 0xFFFF.

- A **good request** is one with no fault from section 6.
- Node: the start change of each good request of kind 0x01 becomes its new zero point, for later requests. The count of that request and of its answer is still measured from the old zero point.
- The answer carries the node's count, not a copy of the partner's.
- The node's count may differ by 1 step plus one thousandth of the elapsed time from that time in steps, whether taken exactly (123.4) or rounded down (123).
- The answer and report 0x90 carry the same node's count.
- Partner: it counts the same way, but moves its zero point only when it receives a good answer to its kind 0x01 request.
- The node does not compare the two counts.

## 5. An exchange

1. The partner sends a request.
2. At its end the node judges it.
3. For a good request, the node's answer makes its start change no earlier than 8 us and no later than 20 us after the last change of the request.
4. The node does not look at P2N from the end of a good request until 4 us after the last change of its answer. After that, and after any bad frame, and after its own start, it accepts a new start bit only once P2N has been high and unchanged for 4 us.

The partner looks at N2P from its own last change. If no change arrives within 30 us, the answer is lost. The partner also discards an answer with a wrong check or wrong layout. The node never repeats an answer. The partner starts a new request no sooner than 5 ms after the last change on either wire, and its first one no sooner than 10 ms after the node's start. Tests too.

**Loaded data** is used once: the answer to a good request takes the data held at the request's start change, and then nothing is held, even if the answer was lost.

## 6. Wrong frames

The node sends no answer to a bad frame, does not move its zero point, keeps its loaded data, and reports one code. A **data bit** is a middle change after the start bit.

| Code | Fault | When found |
|---|---|---|
| 0x02 | too long: a 225th data bit arrives | at that bit |
| 0x05 | missing end: P2N is low at the end of frame | end of frame |
| 0x01 | wrong length: fewer than 32 data bits, or not a multiple of 8 | end of frame |
| 0x03 | wrong check | end of frame |
| 0x04 | wrong kind | end of frame |

Code 0x02 is reported without waiting for the end, and nothing else is reported for that frame. Otherwise the first matching row in the order 0x05, 0x01, 0x03, 0x04 is reported.

A start bit with no data is code 0x01.

## 7. Computer side

The computer takes report bytes at 10,000 per second or more. It may send command bytes slowly and early. The node takes command bytes only between exchanges, never from a request's start change to its answer's last change (for a bad frame: to its end); they wait in the queue. Between exchanges the node takes a waiting byte within 5 ms, and always soon enough for the report times below. It needs no computer byte during a frame.

**Load data:** 0x01, N, then N data bytes (N is 0 to 24). When the node takes N, it drops any data it held. When it has taken the last byte (N itself if N is 0), it holds the new data and reports 0x81, N.

A request starting before the computer has received 0x81 may be answered so: if the whole load had reached the node before the start change, with old data, new data or none; if only part had, old or none; if nothing had, old. Never with a part of a load.

Wrong commands:

- N above 24: report 0xE1, N. No data bytes are read for it; the next byte is a new command. Held data stays.
- A first byte other than 0x01: report 0xE0, that byte. The next byte is a new command.

An incomplete command waits for its bytes without time limit.

Reports:

| Bytes | Meaning |
|---|---|
| 0x81, N | data of N bytes is held |
| 0x90, K, PL, PH, NL, NH, U, N, then N bytes | good request: its kind K, partner's count (PL low, PH high), node's count (NL, NH), U = 1 if loaded data went into the answer else 0, request payload length N, payload |
| 0xE0, B | unknown command byte B |
| 0xE1, N | load length N too large |
| 0xE2, C | bad frame, code C |

Report times. "First byte by" and "last byte by" mean arrival at the computer.

| Report | Earliest start | First byte by | Last byte by |
|---|---|---|---|
| 0x81, 0xE0, 0xE1 | when the causing command byte reaches the node | 300 us after that byte reaches the node (see below) | 5 ms after the same moment |
| 0x90 | end of the request | 300 us after the answer's last change | 5 ms after that change |
| 0xE2, codes other than 0x02 | end of the bad frame | 300 us after its last change | 5 ms after that change |
| 0xE2, 0x02 | the 225th data bit | 300 us after that bit | 5 ms after that bit |

If an exchange is running when that byte arrives, or starts before the first byte is due, both times count from its end.

Reports are never mixed, and follow the order of their causes. A command's report is caused when the node takes its last byte, so a command held back by an exchange is reported after that exchange's report. If the previous report is still going out, both "by" times count from its last byte, when that is later.

At the node's start no data is held and no report is sent.

## 8. Testable statements

- R1: N2P is high from start and while not answering.
- R2: Node changes follow section 2 within 60 ns.
- R3: Requests within those limits are decoded.
- R4: Answer headers use 800 ns cells, the rest 1600 ns.
- R5: Only an answer ending in 0 has a return, 800 ns after its last middle change.
- R6: A good request gets exactly one answer, starting 8 to 20 us after its last change.
- R7: The answer's check follows section 3.
- R8: After 0x81, the next good request gets kind 0x81 and exactly the loaded bytes.
- R9: Without a new load, the next gets 0x80 and no payload.
- R10: Before the first good kind 0x01 request, the count is 0xFFFF.
- R11: Later counts run from its start change (section 4).
- R12: A kind 0x01 request is answered with the count from the earlier zero point.
- R13: A wrong check gets no answer and 0xE2, 0x03.
- R14: A bad kind 0x01 frame keeps the zero point.
- R15: A bad frame keeps loaded data.
- R16: A wire left low gives 0xE2, 0x05.
- R17: 25 payload bytes get no answer and one 0xE2, 0x02.
- R18: A data bit count not a multiple of 8 gives 0xE2, 0x01.
- R19: Kind 0x02 with a right check gives 0xE2, 0x04.
- R20: A 24-byte payload is reported complete and in order.
- R21: N = 25 gives 0xE1, 0x19; held data stays.
- R22: Command bytes sent during an exchange are acted on after it.

## 9. Examples

Times are in ns, with the start change of that frame at 0. "Bits" are in the order sent. The first data cell begins at 400.

### Example 1: first reset request

The node has just started. The computer loads two bytes. The partner, with no zero point, sends kind 0x01 with three bytes.

Computer to node: 01 02 5A C3

Node to computer: 81 02

Request on P2N:

| Field | Byte | Bits | Cell (ns) | First cell begins |
|---|---|---|---|---|
| start bit | - | 0 | 800 | -400 |
| kind | 01 | 10000000 | 800 | 400 |
| count low | FF | 11111111 | 800 | 6800 |
| count high | FF | 11111111 | 800 | 13200 |
| payload 0 | 10 | 00001000 | 1600 | 19600 |
| payload 1 | 20 | 00000100 | 1600 | 32400 |
| payload 2 | 30 | 00001100 | 1600 | 45200 |
| check | 85 | 10100001 | 1600 | 58000 |

Bytes: 01 FF FF 10 20 30 85. Changes: 98. Last change at 70000 (middle change, no return). First five changes: 0 fall, 800 rise, 1600 fall, 2000 rise, 2400 fall.

Answer on N2P (its start change comes 78000 to 90000 on the request's time scale):

| Field | Byte | Bits | Cell (ns) | First cell begins |
|---|---|---|---|---|
| start bit | - | 0 | 800 | -400 |
| kind | 81 | 10000001 | 800 | 400 |
| count low | FF | 11111111 | 800 | 6800 |
| count high | FF | 11111111 | 800 | 13200 |
| payload 0 | 5A | 01011010 | 1600 | 19600 |
| payload 1 | C3 | 11000011 | 1600 | 32400 |
| check | 6F | 11110110 | 1600 | 45200 |

Bytes: 81 FF FF 5A C3 6F. Changes: 82. Last change at 58000 (return). First five changes: 0 fall, 800 rise, 1600 fall, 2000 rise, 2400 fall.

Node to computer: 90 01 FF FF FF FF 01 03 10 20 30

### Example 2: ordinary request 12.34 ms later

This request starts 12.34 ms after the start change of Example 1, so both counts are 123 (0x007B). The computer has loaded empty data.

Computer to node: 01 00

Node to computer: 81 00

Request on P2N:

| Field | Byte | Bits | Cell (ns) | First cell begins |
|---|---|---|---|---|
| start bit | - | 0 | 800 | -400 |
| kind | 00 | 00000000 | 800 | 400 |
| count low | 7B | 11011110 | 800 | 6800 |
| count high | 00 | 00000000 | 800 | 13200 |
| payload 0 | A7 | 11100101 | 1600 | 19600 |
| check | CB | 11010011 | 1600 | 32400 |

Bytes: 00 7B 00 A7 CB. Changes: 68. Last change at 44400 (middle change, no return). First five changes: 0 fall, 400 rise, 800 fall, 1200 rise, 1600 fall.

Answer on N2P (its start change comes 52400 to 64400 on the request's time scale):

| Field | Byte | Bits | Cell (ns) | First cell begins |
|---|---|---|---|---|
| start bit | - | 0 | 800 | -400 |
| kind | 81 | 10000001 | 800 | 400 |
| count low | 7B | 11011110 | 800 | 6800 |
| count high | 00 | 00000000 | 800 | 13200 |
| check | 77 | 11101110 | 1600 | 19600 |

Bytes: 81 7B 00 77. Changes: 56. Last change at 32400 (return). First five changes: 0 fall, 800 rise, 1600 fall, 2000 rise, 2400 fall.

Node to computer: 90 00 7B 00 7B 00 01 01 A7

## Changes after the first version

- 1: pauses unchanged, kept in tests.
- 2: steadiness applies after middle changes.
- 3: header-cell return is 400 ns.
- 4: low wire raised after 100 us or more.
- 5: held-back command reports come last.
- 6: waiting report's times count from previous report.
- 7: both readings of elapsed time pass.
- 8: answer and report counts equal.
- 9: allowed data depends on what reached the node.
- 10: no change; report times include the byte's travel.
- 11: the 5 ms never loosens report times.
- 12: a meeting exchange moves report times to its end.
- Review: command bytes taken within 5 ms.
