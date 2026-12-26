# Questions about the text of Tessel-4, and the reading that the tests use

The text answers all thirteen questions now. Eleven answers are the reading that the tests had already, Q2 and Q12 are not.
These answers changed the tests:

- **Q2, received = in the input queue.** Both limits of R22 and the limit of R23 for a bad command count from the moment when the
  last byte came into the queue of the chip. When the program takes it does not matter any more.
- **Q3, the way to the computer does not count.** The check is closer now: the tests see the hand-over of a report at the queue of
  the chip, between two looks of the computer, and the 80 us for the way are gone. What remains is the time between two looks:
  a report that is up to about 50 us late can still pass.
- **Q4 with Q7 and Q11, a computer that does not fetch.** The report of a bad command may be handed over while the report before it
  still waits in the chip, or later. So before the frame that has to start in time, only one report lies in the chip, not two,
  and the tests never ask that four bytes lie there. The first three commands of this part have five bytes together, because
  more do not fit for sure while the node waits. The fourth one is pushed as far as there is room.
- **Q12, a frame behind a report that had to wait.** Its first edge comes at most 500 us after that report has reached the computer, or
  at E + 500 us if this is later. Before, the tests had no upper limit here.

One reading is left, for Q12: when is a node "waiting to hand over a report"? The tests say: when the report existed before the
computer began to fetch again, because the paragraph speaks of a computer that does not fetch. While the computer fetches, only
E + 500 us counts, also for a node that takes its time with the report before (change 1 of the review).

## What the review names and the tests do in another way, or not at all

The four changes that had to be made are made. In change 4 the new command gets four wrong answers in W1 instead of four lost
ones: the check is the same, and it takes 0.7 ms less.

- **T:185, `len(pc.got) == 2`:** removed, because it could not fail. The test waits until four bytes lie in the chip, but does
  not demand it (Q11).
- **Lengths:** 21 and 63 are new, in place of 2 and 3, which other tests send. 1 to 19, 21, 24, 25, 33, 63 and 64 are sent now.
  The other 39 lengths would take at least 38 ms.
- **"Without limit":** no test can show it. The longest pause inside a command is now 2.1 ms (it was 1.7 ms), in the self-talk 2.7 ms.
- **The end of the last slot:** no edge shows it.
- **3.3 V:** the bench has only 0, 1 and released.
