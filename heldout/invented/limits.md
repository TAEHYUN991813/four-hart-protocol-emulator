# What the author of an invented protocol is told about the chip

This page and the drawn features are all that the author of a protocol gets. The author does not see this repository.

You write the specification of a bus protocol that does not exist yet. It joins a **node** (a small programmable chip) and a **partner**. Another person writes the tests from your text alone, and a third person writes the program of the node from your text alone. Every number, every order and every special case must therefore be in the text.

## Limits

1. The node has eight wires at most, with 3.3 V logic levels. A wire is driven high, driven low or released. A released wire is high at once.
2. No two changes on the wires that the node makes, or has to tell apart, are closer than 200 ns.
3. No limit for the time of a change that the node makes is tighter than 60 ns to either side.
4. The node gets at least 3 us between the last change that it needs to see and the first change of its answer. The acknowledge bit inside a frame is the exception: the node may have to answer in the next bit if one bit lasts at least 800 ns.
5. A frame has at most 64 payload bytes. Beside the running frame the node keeps at most 64 bytes in mind.
6. The computer behind the node sends it bytes and gets bytes from it, both in order, and nothing else. The computer may be slow: the node may have to wait for a byte before a frame starts, and never inside a frame. It may also send the next command early; that waits in a queue until the node takes it. A byte is on its way to the computer for up to 100 us, so the latest time of a report is at least 200 us after its cause.

## What the text must have

- The wires, who drives which one and when, and the levels at rest.
- The time of every change, with its limits, for both sides. Where a side looks at a wire: from when until when the other side keeps it steady.
- For everything that a side does after an event, the reports too: the earliest and the latest time, as numbers. A word such as "at once" is not enough.
- The frame, field by field, with the order of the bits of each field.
- The check, with a worked example in hexadecimal digits.
- Each special feature, with its numbers and with what happens when it goes wrong.
- What the node does with a frame that is wrong: a wrong check, a missing end, an answer that does not come or comes late.
- The computer side: every command and every report, byte by byte.
- Two complete examples: the bytes from the computer, the frame bit by bit, the bytes to the computer.
- A numbered list of the statements that a test can check (R1, R2, ...), 12 to 30 of them.

Use the drawn features as they are. Where two of them disagree, say in one sentence how you joined them. Do not copy a protocol that exists, and do not name one.

The text has at most 2,000 words; the two examples are not counted. Leave out what the drawn features and this page do not ask for: no options, and no second way to do the same thing.
