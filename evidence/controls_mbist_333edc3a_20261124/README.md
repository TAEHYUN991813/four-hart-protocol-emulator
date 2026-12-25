# MBIST controls on the RTL of src/ (src tree 333edc3a), 2026-11-24

`bash test/controls_mbist.sh 3` on this tree (worktree of `de8686b`, src tree `333edc3a`, the
submitted RTL). 9 of 9 controls caught; `summary.txt` has one line per control, `<name>.log` the
make and cocotb output of its run.

| Control | Result |
|---|---|
| no_down | caught (1 of 1 tests FAIL: test_step_down_order, fault) |
| no_final_read | caught (2 of 2: test_step_final_read, fault) |
| ss_single_read | caught (1 of 1: test_step_double_read, fault) |
| big_ignored | caught (1 of 1: test_step_upper_half, fault) |
| one_background | caught (1 of 1: test_step_backgrounds, fault) |
| no_compare | caught (1 of 1: test_fault_table, fault) |
| no_func_hold | caught (1 of 1: test_pdk_pass_all, pdk) |
| no_enter_clock | caught (1 of 1: test_pdk_pass_all, pdk) |
| compare_stage | caught (1 of 1: test_pdk_pass_all, pdk) |

Why it was run again: `tools/ctl_apply.sh` reported four of these controls as not applied on
`src/`. The controls applied to both files; the tool read the list with the wrong field order
(it had not followed the file column added in `bef8af2`). See docs/mbist.md, Controls.
