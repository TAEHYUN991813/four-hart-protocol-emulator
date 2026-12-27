# Questions about the text of Stretto

I found no contradiction: both examples, their tables, check bytes and levels come out right when they are computed from sections 3 and 4. These places leave something open. The tests follow the reading that is given here.

| Place | Question | My reading, and what the tests do |
|---|---|---|
| Section 6, chord; section 4 | Up to 131 notes can stand before a chord. Then the node needs more own digits than the 32 bytes of a command can have. Which are they? | Missing own bytes are 00 (section 4), so the digits after d32 are 0. One subject with 131 notes and a chord on the last place checks it. |
| Section 5, item 2 | The limit of 1200 us counts from the last byte that the computer has sent. What if the node takes no bytes, so that the computer cannot send the rest? | The limit counts from the last byte that went to the node. A node that takes none for 1200 us, while it has nothing else to do, fails. |
| Section 5, items 2 and 6 | Are these limits measured at the node or at the computer? | At the node. The bench needs up to 60 us for a byte, so the tests allow 60 us more on each limit that they can only see through the computer: 1200 us for the call, 200 us + r x 10 us for the report. |
| Section 5, item 6; section 7 | A report of 34 bytes may take 540 us, and the call of the next frame may come after 20 us. Then the limit of the next, shorter report can end before that of the long one, but the reports keep their order. | Section 7: the limit counts that much later. The limit of a report counts from the last of these: the end of its frame, the last byte of the report before, the moment when a stopped computer goes on. |
| Section 5, item 6 | "Its first byte comes after the last change of the subject": may the report come before the end of the frame, which is 11.25 us after the last place? | Yes. Only a report before the last change fails. |
| Section 3, places; section 6 | "Only the last four notes are always on places in a row, unless it has a chord": is the rhythm free everywhere in a subject with a chord, also in its last four notes and before the chord? | Yes, each change is one or two places after the one before, up to the end. |
| Section 6, chord | "Each within 100 ns of it": can two changes of one chord be 200 ns apart? | Yes, one 100 ns before its place and one 100 ns after it. On place 0 they are at most 100 ns apart. |
| Section 6, wrong length | The last four own digits "may be anything". May such a note be missing, or change two wires? | No. Each is one change of any one wire, at its time. |
| Section 2 | May the node drive a high A wire or release it as it likes, also in turn? | Yes, the tests look only at the level of A0 to A3. That it drives an S wire is a fault at any level. |
| Section 5, item 3; section 6, no subject | What if the subject begins between 200 us and 250 us after the call? | The partner never does it, so no test looks at it. |
