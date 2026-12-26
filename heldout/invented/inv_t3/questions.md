# Questions about spec.md (inv_t3, SlotCall)

Times are in us. Questions 1 to 11 are those of the first version, with the answers of the new text. 12 and 13 are open.

## Answered by the new text

1. **Section 3, R3: does the 16 us slot have limits of its own?** No. The tests had this reading already.
2. **Sections 2 and 3, R1: what does DO do during a response?** It stays high. The tests had this reading already.
3. **Section 7, Start: when may the next command start after a fourth attempt without a call?** After the end of that attempt, so from 119
   after the FRM rise. The tests had this reading already; `wrong_responses` now has a command that waits behind such an attempt.
4. **Section 8: when is power-up?** When the node's program starts. The tests had allowed any moment in the last 55 before `start_node`
   returns. Now it is 50 before that return, with 5 before and 1 after it, because the bench does not say it more exactly.
5. **Sections 7 and 9: when has a byte of the computer arrived?** When it reaches the chip, at most 7 after the computer begins to send it. The
   tests had this reading already. New: a bad command that comes during an exchange is taken after it, and its 42 counts from there.
   `bad_commands` tests it with a wrong first byte and with n = 65.
6. **Section 9: what do the 1000 for a report mean when the computer does not read?** They stand still meanwhile. The tests had let them begin
   again when it reads again.
7. **Section 9: do the 1000 include the way to the computer?** No. The tests add 60 for it (BENCH.md), as before.
8. **Section 9: in which order do reports come?** All but 4C in the order of their causes. The tests had this reading already. While any report is
   still due, the next command has no latest start.
9. **Section 9: how fast must the node take the bytes of the computer?** At any speed that keeps the start limits of section 7. So that a test
   ends, it gives up when a byte has waited for 2000 while nothing is running and no report is due. The text has no such number.
10. **Section 4: is it a call when DI is low already at the FRM rise of the request, or falls less than 5 after it?** Either. Not tested.
11. **Section 8, R18: which goes first when a sign is due while a complete command waits for its start?** Either, and the frame may drop the
    sign. The tests had asked for the sign by 1050 in this case too, which was too much.

## Open

12. **Section 9: when is the 42 due if the bad command arrives while a complete command still waits for its start?** No exchange is running then,
    so its cause is the arrival of its last byte. A node that takes one command after the other cannot report it before that exchange has ended.
    The same question comes up when a good and then a bad command arrive during one exchange: is the bad one taken after this exchange, or after
    the exchange of the good one as well?
    Reading of the partner: one command after the other. No test brings a node into either case.
13. **Section 9: what comes first when a bad command has come during an exchange, its 42 or the 52 or 46 of the exchange?** By the text both may have
    the same cause moment, the end of the exchange.
    Reading: the 52 or 46, because the bad command is taken after the exchange.

## What the partner and the computer of the tests do on purpose

The text says what the node does then, although its partner does not do these things:

- In `edges_of_di` DI has each bit only from 500 ns after the CLK fall to 120 ns after the CLK rise, and the other level outside. Section 3: the
  node looks at DI from 100 ns before to 100 ns after each CLK rise.
- Pulses on DI during requests. Section 3: the node ignores them.
- Calls 118.95 and 121.1 after the FRM rise; the partner of the text calls by 100. Section 4: the first is in time, at the second the attempt has
  failed.
- Pulses of 1.9, 8.1 and 9.0 on DI, and pulses of 4.0 that an edge of FRM cuts. Section 8: they do not count as signs. Widths between 2 and 3.6
  and between 4.4 and 8 are left open by the text and are not tested.
- No signs at all, or a single one. Section 8 and R19 say when 4C comes.
- For long commands the computer sends up to four bytes after each look at the chip, as many as there is room for, instead of one. This saves
  simulated time, and the text names no speed of the computer.

## The review

Changes 1 to 3 and both remarks are done; the last byte of `slow_computer` is now aimed with the period of two signs that lie behind a frame.
Each of the statements a to l now has its check on the chip, some at another place than the review proposes, because the waits for 4C that the
tests had already could be used for them:

| | Place |
|---|---|
| a | `bad_commands`: 4C after a good reset response; `slow_computer`: 4C after a good data response |
| b, d | `bad_commands`: the last command comes after n = 255 and after 4C, without a reset |
| c, l | `missed_sign`: two commands at once, M = 1 in all three responses, the first reports wait |
| e, f | `wrong_responses`: all four commands at once, M = 1 in the first reset response |
| g | `four_failures`: `ctl(0x10)`, in place of the second `length(65)`. The last `ctl(0x40)` stays: only there a wrong Z is the cause that 46 gives |
| h | `slow_computer`: the computer does not read until 4C is due as well |
| i | `bad_commands`: the first command succeeds with its reset frame and fails with its data frame |
| j | `bad_commands`: the only sign of the partner comes while a report of 8 bytes waits |
| k | `shortest_and_longest`: a second command of 64 bytes comes during the exchange of the first |

Not tested, as before: the open cases above, and the rules of the partner itself (sections 4, 7 and 8, R21, R22), which the self-talk checks.
