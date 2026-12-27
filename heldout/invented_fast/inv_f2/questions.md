# Questions about spec.md (Lamplight, inv_f2), and the readings that the tests use

The author of the text has answered all of them: every reading below is now a rule of the text (its section 14).

1. **Where do the latest times of reports count (320 us for GOT and WRONG, 2800 us for LOST)?** At the program, when it hands
   the bytes over. BENCH.md says that a byte needs up to 60 us from the program to `pc.got`, so the tests allow 60 us more
   there. For the answer (10 to 50 us) they look at the wire and allow one clock, 20 ns, at both ends.

2. **May the first change of a node frame be off as well?** No, it is time 0. All others lie within 15 ns of their times
   counted from it.

3. **How long may a node leave the computer's bytes in the queue?** A LOAD has five bytes and the queue of the chip four, so
   its last byte comes into the queue only after the node has taken one. A LOAD is ready 200 us after its last byte came into
   the queue. The node takes a waiting LOAD byte within 1000 us, unless it holds a whole LOAD. The tests wait only for the LOAD
   that the next DATA uses, never for a further one, and give up after 1000 us and the 60 us of the bench.

4. **Is a LIFE whose data are not 0x00 right?** Yes, it gets LIFE. One frame in checks_and_kinds is like that.

5. **Is a low on DOWN late in the time from 100 to 1000 ns after the middle of bit 95 also fault 1?** Yes. In long_frames a
   surplus byte begins 900 ns after the middle of bit 95.

6. **A right frame that begins before DOWN has been high for 2 us after a wrong one:** the node ignores all of it. DOWN is high
   for 1.9 us in cut_frames (fault 1) and for 1.5 us in checks_and_kinds (faults 2, 3 and 4).

7. **What is D exactly, when the computer stands still?** The time from the end of the frame whose report waits (or, if only
   LOST waits, from its earliest time) until the computer goes on. The next frame and the latest times come that much later. The
   earliest time of LOST, 2400 us, does not move.

8. **From when on does the node have to drive UP?** From 50 us after the start of its program, which is when `start_node`
   returns. Before that it may drive or release UP, but UP has to stay high. It never drives DOWN. The pins P2 to P7 are not in
   the text, so the tests do not judge them.

9. **Do the 400 us before the next frame also count after bits without a start word?** Yes.

10. **How long does D count for LOST?** Only until the next right frame, which starts the watch again. So the third LOST in
    silence has to come 2400 to 2800 us after its frame, although the computer stood still before.

## Where the tests differ from the proposal of the review

- Change 2: cut_frames has the cut inside the header, as proposed. The cut in the data of a frame to another address is not
  dropped but stands in silence now. Without it a node would pass that no longer listens after a foreign header.
- The option of part 3 is in. The frames of silence are in another order than proposed: after the second LOST come wrong frames
  with every fault and then the full waiting time, and other wrong frames come while the third LOST is awaited. So none of the
  four faults may wake the resting watch. That a wrong frame does not put LOST off is tried with all four faults before the
  first LOST, and with the faults 1 and 2 before the third.
- "Added after 08:05": both changes are in. Before the first LOST the cut frame comes third, not fourth, so that a frame with
  right checks still follows it directly. The same mistake is possible with a LOAD: a node that takes it at bit 95 and looks for
  surplus bits only then has lost it. So in long_frames a LOAD is ready now when DATA with a surplus byte comes.

## Left out on purpose

- The partner of the text never does it, and the text does not say what follows: frames before SETUP is complete, a run with
  wrong bits, a change 76 to 119 ns after a middle change (neither a border nor a middle), a middle change 141 to 165 ns after the
  one before, a low later than 1000 ns after the middle of bit 95 of a right frame, a frame 2 to 400 us after a wrong one.
- The text allows every outcome: whether LOST comes when a right frame ends between its two times, and whether a LOAD is used
  whose last byte came less than 200 us before DATA.

## Statements that no test checks

- Section 2: 3.3 V, and who drives UP before the program has run for 50 us. During the reset itself nothing is judged.
- Sections 7 and 8, duties of the partner: LIFE every 990 to 1010 us, its own watch and report, that it repeats nothing.
- Section 7: that the node never waits for an answer. It sends only answers itself, so there is nothing that a test could see.
- Section 3: a start word later than bit 23, which the partner never sends.
- Section 3: a start word with a single wrong bit is tried for the bits 0, 3 and 7 only.
- Section 4: a single wrong bit of the header check is tried for the bits 5, 9 and all fill bits, not for 0 to 4, 6 to 8 and 10.
- Section 4: a single wrong bit of the payload check is tried for the bits 6 and 7, not for 0 to 5.
- R11: "no other address" is tried with one strange address for each bit of the mask, not with all of them.
- Section 10: LOST while more than two whole LOADs wait, and more than twenty LOADs at once.
- R20 to R22: the earliest times, 0 us and 2400 us, are judged when a byte reaches the computer. A report that leaves the program
  some 5 to 60 us too early passes, so the 0 us are hardly tried. A report that leaves it up to 60 us too late passes as well.
- Whatever shows only after more than 13 ms, the length of the longest test, such as a counter that overflows.
