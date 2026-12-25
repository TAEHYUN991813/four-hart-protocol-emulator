# Result, blind round 4, pick 6: ds1302

Filled by `tools/heldout_r4_fill.py` from the final runs of `final_judge.sh` and the coordinator's decisions; see `heldout/judge_rules_blind4.md`, `heldout/final_run_rule_r4.md`, `heldout/final_run_rule_r4_add1.md` and the section of `docs/flexibility.md`.

This page is the coordinator's record. The firmware session's own documents (preregistration, result, failures, the model review) are in [heldout/r4/ds1302/](r4/ds1302/), unchanged from the pick's official commit. Which test caught each planted bug, the frozen one named for it or a test of the session, is in [heldout/planted_bugs_r4.md](planted_bugs_r4.md).

Ended is the time of the session's result document, 1 to 3 minutes after the end of its last run; rule 4 says "to the last run", and the same reading is used for all six picks.

| Item | Value |
|---|---|
| Outcome (by the frozen tests, first count) | pass |
| Outcome (after any test correction) | pass |
| Started (UTC) | 2026-12-23T01:07:39Z |
| First full pass (UTC, the session's own run) | 2026-12-23T01:44:07Z |
| Ended (UTC) | 2026-12-23T03:33:00Z |
| Time taken | 2 h 25 min |
| Firmware words | 324, two harts of core 0, no Protocol Block (the preregistration expected 250 to 330) |
| Final run (final_judge.sh) | TESTS=12 PASS=12 FAIL=0 SKIP=0 of the 12 frozen tests, 12 single-test runs |
| Firmware commit of the final run | 0641ffca |
| Test commit of the final run | 1bb02eac |
| Controls failing as named | 4 planted bugs: 3 caught by the frozen test named for them; the 4th (a time read while it changes) passes all 12 frozen tests, run by the director after the result, and is caught only by the session's own boundary test: a gap in the frozen tests |
| External judge | sigrok spi decoder with the command frozen in ds1302_model.py, run by the director on commit 0641ffca: the 48 expected bytes in order; a changed expected byte and cpha=1 both differ |
| Board | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 4 of the 12 frozen tests (judge, ce, ram_burst, second), two runs: the sigrok spi decoder gives PASS on every row; no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 |
| What the chip could not do | RTL simulation, and replay on an FPGA board of the tests in the Board row only: no gate-level run. The clock was run with a shortened second (SECOND_MS = 1), or with the 1 ms grid shortened to 10 us for the count of 1000; a real second was not run. The 5 V timing column is outside the task and test_ds1302_figure4 fails in it. The trickle charger is a register only |

## Final runs (every run, also those that did not count)

- ds1302_1223T033351Z_test_ds1302_calendar: test_ds1302_calendar firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T033351Z_test_ds1302_ce: test_ds1302_ce firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T033351Z_test_ds1302_clock_burst: test_ds1302_clock_burst firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T033614Z_test_ds1302_extra_clocks: test_ds1302_extra_clocks firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T033812Z_test_ds1302_figure4: test_ds1302_figure4 firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T033845Z_test_ds1302_judge: test_ds1302_judge firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T033845Z_test_ds1302_ram: test_ds1302_ram firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T033934Z_test_ds1302_ram_burst: test_ds1302_ram_burst firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T034013Z_test_ds1302_registers: test_ds1302_registers firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T034102Z_test_ds1302_second: test_ds1302_second firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T034211Z_test_ds1302_slow_clock: test_ds1302_slow_clock firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- ds1302_1223T034412Z_test_ds1302_write_protect: test_ds1302_write_protect firmware 0641ffca tests 1bb02eac rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted

## From the review

Rests on GATE/blind4_20261222/review/ds1302_sub3.md (result review by sub3; sub2 reviewed the tests). GATE/ is kept outside the repository.

Findings of the review:
- The evidence logs are not in commit 0641ffca. The control copy chosen by DS1302_FW is not printed in the logs, so logs are matched to copies only by start order and failure text (the texts differ, so the match is not ambiguous). The coordinator listed this as a limitation to disclose (2026-12-23 12:56 KST).
- `ds1302_bug_tear` (changes the visible time in place) was run only against the session's boundary test, not against the frozen tests. The result document says so, but it leaves open whether the frozen tests miss this bug, which would mean they do not check the "secondary (user) buffers" of datasheet p. 6. The review suggested one run of the 12 frozen tests (about 30 minutes). The coordinator decided at 12:56 KST, before seeing a result, to run it and to disclose a pass as a frozen-test gap without changing the judgement. At 13:58 KST all 12 frozen tests passed on bug_tear (judge_ds1302/tear_1223T043351Z). Because the bug copy and the firmware are both 324 words, a control was run: at 14:08 KST the boundary test test_ds1302_edge_read_over_change failed with the same call and bug firmware e97714e2 ("no legal answer"). The coordinator then recorded the gap in decisions.json; the official judgement (12 of 12) did not change.
- The sigrok decode of the judging run was not saved to a file. judge.vcd was kept, and the reviewer decoded it again (48 bytes in order).
- "Outcome: pass" has no qualifier next to it. Gate level, SDF and board are stated only in the body and in "Not done".
- Times were measured by the testbench at the core pin. The pad, the rise time of external lines and the real input thresholds of a DS1302 are not included. The worst tCDD, 470 ns, is 59 % of the 800 ns limit.
- A real second (SECOND_MS = 1000 on the 1 ms grid) was not run; the document says so. The count to 1000 was checked only with a copy that changes one constant.
- Frozen test vs source, noted only: only the 2.0 V timing column is judged, the slower of the two columns, which the result also states; test_ds1302_extra_clocks requires a write with bit 7 = 0 to be refused, as p. 5 says; a read with bit 7 = 0 is not defined by the source. No requirement contrary to the source was found.

Coordinator mistakes (from ASSIGN_notes.md):
- 2026-12-23 09:18 KST, concerns all six picks: the six test-writing sessions shared one scratch folder because the coordinator did not give each its own. The ds1302 test-writing session took scratchpad/extra/*.py as its own and deleted it at 09:17:08; it may have held files of the hdq session, and sim.sh may have been overwritten. Each session was then given its own folder.
- 2026-12-23 09:30 KST: the ds1302 test-writing session (with amiga_kbd) read ASSIGN_r4_ADD1.md and so learned the gap in item 2 (the timer state after `.to`). The cause was that kit/PROMPT_test.md did not tell sessions not to open the assignment documents (coordinator). At 09:30 KST the coordinator told the session not to put that content in its tests and documents. The test writer does not write firmware; the firmware session started fresh and did not read outside its isolated folder (read log check). The fact is to be written in the result document.
- 2026-12-23 12:39 KST: the first run of the external judge (sigrok spi) gave no result because it was cut off by a 110 s limit that the coordinator itself set (incomplete_timeout_1234). The next run gave EXTERNAL PASS, 48 of 48 bytes.
- Coordinator's mistake (all picks; stated by the coordinator, not in ASSIGN_notes.md): the board replay of rule 5 was left out of the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST (GATE/blind4_20261222/board/PREREG_board_blind4.md, kept outside the repository).
- Board: not run at the time of writing; the board replay of rule 5 is recorded separately.
