# mutants_4ea9936d

The mutant controls of `formal/run_equiv_gl_mutants.sh` on the final netlist of v4 (MD5 `4ea9936d`, src `8c316b21`, tree `9cae4381`): 15 copies with one cell changed, each run through the same sequential equivalence proof as the unmodified netlist, and the unmodified copy (identity). The cell table, the script (sha256 `a01ec545`, md5 `086ff5d4`, the v2 script with a `4ea9936d` table added) and the rules were registered before any copy ran (`registration/PREREG_gl_mutants_4ea9936d_sub2.md`, Korean). The cells were picked by the same `pick_v2.py` run on the v4 netlist (`registration/pick_v4.out`); the dry run shows each copy differs from the original in one instance (2 or 4 diff lines) and identity in none (`registration/dry.out`).

## Result

Script verdicts as they came out, first result kept (`count.out`, made in this folder by the counting part of `registration/count_mutants_sub2.sh` over `linux-mini/lm.txt` and `window-mini/mut_wm_summary.txt`):

| copy | PC | lemma | main | BMC | seconds | verdict |
|---|---|---|---|---|---|---|
| identity | linux-mini | proved | proved | - | 7,994 | PASS |
| identity | window-mini | proved | proved | - | 2,037 | PASS |
| tie_uo2 | linux-mini | proved | undecided | cex@83 | 14,400 | KILLED-CEX |
| tie_pinoe0_d | linux-mini | proved | cex@11 | - | 7,643 | KILLED-CEX |
| nand_nor_st4 | linux-mini | cex@79 | undecided | - | 14,400 | KILLED-CEX |
| swap_st4 | linux-mini | cex@59 | proved | - | 6,747 | KILLED-CEX |
| xor_xnor_capaddr0 | linux-mini | proved | cex@0 | - | 6,699 | KILLED-CEX |
| swap_capwe | linux-mini | proved | cex@11 | - | 7,977 | KILLED-CEX |
| swap_shmaddr0 | linux-mini | proved | undecided | no trace | 14,400 | KILLED-UNDECIDED |
| tie_rsts_d | window-mini | cex@43 | cex@7 | - | 2,289 | KILLED-CEX |
| nor_nand_uo6 | window-mini | proved | cex@83 | - | 6,126 | KILLED-CEX |
| swap_txsr0 | window-mini | proved | cex@71 | - | 4,260 | KILLED-CEX |
| swap_gpo | window-mini | proved | cex@81 | - | 4,267 | KILLED-CEX |
| swap_paddr0 | window-mini | proved | cex@77 | - | 3,567 | KILLED-CEX |
| swap_p1addr0 | window-mini | proved | cex@0 | - | 2,136 | KILLED-CEX |
| swap_shmwe | window-mini | proved | undecided | no trace | 13,458 | KILLED-UNDECIDED |
| and_or_shm1we | window-mini | proved | undecided | no trace | 14,593 | KILLED-UNDECIDED |

- Both identity runs PASS with the same lemma, main, BMC and verdict columns, the condition of ADD2 for counting the window-mini copies.
- Script count: 12 KILLED-CEX, 3 KILLED-UNDECIDED (swap_shmaddr0, swap_shmwe, and_or_shm1we), 0 SURVIVED, 0 ERROR. The script's "all as expected" line accepts KILLED-CEX and KILLED-UNDECIDED alike; it does not mean caught.
- Under the condition set on 2026-12-23 21:49 (before the and_or_shm1we result; the 14 copies other than swap_shmwe must all be KILLED-CEX by the script): 12 of 14, not met. This first result stands and is not replaced.
- Under the rule of the director's decision of 2026-12-23 23:28:32 (`registration/DECISION_undecided_director.md`, stamped 23:28:34, written after the three undecided results were known and before any deeper search had a result): a copy also counts as caught when a concrete input sequence from reset, keeping the input constraint, makes the same miter's output 1, whatever found it. Under that rule: 14 of 14 (script 12, replay 2: swap_shmaddr0 and and_or_shm1we). swap_shmwe is not in that count, by the same decision; it was registered from the start as possibly undecided, as on v1 and v2.
- As a fact, all 15 copies have a counterexample from reset (script 12, replay 3). The denominator stays 14.

## The undecided copies

| copy | script (14,400 s) | rerun with 14,400 s | deeper BMC | replay from reset |
|---|---|---|---|---|
| swap_shmaddr0 | KILLED-UNDECIDED, linux-mini | not rerun (director's decision) | stopped at frame 74, none in frames 0 to 73 | bad first 1 at step 124,871, cons 0 |
| and_or_shm1we | KILLED-UNDECIDED, window-mini | KILLED-UNDECIDED, fpga-work, 2026-12-23 22:53:00 to 12-24 03:08:04 | stopped at frame 74, none in frames 0 to 73 | bad first 1 at step 267, cons 0 |
| swap_shmwe | KILLED-UNDECIDED, window-mini | KILLED-UNDECIDED, linux-mini, 2026-12-23 21:50:33 to 12-24 02:05:36 | stopped at frame 74, none in frames 0 to 73 | bad first 1 at step 267, cons 0 (not counted) |

- Reruns (ADD1 and ADD3: an undecided window-mini copy is run once more elsewhere with the same settings and both results are written):
  - and_or_shm1we on fpga-work (`rerun_14400s/and_or_shm1we_fpga-work/`): copy md5 `ef3ed318` (the same as the window-mini copy), lemma PROVED (`build/lemma.log`), main proof stopped by the 14,400 s limit while still in its K-step induction (`run.log`: rc 124 elapsed 14400; `build/dprove.log`), BMC on `reduced.aig` no output asserted in 65 frames, timeout 900 s (`build/bmc_deep.log`, 902.74 s). Verdict KILLED-UNDECIDED (`summary.txt`, `fw_rerun_and_or.txt`, maxrss 857,360 kB). Tools copied from linux-mini with equal md5 lists (ADD3).
  - swap_shmwe on linux-mini: started 2026-12-23 21:50:34 (`rerun_14400s/swap_shmwe_linux-mini/swap_shmwe.log`; 21:50:33 in `linux-mini/lm.txt`), ended after 4:15:03 of wall time, that is at 12-24 02:05:36 (`swap_shmwe.time`, exit status 0), with lemma proved, main undecided at 14,400 s, BMC no trace: KILLED-UNDECIDED. The log and the time file were fetched from linux-mini on 2026-12-24 after this folder was first made (same MD5 as the originals there). The number of BMC frames (65 within 900 s) is not in that log; it is from `notes/RESULT_G5_v4_ADD1.md`, where the director recorded reading the run on linux-mini at 02:13.
  - Neither rerun proved equivalence, so neither withdraws the count above.
- Deeper BMC (ADD4: the script's BMC step with `BMC_TIME=10800 BMC_FRAMES=300` on a rebuilt reduced miter, window-mini, started 12-23 23:32): stopped by the director's decision at 12-24 01:20:16, all three while solving frame 74, with no counterexample in frames 0 to 73. One frame is one clock edge, and the shared memories are cleared for 128 clocks (256 frames) after reset, so a BMC from reset hardly reaches the writes (`registration/DECISION_undecided_director_ADD1.md` section 2). Not counted either way. The figures are from `notes/RESULT_equiv_gl_v4_sub2.md`; the BMC logs stayed on window-mini.
- The third method of `DECISION_undecided_director_ADD1.md` (a BMC starting from a state reached by the replay) was allowed to be skipped if the replay caught both copies; there is no record of it in the raw folder.

## Replay

- Registered in ADD5 (written 2026-12-23 23:52:58) and ADD6 (stamped 00:04:41). Inputs: `test/test_shm.py::test_shm_dummy_read_no_steal` on the v4 RTL (commit `1eecfff2`, src `8c316b21`; Icarus Verilog, cocotb 2.0.1), with the testbench dump narrowed to the miter's inputs (clk, rst_n, ena, ui_in, uio_in and the five SRAM outputs A_DOUT; `replay_stim/tree/test/tb.v`). Four harts write `u_shm` and `u_shm1` from 1.225 ms. The first 300,000 steps (3 ms, one step = one clock edge) were written for each miter at the input numbers of its own map by `replay_stim/vcd2stim.py` (`replay_stim/stim_*.txt`) and run by `replay_stim/aigrun2.c`.
- Miters (`replay_miters/`): rebuilt on fpga-work by the same mutant script with a copy of `formal/run_equiv_gl.sh` that adds `-map` to `write_aiger` and stops after it (`registration/deep_bmc/run_equiv_gl_aigbuild.sh`). The copies' netlist md5 equal the first runs (swap_shmaddr0 `67b37b70`, and_or_shm1we `ef3ed318`, swap_shmwe `d4c7dab6`, swap_gpo `356d4bd8`, swap_txsr0 `39ec2293`, swap_p1addr0 `1f3898f6`). Their verdict lines read ERROR because the copy exits 3 without a proof (`AIG_BUILD_ONLY` in each `run.log`); that is the build step, not a result.
- Results (`replay_stim/replay_results.txt`, 300,000 steps):

| miter | miter md5 | bad first 1 | steps with bad 1 | cons first 1 |
|---|---|---|---|---|
| identity | b7f7435d | none | 0 | none |
| swap_gpo (control of the decision) | 1b3cd345 | none | 0 | none |
| swap_txsr0 (control added in ADD6) | c056fa76 | 117,573 | 2,892 | none |
| swap_p1addr0 (control added in ADD6) | 49ec2898 | 0 | 211,232 | none |
| swap_shmaddr0 | 8dfd2082 | 124,871 | 18,652 | none |
| and_or_shm1we | 01fb326e | 267 | 104,658 | none |
| swap_shmwe | 699baec4 | 267 | 284,815 | none |

- Control 2 of the decision (swap_gpo must show 1) was not met: the input never changes gpo bit 0 (chip, u_core and u_core1 gpo bit 0 change 0 times in a dump of the same test, `replay_stim/gpo_count.txt`). ADD6 added swap_txsr0 and swap_p1addr0, both KILLED-CEX by the script and on paths this input must take, before their results; both show 1 with cons 0, and the director accepted the replacement (`DECISION_undecided_director_ADD1.md` section 1).
- `cex/`: the input lines from reset up to the first step with bad 1 for the three copies and identity, the four miters and their maps (`xz -dk`), with the commands to check them (`cex/README.md`). aigsim from the OSS CAD Suite gives the same steps (`replay_stim/shmaddr0_aigsim.txt`, `replay_stim/and_or_aigsim.txt`).

## How it ran

- linux-mini (cores 8 to 23, nice 10, `registration/remote_mut_v4_lm6_sub2.sh`): identity and tie_uo2, tie_pinoe0_d, nand_nor_st4, swap_st4, xor_xnor_capaddr0, swap_capwe, swap_shmaddr0, started 12-23 18:00:37 to 19:10:42. window-mini (WSL Ubuntu-22.04, cores 16 to 23, nice 19, runner wm5): identity and tie_rsts_d, nor_nand_uo6, swap_txsr0, swap_gpo, swap_paddr0, swap_p1addr0, swap_shmwe, and_or_shm1we, started 12-23 17:46:18 to 18:20:42. The split is ADD1 and ADD2; `MUT_TIMEOUT=14400` from the start on both, `BMC_FRAMES=300`, BMC time 900 s.
- Tools: YoWASP Yosys 0.55 (yowasp-yosys 0.55.0.0.post944, git sha1 60f126cd0) with yowasp-runtime 1.96, wasmtime 47.0.1, click 8.5.1, platformdirs 4.12.4; yosys-abc from OSS CAD Suite 20261106 (ABC 1.01, compiled Nov 6 2026). The same versions on window-mini and fpga-work (ADD1, ADD3). Netlist `4ea9936d`, `run_equiv_gl_mutants_4ea9936d.sh` md5 `086ff5d4`, `run_equiv_gl.sh` md5 `c2a3755a`, typ liberty md5 `34e64858` on all three.
- The mutant runs set `HARD_GATE_ALLOW_SRC_MISMATCH=1 SRC_REV=HEAD`: the v4 source gate refuses a copy netlist that has no source stamp, which v2's older gate did not check. Each run.log shows `VERIFY_SRC OVERRIDDEN` with the tree at `9cae4381`, src `8c316b21`; the differences of each copy are fixed by the registered table and the dry run (`registration/NOTE_place_sub2.md`).
- Local home paths of the run machines appear in the window-mini logs, as in the other evidence folders.

## Files

- `count.out`: the count above. `linux-mini/lm.txt`: the linux-mini launcher log with the summary of its seven copies and identity, followed by the start line of the swap_shmwe rerun (as `count_mutants_sub2.sh` pulled it at 00:16; it has no end line for the rerun, so `count.out` shows that rerun as running). `linux-mini/lm_identity.log`: the launcher output of the linux-mini identity run.
- `window-mini/mutants_wm5/`: `summary.txt`, and `run.log` and `mutation.txt` of identity and the eight copies; `window-mini/mlog5/`: launcher output and `/usr/bin/time -v` of each; `window-mini/mut_wm_summary.txt`: the window-mini launcher log.
- `rerun_14400s/and_or_shm1we_fpga-work/`: the rerun, with `build/` lemma, main proof and BMC logs.
- `replay_miters/`, `replay_stim/`, `cex/`: the replay above.
- `registration/`: the registration and its additions (Korean), byte for byte, with their `.ots` and `.sha256` files and the files the `SHA256SUMS_*.txt` list, in the same relative layout, so `sha256sum -c SHA256SUMS_*.txt` runs inside `registration/`. Three lines do not check: `../../r3_full/blind/run_blind2.sh` in ADD4 belongs to another task and is not here; `pull_wm3_sub2.sh` and `wm3_pack_pull.sh` in ADD2 were edited at 17:46:15, after the 17:37 stamp, when wm3 was replaced by wm5 (`NOTE_place_sub2.md`), so their bytes here are the edited ones. Both are result-collection helpers, not part of the proof.
- `notes/`: the result document of the run (`RESULT_equiv_gl_v4_sub2.md`) and the addition to the G5 judgement that records the two reruns (`RESULT_G5_v4_ADD1.md`), both Korean and not stamped.

## Not counted, and not here

- `window-mini/attempt_wm_no_verdict/`: the window-mini attempts before wm5. The first tie_rsts_d (12-23 15:37) was an ERROR in 0 s from the source gate (`mutants_wm/summary_first.txt`), a setup error; the second (16:20:35) stopped without a verdict when WSL restarted (`mutants_wm/tie_rsts_d/run.log` ends without a result). The wm3 and wm4 runners were stopped after 1 and 7 minutes and their folders were set aside without counting (`NOTE_place_sub2.md`); they are not here.
- The per-copy `run.log` and `build/` logs of the linux-mini runs, and the deeper BMC logs stayed on linux-mini and window-mini and were not pulled to the machine this folder was made on. Their verdicts are in the launcher logs here (`linux-mini/lm.txt`) or, for the deeper BMC, only in `notes/`. The `build/` logs of the window-mini runs were not pulled either; their `run.log` files are here.
- The gate-level simulation of the swap_shmwe copy on v4 (unmodified netlist 6 of 6 test_shm tests pass, copy 1 of 6) is a supplement outside the registered count and is not in this folder.
- Large intermediate files (the 300,000-step input files, the miters of the controls, `gold.log` and `aig_*.log` of the rerun) are left out; the miters and input lines that show each counterexample are in `cex/`.
