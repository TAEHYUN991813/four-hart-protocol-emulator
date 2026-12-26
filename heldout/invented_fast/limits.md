# What the author of a fast invented protocol is told about the chip

This page and the drawn features are all that the author of a protocol gets. The author does not see this repository.

You write the specification of a bus protocol that does not exist yet. It joins a **node** (a small programmable chip) and a **partner**. Another person writes the tests from your text alone, and a third person writes the program of the node from your text alone. Every number, every order and every special case must therefore be in the text.

## Limits

1. The node has eight wires at most, with 3.3 V logic levels. A wire is driven high, driven low or released. A released wire is high at once.
2. The node makes its changes on a grid of 10 ns. Each change inside its frame is within 15 ns of the time that the text gives, counted from the first change of that frame. The partner must accept that. The partner's own changes are within 5 ns of the times in the text, and its bit time is within 0.2 percent of the stated one.
3. **Without a clock wire** a frame begins with an even run: 16 to 32 bits, chosen so that the wire changes exactly once in each bit time, at even distances. With plain levels or Manchester these are alternating bits, with NRZI or a biphase code equal bits. Then comes a start word of 8 to 12 bits. You choose it so that it ends the even run within its first four bits, and so that its value cannot be found anywhere earlier in the run. The node may miss the first 8 bits of the run. Only one side sends at a time: the text gives an order in which two frames never overlap, the signs of life included.
4. If bits are stuffed, the start word itself has no run of bits that calls for a stuffed bit, and the count of equal bits goes on from the start word into the first field. A stuffed bit that the last bits of the last field call for is sent too.
5. After the start word every field is a whole number of bytes. The check is the last field, or, with two checks, the last field of the header and the last field of the payload.
6. **If the node drives the clock,** the partner makes its changes 5 to 25 ns after the clock edge at which data change, and keeps them until the next such edge.
7. **If the partner drives the clock,** a change that the node makes because of a change of the clock or of the select wire comes 40 to 125 ns after it, so the partner looks at it 130 ns after that change at the earliest. The clock starts 3 us or more after the select wire has become active, and the select wire stays active for 300 ns or more after the last change of the clock.
8. The node gets at least 8 us between the last change that it needs to see and the first change of its answer. At least 20 us pass between the end of a frame and the start of the next one in the same direction.
9. A frame has at most 64 payload bytes. Beside the running frame the node keeps at most 64 bytes in mind.
10. The computer behind the node sends it bytes and gets bytes from it, both in order, and nothing else. The computer may be slow: the node may have to wait for a byte before a frame starts, and never inside a frame. It may also send the next command early; that waits in a queue until the node takes it. It may take the bytes of a report late; then the node keeps them and loses none, and every limit that follows counts that much later. The latest time of a report with n bytes is at least 200 us + n x 10 us after its cause. After a frame that makes the node report n bytes the partner waits at least 200 us + n x 10 us before its next frame.

## What the text must have

- The wires, who drives which one and when, and the levels at rest.
- The time of every change, with its limits, for both sides. Where a side looks at a wire: from when until when the other side keeps it steady.
- For everything that a side does after an event, the reports too: the earliest and the latest time, as numbers. A word such as "at once" is not enough.
- The frame, field by field, with the order of the bits of each field.
- The check: which bytes it covers, in which order its own bits are sent, how a width that is not 8 or 16 fills its bytes, and a worked example in hexadecimal digits.
- Each special feature, with its numbers and with what happens when it goes wrong.
- What the node does with a frame that is wrong: a wrong check, a missing end, an answer that does not come or comes late.
- The computer side: every command and every report, byte by byte.
- Two complete examples: the bytes from the computer, the frame bit by bit, the bytes to the computer.
- A numbered list of the statements that a test can check (R1, R2, ...), 12 to 30 of them.

Use the drawn features as they are. Where two of them disagree, say in one sentence how you joined them. Do not copy a protocol that exists, and do not name one.

The text has at most 2,000 words; the two examples are not counted. Leave out what the drawn features and this page do not ask for: no options, and no second way to do the same thing.
