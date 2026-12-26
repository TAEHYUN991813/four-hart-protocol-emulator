# notes inv_fd

Start: 2026. 12. 26. (토) 03:19:31 UTC

## Plan (written before the first simulation, Sat Dec 26 03:25:16 UTC 2026)

1. Core 0 only, two harts. No Protocol Block, launcher, tick generator, capture or core 1: a bit lasts 37 ticks at least, enough for shin and shout.
2. Hart 0 is the bus: it waits for SEL and CK with waitp2.to, takes PD with shin.lsb about 180 ns after the CK fall and sets ND with shout.lsb.od about 340 ns after the CK rise (window 200 to 500).
3. Its timer runs from each SEL edge: 350 us for the missing end, 3.7 us for the release, about 20 us for the mark, 1050 us for the answer that nobody fetches.
4. After the SEL rise hart 0 releases ND, then judges count, check (sum with end-around carry, FF turned into 00) and address, builds the next answer frame in memory and pulls the mark.
5. Hart 1 is the computer side: it collects a command without blocking, runs it only when SEL is high and hart 0 is not inside a transfer, and is the only one that uses txb.
6. Reports of hart 0 go through a ring of 256 bytes in the shared SRAM (page 1). The write index moves only behind a whole report, so reports cannot mix and a slow computer cannot hold up the wires.
7. "Noted at the SEL fall" needs no copy: a BUSY byte keeps commands out from the SEL fall until the request is judged and its answer frame is built.
8. May not work: Z and C of waitp2.to in the order that I read (timeout first, then SEL), and the ND delay if the wait ends later than 40 to 80 ns after the edge.
9. May not work: the byte boundary, 13 instructions in a CK low of 740 ns (18 ticks); if it is late, ND of the next bit moves, not PD.
10. May not work: a command in the same moment as the SEL fall (it ends within 2 us, before anything uses the values), and a computer that sleeps longer than the ring is deep (whole reports are dropped then, the wires go on).

## Runs

- First run of the frozen tests: started Sat Dec 26 03:26:49 UTC 2026 (./run sim test_inv_fd, 219 words, petime PASS before it). Result: 14 of 14 pass, ended Sat Dec 26 03:50:57 UTC 2026 (log out/1226T032649Z_sim_test_inv_fd.log)
- First full pass: this same first run, 03:50:57 UTC, 31 min 26 s after the start. The program has not been changed since
- My own tests, extra/test_extra_inv_fd.py: first run 03:31 to 03:43 UTC, 2 of 3 pass. The failure was a mistake of the test (it did not tell the partner that the computer had been asleep: p.moved was old), not of the program; the phase sweep had only one phase. Both corrected, second run 03:43 to 04:00 UTC: 3 of 3 pass (log out/1226T034321Z_sim_test_extra_inv_fd.log). Measured at 40 phases of the edges, 1 ns apart: an answer bit 321 to 359 ns after its CK rise (200 to 500), release 3.72 to 3.76 us (3 to 4.5) and mark 19.80 to 19.84 us (6 to 40) after the SEL rise, missing end 350.1 us (300 to 400), drop 1050.1 us (1000 to 1100). A computer that sleeps through 41 transfers gets 49 of 80 reports, all whole and in order, and every mark and answer is in time
- out/1226T035113Z_sim_test_inv_fd.log is a run of bugs/bug_65th_clock.pe that I stopped after 6 minutes, because I had started ./run with one nice too many on a core that is shared; it says nothing and was started again at 03:58 UTC
- Four-state simulator (./run slow), the same program: all 14 frozen tests pass, in two runs beside each other because it is slow. Tests 1 to 9 in out/1226T043305Z_slow_test_inv_fd.log (04:33 to 05:56 UTC), tests 10 to 14 in out/1226T045037Z_slow_test_inv_fd_test_answers_in_a_row,... .log (04:50 to 05:48 UTC). I stopped the first run by its process id after its ninth test, since the other run had done the rest: the five FAIL at the end of its log are the tests that this cut off (the running one after 1.4 ms, the others after 0 ns), not results

## Planted faults: what should notice them (written Sat Dec 26 03:32:43 UTC 2026, before any of them has run)

| Copy | Changed line | Should be noticed by |
|---|---|---|
| bugs/bug_65th_clock.pe | behind the 64th bit the shift register gets 00 instead of FF, so a 65th CK rise pulls ND low | test_wrong_count (65 clocks, section 4.2) and test_random_frames (its fourth transfer has 90 clocks and no answer); the 12 others pass |
| bugs/bug_drop_early.pe | DROP_H 5F instead of 64: the mark ends about 999 us after the SEL rise, 1 us too early | test_answer_not_fetched only (R17, 1000 to 1100 us) |
| bugs/bug_not_busy.pe | BUSY is not set at the SEL fall: a command that came during a transfer is done before its request is judged | test_values_of_the_request only (R13: the request for 99 while SETUP 99 waits) |

What happened (./run sim test_inv_fd with FW=bugs/<file>, all 14 tests each):

- bug_65th_clock.pe, 03:58 to 04:28 UTC: 12 of 14 pass, as predicted. test_wrong_count: "section 4.2: ND must be released after a 65th CK rise: ND is still low 500 ns after CK rise 65". test_random_frames: "R10: ND stays released in a transfer without an answer, but ND went low 322 ns after CK rise 65"
- bug_drop_early.pe, 04:00 to 04:30 UTC: 13 of 14 pass, as predicted. test_answer_not_fetched: "R17: the end of the mark came 998.86 us after the SEL rise of the request, allowed are 1000.00 us to 1100.00 us"
- bug_not_busy.pe, 04:28 to 04:50 UTC: 13 of 14 pass, as predicted. test_values_of_the_request: "R13: no mark follows a transfer with 64 clocks and PD 99 DE AD BE EF 01 02 D7, but ND went low 19.82 us after the SEL rise"

## End

- Words used: 219 of 1024, all in core 0: hart 0 145 (18 of them the two subroutines), hart 1 74. No firmware/inv_fd_core1.pe.
- Harts used: 2, harts 0 and 1 of core 0. Hart 0 is the bus, hart 1 the computer side.
- Parts of the chip used: the timer of hart 0 (tset, tsetr, twait, waits with .to), waitp and waitp2, shin.lsb and shout.lsb.od, 35 bytes of data memory, page 1 of the shared SRAM as a ring of 256 report bytes, event flag 4 (start of hart 0 after the memory is set up), the two host FIFOs. Not used: Protocol Block, launcher, tick generator, CRC, capture, delay lines, core 1.
- What was hard: (1) finding the few rules that matter in long pages: Z and C after waitp2.to, the timer that stays at 0 after a time-out, one level of call, which shared bytes are free; (2) "noted at the SEL fall" with commands on another hart, solved with a BUSY byte in place of a copy; (3) keeping the wires in time whatever the computer does, solved with the ring; (4) a full run takes 20 to 30 minutes on the shared core, so the predictions were worked out on paper first.
- What does not work, or is outside the text: a computer that sleeps through more than about 24 full transfers loses the later reports, each as a whole, and is not told; the count of E2 is modulo 256; there is no filter, so a spike on CK or SEL that the synchronizer sees counts as an edge; a SEL fall earlier than 20 us after the SEL rise of an own request is seen late (the text asks for 50 us).
- No contradiction between a test and the specification was found, so there is no notes/problems.md.
- Rule of this computer that I did not keep to the letter: the very first "ls" of this folder (before I had read TASK.md) and three "sleep" commands at 04:55 UTC ran without the prefix "taskset -c 8 nice -n 19"; so did shell built-ins such as cd and echo in front of prefixed commands.
- Outside this folder: I listed the names in /dev/shm/inv5_tmp once (03:58 UTC) and later asked whether my own folder there still existed, to see that ./run had cleaned up after I stopped it; I opened no file there. The harness puts the instructions and the memory index of this computer into every session before it starts; I opened none of the files that it names, and it says nothing about the instructions of this chip or about this protocol.
