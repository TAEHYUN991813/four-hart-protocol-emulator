# gl_sdf_official_4ea9936d_20261225

Gate-level simulation of the v4 final netlist with the SDF of the official layout, in the three signoff corners: the SDF groups G1, T2, T1fix, G9 and G5 of `../gl_sdf_rest_4ea9936d_20261224` and `../sdf_tap_4ea9936d_20261224` again, 15 runs. Only the source of the SDF changed.

## The official layout

The official layout is the layout made by run 51475500121 of the official Tiny Tapeout GDS action for the public copy `37d62929` of the submitted source (`../official_ci_v4_51475500121`). Its placed and routed netlist is byte for byte the netlist of `gl/` (MD5 `4ea9936d`); its placement and routing differ from the local v4 layout (LibreLane 3.1.0 against 3.1.0rc1), so its SDF differs.

The action of the final submission commit has not run yet. That it makes the same layout, if it uses the same LibreLane version, is an expectation based on the v2 observation: for v2, the action (run 51045212783) and the local flow, both with LibreLane 3.1.0rc1, made byte-identical layouts (GDS with its time fields blanked, OAS, SPEF without its DATE line, netlist and LEF, `../official_ci_v2_51045212783/cmp_ci.txt`). It is to be confirmed by MD5 after the final run.

## What ran

- Netlist: `runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v` of the local v4 hardening run (tree commit `9cae4381`, `src/` `8c316b21`), MD5 `4ea9936daf2a317227903dccd9ae67ff` (each run's `netlist.md5`), the same bytes as the netlist of the official run (`registration/SHA256SUMS_sdf_official_v4.txt`).
- SDF: `runs/wokwi/final/sdf/` of the official run, from its artifact `GDS_logs` (617,036,506 bytes, SHA-256 `722d1e1dde80e521c0aec5a85140dba677117c93450c079f82f4d77374a16e77`, the digest GitHub shows), downloaded on 2026-12-25 from 03:01:55 to 03:04:55. The three files are in `sdf/` (gzip -9, no name or time in the header); `sdf/source.sha256` gives their SHA-256 and size unpacked, the values of `registration/SHA256SUMS_sdf_official_v4.txt`. Each run converted the SDF for Icarus (`convert.txt`); `sdf/annot_sdf.md5` shows that the five runs of one corner read the same converted SDF.
- Rules: those of `gl_sdf_rest_4ea9936d_20261224` unchanged, `PREREG_sdf_v4.md` with `ADD3` (the T1fix test names) and `ADD4b` (the runner's limit); their SHA-256 in `registration/SHA256SUMS_sdf_official_v4.txt` are those of the copies in `../gl_sdf_rest_4ea9936d_20261224/registration/`. The fixed USB test of ADD3 (G6 to G8) and the G2 stimulus of ADD4 do not touch these five groups, so the test files are the v4 tree's `test/`.
- In `tools/` of this folder: the runner `remote_gl_tc_pf_v4.sh` (the registered runner of `PREREG_sdf_v4.md`, unchanged; only its existing variables `SDF_DIR`, `CPUS` and `TAG` set), the names `nl_names_4ea9936d.py`, the queue `queue_off.sh` with its list `queue_off_list.txt`, and the watcher `wait_off.sh`.
- Clock 50 MHz (CLK_PS 20000). Icarus Verilog 13.0, cocotb 2.0.1. Host linux-mini, one core per run (`registration/started.txt`).
- Dates: 2026-12-25 03:09:05 to 07:37:13 (+09:00), from `registration/started.txt` and `registration/done.txt`.

## Registration

`registration/PREREG_sdf_official_v4.md` and `registration/SHA256SUMS_sdf_official_v4.txt` (the plan, the runner, queue, watcher, test list, names, the comparison script and its output, the test files and the three official SDF files), both time-stamped with OpenTimestamps at 03:08:42, before the first run started at 03:09:05. Run PASS = rc 0, FAIL 0, sdf_errors 0. As in `gl_sdf_rest_4ea9936d_20261224`, the two G5 tests that read `u_core` and the three G9 tests that return at once at gate level are not counted.

## Results

| Group | Tests | fast | typ | slow | Counted |
|---|---|---|---|---|---|
| G1 | test_sdf: sram_clock_to_output, clock_to_pin, reset_release_arrival, hold_margin | 4/4 | 4/4 | 4/4 | 4 |
| T2 | test_usb_fs_fw_fine_sdf_pb | 1/1 | 1/1 | 0/1 | 1 |
| T1fix | test_dly: sdf_output_taps, sdf_input_taps | 2/2 | 2/2 | 2/2 | 2 |
| G9 | test_reset_release: three tests that return at once on the netlist | 3/3 | 3/3 | 3/3 | 0 |
| G5 | test_reset_sync: four tests | 2/4 | 2/4 | 2/4 | 2 |

- sdf_errors=0 in all 15 runs. Each run's `results.xml` gives the same number of tests run and failures as its line in `summary.txt` (cocotb lists the tests left out by the filter as skipped).
- 21 counted verdicts (G1 4, T2 1, T1fix 2, each at three corners): 20 PASS. The other one, slow T2, is a limit of the chip: the test asks for `nx <= 1.0 and pr <= 1.0` (ns), and the slow corner gives `(1.2183, 1.0393)` ns; on the local layout the same run gave 1.220 and 1.040 ns. As predicted, T2 does not pass in that corner.
- G5: two of the four tests read the RTL hierarchy (`u_core`), which the netlist does not have; they say nothing about the SDF and are excluded as registered. The two counted G5 tests pass. Not added to the 21 above, as in the registration.
- G9: 3/3 in each corner, excluded as registered (the tests return at once at gate level).

## Predictions

| Prediction (`PREREG_sdf_official_v4.md` section 4) | Result | Held |
|---|---|---|
| G1 4/4 PASS in each corner | 4/4 in each corner | yes |
| G1: clock to P0 within ±150 ps of the local layout (fast 1585/1564, typ 2341/2311, slow 3593/3541 ps) | official fast 1605/1584, typ 2360/2330, slow 3614/3562 ps, +19 to +21 ps | yes |
| G1: smallest slow recovery margin 3.9 to 4.6 ns (local 4274 ps) | 4270 ps | yes |
| G1: SRAM clock to output unchanged (macro value) | slow `u_prog` 7.241 / 7.111 ns, as on the local layout | yes |
| T2 fast PASS, nx 0.30 to 0.50 ns, pr 0.26 to 0.46 ns | PASS; nx and pr not in the log (a passing run does not print them) | PASS held; values not checked |
| T2 typ PASS, nx 0.45 to 0.72 ns, pr 0.40 to 0.65 ns | PASS; values not in the log | PASS held; values not checked |
| T2 slow FAIL 1, nx 1.08 to 1.36 ns, pr 0.90 to 1.18 ns | FAIL 1, nx 1.2183, pr 1.0393 ns | yes |
| T1fix 2/2 in each corner | 2/2 in each corner | yes |
| T1fix: delay of one tap within ±2 % of the local layout | largest difference of the mean tap ((tap 46 − tap 0) / 46) 0.05 % over the 12 pairs (3 corners × 4 edges) | yes |
| T1fix: bypass and tap 0 within ±10 % | tap 0 at most 0.53 %, bypass 0 % | yes |
| G9 3/3 in each corner (not counted) | 3/3 in each corner | yes |
| G5 2 PASS / 2 FAIL in each corner, the FAILs the u_core error (not counted) | as predicted in each corner | yes |
| Of the 21 counted verdicts only slow T2 FAIL | only slow T2 FAIL | yes |

The tap lines compared are in `t1fix_ours_tap.txt` (from `../sdf_tap_4ea9936d_20261224/measured_lines.txt`) and `t1fix_official_tap.txt` (from the T1fix run logs here). `registration/RESULT_partial_0615.md` and `registration/RESULT_all15_0737.md` are the result notes written during the run (in Korean).

## How much the SDF changed

`sdf_compare.py` (in `tools/`) compared the official and the local SDF of each corner (`sdf_compare_ours_vs_official.txt`): the same number of lines and the same order of entries. Of about 266,000 delay entries (IOPATH and INTERCONNECT), 8,315 (fast), 9,893 (typ) and 11,604 (slow) changed, 3 to 4 %; the mean change of a changed entry is 1.3, 1.5 and 1.8 ps, the largest 26, 30 and 46 ps.

## Limits

- The twelve flip-flops of `hold_ffs` (G1 `test_sdf_hold_margin`) were picked by the static timing of the local layout and were not picked again for the official layout; on the official layout the flip-flops with the smallest hold slack may be others.
- From 03:32 to 04:06 an older queue ran on the same host alongside (cores 8 to 23), so the elapsed time of fast G1 is slower than it would have been. This affects elapsed times only, not the simulated results.
- The SDF and netlist are those of run 51475500121, not of the final submission commit (see above).

## Files

- `<run>/` (15 folders): `results.xml`, `convert.txt`, `netlist.md5`, `portfix.txt`, `netlist_rename.txt`, `run.log.xz` (xz -9 of run.log after the replacements below), copied from the run folders on the remote machine; the large SDF copies there (`annot.sdf`) were not copied.
- `summary.txt`: the REMOTE_GL line of each run as written in `registration/done.txt`, with its time and queue key.
- `log_facts.txt`: SHA-256 and size of each run.log before compression and replacement; the SHA-256 was made on the remote machine and matched the copy.
- `queue_logs/`: the runner's output for each run on this PC.
- `sdf/`: the three official SDF files, `source.sha256`, `annot_sdf.md5`.
- `tools/`: the runner, queue, watcher, test list, names and comparison script of the registration, and `build_sdf_official_evidence.py`, which made this folder (it refuses if a registered file has another hash or a results.xml disagrees with its done line).
- `registration/`: the plan and the hash list with their OpenTimestamps proofs, `started.txt`, `done.txt`, the two result notes and `NOTE_progress.md` (the progress log, in Korean), byte for byte, except one place: in `PREREG_sdf_official_v4.md` (section 5) the account name and network address of the remote PC are written as `<account>@<address>`. Its proof (`PREREG_sdf_official_v4.md.ots`) is kept unchanged and fits only the original, SHA-256 `6db217e9ed45af706767ce51cc89e1bfdf1d805d56ab7649a51fcf73fd3195df` (also in `original_files.sha256` and in `SHA256SUMS_sdf_official_v4.txt`, whose proof still fits); the original of this proof is not in the repository.
- `original_files.sha256`: every file before private strings (paths, account and address) were replaced; `redactions.tsv` lists the replacements. `files.sha256`: every file of this folder as committed, but itself.
