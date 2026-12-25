# Formal checks of the v4 RTL (src/ 8c316b21), 2026-12-23

Eight `formal/run_formal_*.sh` scripts ran on a remote machine (yowasp-yosys 0.55, OSS CAD Suite 20261106) on working copies whose `src/` tree is `8c316b21` (each output lists the MD5 of its files and `src_tree: 8c316b21...`). The registration of these runs is outside this repository (`GATE/v3v4_20261222/formal_v4/PREREG_formal_v4.md` and its additions ADD1 to ADD4, time-stamped). Seven scripts passed and caught every bug planted in them. `formal_coreiso.out` ends without its last line: its bounded check and its reachability control passed, and the run was stopped while it was checking its first planted bug; the six planted bugs were checked in a separate run beside it (below).

| Script | What it proves | Kind | Planted bugs caught |
|---|---|---|---|
| `formal_por.out` | power-on and halted-hart safety of the chip | k-induction (depth 2) and PDR, without a depth bound | 35 of 35 |
| `formal_mbist.out` | the SRAM self-test sequencer | k-induction (depth 4) | 18 of 18 |
| `formal_mbist_col2.out` | the SRAM collars against their model, both macro sizes | k-induction (8 steps) | 8 of 8 |
| `formal_pad_pb_model.out` | the pad register with the Protocol Blocks against its model | k-induction (8 steps) | 3 of 3 |
| `formal_pad_pb.out` | the same pad register, from reset | bounded, 24 steps | 3 of 3 |
| `formal_pb_merge.out` | the wired AND of the two Protocol Blocks' pins | combinational, both settings | 6 of 6 |
| `formal_pbiso.out` | each Protocol Block takes its hart-side inputs only from its own core | connection check | 4 of 4 |
| `formal_coreiso.out` | the two cores do not change each other's state | bounded, 44 clocks from reset (not a proof without a bound) | none in this run (stopped at its first planted bug); 6 of 6 in the run beside it |

## formal_coreiso: the two runs

| Run | File | BMC from reset | Reachability control | Planted bugs |
|---|---|---|---|---|
| registered (12-23 08:25, one core) | `formal_coreiso.out` | no counterexample in 44 clocks (15,128 s) | PASS, trace of 38 clocks (2,203 s) | stopped at 13:21 while checking bug 1, so no result |
| planted bugs beside it (12-23 08:52 to 13:19) | `coreiso_mutants_parallel/m1.out` to `m6.out` | - | - | 6 of 6 caught: traces of 38, 40, 38, 38, 40, 40 clocks in 2,120, 5,705, 2,401, 2,145, 5,149, 4,896 s |

The run beside it uses the script's own planted bugs and its ABC command. For bug 1 the AIG that the registered run made before it was stopped has the same SHA-256 as the one of the run beside it (`reg_aig_hashes.txt`); for bugs 2 to 6 the AIGs made again from the registered tree have the same SHA-256 as those of the run beside it (check outside this repository, `GATE/v3v4_20261222/formal_v4/aigcheck_coreiso_sub2.txt`).

Compared with the v2 record ([`formal_src_a3aca5e2_20261223`](../formal_src_a3aca5e2_20261223)), which stays as the record of the previous RTL: the seven passing scripts and their planted-bug counts are the same; core isolation reached the same 44 clocks, its reachability control passed in the registered run itself (on v2 only in a first run), and its six planted bugs were all caught, in the run beside it (on v2 three were not decided in 3,600 s and were caught in a separate run with 14,400 s).

The outputs were copied unchanged from the remote machine, where they stay; `remote.sha256` is the list made there before the copy, and every copied file has the same SHA-256.
