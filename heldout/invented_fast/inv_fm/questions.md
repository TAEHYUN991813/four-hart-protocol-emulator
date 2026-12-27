# Questions on the text of TWINSTROKE (inv_fm)

The first version of the text left eight things open. The clearer text (its section 13) has made a rule of each. No question
is open now.

## The eight questions, the rules and the tests

1. **Rest levels (section 2).** Rule: in any order within 100 us, and later the node releases no wire. The tests follow it: a
   wire may not be let go from the moment on at which the node first drove it (before: from 100 us after the start on).
2. **Long reports (section 9, R15).** Rule: the time that report bytes wait for the computer is added to 200+10r us. The tests
   follow it now: 60 us on top for the first byte of a report, and 45 us more for each byte after it (next section).
3. **When a byte has come or is taken (section 9).** Rule: when its transfer is over. The tests do as before: a command byte
   counts as come 6 us after the computer began to send it (the transfer takes 5 us), a report byte is taken at `pc.got.at`.
4. **Loss flag 1 although the node was never silent (section 7).** Rule: 0xE3 all the same. The tests do as before.
5. **Signs of life while report bytes wait (section 7).** Rule: they may pause or go on, the 1000 us always hold. The tests do
   as before.
6. **Command bytes that wait in the chip (section 9).** Rule: the node takes each at most 3000 us after the latest of its
   three moments. The tests gave up after 3000 us without any event, and random_traffic failed a node that used the whole
   time, because the computer sees the free place in the chip only at its next look. They give up after 3060 us now. In
   command_that_stops they also ask that the first byte of the command is gone 5000 us after it came.
7. **DP before its first bit (sections 2 and 3).** Rule: released. The tests do as before.
8. **P4 to P7 (section 2).** Rule: unused. No test looks at them.

## What the review proposed and the tests do not do

**Change 7: 12 us instead of 20 for each byte of a long report.** By rule 2 the waiting is added, so a node may hand over a
byte only when the computer has taken the one before it. Every byte then waits for the computer: 23 us were measured with the
model of the computer, and 42 us is the most on the bench of the chip (computed from its transfer times: a look that has just
missed the byte, up to four command bytes, the next look, the transfer of the byte). The right node `one_by_one` of
node_inv_fm.py does this, and it failed with 12 and with 20. The limit is now tighter than it was for the first bytes of a
report and looser for the last ones.

## An error that the review does not name

example_1_data_exchange let the partner find its loss flag by the rule of section 7. A right node that uses the 3000 us of
rule 6 makes this flag 1, and the test then complained about the bits of its own partner. Now it sets the flag to 0, as the
text of the example does.

## Statements that no test checks, or only in part

- Section 2, the node releases its wires before its start: a program cannot break it. From the reset on only DP is watched.
- Section 2, P4 to P7 are unused: no test looks at them.
- R9, every start value: 0, 0x7FFF, every single bit and random ones, not all 32768.
- R12, one wrong bit anywhere: every place only for n = 1, single places in frames up to n = 24.
- R12, a silent partner: only for n = 0, 1, 2 and 24.
- R15, no report byte before the end: a byte that is some 20 us early can pass, because the computer sees it only later.
- R15, the last bytes of a long report: with 26 bytes up to 1185 us later than 200+10r, because the tests cannot see how long
  a byte has waited.
- R19, however late the other bytes come: 5000 us only after the first byte, 130 us after the others.
- R27, no report byte is lost: at most 52 bytes wait at once in the tests.
- Section 8, the partner drops a wrong node frame: that is the partner's part, only the selftalk does it.
- Section 9, the node takes each command byte within 3000 us: seen only where the computer has more bytes than the chip has
  room for, and for a first byte that is alone.
- Section 9, the computer never sends other values: nothing to check.
- Section 5, the output repeats after 63 bits, and section 8, a frame of ones would be right for 29: explanations. The second
  is computed in the selftalk.
- R20, R22 and R24 depend on a single test, missing_partner.
