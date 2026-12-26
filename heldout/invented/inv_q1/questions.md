# Questions about the text of FourDrop

## 1. The nine questions of the first version

The new text answers all of them. For each: the answer, and what the tests do now.

1. **Sections 4 and 7, `82 c`: a reply that could not begin does not count, and the timer runs from the release of the wires.** The test takes only `82 00` now. The timer after such a reply is not tested (part 3, point 3.11).
2. **Section 7: a report longer than 16 bytes** may be later by 8 us for each byte, and it may end after the first reply pulse. The tests did so already.
3. **Section 7: the wires never wait, and the node keeps at least 16 report bytes.** The test holds back exactly 16 bytes now, before it was 13.
4. **Section 7, `85`: a byte reaches the node when the node is free to take it.** Tested now, see question 11.
5. **Section 8: the 100 us count from the start of the program.** In the test D0 is low from the reset until after the start, so nothing changes.
6. **Section 5: if both sides begin together, the partner gives way.** The tests did so already.
7. **Section 4: a second D wire that goes low after step 2 is no fault.** Tested now.
8. **Section 7: only the 1 ms before a request says when the node takes a byte.** The tests did so already. So that they end in a bounded time, they stop with a message when the node takes no byte for 2 ms, counted from the last byte and from the last change on the wires.
9. **Section 7: the node may take the rest of a command at once or after the exchange, and the 1 ms begins only when no exchange is open.** Before, the test counted the 1 ms from the last byte, in the middle of the exchange. Now it counts from the end of the exchange, see question 12.

## 2. New questions

For each: the place, the question, and the reading that the tests use.

10. **Sections 3, 4 and 5: is it a fault when A is low for a moment after a request, but high again before the reply is due?**
    Reading: no, because the reply can still begin in time. It begins at least 150 us after the release (section 3) and at most 600 us after t0 of the request (section 5). In the test A is low from 115 to 145 us after t0, so the reply has to begin 295 to 600 us after t0.
11. **Section 7: "The node takes a command only when no exchange is open". Does this hold for a wrong command byte, too?**
    Reading: yes, because the time of `85` begins when the node is free to take the byte. In the test the byte 02 comes in an open exchange, and `85` has to come after the `82` of this exchange.
12. **Section 5: when does the node accept a request, and when is an exchange over?** The text has times only for the reports.
    Reading: the node has accepted a request, at the latest, when its `81` is at the computer. So the test sends the bytes that have to come after the request only then. In the same way an exchange is over, at the latest, when its `82` is at the computer. The 1 ms of question 9 and the 500 us of question 11 begin there. (The review proposes 110 us after t0 of the acknowledge. With the node model this is almost the same moment.)

## 3. Points of the review that the tests do not follow, or only in part

The task asks for the checks of section 3 only where they cost little simulated time. All ten tests together take 59.7 ms with the node model, and the limit is 60 ms.

- **3.7** Not tested: the timer after an ignored acknowledge, and after a repeat that gets no fifth reply. Each needs 3 ms.
- **3.10** The review proposes a command that is longer than the queue of the chip: its rest has to stay with the computer until the exchange is over. The text does not ask for this. It says "No other limit says when the node takes a byte", so a node may fetch the bytes early and use them later. The tests check what the text says: `85` comes after the exchange (question 11), and a payload that is complete in an open exchange is not in the reply of this exchange.
- **3.11** Tested now: a repeat after a reply that could not begin, and A low only before the reply is due (question 10). Not tested: the timer after a reply that could not begin, and a send by the timer while a wire is low. Each needs 3 ms.
- **3.13** Not tested: a frame of 258 bytes, which needs 4 ms.
- **3.14** The exact limits of the reports stay as they are, because the link of the bench needs up to 60 us. The review says so, too.
- The two checks that can never fail alone (end of section 2 of the review) stay. The review calls them harmless.
