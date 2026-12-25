# v2 layout from a local rc1 run (not a CI run)

The `gds/`, `lef/` and `gl/` files of this branch come from one run of the local Tiny Tapeout flow, not from a GitHub Actions run of this repository. They replace the v1 layout (`5d0c833e`, `22128f84`, `d5e01a4c`, evidence [`physical_rc1_02469ed2_20261209`](../physical_rc1_02469ed2_20261209), which stays as the record of the previous RTL).

| What | Value |
|---|---|
| Source commit (`runs/wokwi/src_tree.txt` stamp) | `6b7d6b93763b7355b23f2f5e98d8b9b0a2c0983a`, `src/` tree `a3aca5e261e24846002bbb46b2db1626afd70773`, no uncommitted path under `src/` |
| Flow | LibreLane 3.1.0rc1, tt-support-tools `79afbe46`, local run started 2026-12-21 19:53:11, harden 7,044 s on 5 CPUs |
| `gds/tt_um_taehyun9999_protocol_emulator.gds` | md5 `be376e0b…` (see `md5.txt`) |
| `lef/tt_um_taehyun9999_protocol_emulator.lef` | md5 `4bce895a…` |
| `gl/tt_um_taehyun9999_protocol_emulator.v` | md5 `a00336ae…` |
| Local precheck (tt-local-check, same GDS) | `Precheck passed` |
| Local gate-level test (same netlist) | 19 tests, 0 failures, 0 errors, 0 skipped |

What this is not: it is not the output of `.github/workflows/gds.yaml` on GitHub. The workflow of this branch is the submission one (custom_gds, md5 `f5196d97`), which publishes these files as they are.

When a CI run of this commit exists: compare the md5 of its GDS artifact, its precheck result and its gl_test result with this table. If the GDS differs, the layout files are replaced by the CI artifact in one commit and this folder records both md5s; this README does not call the local run a CI run in either case.
