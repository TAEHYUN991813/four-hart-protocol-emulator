# r4_rerun: the runs of the next bundle whose inputs changed (group A)

Made 2026-12-24 12:36:30 KST. Verdict: R4_RERUN_A_FINAL PASS: ok 28 bad 0 missing 0 of 28 (registration/judge_A_final.py, judge_A_final.txt). Runs without a result when this folder was made: none. test_tmp102: the fpga-work whole run (ADD2, tree 042dc351) ended 12:04:37 with 9 of 9 passed; the taehyun copy (ADD3, tree 042dc351) ended 12:36 with 9 of 9 passed (th_add3).

## What and why
- Commits: v4/r4-bundle-sub2 on 117f1a96 (the v4 merge, tree f312bce6): 5da4cfa1 (A3: the twelve I2C target firmware files see a START or STOP while they send; R4 ci_shards.judge; R1 formal/replay_mutants.sh; test_i2c_midsend_a/b and test_i2c_midread; ds1302 count_1000 loads its own firmware; doc word counts) and 042dc351 (test/test_tmp102.py: Timer takes whole picoseconds, not a float ns difference). src/, macro/ and gl/ are those of 117f1a96.
- Group A (28 runs) = the runs whose inputs differ from the commit of their earlier result (r3: 1eecfff2; fourth-blind-round modules: eb4ff994), found by classify/classify_rerun_sub2.py (inputs: tools/sim_gap_check.read_files, host/pehost/*.py when named, test/*.v and *.sv, src/ and macro/; FWLOAD lines of the earlier logs checked against the new firmware). The other 200 runs (group B) have the same inputs (classify/bundle_class.tsv, bundle_inputs.tsv.xz) and their earlier results stand. On 042dc351 the split is the same and only test_tmp102 reads the changed file (bundle_042dc351_*). Controls: a changed firmware/uart.pe moves exactly the runs that read it to A (ctl_fw_class.tsv); host/pehost/images.py put back to its 1eecfff2 text moves exactly the three runs whose only changed input it was to B (ctl_images_revert_class.tsv).
- Registered in registration/ (PREREG and ADD1-ADD4, each SHA256SUMS with an OpenTimestamps proof; every stamp finished before the runs it governs started). ADD1 corrected the expected tests of test_tmp102 (nine, one added after r3) and split it into three pieces; ADD2 stopped those pieces (no result) after the Timer defect and runs test_tmp102 whole on 042dc351; ADD3 runs the same whole run a second time on taehyun; ADD4 runs test_thirdparty again where cocotbext is installed. The stopped runs are in dispatch.log.

## Runs
- runs_result.tsv: one row per result file: host, tree, make arguments, counts, make status, wall seconds, note. results/ and logs/ (xz) hold the files (30 results now).
- Wall seconds are differences of date +%s on the machine that ran the run (wall clock, not the boot clock of ps etimes; taehyun's wall clock was 2.47 s behind fpga-work's at 09:2x and drifts slowly, which does not change a difference on one machine).
- judge_A_preview.txt: registration/judge_A.py on the results so far (a preview, not the verdict). Its BAD line for test_thirdparty is the taehyun run with every test skipped because cocotbext is not installed there (ADD4); its MISSING lines are the runs above without a result.

## Verdict
(not yet)
