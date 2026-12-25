# gl_sdf_rest_4ea9936d_20261224

Gate-level simulation of the v4 final netlist with the post-route SDF of each signoff corner: the 21 tests of `test_sdf`, `test_core1`, `test_shm`, `test_reset_sync`, `test_reset_release` and `test_usb_fs` that v1 and v2 counted, plus the six tests that are not counted (as in v1 and v2), plus nine runs under the old USB judgement rule that are kept but not counted.

## What ran

- Netlist: `runs/wokwi/final/nl/tt_um_taehyun9999_protocol_emulator.nl.v` of the local v4 hardening run (tree commit `9cae4381`, `src/` `8c316b21`), MD5 `4ea9936daf2a317227903dccd9ae67ff` (each run's `netlist.md5`). The netlist has no `assign` statement, so no port fix was needed (`portfix.txt`); `netlist_rename.txt` gives the escaped-name renaming.
- SDF: `runs/wokwi/final/sdf/` of the same run, corners `nom_fast_1p32V_m40C`, `nom_typ_1p20V_25C`, `nom_slow_1p08V_125C`, converted for Icarus as `convert.txt` of each run says. The source SDF files are in `sdf_final_4ea9936d_20261224`, and its `annot_sdf.md5` shows that every run of one corner read the same converted SDF.
- Clock 50 MHz (CLK_PS 20000). Icarus Verilog 13.0, cocotb 2.0.1.
- Hosts: linux-mini, taehyun (remote) and fpga-work (this PC); `summary.txt` names the host of each run.
- Dates: 2026-12-23 08:05 to 2026-12-23 22:51 (+09:00), from `registration/done.txt`.
- Test files: the v4 tree's `test/`, except
  - G2 (`test_sdf_tight_hold`): `test/tight_extra.py` replaced by `fixed_test_g2/tight_extra.py` (sha256 `e438c928...`), which adds `_tight_v4` so that all twelve flip-flops of the v4 `hold_ffs` table see D changes (`PREREG_sdf_v4_ADD4.md`, `ADD4b.md`).
  - G6, G7, G8 (counted runs): `test_usb_fs.py` and `test_usb_pb_fw.py` replaced by the fixed files of `PREREG_sdf_v4_ADD3.md` (sha256 `3825d7db...` and `4ae99db8...`, listed in `fixed_test_usb/SHA256SUMS_fixed_test.txt` and in each run's `fixed_test.sha256`). The two fixed files themselves are not in this folder (see the stage report); the counting rule is in `registration/usb_oe_rule/`.

## Counts

Counted runs (top level, 30 runs, `summary.txt`):

| Job | Module and tests | fast | typ | slow | Counted tests |
|---|---|---|---|---|---|
| G1 | test_sdf: sram_clock_to_output, clock_to_pin, reset_release_arrival, hold_margin | 4/4 | 4/4 | 4/4 | 4 |
| G2 | test_sdf: tight_hold (ADD4/ADD4b) | 1/1 | 1/1 | 1/1 | 1 |
| G3 | test_core1: five tests | 4/5 | 4/5 | 4/5 | 4 (test_four_harts_wired_and not counted) |
| G4 | test_shm: three tests | 3/3 | 3/3 | 3/3 | 3 |
| G5 | test_reset_sync: four tests | 2/4 | 2/4 | 2/4 | 2 (two tests not counted) |
| G6 | test_usb_fs: turn, other_ep, errors, line_limits (ADD3) | 4/4 | 4/4 | 4/4 | 4 |
| G7 | test_usb_fs: rate_jitter (ADD3) | 1/1 | 1/1 | 1/1 | 1 |
| G8 | test_usb_fs: bus_reset_tdrst (ADD3) | 1/1 | 1/1 | 1/1 | 1 |
| G9 | test_reset_release: three tests that return at once on the netlist | 3/3 | 3/3 | 3/3 | 0 |
| G10 | test_reset_release: release_time_sweep_pins | 1/1 | 1/1 | 1/1 | 1 |

- 21 counted tests x 3 corners = 63 verdicts, all PASS. sdf_errors=0 in all 30 runs. Each run's `results.xml` gives the same test and failure counts as its summary line.
- Not counted (`not_counted.txt`): the six tests of v1 and v2 (9 FAIL from tests named although marked skip=GL, 9 PASS without a measurement), and the nine runs in `old_rule_not_counted/`.
- G2: `hold_ff_lines.txt` (the log lines of the test's twelve-flip-flop table): every one of the twelve D inputs changes at least 6 times in each corner, so the hold assertion of `PREREG_sdf_v4.md` section 3 is met.

## Judgement against the registration

Registration: `registration/PREREG_sdf_v4.md` (OpenTimestamps 2026-12-23 06:19:45) and ADD1 to ADD4b (ADD1, ADD2: where runs ran; ADD3: the fixed USB test and the T1 name fix; ADD4, ADD4b: G2). Run PASS = rc 0, FAIL 0, sdf_errors 0.

- Predictions that held: G1, G4, G9, G10 PASS; G3 FAIL 1 and G5 FAIL 2 in every corner (the not-counted tests); G2 PASS (ADD4); G6, G7, G8 reruns PASS (ADD3).
- Predictions that were wrong: G6, G7 and G8 were predicted PASS in `PREREG_sdf_v4.md`. Under the old rule, G7 failed in all three corners (run to the end) and typ G6 failed 4 of 4 ("OE after SOP"); the other old-rule G6 and G8 runs were stopped (see `not_counted.txt`). These runs are in `old_rule_not_counted/` with their logs.
- The ADD3 reruns count only if the conditions of `registration/usb_oe_rule/DECISION_oe_rule_director_A1.md` hold (every response the old rule catches starts with D-, D- enable earlier than that change, D+ enable less than 1 ns late; G7 catches at least one response per corner; the measurement runs of `A3` do not contradict). `oldrule_lines/` holds the OLDRULE, CHSKEW and TESTS lines of the nine reruns; `oldrule_check.py` run on those lines alone gives `oldrule_check_from_lines.txt` (nine PASS, condition 1 true, condition 2 true, `OLDRULE_CHECK COUNT`), the same per-run lines as `OLDRULE_CHECK_final.txt`, which was made from the full logs.
- Registration timing: `PREREG_sdf_v4_ADD3.md` was stamped at 14:21:40, after its runs started (14:14:36); the rule and the fixed test files were stamped before, at 14:11:58 (`usb_oe_rule/SHA256SUMS_perline_sub2.txt.ots`). `PREREG_sdf_v4_ADD3.sha256` has no .ots file. G2 was left out of the first registrations for about nine hours by mistake (`PREREG_sdf_v4_ADD4.md` section 1). A first G2 start at 17:48:41 was refused by the runner's limit and ran no test (`PREREG_sdf_v4_ADD4b.md`; its refused line is in `registration/done.txt`).

## Files

- `<run>/`: `results.xml`, `convert.txt`, `netlist.md5`, `portfix.txt`, `netlist_rename.txt`, `run.log.xz` (xz -9 of the whole run.log), and `fixed_test.sha256` where the test files were replaced.
- `summary.txt`: the REMOTE_GL line of each counted run as written in `done.txt`, with the run folder, the done.txt time and the queue key.
- `log_facts.txt`: SHA-256 and size of each run.log before compression. Unlike v2's `remote_facts.txt`, no hash was made on the remote machine; for remote runs the hash is of the copy the runner fetched back.
- `registration/`: the registrations with their .sha256 and OpenTimestamps (.ots) files, `RESULT_sdf_v4_table.md` (the 51-row result table with predictions, in Korean, as written) and `done.txt`; `registration/usb_oe_rule/`: the USB rule decisions and the stamped hashes of the fixed test files.
- `fixed_test_g2/tight_extra.py`; `fixed_test_usb/`: the hash list and the two control patches of the fixed USB test.

`registration/usb_oe_rule/NOTE_first_fail.md` is kept as `NOTE_first_fail.md.txt`: its line 11 writes the pin name D- in parentheses directly after the bracketed index of uio_oe, which the link check of the repository reads as a link to a missing file. The content is unchanged byte for byte, so `NOTE_first_fail.md.ots` still verifies against it (`ots verify -f NOTE_first_fail.md.txt NOTE_first_fail.md.ots`).
