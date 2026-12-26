# Notes inv_n4

Start: Sat Dec 26 03:19:38 UTC 2026

Read until Sat Dec 26 03:25:29 UTC 2026: TASK, BENCH, spec, the four files of frozen/, architecture, isa3, petime, peasm_header, first_protocol, the bench files. Of pblock.md and tickgen.md only the headings: a slot is 250 instructions long, so a hart alone is fast enough.

## Plan (written before the first simulation)

1. Hart 0 of core 0 does everything, one thing after the other. No second hart, no core 1, no Protocol Block, no launcher.
2. Host FIFO: blocking rxb takes a command byte by byte. The payload goes to page 1 of the shared SRAM (stx), SUM is added up on the way with an end-around carry (modulo 255).
3. After the last byte the frame is built once in the order of the wires in the data memory (0xA0 on): LEN, SEQ, CRC, table order (+8 until N, then the next column), SUM. A resend sends the same bytes again.
4. CRC unit of the hart, MSB first and left aligned (polynomial 0xE800, start 0xF800), fed one bit at a time because the text takes bit 0 of each byte first.
5. One subroutine makes every slot: twait with 125 ticks gives both edges of CK, a counted delay puts the data change at 1.0 us, wrp and woe move the four data wires together, rdp reads them right after CK falls. Released wires: enable mask 0x01 instead of 0x1F.
6. Window: up to 20 calls of the same subroutine, the first value other than 0xF decides, then one closing slot.
7. Pauses: the timer is loaded at the last falling edge (40 us, or 1000 us after a failed command and at power-up) and runs on while the next command is read. waitp.to on CK = 1, which never comes, waits for its end and sets no late flag. So a bad command is answered inside the pause.
8. Reports: blocking txb right after the last falling edge, so the order stays and a full queue only makes the node wait.
9. May not work: the pads set output and enable one clock apart when the four wires are taken or left (spread up to 60 ns is allowed); the turn slot must not change the data before the release.
10. May not work: the times that hang on the queues (first edge 5 us after the last byte, at most 500 us after E, also behind a report that waits for a stopped computer); a late flag from a twait reached after a wait for the computer.

## Runs

- 03:26 firmware/inv_n4.pe assembled: 122 words. petime: UNDECIDED (state budget), both twait reached are always in time, least margin 98 of 125 ticks.
- 03:26:59 first run of ./run sim test_inv_n4 started (log out/1226T032659Z_sim_test_inv_n4.log).
- 03:45:45 end of this first run: 9 of 9 frozen tests pass. So the first run is also the first full pass; the program was not changed after it was written.

## Planted faults: what should notice them (written 03:31:22, before any of the copies ran)

1. bugs/inv_n4_bug_sum256.pe: the carry is not added back, SUM is modulo 256. Only payloads with a sum of 255 or more show it. Should fail with R7: test_both_examples (475 gives DB, not DC), test_random_frames_answered_in_every_window_slot, test_longest_frame_and_sums. The other six use short payloads with small sums and should pass.
2. bugs/inv_n4_bug_pause900.pe: after a failed command the next one starts about 903 us after the last falling edge instead of 1005 us. Should fail with R19: test_gives_up_after_four_attempts, the only test with a failed command. The other eight should pass.
3. bugs/inv_n4_bug_drop.pe: the first byte of a report is thrown away when the queue to the computer is full. Should fail with R21: test_slow_computer (the third report finds no room) and test_every_unknown_command (four bad bytes in a row bring eight bytes of reports). The other seven should pass: two bad lengths bring four bytes, and these just fit.

## Planted faults: what happened

1. sum256 (log out/1226T034602Z_sim_test_inv_n4.log, ended 04:28:56): 3 of 9 fail, 6 pass, as written above. All three say R7, first "byte 23 of the frame (SUM) is 0xdb, it must be 0xdc" in test_both_examples; then test_random_frames_answered_in_every_window_slot and test_longest_frame_and_sums.
2. pause900 (log out/1226T034604Z_sim_test_inv_n4.log, ended 04:35:38): 1 of 9 fails, 8 pass, as written above. test_gives_up_after_four_attempts: "R19: a rising edge 903.40 us after the fourth failed attempt".
3. drop: a first run (log out/1226T043022Z_sim_test_inv_n4.log) was ended by me at 04:49 after two tests, both passed. My shell had given ./run a lower priority than it takes by itself, and the core is shared, so I started it again without that. The same holds for a first run on the four-state simulator (out/1226T043547Z_slow_test_inv_n4.log), ended in its first test. Neither of the two logs is a result.
   Second run (log out/1226T044852Z_sim_test_inv_n4.log, ended 05:09:54): 2 of 9 fail, 7 pass, as written above. test_every_unknown_command: "R21: the report of command 3 (bad command 03) is 03 04, it must be 1f 03". test_slow_computer: "R21: the report of command 4 (bad command 80) is 80 10, it must be 1f 80".

So each fault was noticed by exactly the tests named before, and by the statement named before.

## My own checks (extra/)

- check_frames.py runs the part of the program that builds the frame, instruction by instruction in Python, for every length from 1 to 64, both sequence bits and 40 payloads each: 5120 frames equal section 3 of the specification. The copy with fault 1 fails it. It is no simulation of the chip.
- test_extra_inv_n4.py mixes good and bad commands, right, wrong, late and lost answers, a computer that pauses inside a command and one that stops fetching. First on the node model (./run model): seed 1 failed there because of a mistake in my test, which let new bytes overtake waiting ones; corrected, both seeds pass (out/1226T045644Z_model_test_extra_inv_n4.log). Then on the chip: 2 of 2 pass (out/1226T050035Z_sim_test_extra_inv_n4.log).
- Times measured there on the chip: CK high and low 5000 ns each time; data change 960 to 1000 ns after the rising edge; resend 45.2 to 45.5 us after the last falling edge; next command 45.2 us or more after a success and 1005.5 us or more after a failure; first edge 9.8 us or more after the last byte.
- Four-state simulator (./run slow), three of the nine frozen tests, all pass: test_both_examples (05:19, first test of out/1226T051159Z_slow_test_inv_n4.log, a run of all nine that I then ended because it would have taken hours on the shared core), test_slow_computer (05:38) and test_gives_up_after_four_attempts (05:46). The other six did not run there.
- 05:29: one comment corrected in the program and in the three copies (when the data changes: 0.96 us by wrp, 1.0 us by woe). Without comments the four files are line by line the same as before, so no run was repeated.

## At the end (Sat Dec 26 05:47:08 UTC 2026)

**Result.** 9 of 9 frozen tests pass on ./run sim, in the first run, which ended at 03:45:45, 26 minutes after the start at 03:19:38. No contradiction between the tests and the specification was found, so there is no notes/problems.md.

**Words used.** 122 of the 1024 of core 0.

**Harts used.** One: hart 0 of core 0. There is no program for core 1.

**Parts of the chip used.** The timer of the hart (tset, tsetr, twait, and waitp.to as a wait that sets no late flag); its output and enable registers, written as a whole port (wrp, woe), and rdp; its CRC unit; the two host queues with blocking rxb and txb; the shared SRAM of core 0 (data memory 0xA0 to 0xE3 for the frame, page 1 for the payload). Not used: Protocol Block, launcher, tick generators, capture, delay lines, event flags, general outputs, the second hart and the second core.

**What was hard.**
- The pause of 1000 us after a failure has to run while a bad command is read and answered within 500 us, and a twait that is reached after the end of its period sets the late flag. The way out: load the timer at the last falling edge and wait for its end with waitp.to on CK = 1, which never comes.
- The levels and the enables are two instructions. In slot 1 the levels must come first; in the turn slot they must not change before the release, so the last nibble stays in its register.
- The CRC of the text shifts to the left but takes bit 0 of each byte first. Neither crc rd, 8 nor crc.lsb rd, 8 does that in one step, so the bits go in one by one.
- SUM modulo 255: with the carry added back 0xFF and 0 are the same number. Starting at 1 and taking 1 away at the end leaves only the right one.
- The wall time of the simulations: 19 minutes for the nine tests on the first run, up to 49 minutes later on the shared core.

**What does not work.** Nothing that I know of in the specification. What is not shown:
- petime gives no verdict (UNDECIDED, its state budget runs out in the loops that build the frame). The two twait it reached were always in time, with a margin of 98 ticks; counted by hand, at most 26 instructions lie between two twait in a period of 125. The late flags were 0 at the end of every test.
- Six of the nine frozen tests have not run on the four-state simulator. The program was never run on a real chip.
- While an attempt is on the wires no command is read, so only four bytes of the next one wait in the chip. The specification allows that.
