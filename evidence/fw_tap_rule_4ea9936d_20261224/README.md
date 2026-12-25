# fw_tap_rule_4ea9936d_20261224

Model M1 of `PREREG_fw_tap_rule_20261209` (the firmware tap rule of the USB fine-edge output) run again with the tap delays of the v4 netlist (MD5 4ea9936d). This is the v4 counterpart of `fw_tap_rule_a00336ae_20261223`.

## What this verdict means

The registered v4 verdict is about whether the tap rule's model matches the v4 delays: whether, per corner, the model's error for the current rule (M2) is at or below 1.0 ns exactly where the v4 SDF run of `test_usb_fs_fw_fine_sdf_pb` passes. It is not a claim that the 1.0 ns limit is met. In the slow corner the limit is not met: the SDF run fails with (next, paired) = (1.220, 1.040) ns, and the model's M2 for slow is 1.124 ns.

## What ran

- `model_m1.py`: the v2 file (`evidence/fw_tap_rule_a00336ae_20261223/model_m1.py`) with only its header comment and the three netlist rows of `pts` changed. The new rows are the P0 and P1 output-line tap 0 and tap 46 delays (ps) of the v4 T1fix runs, which are in `sdf_tap_4ea9936d_20261224/measured_lines.txt` (fast 1033/25255, 1032/25944, 811/24828, 841/25468; typ 1583/37274, 1603/38585, 1278/36514, 1307/37882; slow 2505/59065, 2483/61713, 2039/57902, 2049/60612), with cal 36, 24 and 15 (the smaller value where two were read).
- `python3 model_m1.py` prints `model_m1_out.txt`; `python3 best_per_cal.py model_m1.py` prints `best_per_cal.txt` (best integer tap pair per cal and its worst M1 error). Both were run again for this folder and give these files byte for byte.
- Date: 2026-12-23 18:12 to 18:14 (+09:00), on fpga-work.

## Judgement against the registration

Registration: `registration/PREREG_fw_tap_rule_v4.md` (OpenTimestamps 18:03, with `PREREG_fw_tap_rule_v4.sha256` covering it and `model_m1.py`). It was written after the v4 T2 results of all three corners and the fast and typ T1fix values were seen, and before slow_T1fix ended (its section 0 says so). PASS needs all of:

- a. Only the three `pts` rows and the header differ from the v2 script, and the script with the v2 values gives v2's output: met per `RESULT_fw_tap_rule_v4.md` (diff of 8 lines; the v2 rerun matched with cmp). The diff of the script bodies can be checked against the v2 folder.
- b. Control `333edc3a slow cal 16` has M2 at or below 1.0 ns: met, 0.692 ns (`model_m1_out.txt`).
- c. In each corner, "current-rule M2 at or below 1.0 ns" agrees with the v4 T2 result: fast M2 0.401 ns and T2 PASS; typ 0.539 ns and PASS; slow 1.124 ns and FAIL. Met.

Verdict as written in `RESULT_fw_tap_rule_v4.md` (in Korean): `G5_VERDICT: PASS`, with the line below it saying that this PASS means the model matches the v4 delays, not that the 1.0 ns fine-edge limit holds in slow (slow exceeds it at 1.220 ns).

## Outside the verdict (registration section 3)

| | v1 d5e01a4c | v2 a00336ae | v4 4ea9936d |
|---|---|---|---|
| Rules of family F with worst M1 at or below 1.0 ns over all cal | 0 | 0 | 0 |
| Current rule, worst M1 | 2.179 ns (cal 13) | 2.170 ns (cal 13) | 2.083 ns (cal 13) |
| Best integer pair per cal, worst M1 over cal 12 to 45 | 1.205 to 1.773 ns | 1.186 to 1.765 ns | 0.992 to 1.684 ns |

On v4 the best integer pair is at or below 1.0 ns for cal 40, 43 and 44 (1.000, 0.992, 0.999 ns) and above it for the other 31 cal values (`best_per_cal.txt`); as on v1 and v2 no rule of family F keeps every cal at or below 1.0 ns. The v1 and v2 columns are copied from `RESULT_fw_tap_rule_v4.md` and the v2 folder.

## Files

`model_m1.py`, `model_m1_out.txt`, `best_per_cal.py`, `best_per_cal.txt`, `RESULT_fw_tap_rule_v4.md` (in Korean, as written), `registration/` (the registration, its .sha256 and both .ots files).
