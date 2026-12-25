# Result, blind round 4, pick 3: x10_tw523

Filled by `tools/heldout_r4_fill.py` from the final runs of `final_judge.sh` and the coordinator's decisions; see `heldout/judge_rules_blind4.md`, `heldout/final_run_rule_r4.md`, `heldout/final_run_rule_r4_add1.md` and the section of `docs/flexibility.md`.

This page is the coordinator's record. The firmware session's own documents (preregistration, result, failures, the model review) are in [heldout/r4/x10_tw523/](r4/x10_tw523/), unchanged from the pick's official commit. Which test caught each planted bug, the frozen one named for it or a test of the session, is in [heldout/planted_bugs_r4.md](planted_bugs_r4.md).

Ended is the time of the session's result document, 1 to 3 minutes after the end of its last run; rule 4 says "to the last run", and the same reading is used for all six picks.

| Item | Value |
|---|---|
| Outcome (by the frozen tests, first count) | pass |
| Outcome (after any test correction) | pass |
| Started (UTC) | 2026-12-23T00:48:27Z |
| First full pass (UTC, the session's own run) | 2026-12-23T02:30:43Z |
| Ended (UTC) | 2026-12-23T03:16:31Z |
| Time taken | 2 h 28 min |
| Firmware words | 155, one hart, no Protocol Block (the preregistration expected 90 to 130) |
| Final run (final_judge.sh) | TESTS=12 PASS=12 FAIL=0 SKIP=0 of the 12 frozen tests, 12 single-test runs |
| Firmware commit of the final run | 01216754 |
| Test commit of the final run | 584e012e |
| Controls failing as named | 5 planted bugs: 4 caught by the frozen test named for them, 1 by the session's own boundary test, which the session had made stricter before that control had a result |
| External judge | none |
| Board | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 3 of the 12 frozen tests (tx_pair_dim, realtime_tx, rx_latest), two runs: registered word NOJUDGE (the registration has no independent decoder for this task); no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 |
| What the chip could not do | RTL simulation, and replay on an FPGA board of the tests in the Board row only: no gate-level run, no TW523 module. True times were run for six half cycles of sending and one received block; the other tests run every time of the source at 1/25. The frozen test accepts a sample time of 200 to 900 us, wider than the 500 to 700 us of the source. The source is a scanned third-party copy that was not compared with an original |

## Final runs (every run, also those that did not count)

- x10_tw523_1223T031711Z_test_x10_echo_differs: test_x10_echo_differs firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T031711Z_test_x10_model_faults: test_x10_model_faults firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T031711Z_test_x10_model_references: test_x10_model_references firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T031713Z_test_x10_model_talk: test_x10_model_talk firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T031715Z_test_x10_realtime_rx: test_x10_realtime_rx firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T031718Z_test_x10_realtime_tx: test_x10_realtime_tx firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T032215Z_test_x10_rx_code: test_x10_rx_code firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T032600Z_test_x10_rx_earliest: test_x10_rx_earliest firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T033016Z_test_x10_rx_falling_start: test_x10_rx_falling_start firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T033715Z_test_x10_rx_latest: test_x10_rx_latest firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T034011Z_test_x10_tx_pair_dim: test_x10_tx_pair_dim firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- x10_tw523_1223T034048Z_test_x10_tx_zc_limits: test_x10_tx_zc_limits firmware 01216754 tests 584e012e rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted

## From the review

Rests on GATE/blind4_20261222/review/x10_sub3.md (result review by sub3) and GATE/blind4_20261222/review/x10_sub2.md (second result review by sub2, written without reading sub3's). GATE/ is kept outside the repository.

Findings of the sub3 review:
- The preregistration predicted "Size: 90 to 130 words"; the result is 155 words. The result document lists only the bug_block prediction as wrong and leaves out the size miss. The coordinator listed it as a correction to disclose (12:27 KST) and noted the miss again in its prediction comparison (20:16 KST).
- "The true times are covered by the two frozen tests" says more than was run. True times were run only for the first 6 half cycles of A/2 (realtime_tx) and one O/10 block (realtime_rx). The silence between requests, echo, late detection and a request just before a zero crossing were tested only at 1/25 scale. Suggested wording: "covered in part". The "less than about 40 us before it at the true times" value is [calculated] with no true-time measurement. The coordinator listed this as a correction to disclose (12:27 KST).
- The evidence logs are not in commit 01216754, and the control copy chosen by X10_FW is not printed in the logs. Logs are matched to copies only by start order and failure text (the texts differ, so the match is not ambiguous). The review recommends moving the out/ logs into evidence and printing firmware name and hash from the next round. The coordinator listed this as a limitation of the same kind as hdq (12:27 KST).
- The second addendum commit dc6559be is 6 s later than the start of the good-firmware run on the new test version, so the order is "at the same time", not "run after registration" (minor). The decision to strengthen the test was still made before the bug_block result (02:42 vs 03:00 UTC).
- "Result: pass" has no qualifier next to it; "Gate level and hardware: not run." is only on the last line.
- Times were measured at the core pin. The open-collector output of a real TW523, pull-up rise time and the pad are not included.
- A host that does not read, and FIFO overflow, are not required by the frozen tests. A blockage like bug_block is caught only by the session's own boundary test, and this is not written as a frozen-test gap. The coordinator split the planted bugs in decisions.json as "4 by frozen tests, 1 (bug_block) by the session's boundary test" (13:34 KST).
- Frozen test vs source, noted only: the envelope start is accepted only at 0 to +50 us after the detect transition (as fixed in the test review); the 50 us window is also applied to the 2nd and 3rd envelopes (an interpretation, strict for the chip); sending may start at either transition, while Figure 4 shows a rising one; Dim/Bright reports read NOTE 3 as "report blocks 1, 4, 7, ..."; the request and report byte format is an interface promise. No requirement contrary to the source was found.

Findings of the sub2 review:
- "Result: pass" on the first line has no qualifier. The review suggests adding "in RTL simulation".
- The logs are not committed (the document says so) and carry no firmware name or hash, only word counts. Control runs are told apart only by failure text and word count (bug_echo 157, bug_block 154, others 155). The firmware commit 68075db8 (00:56:31 UTC) is 4 minutes after the first simulation (00:52:31 UTC). The coordinator listed this as a limitation to disclose (12:55 KST).
- Path notation: the result writes `extra/test_x10_tw523_edge.py` and `extra/make_controls_x10_tw523.py`; in the commit they are under test/ (minor).
- "80 us" and "76 us" for the request just before a zero crossing are true-time conversions inside the scaled test; saying so would be more exact (minor).
- The frozen test accepts a sample time of 200 to 900 us after detect, wider than the 500 to 700 us of the source (p. 3); the docstring says so. The coordinator listed this (12:55 KST).
- Frozen test vs source, noted only: the pulse length uses the Figure 9 minimum (start within 200 us, 1 ms or more) instead of 1.1 ms (p. 3), the stricter of the two; NOTE 3 is not required on the receive side (missing, not contrary); most tests run at 1/25 scale, which makes the 50 us limit stricter. No requirement contrary to the source was found.

Coordinator mistakes (from ASSIGN_notes.md):
- 2026-12-23 12:17 KST: the coordinator assigned the x10_tw523 result review to sub3 by counting the third pick as an even number. sub3 had also reviewed the x10_tw523 tests. The registered rule is a different window from the test review. The coordinator recorded this as its own mistake at 12:52 KST; sub2 then reviewed the result again without reading sub3's review (12:55 KST), and both reviews are disclosed. The official judgement (frozen tests, 12 of 12) does not depend on this.
- 2026-12-23 09:18 KST, concerns all six picks: the six test-writing sessions shared one scratch folder because the coordinator did not give each its own; the ds1302 session deleted scratchpad/extra/*.py at 09:17:08, and sim.sh may have been overwritten. Each session was then given its own folder.
- 2026-12-23 09:30 KST, concerns all six picks: kit/PROMPT_test.md did not tell the test-writing sessions not to open the assignment documents. For x10_tw523, the check of tool inputs and outputs found that the session did not see the ASSIGN_r4_ADD1.md sentence.
- Coordinator's mistake (all picks; stated by the coordinator, not in ASSIGN_notes.md): the board replay of rule 5 was left out of the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST (GATE/blind4_20261222/board/PREREG_board_blind4.md, kept outside the repository).
- Board: not run at the time of writing; the board replay of rule 5 is recorded separately.
