# Result, blind round 3, pick 7: hx711

Firmware: firmware/hx711.pe (hart 0, bit-bang on P0 PD_SCK / P1 DOUT). Pre-registration: heldout/prereg_hx711.md (commit f450c7c6). Evidence: evidence/blind3_hx711_20261214/.

| Column | Value |
|---|---|
| Started (UTC) | 2026-12-13T15:50:03Z |
| First passing test (UTC) | 2026-12-13T15:53:54Z (`test_hx711_read`, run1_clean.log) |
| Ended (UTC) | 2026-12-13T16:29:41Z |
| Time taken | 0 h 39 min |
| Firmware words | 81 (tools/peasm.py) |
| Setting bytes | 0 (no pbwrite, dlyw or tick generator; only the hart timer: tset) |
| External judge | none (judge_rules_blind3.md: hx711 has no decoder) |
| Tests / firmware controls | test_hx711: 5 of 5 pass (read, gain_select, wait_ready, power_down, errors), with the model and test of commit 00a8133a (changed after the firmware was written; the firmware did not change). Boundary tests test/test_hx711_bound.py: 4 of 4 pass (run7_bound.log): fast_in HALF 8 low 280 ns high 360 ns clean; fast_out low 160 ns, model reports T4; slow_in high 50.00 us (T3 max) clean with 27 and 25 pulses; slow_out high 50.04 us, model reports T3. Controls (test/fw_controls/, HX711_FW): early_sample fails test_hx711_read (['0x91a2b', '0x7aa191', '0x3fffff', '0x400000']), fixed25 fails test_hx711_gain_select (all A/128), no_ready_wait fails test_hx711_wait_ready: 3 of 3 fail as named; the clean copy passes those tests |
| What the chip could not do | Nothing found that the chip could not do. Firmware limit: the shortest PD_SCK low is 280 ns (HALF 8; 7 ticks of code between two twaits at a byte end), so the T4 limit of 0.2 us is approached to 280 ns, not reached. The conversion-phase guard needs the conversion period as a firmware constant (PUN, from the RATE pin of a real board) and assumes a stale reading's age from the last fall it saw. |
| Outcome | pass. These tests do not judge the phase guard (no read across a conversion boundary) |
