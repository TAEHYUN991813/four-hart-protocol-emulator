# Tiltpair (inv_fp)

## 1. Overview

A **partner** sends requests and a **node** answers them, on the same two wires. A request brings eight bytes to the computer behind the node. An answer brings back eight bytes that this computer gave before.

Drawn features that disagreed are joined like this:

- The wires are opposite only inside a frame: between frames nobody drives them, and released wires are both high.
- The fixed length ends a frame, so both low does not: it is the **restart**, which clears the sequence bit after a failure.
- The chip only answers, so only the partner has a timer: it repeats a request, the node then repeats its answer, and the next new request acknowledges an answer.
- The answer has a window but the computer may be slow: an answer carries bytes given before its request, or says that there are none.

## 2. Wires

The wires P and N have 3.3 V logic levels and these states:

- one: P high, N low
- zero: P low, N high
- rest: both released, so both high
- restart: both low, driven by the partner

The sender drives both wires, high or low, from the start of its frame to the end (limits: section 3). Outside frames and restarts nobody drives them.

## 3. Bit times

One bit lasts 150 ns. A frame begins with a zero, so its first change, the **start of the frame**, is the fall of P. From there bit k, counted from 0 with all stuffed bits, begins at k x 150 ns.

- The **node** makes each change of P and N within 15 ns of this time.
- The **partner** has a bit time of 149.7 to 150.3 ns, constant in a frame, and makes each change within 5 ns of k bit times. This adds up to 46 ns in a frame; the node should follow the changes.

So both wires are steady from 15 ns (node) or 5 ns (partner) after the beginning of a bit to the same time before its end. The other side reads only this **steady part**; around a change both wires can be equal.

When the last bit is over, the sender releases both wires, within the same limits as for a next bit. The low one rises: this is the **end of the frame**.

## 4. The frame

Requests and answers have the same fields in this order, each byte with its highest bit first:

1. run, 24 bits: 0101...01
2. start word, 8 bits: 0x27 = 00100111
3. kind, 1 byte: 0xF0 + s request, 0xA0 + s full answer, 0x50 + s empty answer
4. tag, 1 byte
5. header check, 2 bytes
6. payload, 8 bytes
7. payload check, 1 byte

So every frame has 13 bytes after the start word. The **sequence bit** s is 0 or 1. Kind and tag are the header. The tag tells what the payload is about, as an answer given early may belong to an older request; the node only passes it on. In an empty answer the tag and the payload bytes are 0x00.

The first two equal bits in a row begin the start word. The node may miss the first eight bits of the run and need not check the others.

**Stuffed bits:** after seven equal bits in a row the sender adds one opposite bit, which the receiver drops and no check covers. The count begins with the start word and runs on through all fields; a stuffed bit counts as the first of the next equal bits. If seven equal bits end the payload check, a stuffed bit still follows as the last bit. With at most 16 stuffed bits a frame has 136 to 152 bits, 20.4 to 22.8 us.

## 5. The two checks

**Header check:** an 11-bit cyclic redundancy check over the 16 bits of kind and tag, in the order of sending. A register of 11 bits starts at 0x000. For each bit: compare it with the highest register bit, shift the register left by one place, and if the two bits differed, exclusive-or the register with 0x5F3. The result is sent as it is, in two bytes: five zero bits, then the 11 bits, highest first. The receiver compares all 16 bits.

**Payload check:** the sum of the eight payload bytes modulo 255, so 0x00 to 0xFE. A sum of 255 or 510 gives 0x00, never 0xFF.

**Example:** header F0 3C: the register holds 0x336 after F0 and 0x2B5 after 3C, so 02 B5 is sent. Payload 01 23 45 67 89 AB CD EF: the sum is 0x3C0 = 960, so C3 is sent.

## 6. Request and answer

1. A new request has the other sequence bit than the request before it. The first one after power-on or a restart has 0.
2. The node answers a good request, one without a fault of section 8, with the same sequence bit. The answer starts **10 to 20 us** after the end of the request, whatever the computer does, and ends at most 43 us after it.
3. The answer acknowledges the request if it starts in this window, has no fault, and is a full or empty answer with the same sequence bit. Any other answer, a late one too, counts as none.
4. Without acknowledgement the partner sends the same bits again, **500 to 600 us** after the end of the last copy, three times at most.
5. If the fourth copy is not acknowledged either, the partner gives up and starts a restart 500 to 600 us after the end of this copy.

The partner starts a request or restart at least 500 us after power-on and after the end of its last request or restart, however wrong; a new request has no latest time. The node only answers, so two frames never overlap.

The node remembers the sequence bit of the last good request, and its answer:

- A good request with the other bit is **new**. The node reports it and answers with a load or, without one, with an empty answer (section 9).
- A good request with the same bit is a **repeat**, whatever else it holds. The node sends the same answer again, bit for bit. It reports nothing and uses no load, even if one has come since.
- After power-on and after a restart nothing is remembered: the next good request is new, even with bit 1.

No load exists at power-on (program start).

## 7. Restart

From rest, the partner pulls both wires low for 20 us and releases them; each change is within 5 ns of its time. It does so after four failed copies, and may do so whenever the pause of 500 us is kept. The rise is the end of the restart.

The node takes both wires low for 10 us or more, from rest, as a restart. It forgets the sequence bit and the last answer, keeps an unused load, and reports 0xB0. It ignores both wires low for 5 us or less. Times in between do not occur.

## 8. Wrong frames

A wrong request gets no answer and changes nothing: the remembered sequence bit, the last answer and the load stay. The node reports one byte, the topmost that fits:

- 0xE1, broken: eight equal bits in a row; or both wires equal for a whole steady part inside the frame; or a wire low for the whole steady part after the last bit (missing end).
- 0xE2: the header check is wrong, or the kind is not 0xF0 or 0xF1.
- 0xE3: the payload check is wrong.

If the whole start word, with opposite wires in each bit, does not follow the run, there is no frame: the node neither answers nor reports.

After a fault, also in the start word, no frame or restart begins before both wires have been high for 2 us. A wrong frame lasts until these 2 us begin.

## 9. The computer

The only command is the **load**, 9 bytes: the tag of an answer, then its eight payload bytes in the order of sending. The node holds one load; early bytes wait in a queue, at most 500 us when it holds none. Loads are used in order, each for one new request.

A load **counts** for a new request if the computer gave its last byte at least 500 us before the start of the request. It does not count if this byte is given after the end of the request. In between, both are right. A part of a load never counts; it waits for its other bytes.

The reports:

- 0x61, tag, eight payload bytes: a new request that gets a full answer
- 0x60, tag, eight payload bytes: a new request that gets an empty answer
- 0xE1, 0xE2 or 0xE3: a wrong frame
- 0xB0: a restart

Tag and payload are those of the request. Each report byte leaves the node 0 to 300 us after the end of the request, wrong frame or restart, none before. If the computer takes bytes late, the node loses none, and every later time in this text, the partner's next frame included, counts that much later.

## 10. Statements to test

R1. The node drives the wires only for answers, and answers only good requests.

R2. An answer starts 10 to 20 us after the end of its request, even if the computer takes no byte.

R3. Its changes are within 15 ns of multiples of 150 ns after its start; in each steady part N is opposite to P.

R4. It begins with 0101...01 (24 bits) and 00100111.

R5. Exactly 13 bytes with their stuffed bits follow, then both wires are released.

R6. One stuffed bit follows each seven equal bits, counted from the start word on, also at the end of the payload check.

R7. A stuffed bit counts as the first of the next equal bits.

R8. The header check is five zero bits and the 11-bit check of kind and tag.

R9. The payload check is the sum modulo 255, 0x00 for a sum of 255.

R10. An answer has the sequence bit of its request.

R11. A new request gets a full answer with the oldest unused load that counts.

R12. Without a load, or with a part of one, it gets an empty answer.

R13. It is reported once: 0x61 (full answer) or 0x60 (empty), then its tag and payload.

R14. Each of three repeats gets the same answer, bit for bit, and no report.

R15. A load that comes after the first good copy waits for the next new request.

R16. A wrong header check, also in one of the five leading zeros, gives no answer and 0xE2.

R17. A kind other than 0xF0 and 0xF1 gives the same.

R18. A wrong payload check gives no answer and 0xE3, also 0xFF in place of 0x00.

R19. Eight equal bits in a row give no answer and 0xE1.

R20. Equal wires for a whole steady part after the start word, as in a frame that stops early, give the same.

R21. A missing end gives the same.

R22. Of several faults only the topmost in section 8 is reported.

R23. A wrong frame changes nothing for the next good request.

R24. A wrong or unfinished start word gives no answer and no report.

R25. A restart gives 0xB0, and the next good request is new, even with the same sequence bit.

R26. An unused load survives a restart.

R27. Both wires low for 5 us or less have no effect.

R28. A report is complete at most 300 us after the end of its cause. If the computer takes it late, no byte is lost.

R29. All this holds for bit times from 149.7 to 150.3 ns and pauses of 500 us.

## 11. Example 1

```
EXAMPLE 1: a load, the first request after power-on, a full answer

Bytes are hexadecimal; k is the number of the first bit in a line; [x] is a stuffed bit.
The bits are the levels of P. N has the opposite level in each bit.

computer to node, at least 500 us before the request: 5A FF 00 FF 00 00 00 00 80

partner to node: request, sequence bit 0
   k  field          hex  bits
   0  run                 010101010101010101010101
  24  start word     27   00100111
  32  kind           F0   1111[0]0000
  41  tag            3C   00[1]111100
  50  header check   02   00000[1]010
  59  header check   B5   10110101
  67  payload        01   0000000[1]1
  76  payload        23   00100011
  84  payload        45   01000101
  92  payload        67   01100111
 100  payload        89   10001001
 108  payload        AB   10101011
 116  payload        CD   11001101
 124  payload        EF   11101111
 132  payload check  C3   11000011
 140  end, 21.00 us after the start; the bits in one line:
01010101010101010101010100100111111100000001111100000001010101101010000000110010001101000101011001111000100110101011110011011110111111000011

node to partner: full answer, sequence bit 0
   k  field          hex  bits
   0  run                 010101010101010101010101
  24  start word     27   00100111
  32  kind           A0   10100000
  40  tag            5A   01011010
  48  header check   07   00000111
  56  header check   1A   00011010
  64  payload        FF   1111111[0]1
  73  payload        00   0000000[1]0
  82  payload        FF   1111111[0]1
  91  payload        00   0000000[1]0
 100  payload        00   000000[1]00
 109  payload        00   00000[1]000
 118  payload        00   0000[1]0000
 127  payload        80   10000000[1]
 136  payload check  80   10000000[1]
 145  end, 21.75 us after the start; the bits in one line:
0101010101010101010101010010011110100000010110100000011100011010111111101000000010111111101000000010000000100000001000000010000100000001100000001

node to computer: 61 3C 01 23 45 67 89 AB CD EF

times in us, counted from the start of the request:
  21.00            end of the request
  31.00 to  41.00  start of the answer
  21.00 to 321.00  report
 521.00 or later   start of the next new request
```

## 12. Example 2

```
EXAMPLE 2: the next new request, an empty answer that gets lost, a repeat

computer to node: nothing since example 1

partner to node: request, sequence bit 1
   k  field          hex  bits
   0  run                 010101010101010101010101
  24  start word     27   00100111
  32  kind           F1   1111[0]0001
  41  tag            3D   00111101
  49  header check   05   00000101
  57  header check   78   01111000
  65  payload        10   00010000
  73  payload        20   00100000
  81  payload        30   00[1]110000
  90  payload        40   01000000
  98  payload        50   0[1]1010000
 107  payload        0F   000[1]01111
 116  payload        00   0000000[1]0
 125  payload        00   000000[1]00
 134  payload check  00   00000[1]000
 143  end, 21.45 us after the start; the bits in one line:
01010101010101010101010100100111111100001001111010000010101111000000100000010000000111000001000000011010000000101111000000010000000100000001000

node to partner: empty answer, sequence bit 1
   k  field          hex  bits
   0  run                 010101010101010101010101
  24  start word     27   00100111
  32  kind           51   01010001
  40  tag            00   0000000[1]0
  49  header check   05   00000101
  57  header check   10   00010000
  65  payload        00   000[1]00000
  74  payload        00   00[1]000000
  83  payload        00   0[1]0000000[1]
  93  payload        00   0000000[1]0
 102  payload        00   000000[1]00
 111  payload        00   00000[1]000
 120  payload        00   0000[1]0000
 129  payload        00   000[1]00000
 138  payload check  00   00[1]000000
 147  end, 22.05 us after the start; the bits in one line:
010101010101010101010101001001110101000100000001000000101000100000001000000010000000100000001000000010000000100000001000000010000000100000001000000

node to computer: 60 3D 10 20 30 40 50 0F 00 00

times in us, counted from the start of the request:
  21.45            end of the request
  31.45 to  41.45  start of the answer
  21.45 to 321.45  report
 521.45 to 621.45  start of the second copy of the request, the same bits

10 to 20 us after the end of the second copy the node sends the same answer again, the same bits.
node to computer after the second copy: nothing
```

## 13. Changes after the first version

- Question 1 (section 8, R22): the place in the list decides, not the time.
- Question 2 (section 8): nothing after a wrong start word counts before 2 us of rest.
- Question 3 (section 8): what follows a broken frame after a shorter rest belongs to it.
- Question 4 (section 9): no report byte before the end of its cause.
- Question 5 (section 6): a first request with bit 1 is new, too.
- Question 6 (section 2): the high wire is driven, too; the drivers keep the limits of the changes.
- Question 7 (section 6): the pause also follows a wrong request, even one that is no frame; lows of 5 us or less may lie in it.
- Question 8 (section 9): a node without a load takes waiting bytes within 500 us.
- Question 9 (sections 7 and 8): both wires low without rest before are part of the wrong frame, no restart.
- Question 10 (section 6): power-on is the start of the node's program.
- Review, section 2, point 3 (sections 3 and 8, R20): "a whole bit time" is now the whole steady part of a bit.
- Review, section 3, point 9 (section 9): the 300 us of a report count at the node, not at the computer.
