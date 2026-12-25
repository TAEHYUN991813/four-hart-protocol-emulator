# Claims of docs/claims.md run again on the v2 tree (src/ a3aca5e2), 2026-12-23

`runs.tsv`: id, exit code, seconds, command, last non-empty line of the log, one row per row of
[docs/claims.md](../../docs/claims.md), in its order; `logs/<id>.log` is the whole output of each.
Every row ran on a copy of one commit of this repository, made like a reviewer's single-commit clone
(the tracked files, `git init`, one commit), with Icarus Verilog 11.0, cocotb 2.0.1, YoWASP Yosys 0.55
and the OpenTimestamps client 0.7.2 (`env_*.txt`).

## Two batches, two commits

- **A**, the eight long rows that read only `src/`, `macro/`, `test/`, `firmware/`, `gl/`, `formal/`
  and `info.yaml` and the tools they call (`fw_controls`, `test_py`, `shard_su`, `shard_pel`,
  `shard_dly`, `shard_mbist`, `shard_usb_fs`, `equiv_gl`): commit `79611a67`, from 11:06 on a remote
  machine (CPUs 8 to 23), two rows at a time. `shard_pel` is the run on a second machine (fpga-work,
  12:55 to 13:00); the same row on the remote machine also passed (`attempts/shard_pel_linux_mini.*`).
- **B**, the other 23 rows: commit `1d804b11` (the tree whose documents these are), 14:48 to 14:56.
- `fp_A.txt` lists the git ids of what the A rows read at `79611a67` (tree ids of those folders, with
  `formal/README.md` left out because no A row reads it, and the blob ids of the tools they call);
  `fp_compare_B.txt` is the same list at `1d804b11`: SAME, 0 of 23 items differ. So the A rows would
  read the same files at `1d804b11`.
- The copy of A was made with `git add -A`, the copy of B with `git add -A -f`: 90 files of the tree are
  tracked although `.gitignore` names them, all under `evidence/`, none under the folders the A rows read.

## Failed attempts, kept

`equiv_gl` failed twice before its run in `logs/`, both times on the remote machine's set-up, not on
the design (`attempts/`):
1. `PDK_ROOT` named a PDK folder without the stdcell liberty (26 s, rc 1).
2. `yosys-abc` was not on `PATH`: after about 20 minutes the script printed `NOT PROVED` and `FAIL`;
   the first line of its `lemma.log` and `dprove.log` was `yosys-abc: command not found` (1,170 s, rc 1).
   [docs/claims.md](../../docs/claims.md) says this under Tools.
The run in `logs/equiv_gl.log` had `yosys-abc` of the OSS CAD Suite 20261106 on `PATH` and the stdcell
liberty of the IHP PDK `e73adb40`: PASS, 7,883 s.

## Exit codes other than 0

`ots_prereg` (exit code 1 without a Bitcoin node; the line printed is the merkle root to check against a
block explorer) and `struct_rev` (`HISTORY_NEEDED`: the commit it names is in the development
repository, not in a single-commit copy), as in v1 (`evidence/claims_rerun_20261210`).
