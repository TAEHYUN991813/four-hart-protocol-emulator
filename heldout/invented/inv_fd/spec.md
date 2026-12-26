# Protocol inv_fd

## 1. Parts and wires

One **partner** talks to one or more **nodes** on shared wires with 3.3 V logic and a common ground. This text describes one node.

| Wire | Driven by | How | At rest |
|---|---|---|---|
| SEL (select) | partner | high or low | high |
| CK (clock) | partner | high or low | low |
| PD (partner data) | partner | high or low | high |
| ND (node data) | nodes | low or released only | released (high) |

A 0 on ND is "low"; a 1 is "released". A node releases ND whenever this text does not tell it to pull ND low. Pins: SEL P0, CK P1, PD P2, ND P3; P4 to P7 are not used.

A **transfer** lasts from SEL falling to SEL rising. It has exactly 64 clock pulses and carries one 8-byte frame on PD (the **request**) and, at the same time, 8 bytes on ND.

**How the features are joined:** because both wires carry data at once but an answer can only follow a complete request, the answer travels on ND in the next transfer (while PD carries the partner's next frame), and the stated answer window applies to a low **mark** that the node puts on ND to start its answer.

## 2. Frame and check

Byte 0 is sent first. In every byte the least significant bit goes first.

| Byte | Field | Request (PD) | Answer (ND) |
|---|---|---|---|
| 0 | address | destination | the node's own address |
| 1 to 6 | payload | 6 bytes, any values | the 6 answer bytes |
| 7 | check | see below | see below |

**Check** = (sum of bytes 0 to 6, as unsigned numbers) modulo 255. It is 00 to FE, never FF. Worked example: bytes `23 DE AD BE EF 01 02` add up to hexadecimal 35E (decimal 862); 862 modulo 255 = 97; the check is `61`.

So a released wire (eight bytes `FF`) is never a right frame. A change from 00 to FF, or back, in bytes 0 to 6 is not detected.

## 3. Addresses

The node holds its own address A, a group value G and a group mask M. At power-up all three are 00. A request with a right check and address x is classed by the first line that fits:

1. x = 00: idle frame, for nobody. No report, no answer. The partner uses it to fetch an answer when it has nothing to say.
2. x = FF: broadcast. Accepted, kind 03.
3. x = A: own. Accepted, kind 01, **and answered**.
4. M is not 00 and (x AND M) = (G AND M): group. Accepted, kind 02.
5. Otherwise: for another node. No report, no answer.

Broadcast and group requests are never answered, because several nodes would drive ND.

## 4. Times

All times are measured at the wires. "After" counts from the named edge.

### 4.1 Partner

| What | Limits |
|---|---|
| SEL fall to first CK rise | 5 to 20 us |
| CK high, each pulse (nominal period 1.6 us) | 740 to 860 ns |
| CK low, between pulses | 740 to 860 ns |
| PD changes to the next bit (bit 0 too) | 200 to 400 ns after the CK rise of that bit |
| Last CK fall to SEL rise | 2 to 20 us |
| PD returns high | 1 to 2 us after SEL rise |
| SEL high between two transfers | at least 50 us |

PD is therefore steady from 300 ns before to 800 ns after each CK fall. The node takes PD at the CK fall, and may look at any time inside this span.

### 4.2 Node

| What | Limits |
|---|---|
| ND takes a bit of an answer (bit 0 too) | 200 to 500 ns after the CK rise of that bit |
| ND released at the end of an answer transfer, whatever its number of clocks | 3 to 4.5 us after SEL rise |
| Answer mark: ND pulled low | 6 to 40 us after the SEL rise of the request |

ND is therefore steady from 200 ns before to 800 ns after each CK fall of an answer. The partner takes ND at the CK fall, inside this span.

The node holds the last bit clocked (the mark, if none) until it releases ND after SEL rise. In a transfer in which it has no answer to send, it leaves ND released for the whole transfer. If a 65th CK rise comes, the node releases ND 200 to 500 ns after it.

## 5. Request and answer

At the SEL fall of each transfer the node notes the A, G, M and answer bytes then in force. They serve for the request of that transfer and its answer. Before the first ANSWER command the answer bytes are six times 00.

When a transfer with 64 CK falls ends and its request is own (kind 01):

1. The node pulls ND low (the mark), 6 to 40 us after SEL rise.
2. The partner looks at ND at any time from 45 us after that SEL rise until it lowers SEL. Low: an answer is ready. High: there is no answer; the partner gives it up and may start the next transfer with any request.
3. The partner lowers SEL for the next transfer between 50 and 900 us after the SEL rise of the request.
4. The node keeps the mark until the first CK rise of that transfer, then sends the answer frame bit by bit.
5. The partner accepts the answer if the check is right and byte 0 is the address it asked. Otherwise it discards it.

The request inside an answer transfer is handled like any other; if it is own, a new mark follows this transfer.

**Answer not taken:** if SEL has not fallen, the node releases ND between 1000 and 1100 us after the SEL rise of the request, drops the answer and reports E4. The partner starts no transfer between 900 and 1200 us after that SEL rise.

## 6. Errors

| Case | What the node does |
|---|---|
| SEL rises and the number n of CK falls is not 64 (0 included) | Reports E2 n. Ignores the request. An answer of this transfer is lost: no A0, no repeat. |
| 64 CK falls, wrong check | Reports E1. No mark. |
| SEL stays low (missing end) | Between 300 and 400 us after SEL fall: releases ND, drops any answer, reports E3, and ignores CK and PD until SEL is high. That SEL rise causes no report, release time or mark. The next transfer is normal. |

The partner raises SEL within 200 us of SEL fall, whatever the number of clocks, except to produce a missing end: then it keeps SEL low for at least 500 us and makes no CK edge from 300 to 400 us after SEL fall. PD is free after the 64th bit of a longer transfer.

At power-up the node releases ND. If SEL is low then, it waits, without any report, until SEL is high.

## 7. Computer side

### 7.1 Commands

| Bytes | Command | Effect | Report |
|---|---|---|---|
| `01 A G M` | SETUP | sets address, group value, mask. A must be 01 to FE; G and M may be anything | `81`, or `E5 01` if A is 00 or FF (all four bytes discarded, nothing changes) |
| `02 d0 d1 d2 d3 d4 d5` | ANSWER | sets the answer bytes; they stay, and serve every own request, until the next ANSWER | `82` |
| any other first byte c | error | that one byte is discarded | `E5 c` |

The node takes commands in order, only while SEL is high, and only when all bytes of the command have arrived. A new value serves every transfer whose SEL fall comes after its report has reached the computer. For a command sent while SEL is high and stays high, the report reaches the computer within 500 us after the last command byte was sent. A command that waits for SEL is reported within 500 us after SEL rise. A test starts no transfer between sending a command and receiving its report.

### 7.2 Reports

| Bytes | Meaning | Cause; report is complete at the computer |
|---|---|---|
| `81` | SETUP done | see 7.1 |
| `82` | ANSWER done | see 7.1 |
| `90 k x p0 p1 p2 p3 p4 p5` | request accepted; k = kind, x = address byte, p = payload | SEL rise; 0 to 500 us after |
| `A0` | an answer transfer ended with exactly 64 clocks | SEL rise; 0 to 500 us after |
| `E1` | wrong check | SEL rise; 0 to 500 us after |
| `E2 n` | wrong number of clocks | SEL rise; 0 to 500 us after |
| `E3` | no end of transfer | SEL fall; 300 to 900 us after |
| `E4` | answer not taken | SEL rise of the request; 1000 to 1600 us after |
| `E5 c` | bad command | see 7.1 |

Reports never mix their bytes. Transfer reports come in the order of their causes; a command report may come before or after them. At the end of an answer transfer, `A0` comes before the `90` or `E1` of its request. A test lets the reports of one transfer arrive before it sends a command.

An upper report limit counts from when the computer is awake; for commands sent in a row, from the previous report if that is later than the last command byte. A test may add the delay with which its computer sees a byte. The times on the wires hold however slowly the computer takes reports, while at most one `90` and one `A0` report wait.

## 8. Examples

Both start from power-up. Bits are listed in the order on the wire, first bit on the left.

### Example 1: own request and its answer

Computer to node: `01 23 40 F0`, then `02 10 32 54 76 98 BA`. Node to computer: `81`, `82`.

Transfer 1. Request `23 DE AD BE EF 01 02 61`; ND stays released.

| Byte | Field | CK pulses | PD hex | PD bits | ND hex | ND bits |
|---|---|---|---|---|---|---|
| 0 | address | 1-8 | 23 | 11000100 | released | 11111111 |
| 1 | payload 0 | 9-16 | DE | 01111011 | released | 11111111 |
| 2 | payload 1 | 17-24 | AD | 10110101 | released | 11111111 |
| 3 | payload 2 | 25-32 | BE | 01111101 | released | 11111111 |
| 4 | payload 3 | 33-40 | EF | 11110111 | released | 11111111 |
| 5 | payload 4 | 41-48 | 01 | 10000000 | released | 11111111 |
| 6 | payload 5 | 49-56 | 02 | 01000000 | released | 11111111 |
| 7 | check | 57-64 | 61 | 10000110 | released | 11111111 |

Node to computer: `90 01 23 DE AD BE EF 01 02`. ND is pulled low 6 to 40 us after SEL rise.

Transfer 2, SEL falling 50 to 900 us after that rise. The partner sends the idle frame `00 00 00 00 00 00 00 00`; the node answers `23 10 32 54 76 98 BA 83`.

| Byte | Field | CK pulses | PD hex | PD bits | ND hex | ND bits |
|---|---|---|---|---|---|---|
| 0 | address | 1-8 | 00 | 00000000 | 23 | 11000100 |
| 1 | payload 0 | 9-16 | 00 | 00000000 | 10 | 00001000 |
| 2 | payload 1 | 17-24 | 00 | 00000000 | 32 | 01001100 |
| 3 | payload 2 | 25-32 | 00 | 00000000 | 54 | 00101010 |
| 4 | payload 3 | 33-40 | 00 | 00000000 | 76 | 01101110 |
| 5 | payload 4 | 41-48 | 00 | 00000000 | 98 | 00011001 |
| 6 | payload 5 | 49-56 | 00 | 00000000 | BA | 01011101 |
| 7 | check | 57-64 | 00 | 00000000 | 83 | 11000001 |

Node to computer: `A0`. ND is released 3 to 4.5 us after SEL rise.

### Example 2: group request, no answer

Computer to node: `01 23 40 F0`. Node to computer: `81`.

Address 4A is not 23, and (4A AND F0) = 40 = (40 AND F0): group. Request `4A 00 FF 80 01 55 AA CB`.

| Byte | Field | CK pulses | PD hex | PD bits | ND hex | ND bits |
|---|---|---|---|---|---|---|
| 0 | address | 1-8 | 4A | 01010010 | released | 11111111 |
| 1 | payload 0 | 9-16 | 00 | 00000000 | released | 11111111 |
| 2 | payload 1 | 17-24 | FF | 11111111 | released | 11111111 |
| 3 | payload 2 | 25-32 | 80 | 00000001 | released | 11111111 |
| 4 | payload 3 | 33-40 | 01 | 10000000 | released | 11111111 |
| 5 | payload 4 | 41-48 | 55 | 10101010 | released | 11111111 |
| 6 | payload 5 | 49-56 | AA | 01010101 | released | 11111111 |
| 7 | check | 57-64 | CB | 11010011 | released | 11111111 |

Node to computer: `90 02 4A 00 FF 80 01 55 AA`. No mark: ND stays released.

## 9. Testable statements

- R1: The node never drives ND high.
- R2: After power-up, without SETUP, only broadcast requests are reported as accepted, and nothing is answered.
- R3: Bits travel least significant first; PD is taken at the CK fall.
- R4: Each ND bit of an answer is set 200 to 500 ns after its CK rise.
- R5: A right own request is reported with kind 01 and marked 6 to 40 us after SEL rise.
- R6: The mark stays until the first CK rise of the next transfer.
- R7: The answer is own address, the six answer bytes and the check, then ND is released 3 to 4.5 us after SEL rise.
- R8: A fully clocked answer is reported with A0.
- R9: A broadcast request is reported with kind 03 and not answered.
- R10: A group request is reported with kind 02 and not answered.
- R11: With M = 00 no request is of kind 02.
- R12: An address that fits both A and the group gives kind 01.
- R13: A right frame to 00 or to another node causes no report and no mark.
- R14: A wrong check gives E1 and no mark.
- R15: A count of CK falls other than 64 gives E2 n and no 90 report.
- R16: A missing end gives E3, and ND is released by 400 us after SEL fall.
- R17: An answer not fetched is dropped between 1000 and 1100 us, with E4.
- R18: An answer transfer can carry a new own request, which is answered in the transfer after it.
- R19: The answer bytes are 00 before the first ANSWER, and stay until the next.
- R20: An answer uses the values in force at the SEL fall of its request, even if a command changes them before it is fetched (testable only if both reports allow the fetch by 900 us).
- R21: A command sent during a transfer is reported only after SEL rises.
- R22: A SETUP with A = 00 or FF gives E5 01 and changes nothing; an unknown command byte c gives E5 c.

## 10. Changes after the first version

- Q1: dropped "n = FF"; no transfer can have 255 clocks.
- Q2: partner's SEL-low times fixed for every transfer.
- Q3: ND release holds for any number of clocks.
- Q4: A0 needs exactly 64 clocks.
- Q5: order of command reports is free.
- Q6: R20 says when it is testable.
- Q7: upper report limits: sleep, commands in a row, test delay.
- Q8: slow computer does not delay the wires.
- Q9: PD free after bit 64.
- Review remark 1: 00/FF blind spot is bytes 0 to 6.
- Review remark 4: pins named.
