# Questions about spec.md of inv_ra, their answers, and the review

## 1. The ten questions

Section 11 of the clearer text answers all of them. Q2, Q7 and Q10 have changed the tests; the other answers are what the tests did already.

| | Question | What the text says now, and what the tests do |
|---|---|---|
| Q1 | Must a command be free of blocks for the whole 2 ms? | Yes, "else it counts only for later answers". New check: a POLL that proves a delivery (R14) sets a waiting 46 free; its own IDLE has to be without that fault, the next DATA has to have it (test_slow_computer). |
| Q2 | Does a wrong 53 wait behind a held payload? | Yes. New check: `53 00` behind the second payload gives 45 02 only after its 58 (test_four_failed_sends). An unknown command that is not behind a 53 gives 45 01 at once (test_slow_computer). |
| Q3 | Does a REQ change without ACK move the end mark? | Yes. Unchanged. |
| Q4 | What is the "late fetch" of R16? | It says "unfetched" now. Only the wording in the tests has changed. |
| Q5 | Which frames count for the 10 ms? | Every pushed frame of TYPE 1. Unchanged. |
| Q6 | May the tests close wrongly and poll with the same S? | Yes, "the node judges only what it receives". Unchanged. |
| Q7 | When are reports due after a pause of the computer? | 2 ms after the pause or after the byte before. One 52 and one 42 report wait, not more: the test now goes on only when both have come. |
| Q8 | An early REQ change | Tests make none. Unchanged. |
| Q9 | Is a fault used up by a partial fetch? | Yes. The fetch now stops after one symbol instead of five. |
| Q10 | What may ACK do in the first millisecond? | Anything. test_bad_commands now looks at the wires at 1 ms and not before; from 1 ms on a change of ACK before the first frame is an error, too. |

Where the new text leaves a little room, the tests use the reading that asks less of the node:

- "waits until 4B or 58": a further 53 goes on only when that report has come, not already at its cause. The 2 ms of a freed 45 count from the arrival of the report. The partner sends a new 53, or the rest of a waiting one, only after it, and counts its own 2 ms from there.
- "count as one": the node may take the first or the last of the four data changes for its 3 to 6 us and 1 to 2 us, so the partner gives it these 60 ns on both sides.
- The partner closes a DATA with fault 03, of which only the fifth ACK was late. Section 7 lets a test partner fetch all of it, and by section 5 a correct closing ACK is a success, so 4B is due.

**Three places where version 1 asked for more than the text.** Right nodes with other habits have shown them now; the review has only the second one, in note a:

1. A node that takes a waiting 53 only after its 58 has gone to the computer was blamed in test_four_failed_sends: the last payload byte came too early for the 2 ms.
2. A node that uses the whole 6 us and the whole 60 ns was blamed for 10 ns (R2).
3. A node that hands over the 68 waiting bytes slowly, 0.4 ms from byte to byte, was blamed for a late 42 in test_slow_computer.

## 2. The review

Changes 1 to 7 are made, notes b, d and f as well. What differs from the proposals:

- **Change 2 (R6, no report).** Behind the repeat come two wrong frames and then one with 256 symbols too many, instead of three wrong frames. Together they last longer than 2 ms. The long frame also shows that every symbol gets its ACK and that the count does not start again after 256.
- **Change 3, the closing ACK with 5 symbols.** It has not gone: it now stands in test_slow_computer (42 02), in place of a second wrong CRC.
- **`add=2` in the DATA of test_example_1 (part 3).** Not done. This DATA is right in all but its place, and it is the only one that shows 42 04 for a DATA in CLOSE. With two symbols too many the code would be 02, and this case would be lost. A DATA of its own needs 1.1 ms, because two DATA in one test must be 10 ms apart, and then the tests take more than 60 ms. The number of symbols is checked with POLL and ACK (8, 10 and 265 symbols).
- **Note a (`TOL`).** Left at 0.05 us, as the review allows; only the 60 ns are exact now, and they are given to the node as the note says.

To make room, some checks have moved. The latest and slowest fetch is now the IDLE of test_example_1 instead of the NAK of test_slow_partner; the closing time of the DATA before it runs out meanwhile, so a false 58 after the 4B shows. Fault 03 is now in a DATA instead of a NAK. The NAK that is pushed in WAIT is one of the wrong frames of test_example_2.

## 3. What no test checks

A partner that keeps to the text cannot show these:

- the node ignores a REQ change while an ACK is due;
- the exact end of ANSWER, and the upper limit of CLOSE;
- "without limit" for missing bytes (the tests wait less than 3 ms).

These would take too much of the 60 ms:

- ANSWER runs out for an ACK, an IDLE and a NAK (2.5 ms each); only a DATA is left unfetched;
- the number of symbols of a DATA (1.1 ms, see above);
- seven of the twelve pairs of fault and TYPE (0.5 to 2.5 ms each): 01 in IDLE and NAK, 02 in ACK and NAK, 03 in ACK, IDLE and NAK.
