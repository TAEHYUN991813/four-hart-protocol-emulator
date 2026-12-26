# Questions about the task and the specification of "Longburst"

No question is open. The questions 1 to 9 of the first version are answered: question 1 by the coordinator (900 ms for all tests of
the chip, 400 ms for the longest one), questions 2 to 9 by the changes 2 to 9 of the text. The tests follow these answers.

## Readings that are left

- **60 us.** Every upper limit for a report, and for the 1.2 ms in which an idle node takes a command byte, is 60 us looser in the
  tests than in the text, because a byte needs up to 60 us on the link (BENCH.md, line 17). The limits on the wires have no such extra.
- **A computer that reads again.** The text has no time for the reports that waited for it. *Used:* the first byte of each one comes at
  most 5 ms after the computer reads again, or after the report before it.
- **Tolerance of T.** 0.1 % "of the value": *used* is the true time.

## Simulated time (`./run model`, one process for each test)

| Test | ms | Slowest node that keeps to the text | Statements |
|---|---|---|---|
| example_1 | 151 | 156 | R1 to R6, R12 to R15, R17, R18 |
| longest_request | 364 | 371 | R1 to R5, R9 (3 and 64 bytes), R10 to R17, R19 (fault 2), R20, R21, R22 |
| too_long_request | 380 | 389 | R1 to R9 (R9: 65 bytes), R12 to R14, R17, R19 (faults 1 and 3), R20, R21, R22 |
| all | 895 | 916 | 13 frames have random contents |

A node that takes a command byte only every 280 us, which the text allows, needs 1084 ms.

The tests are plan A of the review with its one more step, the burst of 268 periods and the end mark alone. Commands that lie in the
waiting times, and T = 0001 instead of FFFF in one answer, made room for more:

- errors 1 to 6 leave the loaded answer, the armed fault and the count as they are (1 to 4 were not checked before);
- 1.0 ms of quiet after a wrong request, and exactly 40 us from one falling edge to the next in a burst (39 us before);
- the byte 41 alone removes the loaded answer; the good request that shows it is also a reference event without an answer, comes in the
  middle of a load, and leaves fault 1 armed;
- the loaded byte is still right after the request of 65 bytes, which has no end mark, so error 4 has to be found before one is due;
- a refused load of 255 bytes with a wrong request in the middle of it.

## No longer tested on the chip, because of the limit on simulated time

All of this is in the self-talk, except the five burst lengths named below; most of it also with a node that breaks it on purpose. I put
145 wrong nodes in the place of the chip (a model without the clock of the chip, log out/1226T030002Z_selftalk_mutants.log, scripts in
out/debug): the tests of the chip notice 124, and the other 21 belong to this list. Seven nodes that keep to the text, from the slowest
to the quickest, pass.

- Example 2 at its true distance, and T above 0.31 s. A clock that is 0.5 % too fast passes the tests of the chip. T at FFFF, 65.5 s
  after the reference event.
- Answers with more than 2 data bytes: K over more than 8 bytes of an answer, and a long answer that is already loaded while a long
  request comes in.
- 64 and 65 bytes at the pace of a correct sender; on the chip they come with 110 us from burst to burst.
- That faults 1 and 3 are used up by one answer, and the answer after fault 3.
- The later one of two reference events.
- Burst lengths that R6 does not name, except 1 and 268. The self-talk has 18, 36, 40 and 60 too; 8, 20, 28, 44 and 52 are sent in neither,
  and a node that accepts one of them passes. C = 40, 81 and FF with a right K; on the chip C = 81 comes with a wrong K.
- An end mark after one bit, a request of one or two bytes, a request that ends after 513 bits.
- Every first byte of a command and every k; on the chip eight wrong first bytes, and k = 4 and FF.

## Not tested at all

- A count that starts at the first falling edge of the end mark, 1.3 ms too early: the tolerance of T hides it, at 0.3 s in 99 of 100 cases.
- Exactly 100 us from one burst to the next: the text gives a good request 110 us, so nothing between 40 and 110 us is sent.
- A command right before a request: the text leaves open whether the node takes it before the request or after it.
- Wrong nodes that I have not tried: two faults at the same time, and a computer that does not read while a wrong request or a request
  without an answer is reported.
