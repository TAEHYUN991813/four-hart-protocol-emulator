# Physical results of the v4 local run (9cae4381)

Files copied from the run folder of the local Tiny Tapeout flow (LibreLane 3.1.0rc1) that made the layout of the v4 RTL (`src/` `8c316b21`, commit `9cae4381`, final netlist MD5 `4ea9936d`); it is a local run, not a GitHub Actions run. The v2 record, [`physical_rc1_6b7d6b93_20261221`](../physical_rc1_6b7d6b93_20261221), stays; the two scripts and the control box file are its unchanged copies, so both layouts are judged the same way.

| File | From |
|---|---|
| `artifacts.md5` | md5 of `runs/wokwi/final/` gds, lef, nl, pnl, def, odb, spef and the three SDF corners |
| `metrics.csv` | `runs/wokwi/final/metrics.csv` |
| `commit_id.json` | `runs/wokwi/final/commit_id.json` |
| `irdrop.rpt` | `runs/wokwi/58-openroad-irdropreport/irdrop.rpt` |
| `resolved.json` | `runs/wokwi/resolved.json` (the flow's resolved configuration, machine paths) |
| `sta_summary.rpt` | `runs/wokwi/57-openroad-stapostpnr/summary.rpt` |
| `checks_<corner>.rpt` | `runs/wokwi/57-openroad-stapostpnr/<corner>/checks.rpt`, the max slew, capacitance and fanout lists of each corner |
| `magic_drc_in_macros.py`, `recovery_removal.py`, `magic_drc_in_macros_control.rpt` | unchanged copies from the v2 record |
| `magic_drc_in_macros.txt` | the Magic DRC items of this run against the SRAM macro boxes of the DEF: 426,488 of 426,488 items of `drc.magic.lyrdb` and 426,605 of 426,605 boxes of `drc.magic.rpt` lie inside a macro box (inputs in `magic_drc_inputs.md5`) |
| `magic_drc_in_macros_control.txt` | the control: the three-box `magic_drc_in_macros_control.rpt` gives 1 inside, 2 outside, as for v1 and v2 |
| `recovery_removal.txt`, `recovery_removal_paths.txt` | the smallest recovery and removal slack per corner from `max.rpt` and `min.rpt` of step 57 (inputs in `recovery_removal_inputs.md5`) and the first path of each |
| `DECISION_fanout.md` | the decision (in Korean) to publish the one fanout item below and not to harden again |

## Results beside v2

| Item | v2 (`a00336ae`) | v4 (`4ea9936d`) |
|---|---|---|
| Setup worst slack, slow / typ / fast | 1.813 / 3.191 / 3.988 ns | 1.674 / 3.127 / 3.975 ns (smaller in the slow corner by 0.139 ns) |
| Hold worst slack, fast / typ / slow | 0.069 / 0.166 / 0.326 ns | 0.079 / 0.171 / 0.330 ns |
| Setup, hold, max slew, max capacitance violations | 0 | 0 |
| Max fanout violations | 0 | 1 in each corner: `clkbuf_leaf_525_clk_regs/X` (a clock tree leaf buffer, `sg13cmos5l_buf_8`) drives 9, the library's default limit is 8 |
| Recovery, smallest slack, fast / typ / slow | 6.905 / 5.388 / 2.903 ns | 6.956 / 5.512 / 3.152 ns |
| Removal, smallest slack, fast / typ / slow | 0.276 / 0.492 / 0.861 ns | 0.118 / 0.244 / 0.468 ns (smaller in every corner) |
| LVS errors, routing DRC, antenna violations | 0, 0, 0 | 0, 0, 0 |
| Magic DRC boxes, all inside the macro boxes; illegal overlaps | 426,612; 0 | 426,605; 0 |
| Static IR analysis, typical corner: power, worst drop VPWR / VGND | 26.9 mW, 1.43 / 1.14 mV | 27.6 mW, 1.43 / 1.04 mV |
| Utilization (of it standard cells) | 80.6 % (74.3 %) | 80.7 % (74.4 %) |

The fanout item: the limit 8 is `default_max_fanout` of the cell library, not a measured limit of the cell. The measured limits of the cell are its maximum capacitance and transition, and this net has no violation of either in any corner. The hardening gate of this project (`hard_gate`, item 4) lists clock leaf buffers and counts only the other fanout items as failures, a rule it has had since 2026-11-14; v4 passed it. Setup, hold, recovery and removal are computed with the real load of this buffer. Hardening again would change the netlist and restart the gate-level, SDF and equivalence runs, so the item is published as it is (`DECISION_fanout.md`).
