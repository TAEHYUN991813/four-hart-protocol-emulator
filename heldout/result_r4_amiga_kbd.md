# Result, blind round 4, pick 5: amiga_kbd

Filled by `tools/heldout_r4_fill.py` from the final runs of `final_judge.sh` and the coordinator's decisions; see `heldout/judge_rules_blind4.md`, `heldout/final_run_rule_r4.md`, `heldout/final_run_rule_r4_add1.md` and the section of `docs/flexibility.md`.

This page is the coordinator's record. The firmware session's own documents (preregistration, result, failures, the model review) are in [heldout/r4/amiga_kbd/](r4/amiga_kbd/), unchanged from the pick's official commit. Which test caught each planted bug, the frozen one named for it or a test of the session, is in [heldout/planted_bugs_r4.md](planted_bugs_r4.md).

Ended is the time of the session's result document, 1 to 3 minutes after the end of its last run; rule 4 says "to the last run", and the same reading is used for all six picks.

| Item | Value |
|---|---|
| Outcome (by the frozen tests, first count) | pass |
| Outcome (after any test correction) | pass |
| Started (UTC) | 2026-12-23T00:48:26Z |
| First full pass (UTC, the session's own run) | 2026-12-23T02:24:26Z |
| Ended (UTC) | 2026-12-23T03:53:32Z |
| Time taken | 3 h 05 min |
| Firmware words | 98 (amiga_kbd_keyboard.pe 80, amiga_kbd_computer.pe 18), one hart each, no Protocol Block (the preregistration expected about 65 and about 20) |
| Final run (final_judge.sh) | TESTS=14 PASS=14 FAIL=0 SKIP=0 of the 14 frozen tests, 14 single-test runs |
| Firmware commit of the final run | e6401c6d |
| Test commit of the final run | 8710c916 |
| Controls failing as named | 13 planted bugs, all caught: 7 named in the preregistration by the frozen tests, 6 written after the firmware by the session's own boundary tests. The first firmware failed two frozen tests (late_handshake, resync) with one cause; it was corrected once |
| External judge | none |
| Board | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 4 of the 14 frozen tests (keyboard_handshake, keyboard_resync, computer_timing, computer_resync), two runs: registered word NOJUDGE (the registration has no independent decoder for this task); no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 |
| What the chip could not do | RTL simulation, and replay on an FPGA board of the tests in the Board row only, with ideal line edges: no gate-level run, no Amiga. The real time-out of 143 ms was run in two frozen tests, the boundary tests use 1 or 2 ms. A 1 us handshake wholly inside the 20 us hold of a last bit 1 cannot be seen, and one extra clock before a code gives the host one garbage byte. Reset Warning, Hard Reset, self-test, Caps Lock LED, key matrix and type-ahead buffer are not built. The session that wrote the frozen tests had read a note of the director about the hart timer after a time-out of a wait, which is the cause of the two first failures; the firmware session had not |

## Final runs (every run, also those that did not count)

- amiga_kbd_1223T035423Z_test_amiga_kbd_computer_codes: test_amiga_kbd_computer_codes firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T035423Z_test_amiga_kbd_computer_power_up: test_amiga_kbd_computer_power_up firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T035423Z_test_amiga_kbd_computer_real_timeout: test_amiga_kbd_computer_real_timeout firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T035755Z_test_amiga_kbd_computer_resync: test_amiga_kbd_computer_resync firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T040058Z_test_amiga_kbd_computer_timing: test_amiga_kbd_computer_timing firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T040059Z_test_amiga_kbd_keyboard_codes: test_amiga_kbd_keyboard_codes firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T040307Z_test_amiga_kbd_keyboard_handshake: test_amiga_kbd_keyboard_handshake firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T040356Z_test_amiga_kbd_keyboard_late_handshake: test_amiga_kbd_keyboard_late_handshake firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T040820Z_test_amiga_kbd_keyboard_power_up: test_amiga_kbd_keyboard_power_up firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T040845Z_test_amiga_kbd_keyboard_real_timeout: test_amiga_kbd_keyboard_real_timeout firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T041306Z_test_amiga_kbd_keyboard_resync: test_amiga_kbd_keyboard_resync firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T041757Z_test_amiga_kbd_model_examples: test_amiga_kbd_model_examples firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T041800Z_test_amiga_kbd_model_faults: test_amiga_kbd_model_faults firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- amiga_kbd_1223T041808Z_test_amiga_kbd_model_pair: test_amiga_kbd_model_pair firmware e6401c6d tests 8710c916 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted

## From the review

Rests on GATE/blind4_20261222/review/amiga_kbd_sub2.md (result review by sub2; sub3 reviewed the tests). GATE/ is kept outside the repository.

Findings of the review:
- The logs do not print the firmware name, hash or word count. The document's 80 words and 18 words, and "all passed with the same two files", could not be checked from the logs; they are confirmed only by the official run of the committed files (14 of 14). The coordinator listed this to disclose (2026-12-23 14:04 KST).
- The logs do not record which control copy ran. Controls are matched to runs only by test name, time order and failure text.
- The rule that a broken $F9 is itself treated like any other code (a counter of owed $F9, edge_lost_f9 expects two $F9) is a choice the source does not make; the source does not say what happens when $F9 breaks again. It is not contrary to the source, but the citation "(p. 359)" extends the source's rule to this case and should say so. The coordinator listed this to disclose (14:04 KST).
- "Result: pass" on the first line has no qualifier. The review suggests adding "in RTL simulation".
- Path notation: the document writes `extra/test_amiga_kbd_edge.py` and `extra/amiga_kbd_controls.py`; in the commit they are under test/ (minor). The coordinator listed this to disclose (14:04 KST).
- The rules section states that at 01:05Z the process list showed the folder name of another simulation. The session wrote that it did not open it, so the review does not treat it as a problem, but the fact that another pick's name was visible stays on record.
- No overstatement, no FAIL missing from the document, and no interpretation contrary to the source were found. All 13 planted bugs failed with the texts in the document.

Coordinator mistakes (from ASSIGN_notes.md):
- 2026-12-23 09:30 KST: the amiga_kbd test-writing session (with ds1302) read ASSIGN_r4_ADD1.md and so learned the gap in item 2 (the timer state after `.to`). The cause was that kit/PROMPT_test.md did not tell sessions not to open the assignment documents (coordinator). The amiga_kbd tests, model and documents contain none of the related words (.to, tset, twait; grep 0 hits). The test writer does not write firmware; the firmware session started fresh and did not read outside its isolated folder (read log check). The amiga_kbd tests were already finished at 09:28 KST, and the 09:30 KST notice went to the other five sessions. At 12:55 KST the coordinator recorded that the firmware session found the timer state after `.to` by itself (failures_r4_amiga_kbd.md F1), to be disclosed together with the 09:30 KST fact.
- 2026-12-23 09:18 KST, concerns all six picks: the six test-writing sessions shared one scratch folder because the coordinator did not give each its own; the ds1302 session deleted scratchpad/extra/*.py at 09:17:08, and sim.sh may have been overwritten. Each session was then given its own folder.
- Coordinator's mistake (all picks; stated by the coordinator, not in ASSIGN_notes.md): the board replay of rule 5 was left out of the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST (GATE/blind4_20261222/board/PREREG_board_blind4.md, kept outside the repository).
- Board: not run at the time of writing; the board replay of rule 5 is recorded separately.
