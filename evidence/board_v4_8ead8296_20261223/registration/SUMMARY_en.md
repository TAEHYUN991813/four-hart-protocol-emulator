<!-- English summary of the registration(s) in this folder, written 2026-12-24 after the results; the stamped Korean originals are unchanged and are the record -->
# Summary: PREREG_board_v4.md, ADD1, ADD2 and RESULT_board_v4_A.md

**What was registered** (before the board run): the v4 replayer bit `8ead8296` on the ZCU104; stage A replays three new-function rows (`v4_pel_host`, `v4_pel_rate`, `v4_dummy`) and two v2 rows, compares the chip's 8 outputs and the bus at every captured sample with the RTL simulation (the v2 replay judge, one clock either way), with six negative controls (three changed expected values that must FAIL, three changed inputs that must fail at the predicted clock within 4); stage B replays the 132 v2 rows. Stop conditions: VCCINT, temperature, alarms, `RTL_REV` other than 0x10.

**Criteria:** in one run all rows PASS, every own row with 0 mismatches and at least 98 % of the simulated states seen, the expected-value controls FAIL, the input controls behave as predicted; overall PASS needs two consecutive runs; a FAIL is kept even if a rerun passes; NOTRUN or NOJUDGE from a tool error allows one rerun.

**First result:** stage A FAIL: `v4_pel_host` 113 mismatches; the expected values had been made with the RTL delay model (`dlyr.cal` 153 against the board's 46).

**What changed after the result** (ADD1, stamped before the second attempt): the expected values were made again from the same tree with `-DSYNTHESIS` (the delay cells without the RTL delay model); rows, judge and controls unchanged.

**Verdict** (`../summary.md` lines 9 to 11): stage A PASS, 2 of 2 runs, every registered row 0 mismatches; stage B 131 of 132 PASS, 1 NOTRUN (a cable) that passed in the registered rerun.
