# Questions about spec.md

Every question with the reading that the tests used until it was answered. Where two readings were possible, the tests took the one that asks less of the node.

**Section 13 of the text now answers all of them, and the tests follow the text.** It agrees with the readings below except for three details, marked with "Answer" (1, 9 and 12).

1. **Flags B1 and B3 (P=0, S=1) with a right check.** Section 4 says that S is 0 without a payload, but section 9, point 1, does not count such a header as wrong, and section 5 does not list it among the headers in use. Reading: a receiver takes it as a good header. The partner never sends one, so no test depends on it. In the node's own frames R4 demands S=0. *Answer (9.3): S does not count with P=0. So such a header has to be taken as a good one, and payloads_both_ways now sends B1 82 as an acknowledgment.*

2. **ND between the rise of SEL and its release.** Section 3, point 5, says that the node keeps the last bit until SEL rises and releases ND 40 to 125 ns later. It does not say whether the level may change in between while the node still drives it. Reading: only a release earlier than 40 ns or later than 125 ns is a fault, a change of the level in between is not.

3. **SEL rises 100 to 110 us after its fall.** Then two rules for the release of ND overlap (40 to 125 ns after the rise, 100 to 110 us after the fall), and a node that notices the missing end at 109 us has seen the rise before. Reading: the text leaves this open. The partner raises SEL either before 100 us or after 110 us, never in between.

4. **Two changes of ND after the same rise of CLK.** Section 3, point 3, and R2 give the window of 40 to 125 ns, but do not say that ND may change only once in it. Reading: every change inside the window is allowed; the level counts from the end of the window on.

5. **Missing end, seen from the partner.** Section 9 says "Nothing in the frame counts", but the sentence stands where the node is the one who notices. It is not said whether the partner may still take a frame of the node that came whole before SEL got stuck. Reading: the frames of both sides are lost. The partner takes neither payload nor acknowledgment from such an exchange, and its own sending in it breaks off as well (its 900 us begin 100 us after the fall).

6. **The exchange after a wrong one.** Section 6 gives the time after an exchange of 2 bytes and after one of more than 2 bytes, not after one of fewer than 16 bits. Reading: up to 16 bits count as 2 bytes (the next exchange starts 1.99 to 2.01 ms after the start, but never less than 600 us after the end), more than 16 bits count as more than 2 bytes. This concerns only the partner; the node has to be ready 600 us after every end.

7. **When may the node take the bytes of the next command?** Section 10 says that the node takes the next command when the payload before is delivered or has failed. A program that reads the bytes earlier and keeps them can be seen from the computer, but breaks nothing on the wires. Reading: this is not judged. The tests look for a node that gives up too early on the wires instead: a good header that ends 899 us after the fourth sending comes before the failure, so the next command still has to wait for another one. (That header does not acknowledge; an acknowledgment at that moment is not tested.)

8. **How far does "every later time moves by that delay" go?** Section 10 does not say how the delay is measured when the computer is late. Reading: the delay is the whole time in which the computer moves no byte. The partner starts its next exchange so much later, and every latest time that counts from a moment before the end of that pause gets so much longer. The least times (900 us, 5 ms, 100 us) do not get shorter.

9. **A good header just after the 5 ms.** Section 8 taken word for word asks for 0xE4 even if a good header ends 5.01 ms after the last one. A node that looks at its clock only between two exchanges would not notice. Reading: if a good header ends 5.0 to 5.4 ms after the last one, both ways are right (with the 60 us of the bench: up to 5.46 ms). Before 5.0 ms no 0xE4 may come, and after 5.4 ms it has to have come. *Answer (8): only a good header within 5.4 ms may prevent the report; the 60 us of the bench are no longer added to that.*

10. **A wrong payload while the partner waits for its acknowledgment.** To save time some tests put a wrong payload into the exchange in which the partner should send P=0, because its own payload waits for its acknowledgment (section 7, point 4). Reading: section 9 judges every frame by itself, whatever the sender was allowed to send, so the node reports 0xE2, keeps its A, and lets the header count. The same holds for a frame with P=1 in the first exchange.

11. **Bits behind a header with P=0.** Section 9, point 3, says that they are ignored. Reading: this holds for any number of them, also if it is not a multiple of 8 or if more than 152 bits come. Such a header is good, and there is no report.

12. **How soon does the node have to take a command?** The 600 us of section 10 begin with the last byte, but the chip holds only four bytes that its program has not asked for. A node that never asks for the others would never have to send, and no statement would be broken. Reading: once section 7 allows a new payload, the node has to take the whole command within 600 us, plus 25 us for each of its bytes, which the computer needs. A test complains only if the command is still not taken after that. *Answer (10, R13): the time begins when a whole command waits and section 7 allows a new payload, that is at the end of an exchange. The tests had counted from the start of the next one, and had looked only for a command that was never taken. Now a command that is taken too late is a fault as well.*

13. **"Earlier if the partner has a payload to send" (section 6).** It is not said whether this also holds while the payload has to wait, for a new good header or for the end of the 900 us. Reading: it does. The partner starts such an exchange 600 us or more after the last end, with P=0. The node cannot know the reason, and has to be ready 600 us after every end anyway.

14. **The partner's own 900 us while the computer is late.** Section 10 says that every later time moves by the delay of the computer. Reading: this gives the node more time, and the start of the next exchange moves, but the partner may still send its payload again if that exchange starts more than 900 us after its sending. For the node this is a payload that has come again (section 9, point 5).

## After the review

All four changes of its section 2 are made, and the text contradicts none of them. Of the statements in its section 3 the tests now also check: A behind a payload that has come again, a new payload right behind a missing end and right behind a wrong header, a sending with a missing end as one of the four with its 900 us at the early side, S=1 with P=0, and ND in the first 50 us. The others are named at the head of tests/test_inv_fs.py. After the fourth sending only one exchange fits into the 900 us, and it is used for the header that ends 899 us after it; an earlier or a later one would need four more sendings, about 4 ms. A new payload after 0xE4 needs another 5 ms.
