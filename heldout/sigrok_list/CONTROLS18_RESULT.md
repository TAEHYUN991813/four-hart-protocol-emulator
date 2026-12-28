# Controls for the 18 existing rows: results

Plan and tool stamped 2026-12-26 03:25 KST (PLAN_controls18.md, SHA256SUMS_controls18.txt.ots); amendments 1-3 stamped before the runs they change. Clean copy of ff431522 for every run; nothing in firmware/, test/, src/ changed.

| Row | Lacked | Condition 3 (flipped record) | Condition 4 (planted bug) | All five now | Decode | Notes |
|---|---|---|---|---|---|---|
| `dali` | 3,4 | DETECTED | CAUGHT | yes | 173 decoded | time base as in amendment 2 (AMEND_controls18_2.md) |
| `i2s` | 3,4 | DETECTED | CAUGHT | yes | 133 decoded |  |
| `ir_nec` | 3,4 | NOT_DETECTED | CAUGHT | no | 80 decoded | bug in gen/nec_ir.json (AMEND 1); the .pe copy does not reach the test |
| `ir_rc5` | 3,4 | NOT_DETECTED | CAUGHT | no | 38 decoded |  |
| `ir_rc6` | 3,4 | DETECTED | CAUGHT | yes | 28 decoded |  |
| `morse` | 3,4 | DETECTED | CAUGHT | yes | 193 decoded |  |
| `rc_encode` | 3,4 | DETECTED | CAUGHT | yes | 50 decoded |  |
| `spdif` | 3,4 | DETECTED | CAUGHT | yes | 846 decoded | decoder settings as in amendment 3 (AMEND_controls18_3.md) |
| `sdcard_sd` | 3,4 | NOT_DETECTED | CAUGHT | no | 2079 decoded |  |
| `usb_power_delivery` | 3,4 | DETECTED | CAUGHT | yes | 208 decoded |  |
| `graycode` | 4 | on record | CAUGHT | yes | sigrok-cli crashed (free(): invalid pointer) on this record |  |
| `jtag` | 4 | on record | CAUGHT | yes | 2124 decoded |  |
| `mdio` | 4 | on record | CAUGHT | yes | 1441 decoded |  |
| `ps2` | 4 | on record | CAUGHT | yes | 180 decoded |  |
| `usb_signalling` | 4 | on record | CAUGHT | yes | 41 decoded |  |
| `qi` | 3 | DETECTED | on record | yes | 150 decoded |  |
| `rgb_led_ws281x` | 3 | DETECTED | on record | yes | 303 decoded |  |
| `wiegand` | 3 | DETECTED | on record | yes | 124 decoded |  |

15 of 18 rows now have all five conditions; `ir_nec`, `ir_rc5`, `sdcard_sd` do not.
