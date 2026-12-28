# sdf_tap_4ea9936d_20261224

Gate-level simulation of the v4 final netlist with the post-route SDF of each corner: the two SDF tests of `test/test_dly.py` (output, enable and input taps; job T1fix) and `test_usb_fs_fw_fine_sdf_pb` (job T2), and the per-tap delays of every line and corner.

## What ran

- Netlist MD5 `4ea9936daf2a317227903dccd9ae67ff` (tree commit `9cae4381`, `src/` `8c316b21`); SDF of the same layout run (`sdf_final_4ea9936d_20261224`). Icarus Verilog 13.0, cocotb 2.0.1, CLK_PS 20000.
- Dates 2026-12-23 14:09 to 18:11 (+09:00). Hosts in `summary.txt`: T1fix on taehyun; T2 fast on taehyun, typ and slow on linux-mini.

| Job | fast | typ | slow |
|---|---|---|---|
| T1fix: test_dly_sdf_output_taps, test_dly_sdf_input_taps | 2/2 PASS | 2/2 PASS | 2/2 PASS |
| T2: test_usb_fs_fw_fine_sdf_pb | 1/1 PASS | 1/1 PASS | 0/1 FAIL |

- sdf_errors=0 in all six runs; each `results.xml` agrees with its summary line.
- T2 in the slow corner is a limit of the chip: the test asks for `nx <= 1.0 and pr <= 1.0` (ns), and the slow corner gives 1.220 and 1.040 ns (`measured_lines.txt`). v1 gave 1.072 and 1.146, v2 1.288 and 1.138, as the result table notes.
- Tap delays (`tap_summary.txt`): input lines, mean per tap fast 511.1 to 526.1 ps, typ 746.5 to 781.4 ps, slow 1182.5 to 1249.7 ps; `dlyr.cal` read fast 36 or 37, typ 24 or 25, slow 15 (`line_table.txt`).

## Judgement against the registration

- `registration/PREREG_sdf_v4.md` predicted T2 PASS in fast and typ and FAIL 1 in slow (as v1 and v2), and T1 PASS in all corners. The T2 predictions held.
- `PREREG_sdf_v4_ADD3.md` section 2 registered T1 with the names of the two tests in `test_dly.py` (T1fix, the names v2 used), prediction 2 tests PASS: all three corners passed.
- Verdict: test_dly SDF 2 of 2 PASS in fast, typ and slow; test_usb_fs_fw_fine_sdf_pb PASS in fast and typ, FAIL in slow, as registered.

## Files

- `<run>/`: `results.xml`, `convert.txt`, `netlist.md5`, `portfix.txt`, `netlist_rename.txt`, `run.log.xz`.
- `measured_lines.txt`: `grep -E 'DLY SDF corner|USBFS FW FINE SDF|AssertionError: |TESTS='` over the six counted logs, each line prefixed with its folder; `line_table.txt` and `tap_summary.txt` are derived from it alone by `derive()` of the v2 packaging script `build_sdf_tap_evidence.py` (the same derivation as v1 and v2).
- `summary.txt`: REMOTE_GL lines as in `done.txt`. `wrong_name_not_counted/` has those of three runs in which no test ran.
- `log_facts.txt`: SHA-256 and size of each run.log before compression (copies fetched back by the runner; no remote-side hash, unlike v2's `remote_facts.txt`).
- `registration/`: `PREREG_sdf_v4*.md` (base, ADD1 to ADD3) with .sha256 and .ots files, `RESULT_sdf_v4_table.md` (in Korean, as written), `done.txt`.
