# Result, blind round 4, pick 4: mbus

Filled by `tools/heldout_r4_fill.py` from the final runs of `final_judge.sh` and the coordinator's decisions; see `heldout/judge_rules_blind4.md`, `heldout/final_run_rule_r4.md`, `heldout/final_run_rule_r4_add1.md` and the section of `docs/flexibility.md`.

This page is the coordinator's record. The firmware session's own documents (preregistration, result, failures, the model review) are in [heldout/r4/mbus/](r4/mbus/), unchanged from the pick's official commit. Which test caught each planted bug, the frozen one named for it or a test of the session, is in [heldout/planted_bugs_r4.md](planted_bugs_r4.md).

Ended is the time of the session's result document, 1 to 3 minutes after the end of its last run; rule 4 says "to the last run", and the same reading is used for all six picks.

| Item | Value |
|---|---|
| Outcome (by the frozen tests, first count) | pass |
| Outcome (after any test correction) | pass |
| Started (UTC) | 2026-12-23T00:52:25Z |
| First full pass (UTC, the session's own run) | 2026-12-23T04:40:14Z |
| Ended (UTC) | 2026-12-23T08:48:07Z |
| Time taken | 7 h 55 min |
| Firmware words | 138, one hart, no Protocol Block (the preregistration expected about 120) |
| Final run (final_judge.sh) | TESTS=12 PASS=12 FAIL=0 SKIP=0 of the 12 frozen tests, 12 single-test runs |
| Firmware commit of the final run | b76ccf4c |
| Test commit of the final run | e942ea3d |
| Controls failing as named | 7 planted bugs named in the preregistration: 5 caught by the frozen test named for them, 2 missed (stopbit: stop bit not checked; nofollow: a long frame not followed by its L field), because the firmware also watches the line before it answers and drops the answer. Both are caught by the session's own boundary tests; those two controls, and a third bug (resync), were added after the preregistration, each with its test written down before its run |
| External judge | none: sigrok has no M-Bus decoder, only a UART decoder for the characters |
| Board | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 3 of the 12 frozen tests (rsp_fixed, snd_nke, foreign_telegram), two runs: registered word NOJUDGE (the registration has no independent decoder for this task); no captured sample differs from the RTL simulation (edge times within 1 clock); a UART decoder, for reference only, reads the listed characters. evidence/board_blind4_278a2d1c_20261224 |
| What the chip could not do | RTL simulation, and replay on an FPGA board of the tests in the Board row only: no gate-level run, no M-Bus transceiver or meter. SND_UD and REQ_UD1 to this slave, secondary addressing, change of the bit rate by telegram, more than one RSP_UD telegram and collision detection are not built; 19200 and 38400 Baud were not run. For this firmware the passes of test_mbus_faults and test_mbus_foreign_telegram do not show that the stop bit is checked in every character or that a long frame is followed to its end; the session's boundary tests every_fault and long_faults do |

## Final runs (every run, also those that did not count)

- mbus_1223T084921Z_test_mbus_2400: test_mbus_2400 firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T084921Z_test_mbus_300: test_mbus_300 firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T084921Z_test_mbus_addresses: test_mbus_addresses firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T091008Z_test_mbus_faults: test_mbus_faults firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T091417Z_test_mbus_fcb: test_mbus_fcb firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T093819Z_test_mbus_foreign_telegram: test_mbus_foreign_telegram firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T094030Z_test_mbus_model: test_mbus_model firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T094034Z_test_mbus_model_bugs: test_mbus_model_bugs firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T094037Z_test_mbus_repeat_after_time_limit: test_mbus_repeat_after_time_limit firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T094740Z_test_mbus_rsp_fixed: test_mbus_rsp_fixed firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T100010Z_test_mbus_rsp_variable: test_mbus_rsp_variable firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- mbus_1223T100233Z_test_mbus_snd_nke: test_mbus_snd_nke firmware b76ccf4c tests e942ea3d rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted

## From the review

Rests on GATE/blind4_20261222/review/mbus_sub3.md (result review by sub3; sub2 reviewed the tests). GATE/ is kept outside the repository.

Findings of the review:
- Missing record (3-1): the boundary-test model-side run at 01:03:38 UTC ended with a cocotb error (`AttributeError: 'RegressionManager' object has no attribute '_running_test'`, no summary line). It does not affect the result, but one line in the run list is recommended. The coordinator listed it as a correction to disclose (2026-12-23 18:01 KST).
- Missing record (3-2): in the model-side run at 01:03:45 UTC, test_mbus_edge_gaps failed ("SND_NKE and a character 16h more: the slave sends where no answer is due"). At 01:04:47 UTC the boundary test was changed and this case moved to test_mbus_edge_choices, which has no model side; gaps then passed at 01:04:09 and 01:05:09 UTC. The document gives "one more character" as its own choice but not the order of changing the boundary test after seeing the model result. Not a rule breach (not a frozen test); one line is recommended. The coordinator listed it to disclose (18:01 KST).
- Recommendation (4-1): test_mbus_faults puts a stop-bit error only in the last character, and test_mbus_foreign_telegram only uses characters that follow the inner telegram without a pause. For a slave that watches the line before answering, these PASS results do not show the properties the descriptions state ("checks the stop bit", "follows the L field to the end"). The review agrees these are not test errors, but recommends one line in the result document. The boundary tests every_fault and long_faults fill the gap (the coordinator also names bugs stopbit2 and nofollow2). The coordinator listed this line to disclose (18:01 KST).
- Frozen test asks less than the source (4-2): master bits have zero error (no number in the source; the boundary test checks plus or minus 4 %); REQ_UD2 with FCV = 0, one extra character and optional features are not tested. On "one extra character" this firmware (cancels its answer) and the test model (answers) behave differently, and the frozen tests do not ask.
- Frozen test asks more than the source (4-3), declared with * in its header: 11 bit times counted from the end of the stop bit, a cut telegram ends at a pause, a start bit is an error if only its first 1/8 is space, edges within plus or minus 1/16 bit. This firmware passed all of them.
- External decoder: sigrok-cli on this PC has no M-Bus decoder (modbus is another protocol); DSView is not on this PC and one search found none. Only character level (UART 8E1) can be checked externally; there is no telegram-level external judgement. The coordinator recorded this (18:01 KST).
- The explanations of the two missed bugs (stopbit, nofollow) were confirmed by reading the firmware and frozen-test code, not by running the simulation again.

Coordinator mistakes (from ASSIGN_notes.md):
- 2026-12-23 15:49 KST (06:49 UTC): the coordinator sent a message to the running mbus firmware session (ae12277f). It was resource information only: the limit of simultaneous simulations on this PC was raised from 2 to 4. It said nothing about the task, and the deadline 17:52 KST stayed. The review records 4 simultaneous runs from 06:48 UTC as allowed by the coordinator, and the result document lists it.
- 2026-12-23 09:18 KST, concerns all six picks: the six test-writing sessions shared one scratch folder because the coordinator did not give each its own; the ds1302 session deleted scratchpad/extra/*.py at 09:17:08, and sim.sh may have been overwritten. Each session was then given its own folder.
- 2026-12-23 09:30 KST, concerns all six picks: kit/PROMPT_test.md did not tell the test-writing sessions not to open the assignment documents. For mbus, the check of tool inputs and outputs found that the session did not see the ASSIGN_r4_ADD1.md sentence.
- Coordinator's mistake (all picks; stated by the coordinator, not in ASSIGN_notes.md): the board replay of rule 5 was left out of the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST (GATE/blind4_20261222/board/PREREG_board_blind4.md, kept outside the repository).
- Board: not run at the time of writing; the board replay of rule 5 is recorded separately.
