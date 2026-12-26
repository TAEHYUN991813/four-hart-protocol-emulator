# FourDrop: a request and reply bus

A **partner** sends requests. The **node** answers each with a reply. The node never starts an exchange.

How features that did not fit were joined:

- A byte and its parity bit are nine bits, so the ninth bit travels in a fifth pulse whose upper bit is always 0.
- The fifth wire acknowledges only pulses; frames are acknowledged separately, a request by the reply and a reply by an acknowledge frame.
- Since the node only answers, the partner repeats a request that got no reply, and the node repeats only its reply.

## 1. Wires

Five wires: D0, D1, D2, D3 and A. Both sides only drive a wire low or release it; neither drives high. At rest all five are released (high). The side sending a frame (**sender**) drives D0 to D3. The other side (**receiver**) drives A.

## 2. One pulse

Each pulse carries two bits. Pulling wire Dk low means the value k (k = 0 to 3).

| Step | Who | Change | Time, earliest to latest |
|---|---|---|---|
| 1 | sender | Dk low | see below |
| 2 | receiver | A low | 0.5 to 10 us after step 1 |
| 3 | sender | Dk released | 0.5 to 10 us after step 2 |
| 4 | receiver | A released | 0.5 to 10 us after step 3 |

The next step 1 of the same frame comes 0.5 to 20 us after step 4, and at least 2 us after the previous step 1.

The sender holds Dk low, and all other D wires released, until it has seen A low. The receiver reads the D wires between step 1 and step 2. It holds A low until it has seen Dk released.

## 3. Frames

A frame is: header byte, 0 to 64 payload bytes, check byte.

Each byte is five pulses, in this order: bits 1-0, bits 3-2, bits 5-4, bits 7-6, parity. In each pair the value is 2 x upper bit + lower bit. The parity pulse is D0 for parity 0 and D1 for parity 1. The parity bit is the exclusive or of the eight bits of the byte.

The check byte is the exclusive or of the header and all payload bytes. It has its own parity pulse.

Header: bit 0 is the sequence bit s. Bits 2-1 are the kind. Bits 7-3 are 0.

| Kind | Header | Sent by | Payload |
|---|---|---|---|
| request | 00 or 01 | partner | 0 to 64 |
| reply | 02 or 03 | node | 0 to 64 |
| acknowledge | 04 or 05 | partner | none |

All header values are hexadecimal.

**Payload order.** Write the payload into a table of 4 columns, row by row: byte number i (from 0) goes to row i div 4, column i mod 4. Send column 0 from top to bottom, then columns 1, 2 and 3. Skip empty cells. Six bytes 0..5 are sent as 0, 4, 1, 5, 2, 3. Header and check byte stay in place. The receiver undoes the order at the end of the frame.

**Start and end.** A frame ends when all five wires have stayed high long enough: a receiver takes a pause under 90 us as inside the frame and a pause over 110 us as the end. Neither side begins a pulse after a pause of 90 to 110 us. **t0** of a frame is the moment its last step 4 made all wires high. A side begins a new frame only after all five wires have been high for at least 150 us.

## 4. Wire faults

A fault is:

- the sender has waited 50 us for step 2 or step 4, or the receiver has waited 50 us for step 3 (a change within 45 us is accepted; the side has given up by 55 us);
- the receiver, reading between steps 1 and 2, sees two or more D wires low (another D wire going low later is no fault);
- the node cannot begin its reply in time because a wire is low. A low on A after the request is no fault if all five wires are high again early enough for the reply to begin 150 us or more after that and at most 600 us after t0 of the request.

The side that sees a fault releases all its wires, drops the frame and ignores the wires until all five have been high for 100 us. For such a frame, t0 is the moment all five became high. A dropped reply counts as a send only if its first pulse had begun; a reply that could not begin has this t0 too.

## 5. Exchange

1. The partner sends a request with sequence bit s.
2. The node begins its reply, with the same s, 150 to 600 us after t0 of the request.
3. The partner sends an acknowledge with the same s, beginning 150 to 1000 us after t0 of the reply.

The exchange is **open** from the moment the node accepts a new request until the acknowledge, a new request or giving up. For the computer, a request has been accepted when its `81` arrives, and an exchange is over at the latest when its `82` or `83` is due.

**Partner rules.** If no D wire has gone low within 1000 us after t0 of its request, it repeats the request, beginning 1000 to 1500 us after that t0; after a reply pulse it does not. It acknowledges every good reply, also a repeated one, and is silent after a bad one. It uses the other sequence bit for the next exchange (the first is free). It gives up after four request sends without a reply pulse, or four bad replies, and then stays silent for 100 ms.

**Node, request.** When no exchange is open, every good request is new, whatever its s. When one is open, a request with the other s is new: it first closes the old exchange as acknowledged. A request with the same s is a repeat: the node does not report it and ignores its payload; if it has sent the reply fewer than four times, it sends it again, 150 to 600 us after t0 of the repeat.

**Node, reply.** For a new request the node fixes the reply payload: the loaded payload (section 7) if one is complete, else nothing. A repeated reply is identical. A good acknowledge with the right s closes the exchange. One with the wrong s, or one arriving when no exchange is open, is ignored without report.

**Resend.** While an exchange is open, the node runs a timer from t0 of the last frame on the wires (sent or received, good, bad or faulty). Any D wire going low stops the timer. After 2.8 to 3.3 ms the node begins the reply again. After four sends it instead gives up: it closes the exchange, discards the payload and reports.

If a D wire goes low before the node has begun a planned reply, the node receives that frame, and the planned send is cancelled and not counted. If both begin together (the node pulls a D wire low before it has pulled A for the partner's first pulse), the partner releases its wire and receives the reply.

## 6. Bad frames

The node acknowledges every pulse (unless there is a fault), then judges the whole frame. It reports one code, the first that applies:

- 04: wire fault;
- 03: wrong shape: pulse count not a multiple of 5, fewer than 2 bytes, more than 66 bytes, a parity pulse on D2 or D3, a header other than 00, 01, 04, 05, or an acknowledge with payload;
- 01: a parity bit is wrong;
- 02: the check byte is wrong.

A bad frame gets no answer and changes nothing, except that it restarts the resend timer.

## 7. Computer side

One command exists, all bytes hexadecimal here and below:

- `01 N p1 ... pN`: load a reply payload, N from 01 to 40 (1 to 64 bytes).

The node takes a command only when no exchange is open and no loaded payload is waiting; the rest of a command already begun may be taken at once or after the exchange. The payload is complete when the node has its last byte, and is used by one exchange. The wires never wait for the computer. A command is in a reply if at least 1 ms before the first pulse of the request its last byte had been sent and no exchange was open (with no payload waiting). No other limit says when the node takes a byte. For the time of `85`, a byte reaches the node when the node is free to take it; a bad byte, also a wrong N, never does so in an open exchange, so its `85` follows that exchange's `82` or `83`.

A command byte other than 01 is discarded and reported as `85`. After `01 00` the node reports `85`. After `01 N` with N above 40 it reports `85` and discards the next N bytes.

Reports, in the order of their causes. "Handed over" means all bytes given to the link to the computer.

| Bytes | Meaning | Handed over |
|---|---|---|
| `81 N p1 ... pN` | new request, N from 00 to 40, payload in original order | 90 to 500 us after its t0, and before the first reply pulse |
| `82 c` | reply acknowledged; c counts its sends, 01 to 04 (00 if none had begun) | 90 to 500 us after t0 of the acknowledge or new request |
| `83` | reply given up | 2.8 to 3.8 ms after the timer's t0 |
| `84 e` | bad or faulty frame, code e | code 01 to 03: 90 to 500 us after t0; code 04: 0 to 500 us after the fault is seen |
| `85` | bad command | 0 to 500 us after the offending byte (N, if N is wrong) reaches the node |

A report longer than 16 bytes may be later than the table says, by 8 us for each of its bytes, and may end after the first reply pulse. The wires do not wait even for `81`: while the computer takes nothing, the node keeps at least 16 report bytes and hands them over, in order, within 500 us after the computer takes again.

When a new request closes an old exchange, `82` comes before `81`. A repeat and an ignored acknowledge give no report.

## 8. Start values

After power-up all wires are released, no exchange is open, no payload is loaded and no report is pending. The node ignores the wires until all five have been high for 100 us, counted from when the node's program starts.

## 9. Testable statements

- R1: The node never drives high; at rest all wires are released.
- R2: Receiving, it times A as in section 2.
- R3: Sending, it releases Dk as in section 2.
- R4: Its pulses are spaced as in section 2.
- R5: Pauses under 90 us stay in a frame; over 110 us ends it.
- R6: Its bytes have five pulses, low bits first, right parity.
- R7: Its check byte is right.
- R8: Reply payload goes out in 4-column order.
- R9: It reports request payload in original order.
- R10: A good new request gets a timely reply with the same s.
- R11: Wrong parity: no reply, `84 01`.
- R12: Wrong check byte: `84 02`.
- R13: Wrong shape: `84 03`.
- R14: Stuck or doubled wire: `84 04`, wires released.
- R15: A repeat in an open exchange: same reply, no `81`.
- R16: An unacknowledged reply is sent again after 2.8 to 3.3 ms.
- R17: At most four sends, then `83`.
- R18: A good acknowledge: `82 c`, no further reply.
- R19: A new request in an open exchange: `82`, then `81`.
- R20: Nothing loaded: empty reply.
- R21: A loaded payload is used in one exchange.
- R22: A bad command: `85`, nothing on the wires.

## 10. Examples

### Example 1: a clean exchange

From the computer, more than 1 ms before the request: `01 06 10 20 30 40 50 60`.

**Request, s = 0**, bytes on the wires: `00 41 45 42 43 44 41`

| byte | bits 7..0 | pulses, in time order |
|---|---|---|
| 00 | 00000000 | D0 D0 D0 D0 D0 |
| 41 | 01000001 | D1 D0 D0 D1 D0 |
| 45 | 01000101 | D1 D1 D0 D1 D1 |
| 42 | 01000010 | D2 D0 D0 D1 D0 |
| 43 | 01000011 | D3 D0 D0 D1 D1 |
| 44 | 01000100 | D0 D1 D0 D1 D0 |
| 41 | 01000001 | D1 D0 D0 D1 D0 |

Check byte: 00 xor 41 xor 42 xor 43 xor 44 xor 45 = 41.

To the computer, before the reply: `81 05 41 42 43 44 45`.

**Reply, 150 to 600 us after t0 of the request**, bytes on the wires: `02 10 50 20 60 30 40 72`

| byte | bits 7..0 | pulses, in time order |
|---|---|---|
| 02 | 00000010 | D2 D0 D0 D0 D1 |
| 10 | 00010000 | D0 D0 D1 D0 D1 |
| 50 | 01010000 | D0 D0 D1 D1 D0 |
| 20 | 00100000 | D0 D0 D2 D0 D1 |
| 60 | 01100000 | D0 D0 D2 D1 D0 |
| 30 | 00110000 | D0 D0 D3 D0 D0 |
| 40 | 01000000 | D0 D0 D0 D1 D1 |
| 72 | 01110010 | D2 D0 D3 D1 D0 |

Check byte: 02 xor 10 xor 20 xor 30 xor 40 xor 50 xor 60 = 72.

**Acknowledge, 150 to 1000 us after t0 of the reply**, bytes on the wires: `04 04`

| byte | bits 7..0 | pulses, in time order |
|---|---|---|
| 04 | 00000100 | D0 D1 D0 D0 D1 |
| 04 | 00000100 | D0 D1 D0 D0 D1 |

To the computer: `82 01`.

### Example 2: a damaged request and a lost acknowledge

From the computer, more than 1 ms before the first request: `01 01 5A`.

**Request, s = 1, damaged**, bytes on the wires: `01 01 05 02 06 03 04 06`

| byte | bits 7..0 | pulses, in time order |
|---|---|---|
| 01 | 00000001 | D1 D0 D0 D0 D1 |
| 01 | 00000001 | D1 D0 D0 D0 D1 |
| 05 | 00000101 | D1 D1 D0 D0 D1 (parity pulse wrong) |
| 02 | 00000010 | D2 D0 D0 D0 D1 |
| 06 | 00000110 | D2 D1 D0 D0 D0 |
| 03 | 00000011 | D3 D0 D0 D0 D0 |
| 04 | 00000100 | D0 D1 D0 D0 D1 |
| 06 | 00000110 | D2 D1 D0 D0 D0 |

To the computer: `84 01`. The node does not answer.

**Same request, 1000 to 1500 us after t0 of the damaged one**, bytes on the wires: `01 01 05 02 06 03 04 06`

| byte | bits 7..0 | pulses, in time order |
|---|---|---|
| 01 | 00000001 | D1 D0 D0 D0 D1 |
| 01 | 00000001 | D1 D0 D0 D0 D1 |
| 05 | 00000101 | D1 D1 D0 D0 D0 |
| 02 | 00000010 | D2 D0 D0 D0 D1 |
| 06 | 00000110 | D2 D1 D0 D0 D0 |
| 03 | 00000011 | D3 D0 D0 D0 D0 |
| 04 | 00000100 | D0 D1 D0 D0 D1 |
| 06 | 00000110 | D2 D1 D0 D0 D0 |

Check byte: 01 xor 01 xor 02 xor 03 xor 04 xor 05 xor 06 = 06.

To the computer: `81 06 01 02 03 04 05 06`.

**Reply, 150 to 600 us after t0 of the request**, bytes on the wires: `03 5A 59`

| byte | bits 7..0 | pulses, in time order |
|---|---|---|
| 03 | 00000011 | D3 D0 D0 D0 D0 |
| 5A | 01011010 | D2 D2 D1 D1 D0 |
| 59 | 01011001 | D1 D2 D1 D1 D0 |

Check byte: 03 xor 5A = 59.

The partner sends nothing. 2.8 to 3.3 ms after t0 of the reply the node sends the same reply again.

**Reply, second send**, bytes on the wires: `03 5A 59`

| byte | bits 7..0 | pulses, in time order |
|---|---|---|
| 03 | 00000011 | D3 D0 D0 D0 D0 |
| 5A | 01011010 | D2 D2 D1 D1 D0 |
| 59 | 01011001 | D1 D2 D1 D1 D0 |

**Acknowledge, 150 to 1000 us after t0 of the second reply**, bytes on the wires: `05 05`

| byte | bits 7..0 | pulses, in time order |
|---|---|---|
| 05 | 00000101 | D1 D1 D0 D0 D0 |
| 05 | 00000101 | D1 D1 D0 D0 D0 |

To the computer: `82 02`.

## Changes after the first version

- 1: Unbegun replies are not counted; timer from release.
- 2: Long reports may be later.
- 3: Wires never wait; 16 report bytes are kept.
- 4: `85` time counts once the node is free.
- 5: 100 us counts from program start.
- 6: Simultaneous start: partner gives way.
- 7: Only wires low at reading count.
- 8: No byte-taking limit but 1 ms.
- 9: Command rest may wait; 1 ms needs no open exchange.
- All: shorter wording in sections 3, 5 and 9; same rules.
- 85: A bad byte in an open exchange is reported after its `82` or `83`.
- Accepted and over: the computer goes by `81`, and by `82` or `83`.
- Third fault: a short low on A is no fault if the reply can still begin in time.
