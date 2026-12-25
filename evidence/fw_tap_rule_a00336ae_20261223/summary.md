# Firmware tap rule, model M1 run again on the v2 netlist (a00336ae), 2026-12-23

`model_m1.py` is `evidence/fw_tap_rule_20261209/model_m1.py` (registered in `PREREG_fw_tap_rule_20261209.md` of that folder) with the three netlist rows of `pts` replaced by the P0 and P1 output-line tap 0 and tap 46 values of `evidence/sdf_tap_a00336ae_20261223/measured_lines.txt`; the `333edc3a slow` row and every other line are unchanged. `python3 model_m1.py` prints `model_m1_out.txt`; `best_per_cal.txt` is `best` of its first 31 lines printed per cal, the same way as v1's (that way gives v1's file byte for byte from v1's script).

Over cal 12 to 45 the best integer tap pair has a worst neighbouring-edge error of 1.186 to 1.765 ns (v1: 1.205 to 1.773 ns); no cal and no rule of family F reaches 1.0 ns, as on v1.

v1's `model_m1_out.txt` has 8 lines that its script does not print (four `M2 info` lines and four `M1 best pair` lines); how they were made is not recorded, and they are not made again here.
