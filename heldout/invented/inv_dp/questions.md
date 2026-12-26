# Questions about spec.md (inv_dp)

State after the clearer text and the review. Part 1: the twelve questions of the first version and what the new text made of them. Part 2: readings that are left. Part 3: what the review names and I did not change or test, with the reason.

## 1. The questions of the first version, all answered by the text

1. **Low gap in the mark or the preamble.** 02 or 05. The tests accept both, as before. New: a low gap in the mark.
2. **Character with a wrong stop bit.** Its `W`, `D` or `U` may come before `E 03`. As before.
3. **Character with a wrong value.** No `W`, `D` or `U`. The tests had let one pass, now they refuse it.
4. **Store empty** from the cause of `S`. The 300 us for the `K` of a waiting `L` now count from there, not from the end of the frame.
5. **Up to 3 us early,** for reports and now for E too: the answer may begin 197 us after the partner's E, and an answer has to be used if it was complete 203 us before it.
6. **The moments at which a fault is seen.** Taken over as they are; most of them begin a little earlier than in my reading (first wrong bit instead of the first look).
7. **Frame broken off by the partner.** As before: level 1 stays until the broken character is over.
8. **Low gap right at the end of a bad character.** The tests now send it there (before: 1 or 2 T later), except in the case of part 2, point 8.
9. **Bad bytes behind a held command** wait too, and `4C 00` does not wait for the store. Both are tested now.
10. **Four report bytes.** As before: while the computer is held, never more are due.
11. **Start bit 1 at its look:** 03. Tested now, in a header and in a payload character.
12. **Tolerance of the node's limits.** Taken over. New are right values just inside the limits: low gap 42.0 us, edge 0 after 98 us, edges 20.5 and 32.5 us apart.

## 2. Readings that are left

1. **Shortest low gap of the partner.** 1.9 x 22.1 us = 41.99 us, but only 42 us or more is surely a low gap. Reading: 42 us is meant. The tests send 42.0 us.
2. **Cause of `E 02` for a low gap,** "the low gap reaches 35 us", measured roughly. Reading: 30 to 42 us after both wires have gone low.
3. **Looks at 0.3 T and 0.7 T.** Two frames change their levels almost 0.3 T too late or too early, so that only a look outside the window sees it. T is M / 7, and the node may measure M a little wrong. Reading: of the 3 us in section 4, 2 us are the partner's (M 1 us short), 1 us at E is the node's, that is M 0.5 us wrong. The tests leave the node this and 0.3 us more.
4. **"First in line".** A command or a wrong byte is first in line when the one before it has been taken. Reading: the 100 us for taking hold for a wrong byte too. The 300 us of `E 06` count from the latest such moment, behind a held command and in a row of wrong bytes that come faster than one in 100 us.
5. **`S` and the `K` of the waiting `L`** have the same moment as their cause. Reading: `S` first, because R21 wants the `K` only after the DATA frame. For `V` and the report behind a held `U` the tests accept both orders.
6. **Order of the reports.** The cause of `K` and `E 06` is the arrival of the last byte, which the tests know to 5 us. Where two causes are nearer than that, or than the 3 us of section 4, both orders pass.
7. **"The 300 us do not hold" while the computer takes no bytes.** Reading: this time is not counted; afterwards the rest of the 300 us holds again.
8. **Both wires low at the look at bit 12 or 13 of a character.** A node that waits the 35 us is still busy when the character ends, and with a low gap right behind it the wires would simply stay low. Reading: the text does not mean this case. The next low gap comes 2 T later there.

## 3. Named in the review, not changed or not tested

- **P 381, P 277 and P 283:** the review says that they may stay, and they do no harm.
- **18 T as the lower end for code 02:** the partner sends no start edge between 17 T and 18 T, so no frame can show it.
- **Low gap between E of a good frame and the answer:** the text now says that the partner sends none there.
- **Low gap in the stop bit of the check, after the look:** the text now says that the check has ended at the look; the frame is good and the case is the one above. Before the look it is tested.
- **The limits exactly** (30 to 42 us, 18 to 20 and 33 to 35 us, 100 to 130 us, M 145 to 150 and 217 to 224 us): either verdict is allowed there.
- **M from 150 to 153.7 and from 210.3 to 217 us:** right by the text, but no partner with 22.1 to 29.9 us sends it, and such a T would put the looks at the wrong places of the partner's bits.
- **More than four report bytes that nobody fetches:** the node need not keep them.
- **Whether the partner got the DATA frame, what it does with an urgent byte, what the computer does with bytes before an error:** nothing that the node shows on its wires or in its reports.
