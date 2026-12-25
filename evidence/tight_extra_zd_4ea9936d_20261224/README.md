# tight_extra_zd_4ea9936d_20261224

The stimulus check behind the v4 G2 run (`test_sdf_tight_hold`, in `gl_sdf_rest_4ea9936d_20261224`): `_tight_v4`, the part that `PREREG_sdf_v4_ADD4.md` added to `test/tight_extra.py` so that the four v4 `hold_ffs` flip-flops left still by the existing stimulus also see D changes. This is the v4 counterpart of `tight_extra_zd_a00336ae_20261223`, but it is not the same experiment; see "Differences from v2" below.

## Background (from the registration)

The v4 `hold_ffs` table has twelve flip-flops (`PREREG_sdf_v4.md` section 1). A zero-delay probe with the existing stimulus ("probe4", linux-mini, ended 2026-12-23 07:44) found 8 of 12 moving; the four with 0 changes were `u_dly.g_pin[0].u_in.on` (on_q[4]), `u_pblock1.tq0[3]`, `u_pblock1.smpr[3]` and `start3[9]` (`registration/PREREG_sdf_v4_ADD4.md` section 1). The probe4 log is not in this folder (it stayed on linux-mini). `_tight_v4` was written for those four (`tight_extra.py`, sha256 `e438c928...`; `tight_extra.orig.py` is the v4 tree's file, sha256 `3d75a42a...`; the diff adds `_tight_v4`, its call and one assertion, and changes one header comment line).

## What ran (all on fpga-work, 2026-12-23, `_tight_v4` alone)

| Folder | Netlist / model | Delays | Result | D changes: on_q[4] (u_in.on), tq0[3], smpr[3], start3[9] |
|---|---|---|---|---|
| `g2v4_rtl/` | RTL | none | PASS, end marker 0x5A (`probe_rtl.log`) | 5, 5, 5, 6 (register Q, `G2V4_PROBE` line) |
| `g2v4_zd/` | netlist MD5 4ea9936d | zero delay | TESTS=1 PASS=1 | 0, 11, 11, 11 |
| `g2v4_sdf_fast/` | netlist MD5 4ea9936d | SDF fast | TESTS=1 PASS=1 | 5, 11, 11, 11 |
| `g2v4_sdf_typ/` | netlist MD5 4ea9936d | SDF typ | TESTS=1 PASS=1 | 5, 5, 11, 11 |
| `g2v4_sdf_slow/` | netlist MD5 4ea9936d | SDF slow | TESTS=1 PASS=1 | 5, 11, 11, 11 |

- The gate-level counts are the `G2V4_ZD` line of each run.log, printed by `test_g2v4_zd.py` (in each folder), which counts changes between 0 and 1 on the twelve D pins named by the v4 name table. The other eight flip-flops show 0 in these runs except `u_host.tx_sr[4]` (11 zero delay, 13 fast and slow, 11 typ); they are moved by the existing stimulus, which these runs leave out.
- `u_in.on` does not change in the zero-delay netlist run. The registration (`PREREG_sdf_v4_ADD4.md` section 2) gives the reason before the SDF results: the input line turns on only when the calibration is in range (12 to 45), and with zero delay the calibration reads NT (46). With SDF it changes 5 times in every corner.
- SDF runs: the converted SDF each read has the per-corner MD5 that all v4 SDF runs of that corner read (`log_facts.txt`, compare `sdf_final_4ea9936d_20261224/annot_sdf.md5`); none reported an SDF error.

## Judgement against the registration

- ADD4 section 3 said: if on_q[4] does not move in the SDF runs, the G2 runs then running are stopped and a new version is registered. On_q[4] moved in all three corners, so that condition did not occur (`RESULT_short_check.md`, written 17:55 in Korean).
- Timing: ADD4 was stamped at 17:48:31 while the three SDF checks were still running and before their results were read (ADD4 section 3). The RTL and zero-delay results were seen before the stamp.
- The counted hold verdict is the G2 runs themselves (`gl_sdf_rest_4ea9936d_20261224/hold_ff_lines.txt`): with the full stimulus, all twelve D inputs change at least 6 times in each SDF corner and the test passes.

## Differences from v2's tight_extra_zd_a00336ae_20261223

- v2 ran the whole `_tight_extra` stimulus on the zero-delay netlist and counted the nine v2 `hold_ffs`. Here only `_tight_v4` was run, on RTL, zero delay and the three SDF corners. There is no v4 zero-delay run of the full stimulus with all twelve flip-flops in this folder.

## Files

- `g2v4_*/`: `results.xml`, `netlist.md5`, `netlist_rename.txt`, `portfix.txt`, `run.log.xz`, the probe test file. The run folders were in `GATE/_scratch_sub3_20261223/` (outside `sdf_v4`); the `convert.txt` there was left out because it was a staging copy older than the converted SDF (14:17 vs 16:55 for the SDF runs) and the zero-delay run used no SDF.
- `g2v4_rtl/`: `probe_rtl.log`, `results.xml`, `test_g2v4_probe.py`.
- `log_facts.txt`: SHA-256 and size of each run.log before compression, SHA-256 of `probe_rtl.log`, MD5 of each `annot.sdf`.
- `registration/`: `PREREG_sdf_v4_ADD4.md`, `.sha256` and their `.ots`.
