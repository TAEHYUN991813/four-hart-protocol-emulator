# The official GDS action on a GitHub-hosted runner, for a public copy of the v4 source (run 51475500121)

The official Tiny Tapeout GDS action (`gds` workflow, `workflow_dispatch`) ran on GitHub-hosted runners (ubuntu-24.04) for a public copy of the submitted source: branch `v4` of the public copy, commit `37d62929`. Its `src/` (tree `8c316b21`), `macro/` (tree `76c290df`) and `info.yaml` (blob `82190b69`) are those of this repository's commit `8c79fb4a`; the 28 files of `src/` of the downloaded `tt_submission` have the blobs of `src/` here (the two other files there, `config_merged.json` and `user_config.json`, are written by the flow). It is not a run of the commit that is entered; the entry form links that one.

| Job | Conclusion | Time (UTC) |
|---|---|---|
| `gds` | success | 2026-12-24 00:42:34 to 04:47:52 |
| `precheck` | success, 10 of 10 checks (`precheck_results.md`, `precheck_results.xml`) | 04:47:54 to 04:55:32 |
| `gl_test` | success, 19 test cases, 0 failures (`gl_test_results.xml`) | 04:47:55 to 05:28:35 |
| `viewer` | failure: GitHub Pages is off for the public copy | 04:47:55 to 04:48:17 |

`jobs.tsv` is what the GitHub API (GET) returned for the jobs of the run. Because of the `viewer` job, GitHub shows the run as failed. Its log ends with "Creating Pages deployment failed", "Failed to create deployment (status: 404)" and "Ensure GitHub Pages has been enabled"; the Pages endpoint of the public copy answers 404 and the repository reports `has_pages` false. The viewer job only publishes the layout viewer; it does not touch the chip files.

## What the action made, compared with the local v4 run

`cmp_ci.py` is the unchanged copy of `../official_ci_v2_51045212783/cmp_ci.py` (GDS compared with the time fields of its BGNLIB and BGNSTR records blanked, SPEF without its DATE line, the other files byte for byte, then `stats/metrics.csv` key by key). `cmp_ci.txt` is its output with the `tt_submission` of the download as the first folder and the `tt_submission` of the local run `physical_v4_9cae4381_20261223` (commit `9cae4381`, the run whose GDS, LEF and netlist are `gds/`, `lef/` and `gl/` here, see `../layout_v4_local_9cae4381_20261223`) as the second. It ends with `CMP_CI FAIL 3`:

| File | Result |
|---|---|
| placed and routed netlist (`.v`) | the same, byte for byte (MD5 `4ea9936d`, the `gl/` netlist of this repository) |
| LEF | the same, byte for byte (MD5 `af1f4757`) |
| GDS | different, also with the 345 time fields blanked on each side (action MD5 `0cf1a2bd`, local `54fab8aa`) |
| OAS | different |
| SPEF (nominal) | different, also without its DATE line |
| metrics | 260 keys on each side, the same keys; 56 values differ: 10 run times and 46 others |

The two runs did not use the same flow version: `pdk.json` of the action says LibreLane `3.1.0` and the Tiny Tapeout tool `main 18d83711` (`commit_id.json`), the local run LibreLane `3.1.0rc1` and the tool `79afbe46`; the PDK is `e73adb40` on both sides. The same netlist was routed differently: the 46 other metrics are routing and the values that follow from it (wire length 2,220,366 against 2,220,468; vias 345,442 against 345,492; routing DRC items in the detailed-routing iterations 0, 133, 94, 5 against 920, 181, 200, 25), clock skew, IR drop, power, maximum frequency and slacks. Setup worst slack is 1.634 ns in the action and 1.674 ns locally (slow corner), hold worst slack 0.078 ns and 0.079 ns (fast corner). The counts are the same on both sides: setup, hold, max slew and max capacitance violations 0, max fanout 1 (the clock tree leaf buffer of `../physical_v4_9cae4381_20261223/DECISION_fanout.md`), final routing DRC 0, antenna 0, LVS errors 0, instances 76,808.

So the GDS of `gds/` is the local GDS, not the action's; the two GDS files differ in their routing. The gate-level test of the action ran on the netlist of `gl/` and gives the same 19 test cases with the same simulated time per test (12,869,300 ns in all) as the local gate-level run `../gl_test_4ea9936d_20261223`.

## Files

| File | From |
|---|---|
| `artifacts.sha256` | SHA-256 of the three downloaded artifact zips; each equals the digest GitHub shows for the artifact |
| `jobs.tsv` | the jobs of the run from the GitHub API |
| `precheck_results.md`, `precheck_results.xml` | `results.md` and `results.xml` of the artifact `precheck_reports`, unchanged |
| `gl_test_results.xml` | `results.xml` of the artifact `gatelevel_test_results`, unchanged |
| `cmp_ci.py`, `cmp_ci.txt` | the comparison above |

Not copied: the GDS, OAS, SPEF and netlist of the action (in `tt_submission`, 23.7 MB as a zip), `tb.fst` of `gatelevel_test_results`, the three KLayout DRC reports of `precheck_reports`, and the artifacts `gds_render` and `github-pages-1`, which were not downloaded. The artifact `GDS_logs` (617,036,506 bytes) was not downloaded at first; it was downloaded afterwards, on 2026-12-25, and its SHA-256, `722d1e1dde80e521c0aec5a85140dba677117c93450c079f82f4d77374a16e77`, equals the digest GitHub shows. It is not copied here either; the SDF files of its `runs/wokwi/final/sdf/` are the SDF of the gate-level runs in `../gl_sdf_official_4ea9936d_20261225`, which keeps them.
