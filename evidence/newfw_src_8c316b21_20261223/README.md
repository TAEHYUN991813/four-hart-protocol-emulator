# newfw_src_8c316b21_20261223

The tests and firmware that the v4 regression (`evidence/regression_src_8c316b21`) did not run on the v4
RTL, run on it: 25 modules, 142 tests, on the tree of commit 40a4adc3 (src/ 8c316b21).

Why: the regression ran on a work tree of a637e2c4. After it, tests and firmware
came in that it never ran (the 15 modules of the third blind round, `test_dmx512`, `test_modbus256`,
`test_spi_master_mcs`), `firmware/can_gen.pe` changed (so the six modules that load it: `test_can_gen`,
`test_can_fc`, `test_can_j7`, `test_can_b500`, `test_can_dist`, `test_inject_can`), and `test_core1.py` changed
in two docstring lines. `test_spi_device_mode` is covered by `evidence/test_bounds_8c316b21_20261223` (all four
tests). The list was made by machine, registered before any result (`registration/PREREG_newfw_v4.md`, stamp
2026-12-23 20:11:24; the moves between machines in `PREREG_newfw_v4_ADD1.md`, stamp 20:22:07).

| Machine | Modules | Tests | Failures |
|---|---|---|---|
| fpga-work | 8 | 45 | 0 |
| taehyun | 8 | 42 | 0 |
| linux-mini | 9 | 55 | 0 |

Every module: make status 0, the number of tests and of skips equal to the v2 result named in
`registration/expected.tsv` (no skips), no failure. Result: 25 of 25 as expected.

- Each machine's folder holds `logs/<module>.log`, `results/<module>.xml` and its `summary.tsv` (module, tests,
  pass, fail, skip, make status, seconds). Icarus Verilog 11.0, cocotb 2.0.1.
- Copies of the tree on taehyun and linux-mini had the src, test, firmware, tools and spec tree hashes of
  40a4adc3 (checked before the runs).
- Result files written from 2026-12-23 20:40:35 to 2026-12-24 00:16:56 (KST).
