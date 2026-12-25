# The 15 modules of the third blind round on the v1 RTL, the control

The 15 cocotb modules of the third blind round that are not in the full regression `regression_src_a3aca5e2` (189 runs): `test_hx711`, `test_hx711_bound`, `test_pocsag_bound`, `test_pocsag_rx`, `test_pocsag_tx`, `test_psx_pad`, `test_rcmm`, `test_sbw`, `test_seatalk1_rx`, `test_seatalk1_tx`, `test_tcp_echo`, `test_tcp_echo_bounds`, `test_tcp_echo_judgecap`, `test_tm1638`, `test_tm1638_bound`.

- Tree: linux-mini:jane_sim/trees/v1blind_13499f61, commit 13499f61, src tree a5e5cff8 (the v1 design).
- The 15 test files are byte for byte those of this branch (`run/test.md5`), and so are the firmware files, models and tools they use; `run/src.md5` lists the src files of the tree.
- Run: 2026-12-20, ended 06:33, on the second PC (linux-mini), five at a time, `make -B NODUMP=1 COCOTB_TEST_MODULES=<module>` per module in its own copy of `test/` (`run/order.txt`, `run/scope.txt`).
- Result: 15 runs, 66 tests, 66 pass, 0 fail, 0 skipped; every make status 0.
- `summary.tsv`, `logs.tar.xz` and `results_xml.tar.xz` were made from the run folder by `run/build_blind_evidence.py`; `tools/evidence_check.py` checks the summary against the archives.
- This is a run of its own, on another day and another tree than the 189-run regression; the two are not one regression.
