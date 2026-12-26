# Questions on spec.md, the answers of the text, and what the tests do

## The first ten questions, with the answers of the new spec.md

| | Question | The text now | The tests now |
|---|---|---|---|
| 1 | The pauses of section 5 do not fit into 60 ms | "Tests keep these pauses" | keep them: 46 frames of the partner, 294 ms |
| 2 | Section 2: steady for 340 and 740 ns | after a middle change | unchanged: 280 and 680 ns between a late border change and an early middle change |
| 3 | The return of a frame that ends inside the header | 400 ns | unchanged |
| 4 | When P2N goes high again after a low end | 100 us after the last change, or later | 100 us, and 400 us in one frame |
| 5 | A whole command that is in the queue before a request ends: which report is first? | the one of the exchange | new check in test_too_long: a load of four bytes, 0x90 has to be first |
| 6 | The times of a report that waits for another one | from the last byte of that one | unchanged |
| 7 | The true value of the count | 123.4 or 123 | unchanged |
| 8 | The same count in the answer and in 0x90 | yes | unchanged |
| 9 | A load that comes around a start change | all of it there: old, new or none. A part: old or none. Nothing: old | unchanged for a part and for nothing; new in test_random: all of it there |
| 10 | 60 us more for the way of a byte to the computer | the report times include it | **changed:** 300 us and 5 ms at the computer, without the 60 us, also with the slowest computer |

New in the text: "Between exchanges the node takes a waiting byte within 5 ms." The tests check it wherever more than four bytes are
waiting (before: a limit of 6 ms that had no rule behind it). They allow 60 us more here, because the computer sees the free place in
the queue only so much later.

## The review

All five edits of part 2 are in the tests. Three points differ from the proposal:

- **E:** the good request of kind 0x01 stands after the first frame that is too long, and not at the start of the test. So code 0x02 is
  tested without a zero point and with one, for the same time.
- **A:** the interrupted loads have 12 to 24 bytes. A fourth request starts after the last byte of a load.
- **Question 10:** the review agrees with 60 us more. The text does not, so they are gone.

From part 3 these checks are new: a frame of 13 data bits; a wrong kind with one of the bits 2 to 6; 0x05 before 0x01 with 35 data bits;
R14 with a zero point for every code; a request 256 steps after the zero point; loads sent during a request and read back by the next
one; N2P let go for any time; a request that starts while reports wait for a slow computer; a command that waits 20 ms for its second
byte; a count above 511.

Still not checked:

- Section 5, item 4 (P2N is not looked at during an answer, 4 us of rest before a start bit): the text allows no traffic that shows it.
- Section 4, counts from 65535 upward: they take 6.55 s. The largest count is 536, so a count of ten bits passes.
- Section 4, one thousandth: a clock that is 0.3 % too fast can still hide behind the one step that is allowed. To see it, two requests
  have to be much further apart.
- Section 7, "earliest start": a report that starts some us too early. The computer looks only every 17 to 25 us.
- R11, the two bytes of the count read apart: the request comes at the step from 255 to 256, but the node decides whether it reads its
  count at that very moment.

## Two new questions

**11. Section 7: "takes a waiting byte within 5 ms" and "first byte by 300 us after that byte reaches the node".**
A node that takes its time for every byte cannot keep the second limit for a byte that ends a command.
*Reading:* both hold. The last byte of a command has to be taken in time for its report, and so do the bytes that wait before it in the
queue. The 5 ms are left for the earlier bytes of a long load.

**12. Section 7, times of 0x81, 0xE0 and 0xE1: "or after the exchange then running ends".**
A command byte may reach the node shortly before a start change. No exchange is running then, but the node may not take the byte before
the next one ends.
*Reading:* the times count from the end of that exchange. The report comes before 0x90 if the node took the byte before the start
change, and after 0x90 if not: the tests take both.
