# Physical results of the v2 local rc1 run (6b7d6b93)

Files copied from the run folder of the local Tiny Tapeout flow that made the layout of this branch ([`layout_v2_local_6b7d6b93_20261221`](../layout_v2_local_6b7d6b93_20261221)); it is a local run, not a GitHub Actions run.

| File | From |
|---|---|
| `artifacts.md5` | md5 of `runs/wokwi/final/` gds, lef, nl, pnl, def, odb, spef and the three SDF corners |
| `metrics.csv` | `runs/wokwi/final/metrics.csv` |
| `commit_id.json` | `runs/wokwi/final/commit_id.json` |
| `irdrop.rpt` | `runs/wokwi/58-openroad-irdropreport/irdrop.rpt` |

| `resolved.json` | `runs/wokwi/resolved.json` (the flow's resolved configuration, machine paths) |
| `sta_summary.rpt` | `runs/wokwi/57-openroad-stapostpnr/summary.rpt` |
| `magic_drc_in_macros.py`, `recovery_removal.py`, `magic_drc_in_macros_control.rpt` | unchanged copies from [`physical_rc1_02469ed2_20261209`](../physical_rc1_02469ed2_20261209), the v1 record |
| `magic_drc_in_macros.txt` | the Magic DRC items of this run against the SRAM macro boxes of the DEF: 426,495 of 426,495 items of `drc.magic.lyrdb` and 426,612 of 426,612 boxes of `drc.magic.rpt` lie inside a macro box (inputs in `magic_drc_inputs.md5`) |
| `magic_drc_in_macros_control.txt` | the control: the three-box `magic_drc_in_macros_control.rpt` gives 1 inside, 2 outside, as for v1 |
| `recovery_removal.txt`, `recovery_removal_paths.txt` | the smallest recovery and removal slack per corner from `max.rpt` and `min.rpt` of step 57 (inputs in `recovery_removal_inputs.md5`) and the first path of each |
