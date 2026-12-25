# Claims of docs/claims.md, batch A, run again on the v4 tree (src/ 8c316b21), 2026-12-24

`runs.tsv`: id, exit code, seconds, command, last non-empty line of the log, one row per row run; `logs/<id>.log` is the whole output of each. Batch A is the eight long rows that read only `src/`, `macro/`, `test/`, `firmware/`, `gl/`, `formal/`, `info.yaml` and the tools they call (`equiv_gl`, `test_py`, `shard_su`, `shard_pel`, `shard_dly`, `shard_mbist`, `shard_usb_fs`, `fw_controls`). Each run is on a copy of one commit made like a reviewer's single-commit clone, on linux-mini, with Icarus Verilog 11.0, cocotb 2.0.1, YoWASP Yosys 0.55, berkeley-abc and the OpenTimestamps client 0.7.2 (`env_line1.txt`, `env_line2.txt`). The registration and its addenda ADD1 to ADD3, with stamped hash lists, are in `registration/`.

The last run (this folder's top level) is on commit 93de874c (fw/midread-20261224, src/ 8c316b21, gl/ 4ea9936d), started 02:15:55 and ended 04:53:41: all eight rows exit 0 with their expected last lines. The inputs these rows read are fingerprinted (`fp_A.txt`: the tree hashes of src, macro, gl, formal without its README, firmware, test, info.yaml and the tools); `fp_compare_fw_midread.txt` compares them with fw/midread-20261224 at 446a7aa7: `CLAIMS_FP SAME (24 items, 0 differ)`, so the result holds for any commit with the same fingerprint (`python3 GATE claims_fp.py cmp`, run again before merging).

Two earlier runs of the same rows are kept as they ran: `earlier_40a4adc3/` (v4/docs-wip-20261223) and `earlier_bb439ea9/` (the integration branch); every row exited 0 in both. The third run was needed because the tmp102 fix changed `firmware/tmp102.pe` and `test/test_tmp102.py`, which are among the fingerprinted inputs.

The logs name the home folder of linux-mini; they are kept as written.

`runs.tsv` had no header line as written by the runner; the line `id rc seconds command last_line` was added when the folder was put into the repository, so that docs/ledger.yaml can read the cells by column name.
