# Ternwire

This is the example of `docs/your_protocol`. The author of the tools wrote the text, the tests and the program, to try the tools with them. It shows the form of a text, and it is not evidence for the chip.

## 1. What it is

The node sends bytes to the partner over one wire. A byte goes as six digits of base 3, and each digit is one low pulse: the longer the pulse, the higher the digit. The partner adds the six digits and answers with one pulse, and the node compares.

## 2. The wire

The wire `W` is on P0. Each side only drives it low or releases it; nobody drives it high. At rest it is released, and therefore high. The partner drives it only for its answer.

## 3. A digit

The digit d (0, 1 or 2) is a low pulse of d + 1 us. The pulses of the node have this length within 60 ns, those of the partner within 100 ns.

## 4. A frame

A frame carries one byte B. The node sends six digits d5, d4, d3, d2, d1, d0, in this order, with

B = 243 d5 + 81 d4 + 27 d3 + 9 d2 + 3 d1 + d0.

Between two pulses the wire is high for 1 us, within 60 ns.

The check C is the remainder of d5 + d4 + d3 + d2 + d1 + d0 divided by 3. After the sixth pulse the partner answers with one pulse, the digit C. This pulse begins 3 to 10 us after the end of the sixth pulse. The frame ends when the pulse ends. Example: B = 64 (hexadecimal) has the digits 0 1 0 2 0 1, so C = 1.

## 5. What can go wrong

- The answer is another digit than C: see report 45.
- No answer has begun 12 us after the end of the sixth pulse: the frame ends at this moment, see report 54. An answer never begins later than 10 us.

## 6. The computer

Each byte that the computer sends is the byte B of one frame. The computer may send the next bytes early; they wait in a queue, and the node sends one frame after the other. For each frame the computer gets one byte, at the latest 260 us after the end of the frame:

| Report (hexadecimal) | Meaning |
|---|---|
| 4B | the answer was C |
| 45 | the answer was another digit |
| 54 | there was no answer |

The computer may take the reports late; then the node keeps them, and every limit that follows counts that much later.

The first pulse of a frame begins at least 5 us after the end of the frame before. It begins at the latest 260 us after the computer sends the byte or after the end of the frame before, whichever is later.

## 7. Two examples

| | From the computer | Pulses of the node | Answer | To the computer |
|---|---|---|---|---|
| 1 | 64 | 1, 2, 1, 3, 1, 2 us | 2 us (C = 1) | 4B |
| 2 | FF | 2, 1, 1, 2, 2, 1 us | 2 us (C is 0) | 45 |

## 8. What a test can check

- R1. The node never drives `W` high, and `W` is released at rest.
- R2. The pulses of the node last 1, 2 or 3 us, within 60 ns.
- R3. Between two pulses of a frame `W` is high for 1 us, within 60 ns.
- R4. The six digits are those of the byte, d5 first.
- R5. From the end of the sixth pulse to the end of the frame the node does not drive `W`.
- R6. The right answer gives the report 4B, also at the ends of the allowed times.
- R7. Each wrong digit gives the report 45.
- R8. No answer gives the report 54. An answer that begins 10 us after the sixth pulse still counts.
- R9. A frame begins at least 5 us after the end of the frame before, and at the latest 260 us after its byte or after that end.
- R10. Each frame gives one report, in the order of the bytes, at the latest 260 us after its end.
- R11. With a computer that sends early or takes the reports late nothing is lost.
