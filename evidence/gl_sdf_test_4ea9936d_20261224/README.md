# gl_sdf_test_4ea9936d_20261224

`test/test.py` (19 tests) on the v4 final netlist with the post-route SDF of the fast, typical and slow signoff corners, 50 MHz.

## What ran

- Netlist: final netlist of the local v4 hardening run (tree commit `9cae4381`, `src/` `8c316b21`), MD5 `4ea9936daf2a317227903dccd9ae67ff` (`netlist.md5`). No port fix was needed (no `assign` statement, `portfix.txt`).
- SDF: `nom_fast_1p32V_m40C`, `nom_typ_1p20V_25C`, `nom_slow_1p08V_125C` of the same run (files in `sdf_final_4ea9936d_20261224`), converted as `convert.txt` says.
- Icarus Verilog 13.0, cocotb 2.0.1, CLK_PS 20000.

| Run | Host | Start (2026-12-23, +09:00) | End | Elapsed s | Result |
|---|---|---|---|---|---|
| fast_test_20000 | linux-mini | 13:12:43 | 22:25:53 | 33,180 | TESTS=19 PASS=19 FAIL=0, sdf_errors=0 |
| slow_test_20000 | linux-mini | 13:10:43 | 21:36:45 | 30,354 | TESTS=19 PASS=19 FAIL=0, sdf_errors=0 |
| typ_test_20000 | taehyun | 19:50:46 | 2026-12-24 00:04:40 | 15,250 | TESTS=19 PASS=19 FAIL=0, sdf_errors=0 |

Each `results.xml` has 19 run test cases and 0 failures.

## Judgement against the registration

- `registration/PREREG_sdf_v4.md` registered F (this run) in the fast and slow corners only, with the prediction "TESTS=19 FAIL=3 (as v1)". Both corners passed 19 of 19, so that prediction was wrong. `registration/NOTE_F_prediction.md` (stamped 2026-12-23 19:54, before any F result) gives its source: v1's first runs were 16/19 in each corner and the three failing tests passed when run again one by one; v2 passed 19/19 from the start with the fixed runner, which v4 also uses. The note also fixes the judgement: a corner passes only with 19/19, and a FAIL is not counted as a pass because FAIL was predicted.
- The typical corner was missing from the v4 list (inherited from v2's first plan) and was added by `registration/PREREG_sdf_v4_ADD5_typF.md` (stamped 19:50:20, before the run started at 19:50:46), prediction PASS: it passed 19/19.
- Verdict: 19 of 19 in fast, typical and slow, sdf_errors 0 in all three runs.

## Files

- `<run>/`: `results.xml`, `convert.txt`, `netlist.md5`, `portfix.txt`, `netlist_rename.txt`, `run.log.xz` (xz -9 of run.log).
- `summary.txt`: the REMOTE_GL line of each run as in `done.txt`, with folder, time and queue key.
- `log_facts.txt`: SHA-256 and size of each run.log before compression (the copy the runner fetched back from the remote host; no hash was made on the remote machine, unlike v2's `remote_facts.txt`).
- `registration/`: `PREREG_sdf_v4*.md` with their .sha256 and .ots files, `NOTE_F_prediction.md` and its .ots, `RESULT_sdf_v4_table.md` (in Korean, as written) and `done.txt`.
