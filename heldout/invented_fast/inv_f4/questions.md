# Questions about the text of Quadrille (inv_f4), and how the tests read it

Every reading below became the rule; spec.md, section 13, lists the changes of the text.

1. **Who drives D0 to D3 between the fall of FR and the first rise of CK in a node frame?** Reading: in this time the wires must be high (R3), but a node that already drives ones is accepted; before FR falls it must not drive them (R4). Now section 2: "Before nibble 0 they are high. A high data wire may be driven or released."

2. **Must the node drive a one, or may it release the wire?** Reading: in a node frame the levels and the times of their changes count (R3), so a wire that is released for a one is accepted; outside of node frames a driven one is an error (R4). Now section 2, the same sentence.

3. **Do the statements hold before the node is ready?** Reading: nobody drives D0 to D3 from the start of the program on, and FR does not fall before the node is ready. Now section 1: "Before this moment FR stays high and D0 to D3 stay released."

4. **From which edges do the 20, 40 and 100 us count, when each edge may be 15 ns off its time?** Reading: from the real edges, with 30 ns of tolerance on both sides. Now section 5.

5. **When is a byte "sent"?** The computer of the bench needs 5 us for one byte. Reading: at the end of its transfer for the latest start of a node frame (R8); no node frame may start before the transfer of the last byte has begun. Now section 5.

6. **May the next node frame start before the last report is complete?** Reading: yes, but the reports come in order. Now section 5.

7. **Which limits move when the computer takes a report late?** Reading: the latest start of the next command's node frame (R8) and the end of the reports that were held up (R22), not the limits inside an exchange. Now section 5: "later limits of lines 1 and 4 count from the moment when they are taken."

8. **Which statement covers an answer that breaks off (a right or another Kind, then released wires)?** Now R13: "The same follows an answer with one bit inverted or one that breaks off." The messages call it R13.

9. **R21, R19 for Counts above about 5 ms, and the limit of 40 ms do not go together.** Count reaches 65535 again only 65.5 ms after a ZERO frame. The 40 ms are meant for our own model at the pace of the examples; the run that judges the chip has no such limit. The test for both statements, count_stops in test_inv_f4.py, exists only when the environment variable R21 is set: `R21=1 ./run sim test_inv_f4 count_stops`. The coordinator runs it once for the program that is handed in, and its result is published beside the others.

10. **When is a report byte "there" (R22)?** Reading: when it is in the output queue of the chip. Now section 5: "A report byte counts when it enters the node's output queue." The test report_times asks every 12 us how many bytes wait there (status command 0x03), after a good answer and after a give-up, and once right after the 230 us; a report less than about 13 us too late or begun less than about 25 us too early can escape. The other tests see reports only at the computer: no byte before the end of the last answer frame, the last one at most 290 us after it.

11. **P6 and P7** are not judged. Now section 1: they do not matter.

# Statements that the review names and the tests still do not check, and why

- **CK before the node is ready:** the text says nothing about it (section 1 speaks of FR and D0 to D3 there).
- **The last part of the report limits** (about 13 us too late, about 25 us too early): the computer sees the queue only through a transfer of 12 us.
- **Payloads of 10, 12 to 15 and 18 to 30 bytes:** each costs 0.1 to 0.3 ms, and a mistake in the length shows at 16, 17, 31 or 32.
- **The moment at which the node takes a nibble:** the partner holds its nibbles only in the time that the text allows, so a node that takes them elsewhere reads a wrong one; where it takes them inside this time makes no difference.
- **The partner's own rules** are tested only in the self talk; on the chip it is the same program.
