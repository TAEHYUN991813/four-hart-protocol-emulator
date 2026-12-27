# Questions to the text of Tiltpair (inv_fp)

No question is open. The text has made a rule of each of the ten readings that the tests had chosen (its section 13), so no test
had to change for them; point 11 comes from the review, and the text answers it, too. Each point: the question, the rule as it is
now, and the events that depend on it. The events of a test are counted from 1, as in its failure messages; a short low of both
wires inside a pause does not count.

1. **Several faults (section 8, R22).** The first in the list or the first in time? A frame can have a wrong header check and
   break only later. Rule: the topmost in the list, so 0xE1 goes before 0xE2 and 0xE2 before 0xE3, wherever the faults are.
   Depends on it: event 10 of `wrong_header_check` (wrong header check, then both wires low for one bit time after the last
   bit: 0xE1) and event 6 of `wrong_payload_check` (wrong payload check, then P low for one bit time after the last bit:
   0xE1). Event 9 of `wrong_header_check` (wrong header check and wrong payload check: 0xE2) is the same in both readings.

2. **After a wrong start word (section 8, R24).** May the node find a run and a right start word further on in the same
   transmission, for example in the payload? Rule: no, nothing counts before 2 us of rest.
   Depends on it: event 5 of `wrong_start_word` (start word 0x37, payload 55 55 55 27 ..: nothing may happen).

3. **After a broken frame (section 8, R20).** If it goes on after a rest of less than 2 us, is all of it one wrong frame with one
   report, even if what follows looks like a good request? Rule: yes, and it ends where the first 2 us of rest begin.
   Depends on it: event 7 of `equal_wires` (a frame stops in its payload, 1.5 us of rest, then a whole request: one 0xE1 and
   no answer).

4. **The earliest report (section 9, R28).** May it come before the end of its cause, for example 0xE1 as soon as the frame is
   broken, or 0xB0 as soon as both wires have been low for 10 us? Rule: no byte of it.
   Depends on it: mainly the long causes show it, event 7 of `eight_equal_bits_missing_end` (a frame that goes on for 83 us
   after its fault), event 7 of `equal_wires` and event 3 of `slow_computer_and_restarts` (a restart of 100 us).

5. **The first request (section 6, R25).** The partner begins with sequence bit 0 after power-on and after a restart. What if it
   begins with 1? Rule: the request is new, too.
   Depends on it: `slow_computer_and_restarts` begins with bit 1 and uses bit 1 again after the restarts.

6. **The drivers (section 2).** How exactly do they go on and off, and is a high level from the pull-up enough? Rule: they keep
   the limits of the changes, 15 ns for the node, and the high wire is driven, too. Every answer is judged like this.

7. **The pause (section 6).** Does the partner also keep its 500 us after a wrong request and after a transmission that is no
   frame? Rule: yes. Only lows of 5 us or less may lie in a pause; those of the tests lie 380 us after the event before them and
   more than 100 us before the next one.

8. **The queue (section 9).** How soon does the node take bytes from it when it holds no load? Rule: within 500 us.
   The tests already needed that, so no event was added for it: the first request of `examples` and of `copies_loads_restart`
   starts exactly 500 us after the last byte of the load that it uses.

9. **Both wires low without rest before (sections 7 and 8).** A restart, or a part of the wrong frame? Rule: a part of the wrong
   frame. No test does this.

10. **Power-on (section 6).** Rule: the start of the node's program. On the bench that is 50 us before `start_node` returns, so
    the first event comes 450 us after it.

11. **"For a whole bit time" (sections 3 and 8, R20, R21; review, section 2, point 3).** A length of at least 149.7 ns, or the
    steady part of the bit? Rule: the whole steady part, which is what the tests had taken. The changes of the partner may be
    5 ns off, so a bit of it lasts 139.7 to 160.3 ns on the wires.
    Depends on it: the faults that are shorter than 149.7 ns on the wires, event 4 of `equal_wires` (both low for 139.7 ns),
    event 4 of `eight_equal_bits_missing_end` (P low for 148.7 ns after the last bit), event 6 of `wrong_payload_check` (the same
    for 149.1 ns) and event 6 of `wrong_start_word` (both high for 140.8 ns in the start word).

## The review

Everything that it asks for in section 2 is done, and points 1, 2 and 6 of its section 3. Nothing in it contradicts the text. The
other points of section 3 stay untested; the header of `test_inv_fp.py` names them.
