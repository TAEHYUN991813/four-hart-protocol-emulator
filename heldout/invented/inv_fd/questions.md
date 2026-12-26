# Questions on spec.md (inv_fd)

No question is open. Part 1 has the nine questions on the first version of the text, each with the answer that the text gives
now (its section 10) and with what the tests do. Part 2 has what the review names and the tests leave out, with the reason.

## 1. The nine questions and their answers

1. **E2 with n = FF.** It cannot come, no transfer has 255 clocks. The tests go up to n = 130, the most that fit in 200 us
   (198.7 us).
2. **SEL low for 200 to 500 us.** It does not occur. The partner model refuses a transfer that is longer than 200 us, a missing
   end that is shorter than 500 us, and a CK edge between 300 and 400 us after the SEL fall of a missing end.
3. **ND at the end of an answer transfer with another count than 64.** Released 3 to 4.5 us after SEL rise, whatever the count.
4. **A0 after 65 or more clocks.** None; only E2 n comes.
5. **The place of a command's report.** Free against all reports of transfers: the judge takes it before or after any of them.
   The reports of the transfers must keep their order, and so must those of the commands.
6. **R20 on a slow node.** Not testable there. If the two reports have not come 890 us after SEL rise, the test does not fetch,
   expects E4 and logs the warning "R20 is not checked here".
7. **Upper report limits.** They count from when the computer is awake, and for commands in a row from the previous report if
   that is later than the last byte. The tests add 60 us, the delay with which the computer of the bench may see a byte.
8. **A slow computer.** The wires keep their times. While it sleeps, one 90 and one A0 wait at most.
9. **PD behind the 64th bit.** Free. The partner goes on with other bits or keeps the last level.

One reading of a new sentence: "P4 to P7 are not used" means that the node leaves them released. A node that drives one of them
fails.

## 2. What the review names and the tests leave out

All six additions of part 2 of the review are in the tests; the group of one address has G = 5F in place of 5B, so that bit 2 of
G counts, too. Of the twelve statements of part 3 that no test checked, no. 5 (another node answers on the same ND) and no. 12
(P4 to P7) are tested now, and these stay open:

- No. 1, E2 n with n above 130: more clocks do not fit in the 200 us of section 6.
- No. 2, a command during the own request itself: by section 7.2 a test sends a command only when the reports of the transfer
  have arrived.
- No. 3, R20 on a node with slow reports: "testable only if both reports allow the fetch by 900 us" (R20).
- No. 4, other start values of A: the tests try 00, 01, 23, 4A, 5A, 80 and FE; all 254 would take 42 ms.
- No. 6 and 7, what the partner does with a wrong answer, and the blind spot of the check: nothing that the node does.
- No. 8, SEL low for 200 to 500 us: section 6 forbids it to the partner.
- No. 9, a SEL fall inside a command: by section 7.1 a test starts no transfer before the report of the command.
- No. 10, the last 60 us of the report limits: by section 7.2 a test may add the delay of its computer. A needless report up to
  560 us after the last transfer is seen now, in the two tests of the examples.
- No. 11, pauses longer than 2.7 ms with SEL high and 1.4 ms with SEL low (missing end): the text has no upper limit, and a
  longer pause costs its own time.
