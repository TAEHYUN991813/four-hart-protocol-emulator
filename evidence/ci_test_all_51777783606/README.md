# The full regression on GitHub-hosted runners

The `test_all` workflow ran every run of its plan (238 runs in 63 jobs) on the public commit `b8e96e0d`, whose `src/` (tree `8c316b21`), `test/` and `firmware/` are those of this repository: [run 51777783606](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/runs/51777783606), 2026-12-25.

| | This run (GitHub) | [Run of record](../regression_r6_8c316b21_20261225/README.md) (our machines) |
|---|---|---|
| Runs | 238 | 239 |
| Tests | 1,475: 1,434 pass, 0 fail, 41 skipped | 1,473: 1,435 pass, 0 fail, 38 skipped |
| Simulator | Icarus Verilog 12.0 | Icarus Verilog 11.0 |
| Machine time | 86.2 h | 198.6 h |

Every test had the same outcome in both (1,574 of 1,574 rows of the result files), and each of the 1,434 tests that ran ended at the same simulated nanosecond.

One test is not in this run: `test_mbus_300` (the run `test_mbus.p300`), a single exchange at 300 Baud. It takes about 12,840 s on our machine, longer than a job on a hosted runner may take there; the plan runs the shorter `test_mbus_300_ack` instead. Its record is the run of record.

Why the counts differ by three skipped tests: this table counts `test_mbus_300` as skipped, and also `test_ds1302_edge_count_1000` and `test_cbm_iec_edge_debug`, which skip by design unless an environment variable is set ([why](../../docs/flexibility.md)). The run of record leaves those two out of its count.

| File | From |
|---|---|
| `results_xml.tar.xz` | the `results.xml` of each run, taken from the artifacts of the jobs, unchanged |
| `compare.txt`, `compare.tsv` | what `compare.py` prints, and one row for each run |
| `jobs.tsv`, `artifacts.tsv` | the jobs and the artifacts of the run from the GitHub API; each downloaded zip had the digest in the table |

Compare again: `python3 evidence/ci_test_all_51777783606/compare.py . evidence/ci_test_all_51777783606` (last line `TEST_ALL_COMPARE SAME`). Not copied: the logs of the runs, which stay in the artifacts on GitHub.
