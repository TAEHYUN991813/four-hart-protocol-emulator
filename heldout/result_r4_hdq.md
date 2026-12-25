# Result, blind round 4, pick 1: hdq

Filled by `tools/heldout_r4_fill.py` from the final runs of `final_judge.sh` and the coordinator's decisions; see `heldout/judge_rules_blind4.md`, `heldout/final_run_rule_r4.md`, `heldout/final_run_rule_r4_add1.md` and the section of `docs/flexibility.md`.

This page is the coordinator's record. The firmware session's own documents (preregistration, result, failures, the model review) are in [heldout/r4/hdq/](r4/hdq/), unchanged from the pick's official commit. Which test caught each planted bug, the frozen one named for it or a test of the session, is in [heldout/planted_bugs_r4.md](planted_bugs_r4.md).

Ended is the time of the session's result document, 1 to 3 minutes after the end of its last run; rule 4 says "to the last run", and the same reading is used for all six picks.

| Item | Value |
|---|---|
| Outcome (by the frozen tests, first count) | pass |
| Outcome (after any test correction) | pass |
| Started (UTC) | 2026-12-23T00:56:59Z |
| First full pass (UTC, the session's own run) | 2026-12-23T02:03:12Z |
| Ended (UTC) | 2026-12-23T02:45:48Z |
| Time taken | 1 h 48 min |
| Firmware words | 106 (hdq_host.pe 62, hdq_device.pe 44), one hart, no Protocol Block (the preregistration expected under 150) |
| Final run (final_judge.sh) | TESTS=9 PASS=9 FAIL=0 SKIP=0 of the 9 frozen tests, 9 single-test runs |
| Firmware commit of the final run | 89a3f4f9 |
| Test commit of the final run | 48714e53 |
| Controls failing as named | 8 planted bugs named before the first simulation: 7 caught by the frozen test named for them, 1 missed (D3: a break does not clear the bits of the command; test_hdq_device_break passes on it). The session's own test test_hdq_ext_device_break_bits, committed before the result of D3 was seen but not registered for it, fails on the same copy |
| External judge | none |
| Board | 2026-12-24, ZCU104 replay of the v2 RTL (FPGA emulation, bit 278a2d1c, not the chip), 4 of the 9 frozen tests (host_read_corners, host_write, device_host_corners, device_break), two runs: registered word NOJUDGE (the registration has no independent decoder for this task); no captured sample differs from the RTL simulation (edge times within 1 clock). evidence/board_blind4_278a2d1c_20261224 |
| What the chip could not do | RTL simulation, and replay on an FPGA board of the tests in the Board row only: no gate-level run, no second core, no real HDQ part. HDQ16, a 1 shorter than 32 us and spike rejection are left to the part by the source and were not built. A write that fails while the line is held low is not reported |

## Final runs (every run, also those that did not count)

- hdq_1223T024619Z_test_hdq_device_break: test_hdq_device_break firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- hdq_1223T024619Z_test_hdq_device_gaps: test_hdq_device_gaps firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- hdq_1223T024619Z_test_hdq_device_host_corners: test_hdq_device_host_corners firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- hdq_1223T025254Z_test_hdq_device_read: test_hdq_device_read firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- hdq_1223T025709Z_test_hdq_device_write: test_hdq_device_write firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- hdq_1223T025857Z_test_hdq_host_no_response: test_hdq_host_no_response firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- hdq_1223T030053Z_test_hdq_host_read: test_hdq_host_read firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- hdq_1223T030454Z_test_hdq_host_read_corners: test_hdq_host_read_corners firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted
- hdq_1223T030501Z_test_hdq_host_write: test_hdq_host_write firmware 89a3f4f9 tests 48714e53 rc 0 TESTS=1 PASS=1 FAIL=0 SKIP=0; counted

## From the review

Rests on GATE/blind4_20261222/review/hdq_sub2.md (result review by sub2). GATE/ is kept outside the repository.

Findings of the review:
- The result table says "the same" for some rows. The review found slightly different values (host_read_corners t(CYCH) max 200.44 us, no_response 200.48 us, device_host_corners t(RSPS) 220.34 to 220.36 us). All are inside Table 1, so the outcome is not affected. Suggested wording: "within the same ranges" (minor). No coordinator action is recorded.
- failures_r4_hdq.md explains why the frozen test missed planted bug D3. Steps 1 and 2 differ from the real ctl_D3.pe: `shin.lsb` has already shifted the low at 75 us into r1, so each break adds one uncounted 0. The first false command is a read of 0x30, not 0x31. "D3 keeps the 3 bits" and "1 0 0 0 1 1 0 0, a read of 0x31" leave out this 0. The coordinator (2026-12-23 11:54 KST) left the session's document unchanged and listed this as a correction to be written in the review section of heldout/result_r4_hdq.md.
- The bit steps in the document come from the hand-written model out/trace_d3.py, not from a simulation. The sentence "(run of 02:13 to 02:21 UTC; the bits followed with a small script)" mixes the two sources. The coordinator recorded this with the correction above (11:54 KST).
- The general statement "only for a device that lets a host low end its response and answers later than 191 us" misses a condition: D3 also hides because both false commands are reads. A false write would be stored, and finish_device would catch it unless the stored value equalled the original.
- Planted bug D3 is a slightly different mutation from its registered name: besides not clearing the bits, it shifts in one uncounted 0 per break. The conclusion does not change (frozen test misses it; test_hdq_ext_device_break_bits fails on it, log 1223T022742Z).
- "Result: pass" has no qualifier on the first line. The review suggests adding "in RTL simulation" there.
- Times were measured by the testbench at the core pin. Pull-up rise time, the Tiny Tapeout multiplexer and the pad are not included. The "late rise" boundary test covers one 4 us late rise, but the document does not say so (suggested: one line).
- The evidence logs are not in commit 89a3f4f9, and the logs carry no firmware hash, only word counts. The firmware commit f89b637f (01:19 UTC) is 19 minutes after the first simulation (01:00:33 UTC). "The first version that was simulated" rests only on equal word counts and the session's statement. The coordinator (11:54 KST) decided that only the official judgement of commit 89a3f4f9 is used as the result; it gave 9 of 9 PASS (12:12 KST).
- Path notation: the result writes `extra/test_hdq_ext.py` and `extra/hdq_controls.py`, and failures writes `notes/prereg_r4_hdq.md`; in the commit they are under test/ and heldout/ (minor).
- The D3 copy is 47 words, 3 more than 44. "One changed place each" is one branch plus a three-line block (minor).
- Frozen test vs source, noted only: host_read_corners asks the host to wait for a 260 us device bit (bq2650x, note 4), wider than the 250 us of the main table, with a basis in note 4.
- Frozen test vs source, noted only: the host t(HW1) minimum of 32 us is the bq2019/bq262x0 value; strict for the host and consistent with the source.
- Frozen test vs source, noted only: the device test gives the host 0 only as 100 to 145 us; the 86 us of note 3 is not tested.
- Frozen test vs source, noted only: the TIMEOUT report value (0x01) on no response is an interface promise, not in the source.
- Frozen test vs source, noted only: the device break requirement "stops its own response with the line released by the end of the break" is derived from the Break section (p. 2), not written there. No requirement contrary to the source was found.

Coordinator mistakes (from ASSIGN_notes.md):
- 2026-12-23 09:18 KST, concerns all six picks: the six test-writing sessions were set up to share one scratch folder because the coordinator did not give each session its own folder. The ds1302 session deleted scratchpad/extra/*.py at 09:17:08, which may have held files of the hdq session; sim.sh may also have been overwritten. The hdq test files in 07_WT/blind4_t_hdq were intact. Each session was then given its own folder.
- 2026-12-23 09:30 KST, concerns all six picks: kit/PROMPT_test.md did not tell the test-writing sessions not to open the assignment documents. For hdq, the check of tool inputs and outputs found that the session did not see the ASSIGN_r4_ADD1.md sentence.
- Coordinator's mistake (all picks; stated by the coordinator, not in ASSIGN_notes.md): the board replay of rule 5 was left out of the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST (GATE/blind4_20261222/board/PREREG_board_blind4.md, kept outside the repository).
- Board: not run at the time of writing; the board replay of rule 5 is recorded separately.
