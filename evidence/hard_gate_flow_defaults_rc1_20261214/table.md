| key | hard_gate FLOW_DEFAULTS | dev4 (3.1.0.dev4) | rc1 (3.1.0rc1) | run resolved.json | same |
|---|---|---|---|---|---|
| `CTS_APPLY_NDR` | `"half"` | `"half"` (package) | `"half"` (package) | `"root_only"` (set by config, not judged) | yes |
| `CTS_CLK_BUFFERS` | `["sg13cmos5l_buf_8", "sg13cmos5l_buf_4", "sg13cmos5l_buf_2"]` | `"sg13cmos5l_buf_8 sg13cmos5l_buf_4 sg13cmos5l_buf_2"` (pdk) | `"sg13cmos5l_buf_8 sg13cmos5l_buf_4 sg13cmos5l_buf_2"` (pdk) | `["sg13cmos5l_buf_8", "sg13cmos5l_buf_4", "sg13cmos5l_buf_2", "sg13cmos5l_buf_1"]` (set by config, not judged) | yes |
| `CTS_CLK_MAX_WIRE_LENGTH` | `0` | `0` (package) | `0` (package) | `0` | yes |
| `CTS_DISABLE_POST_PROCESSING` | `false` | `false` (package) | `false` (package) | `false` | yes |
| `CTS_DISTANCE_BETWEEN_BUFFERS` | `0` | `0` (package) | `0` (package) | `100` (set by config, not judged) | yes |
| `CTS_ROOT_BUFFER` | `"sg13cmos5l_buf_16"` | `"sg13cmos5l_buf_16"` (pdk) | `"sg13cmos5l_buf_16"` (pdk) | `"sg13cmos5l_buf_16"` (set by config, not judged) | yes |
| `CTS_SINK_CLUSTERING_ENABLE` | `true` | `true` (package) | `true` (package) | `true` | yes |
| `DESIGN_REPAIR_BUFFER_INPUT_PORTS` | `true` | `true` (package) | `true` (package) | `true` | yes |
| `DESIGN_REPAIR_BUFFER_OUTPUT_PORTS` | `true` | `true` (package) | `true` (package) | `false` (set by config, not judged) | yes |
| `DESIGN_REPAIR_MAX_CAP_PCT` | `20` | `20` (package) | `20` (package) | `20` | yes |
| `DESIGN_REPAIR_MAX_SLEW_PCT` | `20` | `20` (package) | `20` (package) | `50` (set by config, not judged) | yes |
| `DESIGN_REPAIR_MAX_UTILIZATION` | `0` | `0` (package) | `0` (package) | `0` | yes |
| `DESIGN_REPAIR_MAX_WIRE_LENGTH` | `0` | `0` (package) | `0` (package) | `300` (set by config, not judged) | yes |
| `DESIGN_REPAIR_PRE_PLACEMENT` | `false` | `false` (package) | `false` (package) | `false` | yes |
| `DESIGN_REPAIR_REMOVE_BUFFERS` | `false` | `false` (package) | `false` (package) | `false` | yes |
| `DESIGN_REPAIR_TIE_FANOUT` | `true` | `true` (package) | `true` (package) | `true` | yes |
| `DESIGN_REPAIR_TIE_SEPARATION` | `false` | `false` (package) | `false` (package) | `false` | yes |
| `DRT_ANTENNA_REPAIR_DIODE_ONLY` | `false` | `false` (package) | `false` (package) | `false` | yes |
| `DRT_ANTENNA_REPAIR_ITERS` | `3` | `3` (package) | `3` (package) | `10` (set by config, not judged) | yes |
| `DRT_ANTENNA_REPAIR_JUMPER_ONLY` | `false` | `false` (package) | `false` (package) | `false` (set by config, not judged) | yes |
| `DRT_ANTENNA_REPAIR_MARGIN` | `10` | `10` (package) | `10` (package) | `10` | yes |
| `GRT_ANTENNA_REPAIR_DIODE_ONLY` | `false` | `false` (package) | `false` (package) | `false` | yes |
| `GRT_ANTENNA_REPAIR_ITERS` | `3` | `3` (package) | `3` (package) | `3` | yes |
| `GRT_ANTENNA_REPAIR_JUMPER_ONLY` | `false` | `false` (package) | `false` (package) | `false` | yes |
| `GRT_ANTENNA_REPAIR_MARGIN` | `10` | `10` (package) | `10` (package) | `10` | yes |
| `GRT_DESIGN_REPAIR_MAX_CAP_PCT` | `10` | `10` (package) | `10` (package) | `25` (set by config, not judged) | yes |
| `GRT_DESIGN_REPAIR_MAX_SLEW_PCT` | `10` | `10` (package) | `10` (package) | `50` (set by config, not judged) | yes |
| `GRT_DESIGN_REPAIR_MAX_UTILIZATION` | `0` | `0` (package) | `0` (package) | `0` | yes |
| `GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH` | `0` | `0` (package) | `0` (package) | `300` (set by config, not judged) | yes |
| `GRT_DESIGN_REPAIR_RUN_GRT` | `true` | `true` (package) | `true` (package) | `true` | yes |
| `GRT_RESIZER_HOLD_SLACK_MARGIN` | `0.05` | `0.05` (package) | `0.05` (package) | `0.1` (set by config, not judged) | yes |
| `GRT_RESIZER_SETUP_SLACK_MARGIN` | `0.025` | `0.025` (package) | `0.025` (package) | `3` (set by config, not judged) | yes |
| `HOLD_VIOLATION_CORNERS` | `["*"]` | `["*"]` (package) | `["*"]` (package) | `["*"]` | yes |
| `MAX_CAP_VIOLATION_CORNERS` | `[""]` | `[""]` (package) | `[""]` (package) | `[""]` | yes |
| `MAX_SLEW_VIOLATION_CORNERS` | `[""]` | `[""]` (package) | `[""]` (package) | `[""]` | yes |
| `PL_RESIZER_HOLD_SLACK_MARGIN` | `0.1` | `0.1` (package) | `0.1` (package) | `0.05` (set by config, not judged) | yes |
| `PL_RESIZER_SETUP_SLACK_MARGIN` | `0.05` | `0.05` (package) | `0.05` (package) | `2.5` (set by config, not judged) | yes |
| `RSZ_DONT_TOUCH_RX` | `"$^"` | `"$^"` (package) | `"$^"` (package) | `"g_next.u_t.dlyc0$|dlyc1$|g_next.u_t.dlym$|dlyo$|u_(chain|cal)\\.t\\W+[0-9]+\\W+$|sram_clkb$|u_ckn[01]$|\\.sram_(addr|baddr|din|bdin|men|we|ben|bmen|bwen|bren)(\\W+[0-9]+\\W+)?$"` (set by config, not judged) | yes |
| `RUN_ANTENNA_REPAIR` | `true` | `true` (package) | `true` (package) | `true` | yes |
| `RUN_POST_GPL_DESIGN_REPAIR` | `true` | `true` (package) | `true` (package) | `true` | yes |
| `RUN_POST_GRT_DESIGN_REPAIR` | `false` | `false` (package) | `false` (package) | `true` (set by config, not judged) | yes |
| `SYNTH_STRATEGY` | `"DELAY 4"` | `"DELAY 4"` (package) | `"DELAY 4"` (package) | `"AREA 0"` (set by config, not judged) | yes |
| `TIMING_VIOLATION_CORNERS` | `["*"]` | `"*"` (pdk) | `"*"` (pdk) | `["*"]` (set by config, not judged) | yes |

43 keys, 0 differ
