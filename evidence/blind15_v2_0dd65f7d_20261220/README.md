# The 15 modules of the third blind round on the v2 RTL

The 15 cocotb modules of the third blind round that are not in the full regression `regression_src_a3aca5e2` (189 runs): `test_hx711`, `test_hx711_bound`, `test_pocsag_bound`, `test_pocsag_rx`, `test_pocsag_tx`, `test_psx_pad`, `test_rcmm`, `test_sbw`, `test_seatalk1_rx`, `test_seatalk1_tx`, `test_tcp_echo`, `test_tcp_echo_bounds`, `test_tcp_echo_judgecap`, `test_tm1638`, `test_tm1638_bound`.

- Tree: linux-mini:jane_sim/trees/v2blind_0dd65f7d, a copy of commit 13499f61 (the tree of the third blind round) with `src/` and `tools/peasm.py` of commit 0dd65f7d put over it: src tree 6e63a908, which differs from the submitted src a3aca5e2 only in src/config.json: GRT_LAYER_ADJUSTMENTS [0.3, 0.3, 0.11, 0.3, 0.3] there, [0.3, 0.45, 0.11, 0.3, 0.3] in a3aca5e2 (a setting of the layout flow's global router, read by neither the RTL nor these 15 tests).
- The 15 test files are byte for byte those of this branch (`run/test.md5`), and so are the firmware files, models and tools they use; `run/src.md5` lists the src files of the tree.
- Run: 2026-12-20, 03:34 to 05:34, on the second PC (linux-mini), five at a time, `make -B NODUMP=1 COCOTB_TEST_MODULES=<module>` per module in its own copy of `test/` (`run/order.txt`, `run/scope.txt`).
- Result: 15 runs, 66 tests, 66 pass, 0 fail, 0 skipped; every make status 0.
- `summary.tsv`, `logs.tar.xz` and `results_xml.tar.xz` were made from the run folder by `run/build_blind_evidence.py`; `tools/evidence_check.py` checks the summary against the archives.
- This is a run of its own, on another day and another tree than the 189-run regression; the two are not one regression.
