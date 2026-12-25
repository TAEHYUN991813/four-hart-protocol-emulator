# edge_default: two fourth-blind-round modules run with the tree's own arguments (default conditions)

Made 2026-12-24 07:40:10 KST. Registered in registration/PREREG_edge_default.md; the text and its OpenTimestamps stamp were finished before the runs were started (a separate command after the stamp).

## Result: PASS (as registered)

| module | tests | pass | skip | fail | make | wall s |
|---|---|---|---|---|---|---|
| test_ds1302_edge | 8 | 7 | 1 (test_ds1302_edge_count_1000) | 0 | 0 | 7,166 |
| test_cbm_iec_edge | 13 | 12 | 1 (test_cbm_iec_edge_debug) | 0 | 0 | 6,342 |

- Why: the two tests skip by design under the default conditions (count_1000 needs DS1302_SCALED, edge_debug needs CBM_IEC_CASE). The x64 jobs named each test with COCOTB_TESTCASE, and a named test runs even when marked skip, so those jobs are no evidence of the skip. In x64 the two named jobs failed under these default conditions, on v2 and v4: count_1000 ran without DS1302_SCALED and the 10 us firmware, and edge_debug stopped with KeyError 'CBM_IEC_CASE' (evidence/x64_8c316b21_a3aca5e2_20261224, README.md lines 9 and 10); they need DS1302_SCALED and CBM_IEC_CASE. These runs name no test: the make arguments are COCOTB_TEST_MODULES only, and the logs show COCOTB_TESTCASE= and COCOTB_TEST_FILTER= empty.
- Tree: v4, commit eb4ff994 (src 8c316b21), on taehyun (~/jane_sim/trees/r3_blind_sub2; its 663 .v/.py/.pe/Makefile/.sh files hash the same as git archive eb4ff994), both modules at the same time, nice 10, started 2026-12-24 05:38 KST.
- Second results: the other 19 tests of the two modules also ran one by one in x64 (evidence/x64_8c316b21_a3aca5e2_20261224); all 19 pass in both (second_results.tsv).
- Files: results/ (results.xml), logs/ (xz), summary.tsv, second_results.tsv, registration/.
