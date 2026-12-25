# Formal checks of the submitted RTL (src/ a3aca5e2, v2), 2026-12-22 to 23

Eight `formal/run_formal_*.sh` scripts ran on a remote machine (yowasp-yosys 0.55, OSS CAD Suite 20261106) on a working copy whose `src/` tree is `a3aca5e2` (each output lists the MD5 of its files and `src_tree: a3aca5e2...`). Seven passed and caught every bug planted in them. `formal_coreiso.out` ended `CORE_ISO_ALL FAIL` because the bounded check could not decide three planted bugs and the reachability control within the time limit of 3,600 s per control; it found no counterexample. Those were decided by a second run with a longer limit, below.

| Script | What it proves | Kind | Planted bugs caught |
|---|---|---|---|
| `formal_por.out` | power-on and halted-hart safety of the chip | k-induction (depth 2) and PDR, without a depth bound | 35 of 35 |
| `formal_mbist.out` | the SRAM self-test sequencer | k-induction (depth 4) | 18 of 18 |
| `formal_mbist_col2.out` | the SRAM collars against their model, both macro sizes | k-induction (8 steps) | 8 of 8 |
| `formal_pad_pb_model.out` | the pad register with the Protocol Blocks against its model | k-induction (8 steps) | 3 of 3 |
| `formal_pad_pb.out` | the same pad register, from reset | bounded, 24 steps | 3 of 3 |
| `formal_pb_merge.out` | the wired AND of the two Protocol Blocks' pins | combinational, both settings | 6 of 6 |
| `formal_pbiso.out` | each Protocol Block takes its hart-side inputs only from its own core | connection check | 4 of 4 |
| `formal_coreiso.out` | the two cores do not change each other's state | bounded, 44 clocks from reset (not a proof without a bound) | 3 of 6 in this run, 3 not decided in 3,600 s; 6 of 6 with the runs below |

## formal_coreiso: the three runs

| Run | File | BMC from reset | Reachability control | Planted bugs |
|---|---|---|---|---|
| first (12-22 17:20, separate batch) | `coreiso_first_run/formal_coreiso.out` | no counterexample in 44 clocks (14,400 s limit) | PASS, trace of 38 clocks | 1 caught (38 clocks); 2 to 6 not decided in 3,600 s |
| main (12-22 20:43, this batch) | `formal_coreiso.out` | no counterexample in 44 clocks | not decided in 3,600 s (37 clocks) | 1, 3, 4 caught (38 clocks); 2, 5, 6 not decided in 3,600 s |
| bugs 2 to 6 again (12-23 03:52) | `coreiso_mutant_rerun_T14400/` | - | - | 2 to 6 caught: frames 40, 38, 38, 40, 40 in 6,687, 5,267, 2,847, 4,978, 4,073 s (`m*.bmc3.log`; `summary.txt` gives the wall times) |

The third run is the same ABC command as the script's (`read_aiger; fold; strash; bmc3 -F 60 -v`) on the planted-bug files `m2.aig` to `m6.aig` that the first run kept, with `-T 14400` in place of `-T 3600` (`run.sh`); the SHA-256 of the five files is in `remote.sha256`. The machine was loaded (load about 13 on 12 cores) during the first two runs. v1 (`formal_src_a5e5cff8_20261208`) caught the same six bugs within 3,600 s each.

The outputs were copied unchanged from the remote machine, where they stay; `remote.sha256` is the list made there before the copy, and every copied file has the same SHA-256.
