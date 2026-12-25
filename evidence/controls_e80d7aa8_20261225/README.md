# Every control of test/controls*.sh, run again on commit `e80d7aa8`

A control plants one error in a copy of the RTL, the firmware or a test setting and passes (`caught`) when the named test fails.

Verdict: **PASS**: 478 of 478 controls run were caught.

| Script | Controls run | Caught |
|---|---|---|
| controls.sh | 261 | 261 |
| controls_can_fc.sh | 9 | 9 |
| controls_can_j7.sh | 4 | 4 |
| controls_can_tx.sh | 6 | 6 |
| controls_gaps.sh | 76 | 76 |
| controls_host.sh | 11 | 11 |
| controls_inject.sh | 5 | 5 |
| controls_inject_can.sh | 5 | 5 |
| controls_margin.sh | 4 | 4 |
| controls_mbist.sh | 9 | 9 |
| controls_spec.sh | 4 | 4 |
| controls_su.sh | 57 | 57 |
| controls_sym.sh | 15 | 15 |
| controls_symmetry.sh | 3 | 3 |
| controls_tickgen.sh | 9 | 9 |

- `controls.tsv`: one line per control (result, tests that failed, machine, start, seconds). `logs.tar.xz`: the make and cocotb output of each control.
- 2 controls (`gap_qi_short_preamble_counted`, `gap_qi_stop_as_parity`) reached the time limit of their script on a slow PC. cocotb writes a failed test when it is stopped from outside, so the script printed them as caught although no check had failed. Those two results do not count: both were run again on a faster PC, `controls.tsv` has the second run, and the first logs are kept as `*.first_run_cut_off.log`. Since commit `69b0d820` the scripts print `TIME_LIMIT` for such a run and fail.
- `controls_beacon.sh` is an offline check of a stored drand value, not a simulation, and is not in this table.

## Which version

- Commit `e80d7aa8`: `src/` tree `8c316b21`, the submitted circuit. `src/` and `macro/` have not changed since.
- Later commits changed the control scripts only in how they report a run that reached its time limit, and added the module `test_pel_step` and tests in `test_clkfollow`; no control uses those two modules.
- `tools/ctl_apply.sh` finds no planted error of any list that leaves its file unchanged.
- 477 controls plant an error. One more, `one_table` of `controls_spec.sh`, is an intact case that must pass; its result is `ok`.
- Why the tests failed, counted again from the logs: a failed assertion in 476 controls. In the last one, `shm_no_zero_fill`, the memory is not cleared, so the output pins carry an undefined value and the test stops on it.
- Run from 2026-12-24 18:04:21 to 2026-12-25 04:06:16 (start of the last one, KST) on Linux PCs, one simulation per core.
