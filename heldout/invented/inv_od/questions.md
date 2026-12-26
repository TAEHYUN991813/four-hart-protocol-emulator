# Questions about spec.md (inv_od)

## Answered by the new text (its last section, Q1 to Q8)

The tests follow the text. Where it differs from the reading that they used before:

- **Q2, the 500 us exclude the computer's fetching.** The tests added 8 us for each byte after the fourth. The computer needs up to
  581 us for 68 bytes, so that was 9 us too little for the slowest right node. Now it is 60 us, and 35 us for each further look that the
  computer needs (four bytes each).
- **Q3, E1 may count from the pull of CLK.** A bad command now also waits behind a loaded answer.
- **Q4, after a missing end the times count from the rise before the gap.** The tests accepted the late rise too. Now they do not.
- **Q7, the release of CLK also waits for earlier reports.** The limit is the latest of the three times. The tests avoided a short
  command behind a long report; now they have one.

Q1, Q5, Q6 and Q8 are what the tests did before.

## Open: the reading that the tests use

9. **7.1, "The node takes a command only when busy with no answer loaded. Commands sent earlier wait in the queue."** May the program
   have the first byte of the next command in a register while an answer is loaded? By the letter it may not, but nobody can see it on
   the wires or in the reports.
   Reading: four bytes wait in the queue of the chip, and one more is accepted. A node that takes more of them breaks 7.1.

10. **7.3, the limit of a report that waits behind a longer one.** E0 may be due while 68 bytes of the report before are still on their
    way.
    Reading: "time the computer takes to fetch bytes is added" means all bytes that it had not fetched when the 500 us began, also
    those of the reports before.

## Points of the review that change nothing in the tests

- **2.6** (P471-475, a check that cannot fail): it stays, as the review allows.
- **3.2** (DATA released 1.35 to 1.75 us after a held last bit) and **3.4** (report 81 before the last rise): the new text allows both.
- **3.3**: a rise after exactly 8 us must be accepted and one after 16.1 us must be too late. Between 16.0 and 16.1 us nothing is tested,
  so that a chip which looks at the wires every few clocks is not judged by one of them.
- **3.9** ("no limit"): one wait of 1.35 ms before the first command, one of 1.4 ms inside a command and one of 1.4 ms before a start
  mark: each is longer than 16 bits can count of the chip's clocks. Longer ones cost too much simulated time.
- **3.10** (the memory of the node) cannot be seen from outside, except that the node takes no command ahead (question 9).
- **3.11** (the rules for the partner alone): the partner keeps them, and no test of a chip can check them.
