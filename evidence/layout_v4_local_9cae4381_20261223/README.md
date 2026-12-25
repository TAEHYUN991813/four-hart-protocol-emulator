# v4 layout from a local rc1 run (not a CI run)

The v4 `gds/`, `lef/` and `gl/` files come from one run of the local Tiny Tapeout flow, not from a GitHub Actions run of this repository.

| What | Value |
|---|---|
| Source commit (`src_tree.txt` stamp) | `9cae438186ce4ab22ef44c31264682f7a09be897`, `src/` tree `8c316b21ae05f4262fd10074bb8f46d7e16cbb9e`, no uncommitted path under `src/` |
| Flow | LibreLane 3.1.0rc1, tt-support-tools `79afbe46`, local run started 2026-12-23 00:05:20, harden 14,120 s on 5 CPUs |
| `gds/tt_um_taehyun9999_protocol_emulator.gds` | md5 `54fab8aa…` (see `md5.txt`) |
| `lef/tt_um_taehyun9999_protocol_emulator.lef` | md5 `af1f4757…` |
| `gl/tt_um_taehyun9999_protocol_emulator.v` | md5 `4ea9936d…` |
| Local precheck (same GDS) | `Precheck passed` |
| Local gate-level test (same netlist) | 19 tests, 0 failures, 0 skipped |
| Layout checks | setup, hold, slew, capacitance, DRC, LVS, antenna: 0. One clock leaf buffer has fanout 9, over the library's default limit of 8 ([`DECISION_fanout.md`](../physical_v4_9cae4381_20261223/DECISION_fanout.md)) |

What this is not: it is not the output of `.github/workflows/gds.yaml` on GitHub. When a CI run of this commit exists, its GDS, precheck and gate-level test are compared with this table, and this folder records both md5s if they differ.
