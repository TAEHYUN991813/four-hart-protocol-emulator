# Hardening inputs of the submitted layout

`gds/`, `lef/` and `gl/` come from one run of the local Tiny Tapeout flow on 2026-12-21, recorded in [`evidence/physical_rc1_6b7d6b93_20261221`](../physical_rc1_6b7d6b93_20261221). This folder records what went into that run, so that the files of this repository can be compared with it by content.

| File | What it is |
|---|---|
| `inputs.txt` | the run's inputs: the git tree ids of `src/` and `macro/`, the blob id of `info.yaml`, the Tiny Tapeout tool commit, the LibreLane version and container image digest, the PDK and its commit, `CTS_APPLY_NDR` |
| `src_tree.txt` | the stamp of `tools/hard_gate.py stamp` in the run folder (copied as written; `tree:` is the author's work folder). The run script read the commit id and found no uncommitted path under `src/` when the run started (19:53:11); the stamp was written when the run ended (21:50:35, after 7,044 s), again with no uncommitted path under `src/` (`src_dirty: 0`) |
| `pdk.json` | the flow's own record of the PDK (copied as written) |

**Check.** `python3 tools/hardening_input_check.py` compares `src/`, `macro/` and `info.yaml` of `HEAD` with `inputs.txt` and the run stamp, and `gl/`, `gds/` and `lef/` with the run's `artifacts.md5`. With `--commit-id commit_id.json` it also checks the commit that a flow run of this repository names (the GitHub gds workflow writes that file into its artifact). `run_commit` is a commit of the private development repository (a measurement commit with the same `src/` tree as the submitted one); the check does not need it.

**Conditions to run the flow again.**

- Tiny Tapeout tool `tt/` at commit `79afbe46` (`python tt/tt_tool.py --create-user-config --ihp`, then `--harden --ihp`).
- LibreLane 3.1.0rc1, container `ghcr.io/librelane/librelane@sha256:95c84e53d1859d0c2a1a766038679845b0cfd215d317785880c909d949818e07` (not 3.1.0.dev8; the digest of the 3.1.0rc1 tag read from the local image on 2026-12-22, the run log does not record one).
- PDK `ihp-sg13cmos5l` at IHP-Open-PDK commit `e73adb4045731ddec21634146d536380057f6a26` (`ciel enable --pdk-family ihp-sg13 e73adb40...`).
- The flow setup is in `src/`: `src/config.json`, `src/pdn_cfg.tcl` (the Metal4 straps through the SRAM macros), `src/pe_dly.sdc`, `src/pe_dly_pnr.sdc`; `CTS_APPLY_NDR` is `root_only`.

**What a rerun shows.** It was not shown that a rerun gives the same layout bit for bit. A rerun is expected to pass the same signoff checks (setup and hold in the three corners, DRC, LVS, antenna; the numbers are in [`evidence/physical_rc1_6b7d6b93_20261221`](../physical_rc1_6b7d6b93_20261221)), not to give the same GDS file. The GDS of record is the one in `gds/`, whose MD5 is that of the run.
