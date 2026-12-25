# Formal checks run again from this tree (commit 1507748c), 2026-12-10

The eight `formal/run_formal_*.sh` scripts of `evidence/formal_src_a5e5cff8_20261208` ran again on a git-archive copy of commit 1507748c (src/ tree `a5e5cff8`) on the same remote machine (yowasp-yosys 0.55, OSS CAD Suite 20261106), through `regress_tools/formal_batch.sh` with a time limit of 14400 s per script.

| Script | Verdict | Planted bugs caught |
|---|---|---|
| `formal_por.out` | POR_ALL PASS | 35 of 35 |
| `formal_mbist.out` | MBIST_ALL PASS | 18 of 18 |
| `formal_mbist_col2.out` | COL2_ALL PASS | 8 of 8 |
| `formal_pad_pb_model.out` | PADPBM_ALL PASS | 3 of 3 |
| `formal_pad_pb.out` | PADPB_ALL PASS | 3 of 3 |
| `formal_pb_merge.out` | PBM_ALL PASS | 6 of 6 |
| `formal_pbiso.out` | PBISO_ALL PASS | 4 of 4 |
| `formal_coreiso.out` | CORE_ISO_ALL PASS: bounded: BMC from reset, 44 frames (reference run 45; the 14400 s limit stopped it 1 frame shallower), no unbounded proof | 6 of 6 |
| `rerun_20261211/` (core isolation run again with 25000 s) | CORE_ISO_BMC PASS: bounded: BMC from reset, 45 frames (the same as the reference run), CORE_ISO_REACH PASS; this is a split run: MUTANT 1 to 5 from the first run, MUTANT 6 from rerun2 (below) | 6 of 6 |

Core isolation: the frame count is the number of frames bmc3 finished without a failing output before its time limit ("No output asserted in 44 frames. Resource limit reached (timeout 14400 sec)", `coreiso_main.bmc3.log`). The run of 2026-12-08 (the reference run) reached 45 frames in 22388 s; this run, limited to 14400 s, stopped 1 frame shallower, so it checks core isolation to a smaller depth than the reference run.

Against 2026-12-08: the `src_tree` line is `a5e5cff8` (2026-12-08: `21b5ec45`, a working copy whose Verilog and SDC files were those of `02469ed2`), and the MD5 lines differ in `src/config.json`, `src/pdn_cfg.tcl` and the two MBIST scripts, `run_formal_mbist.sh` and `run_formal_mbist_col2.sh`, which since commit 93e813df read the earlier RTL from `formal/ref/`; every Verilog file of `src/` and every property file has the same MD5. The same 83 planted bugs are caught, the same verdict per script.

`remote.sha256` was made on the remote machine before the copy; every copied file has the same SHA-256 (`coreiso_main.bmc3.log` is `logs/coreiso_20261210_160912/main.bmc3.log` there).

Core isolation run again (`rerun_20261211/`): to check it to the depth of the reference run, `run_formal_coreiso.sh '' 25000` ran again on the same remote machine and the same tree copy from 2026-12-10 23:08. The BMC reached 45 frames ("No output asserted in 45 frames. Resource limit reached (timeout 25000 sec)", `first_run_main.bmc3.log`), the same depth as the reference run, and the reachability control and MUTANT 1 to 5 were caught (`first_run_formal_coreiso.out`). At 08:27 on 2026-12-11 the remote machine restarted (a scheduled Windows update) while MUTANT 6 was running, so that output has no `CORE_ISO_ALL` line. MUTANT 6 alone then ran in a separate folder (rerun2) with `m6_run_m6.sh`, made from the lines of `run_formal_coreiso.sh` with the folder lines changed, `i` starting at 5 and one closing `echo` line added, on the same tree, script MD5, Yosys 0.55, yosys-abc and MTMO of 3600 s (`m6_RECORD.txt`): MUTANT 6 caught, trace of 40 clocks (`m6_formal_coreiso.out`, `m6_bmc3.log`). The row above combines the two runs; the 44-frame row is the complete run of 2026-12-10. `rerun_20261211/remote.sha256` was made on the remote machine; every copied file has the same SHA-256.
