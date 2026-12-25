# Result, blind round 4, pick 2: cbm_iec

Filled by `tools/heldout_r4_fill.py` from the final runs of `final_judge.sh` and the coordinator's decisions; see `heldout/judge_rules_blind4.md`, `heldout/final_run_rule_r4.md`, `heldout/final_run_rule_r4_add1.md` and the section of `docs/flexibility.md`.

This page is the coordinator's record. The firmware session's own documents (preregistration, result, failures, the model review) are in [heldout/r4/cbm_iec/](r4/cbm_iec/), unchanged from the pick's official commit. Which test caught each planted bug, the frozen one named for it or a test of the session, is in [heldout/planted_bugs_r4.md](planted_bugs_r4.md).

Ended is the time of the session's result document, 1 to 3 minutes after the end of its last run; rule 4 says "to the last run", and the same reading is used for all six picks.

| Item | Value |
|---|---|
| Outcome (by the frozen tests, first count) | pass |
| Outcome (after any test correction) | pass |
| Started (UTC) | 2026-12-23T00:58:13Z |
| First full pass (UTC, the session's own run) | 2026-12-23T03:07:42Z |
| Ended (UTC) | 2026-12-23T04:20:46Z |
| Time taken | 3 h 22 min |
| Firmware words | 205, one hart, no Protocol Block (the preregistration expected 150 to 200) |
| Final run (final_judge.sh) | TESTS=14 PASS=14 FAIL=0 SKIP=0 of the 14 frozen tests, 14 single-test runs |
| Firmware commit of the final run | 50412aad |
| Test commit of the final run | e05d42f2 |
| Controls failing as named | 6 planted bugs: 5 caught by the tests as they were registered, 1 (gap: no wait for a stable CLK after ATN) missed by the session's boundary test and caught only after that test was changed. The first firmware failed the frozen test talk_range; it was corrected once |
| External judge | DSView iec decoder (3b027abe, run through a subclass that changes only the type of one field), run by the director on commit 50412aad: the 14 rows of the session test in order; a changed expected row differs, and 75 of 78 copies with one DATA low pulse removed read differently. The other 3 are the data accepted pulse of the last byte before ATN is released, which the decoder does not look at |
| Board | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 3 of the 14 frozen tests (session, talk_range, listen_range), two runs: the DSView iec decoder gives PASS on every row; no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 |
| What the chip could not do | RTL simulation, and replay on an FPGA board of the tests in the Board row only: no gate-level run, no Commodore device. TPR is not measured, SRQ and RESET are not used, and the boundary tests use the addresses 4, 8, 15, 16 and 30. Two runs of the session show failures without a message: the session had stopped those simulations itself, which its result file does not say |

## Final runs (every run, also those that did not count)

- cbm_iec_1223T042141Z_test_cbm_iec_atn_interrupts: test_cbm_iec_atn_interrupts firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T042141Z_test_cbm_iec_attention: test_cbm_iec_attention firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T042141Z_test_cbm_iec_frame_error: test_cbm_iec_frame_error firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T042616Z_test_cbm_iec_listen: test_cbm_iec_listen firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T042944Z_test_cbm_iec_listen_holdoff: test_cbm_iec_listen_holdoff firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T042959Z_test_cbm_iec_listen_range: test_cbm_iec_listen_range firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T043137Z_test_cbm_iec_listen_to_device: test_cbm_iec_listen_to_device firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T043309Z_test_cbm_iec_model: test_cbm_iec_model firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T043311Z_test_cbm_iec_model_controls: test_cbm_iec_model_controls firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T043315Z_test_cbm_iec_not_addressed: test_cbm_iec_not_addressed firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T043541Z_test_cbm_iec_session: test_cbm_iec_session firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T043715Z_test_cbm_iec_talk: test_cbm_iec_talk firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T043905Z_test_cbm_iec_talk_range: test_cbm_iec_talk_range firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- cbm_iec_1223T044242Z_test_cbm_iec_two_listeners: test_cbm_iec_two_listeners firmware 50412aad tests e05d42f2 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted

## From the review

Rests on GATE/blind4_20261222/review/cbm_iec_sub3.md (result review by sub3; sub2 reviewed the tests). GATE/ is kept outside the repository.

Findings of the review:
- The result says "One frozen test failed on its first run (talk_range)" and lists the other tests as "pass, first run after the F1 fix". The first-firmware batch run 011058Z had TESTS=6 PASS=2 FAIL=4: talk_range (F1), frame_error (FAIL at 6.6 ms with no AssertionError in the log), and atn_interrupts and session (FAIL at 0 ns, never ran). The review asked for "4 of 6 failed with the first firmware" to be written. The coordinator checked the session record (13:25 KST): the session killed its own run ("kill 1387949" at 01:34:41Z) after seeing talk_range fail. This is not written in the result or failures document, so it is to be disclosed.
- Boundary test addresses failed once in batch run 024838Z (at 1.97 ms, no message, TESTS=5 PASS=4 FAIL=1) and passed alone in 035419Z. The result lists addresses only as PASS. The cause was not visible in the logs. The coordinator found (13:25 KST) that the session stopped this overlapping run itself ("stop 3347384 .../.w.NTYR/test" at 04:20:20Z) after addresses had already passed alone. It is to be disclosed, since the documents record no manually stopped run.
- Missed predictions are not in the result document, which has no section comparing with the preregistration: size "about 150 to 200 words" vs 205; "most at risk" listen_to_device, atn_interrupts, listen_holdoff, while talk_range was the one that failed. The coordinator listed both to disclose (13:25 KST) and noted the size miss again in its prediction comparison (20:16 KST).
- Planted bug gap passed the boundary test as registered (F2) and was caught only after the test was changed. The change was decided before that control's result (file time 03:31:46 UTC, run ended 03:36:37 UTC), but no stamped time exists, only the file modification time. The review counts controls as 5 of 6 caught by the tests as registered. The coordinator adopted this count and will not write "all six" (13:25 KST).
- Planted bug hold (F3): the first copy failed for a different reason (it overwrote r4), the fixed copy fails for the named reason. No control was missed; the order is in the document. No correction requested.
- The evidence logs are not in the commit, and the logs carry no firmware name or hash. The use of the F1-fixed firmware in run 014346Z rests on indirect evidence (file time and talk_range passing). Controls are matched through controls.txt and failure text. The coordinator listed this to disclose (13:25 KST).
- In boundary cases with a model talker, model times (40.0, 60.0, 70.0, 80.02) share log lines with chip times, so the TDA and TBB ranges cannot be rebuilt for the chip alone from the logs.
- Gate level, board and real cable are only in "Not done, not shown", not next to the first line. The firmware's 4 us allowance for the DATA rise is an assumption about bus RC that was not measured.
- The expected values of the host_asleep boundary test were not confirmed by the model, because the frozen reference device does not pass that case; the failures document says so.
- "With one firmware file" is right if it means the last version passed all 14, but the first line alone could read as if no F1 fix was made. The next line corrects this (minor).
- Source interpretation (note 4 on TS and TV, TH 251 us, the byte cut by ATN, EOI release, no answer before addressing, F1 reasoning) was checked against the cited pages. No interpretation contrary to the source was found.

Coordinator mistakes (from ASSIGN_notes.md):
- 2026-12-23 09:18 KST, concerns all six picks: the six test-writing sessions shared one scratch folder because the coordinator did not give each its own; the ds1302 session deleted scratchpad/extra/*.py at 09:17:08, and sim.sh may have been overwritten. Each session was then given its own folder.
- 2026-12-23 09:30 KST, concerns all six picks: kit/PROMPT_test.md did not tell the test-writing sessions not to open the assignment documents. For cbm_iec, the check of tool inputs and outputs found that the session did not see the ASSIGN_r4_ADD1.md sentence.
- Coordinator's mistake (all picks; stated by the coordinator, not in ASSIGN_notes.md): the board replay of rule 5 was left out of the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST (GATE/blind4_20261222/board/PREREG_board_blind4.md, kept outside the repository).
- Board: not run at the time of writing; the board replay of rule 5 is recorded separately.
