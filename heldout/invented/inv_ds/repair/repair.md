# inv_ds, rule 5.1: the next request must wait until the computer has the last report

**It is a limit of the chip: no program alone can keep this rule. One wire on the board and three more words of program can.**

**The rule.** The chip sends requests to a partner and gives the computer a short report on each. The next request may start only after the computer has taken the last byte of that report, and then within 1000 us.

**When it is broken.** The computer sends the next command ahead and then does not look at the chip for about 1 ms, as a busy PC may. A computer that reads each report before it sends the next command never meets the fault.

**The old program** (242 words) gives every computer the same time: the request starts 981 us after the last byte of the report is ready. A computer that takes this byte later gets the request too early.

**Why no program can do better.** A program can see that the queue to the computer is full (four bytes), but not that it is empty. A report of two bytes does not fill it, and the text allows no other byte. Take two computers: one reads the report at once, so the request has to come within 1000 us; the other reads it after 2 ms, so the request must not come before that. A program cannot tell them apart (output: `limit.log`):
- in a run, every input of both cores is the same for the two until the request starts, and the reading acts on nothing in the chip but the queue (`test_inv_ds_limit.py`);
- in the netlist, the reading gets from the queue to the cores only through the flag "full", whatever the program is (`limit_cone.ys`).

**The new program** (245 words) needs a wire from pin uo[1], which is high while a byte waits for the computer, to pin ui[3], an input that the protocol does not use. It holds the request back while ui[3] is high. If the computer is late, the request starts 101 us after the report is taken; if not, at the same time as before. **The new tests have this wire; the bench of the round does not.**

| Icarus, frozen circuit | Old program | New program |
|---|---|---|
| the two new tests, with the wire (`WIRE=0` leaves it out) | both fail (`rule_old.log`) | both pass (`rule_new.log`) |
| the 14 tests of the round, without it | all pass (`judge.log` of the round) | all pass (`round_new.log`) |

**The edge.** The text lets a request start 15 us early. The old program passes if the report is left for 940 us (10 us early) and fails at 950 us (20 us early). The new one passes up to 4 ms, the longest time in the tests. Tried besides, in Verilator and without a log here: 14 random reports left for up to 5 ms, and four tests of the round with the wire in place. All passed. The wire has not been tried on a real board.

**Cost:** three words, one input pin, 0.1 us. **Still not met:** without the wire the new program breaks the rule like the old one (`limit.log`), and ui[3] has to be low then, or no request starts. On the project's board a pin of the microcontroller drives ui[3]; it has to be released before the wire goes in. A later chip needs no wire if its wait instruction (`waite`) gets an event "queue empty"; its event bit 0 is unused. Work: 2026-12-27T05:00:35Z to 2026-12-27T07:32:56Z.
