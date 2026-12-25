# Hardening inputs of the v4 layout

The v4 layout (GDS `54fab8aa`, LEF `af1f4757`, netlist `4ea9936d`) comes from one run of the local Tiny Tapeout flow on 2026-12-23, recorded in [`evidence/physical_v4_9cae4381_20261223`](../physical_v4_9cae4381_20261223). This folder records what went into that run, so that the files of this repository can be compared with it by content.

| File | What it is |
|---|---|
| `inputs.txt` | the run's inputs: the git tree ids of `src/` and `macro/`, the blob id of `info.yaml`, the Tiny Tapeout tool commit, the LibreLane version and container image digest, the PDK and its commit, `CTS_APPLY_NDR` |
| `src_tree.txt` | the stamp of `tools/hard_gate.py stamp` in the run folder (copied as written; `tree:` is the author's work folder). The run script read the commit id and found no uncommitted path under `src/` when the run started (00:05:20); the stamp was written when the run ended (04:00:42), again with no uncommitted path under `src/` |
| `pdk.json` | the flow's own record of the PDK (copied as written) |

Against the v2 run (`hardening_input_a3aca5e2_20261222`) only `run_commit` and `src_tree` differ. The macros, `info.yaml`, the tools, the container, the PDK and `CTS_APPLY_NDR` are the same.

**Check.** `python3 tools/hardening_input_check.py` compares `src/`, `macro/` and `info.yaml` of `HEAD` with `inputs.txt` and the run stamp, and `gl/`, `gds/` and `lef/` with the run's `artifacts.md5`. `run_commit` is a commit of the private development repository; the check does not need it.

**Conditions to run the flow again.** The same as for v2, with this `src/` tree: Tiny Tapeout tool `79afbe46`, LibreLane 3.1.0rc1 (container digest in `inputs.txt`), PDK `ihp-sg13cmos5l` at IHP-Open-PDK `e73adb40`, `CTS_APPLY_NDR` `root_only`.

**What a rerun shows.** It was not shown that a rerun gives the same layout bit for bit. The GDS of record is the one whose MD5 is that of the run.
