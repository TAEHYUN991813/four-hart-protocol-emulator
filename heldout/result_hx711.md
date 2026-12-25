# Result, blind round 3, pick 7: hx711

Firmware: firmware/hx711.pe (hart 0, bit-bang on P0 PD_SCK / P1 DOUT). Pre-registration: heldout/prereg_hx711.md (commit f450c7c6). Evidence: evidence/blind3_hx711_20261214/.

| Column | Value |
|---|---|
| Started (UTC) | 2026-12-13T15:50:03Z |
| First passing test (UTC) | 2026-12-13T15:53:54Z (`test_hx711_read`, run1_clean.log) |
| Ended (UTC) | 2026-12-13T16:29:41Z |
| Time taken | 0 h 39 min |
| Firmware words | 81 (tools/peasm.py) |
| Setting bytes | 0 (no pbwrite, dlyw or tick generator; only the hart timer: tset) |
| External judge | none (judge_rules_blind3.md: hx711 has no decoder) |
| Tests / firmware controls | test_hx711: 4 of 5 pass (run6_clean.log): read, gain_select, wait_ready, errors pass; power_down fails at `d.reads[n_before]` (IndexError), every assertion before it passes. Boundary tests test/test_hx711_bound.py: 4 of 4 pass (run7_bound.log): fast_in HALF 8 low 280 ns high 360 ns clean; fast_out low 160 ns, model reports T4; slow_in high 50.00 us (T3 max) clean with 27 and 25 pulses; slow_out high 50.04 us, model reports T3. Controls (test/fw_controls/, HX711_FW): early_sample fails test_hx711_read (every value one bit short), fixed25 fails test_hx711_gain_select (all A/128), no_ready_wait fails test_hx711_wait_ready (FFFFFF read), no_phase_guard fails test_hx711_errors (21 + 4 pulses across a conversion boundary): 4 of 4 fail as named; the clean copy passes those four tests. Scratch copy of power_down that waits for the conversion period to close before its last assertion (evidence/.../test_hx711_pdcheck.py.txt, not a committed test): passes (run8_pdcheck_scratch.log) |
| What the chip could not do | Nothing found that the chip could not do. Firmware limit: the shortest PD_SCK low is 280 ns (HALF 8; 7 ticks of code between two twaits at a byte end), so the T4 limit of 0.2 us is approached to 280 ns, not reached. The conversion-phase guard needs the conversion period as a firmware constant (PUN, from the RATE pin of a real board) and assumes a stale reading's age from the last fall it saw. |
| Outcome | partial: the one failing test is a test bookkeeping issue (failures_hx711.md 1: `test_hx711_power_down` and `test_hx711_wait_ready` cannot both pass for any firmware, the model appends a read only at the next period); the model and tests were not changed, as the task rule says. With that one line corrected the firmware passes every test. A second model deviation from the data sheet (conversion while PD_SCK is high from power-up, stale DOUT kept across the reset) is failures_hx711.md 2; it changes no result of test_hx711.py |

## Run log

| Run | Firmware | Result | Note |
|---|---|---|---|
| run1_clean | plain bit-bang, answer at once, HALF 10 with call overhead | 3/5 | errors: a read of stale data crossed a conversion boundary (17 + 8 pulses); power_down IndexError |
| run2_clean | + idle phase counter, answer after the next DOUT fall | 3/5 | power_down passes, wait_ready fails (`d.t_ready` is then the next conversion); errors still crossed |
| debug | black box: shin Z, waite timer event, twait loop with host polling | | shin Z correct; waite timer event stays set after the first period end; twait loop exact under host polling; the counter lost time in the blocking `rxb` of the second command byte (r6 51 where 7 was due) |
| run3_clean | count also while the G byte is awaited, answer at once, HALF 8 | 4/5 | power_down IndexError only |
| run4_bound | HALF 6/5, slow first_ready 300 | 1/4 | HALF 6 late flag; HALF 5 not under T4 (late twait stretches low); slow_in hit failures entry 2 |
| run6_clean, run7_bound | final (HALF 10), boundary with HALF 8 / twait removed / first_ready 1000 | 4/5, 4/4 | |
| ctl_*, run8 | controls, pdcheck scratch | 4 controls fail as named; pdcheck passes | |

## After the model correction (2026-12-14, cross-review session Jane_sub3)

The table above is the result before the model correction and stays as it was. The model and the test were corrected in a separate commit, 00a8133a (2026-12-13T16:33:22Z, test/hx711_model.py and test/test_hx711.py only, from blind3/models-sub2 714e4710; failures_hx711.md, "Handling"). firmware/hx711.pe and the four controls were not changed. Rerun on a second PC from `git archive 00a8133a`, one core each, nice 19 (logs: <sim work>/runs/xr_hx711_20261214/, 2026-12-13T16:34Z to 16:43Z).

| Run | Before the correction | After the correction |
|---|---|---|
| test_hx711 (5 tests) | 4 of 5 (power_down IndexError) | 5 of 5: read, gain_select, wait_ready, power_down, errors |
| test_hx711_bound (4 tests) | 4 of 4 | 4 of 4 |
| control early_sample -> test_hx711_read | fails | fails (['0x91a2b', '0x7aa191', '0x3fffff', '0x400000']) |
| control fixed25 -> test_hx711_gain_select | fails | fails (all A/128) |
| control no_ready_wait -> test_hx711_wait_ready | fails | fails |
| control no_phase_guard -> test_hx711_errors | fails (21 + 4 pulses across a conversion boundary) | **passes** |

Why the fourth control now passes: before the correction the read in `test_hx711_errors` used the stale pre-reset data that the model kept (failures_hx711.md 2), and without the guard it crossed a conversion boundary. The corrected model has no data until the first conversion after the reset, so the read no longer comes near a boundary, and no committed test makes a read start just before a conversion ends. The control also changes HALF from 10 to 8 besides removing the guard (two changes).

| Column | Before the correction | After the correction |
|---|---|---|
| Tests / firmware controls | test_hx711 4/5; bound 4/4; controls 4 of 4 fail as named | test_hx711 5/5; bound 4/4; controls 3 of 4 fail as named, no_phase_guard passes test_hx711_errors |
| Outcome | partial | not decided here. judge_rules_blind3.md requires for `pass` that every test and boundary test passes (met) and that each planted-bug control fails the tests named for it (not met by no_phase_guard). Whether that control is withdrawn (its defect is not reachable by any committed test after the correction; three controls still fail, more than the "at least two planted-bug controls" of docs/flexibility.md) or a test is added that starts a read just before a conversion ends is the director's decision. |

- Not judged by this task's tests: the phase guard (no read across a conversion boundary, Serial Interface 25-27 pulses per conversion period). After the model correction no committed test starts a READ just before a conversion ends, so the control hx711_bug_no_phase_guard is withdrawn (it also changed HALF); see GATE DECISION_hx711_control_20261214.md.
