# claims A on 042dc351 (claims A ADD5, four lines)

Made 2026-12-24 10:32:35 KST. The eight claims A rows of docs/claims.md (equiv_gl, shard_su, test_py, fw_controls, shard_usb_fs, shard_dly, shard_mbist, shard_pel) run on a single-commit copy of 042dc351 (v4/r4-bundle-sub2: the v4 merge 117f1a96 with the next bundle) on linux-mini, four lines (run_claims_A_v4_4l.sh), cores 8-23, nice 10, 08:43:05 to 10:27:20 KST.

- Result: PASS. All eight rows rc 0 with the expected last lines (runs.tsv), the same as the earlier claims A runs apart from wall_s (40a4adc3, bb439ea9, 93de874c; in claims_A_8c316b21_20261224). equiv_gl PASS in 6,251.5 s.
- AIG of equiv_gl (the judging line of ADD5): miter.aig b7f7435d1fd186f2fe961ac1ccb95d21, lemma.aig 7556b3d7aedaa763e65ee29e35190c14, the same as the 93de874c run: the -map option added to write_aiger does not change the AIG the proof reads.
- Registration: registration/ (PREREG and ADD1-ADD5 with their SHA256SUMS and .ots; ADD5 stamped 08:42:11.05, before the start). Fingerprint: fp_A.txt (fp_A_ADD4_vs_ADD5.diff: only test/ differs from ADD4, by test/test_tmp102.py); fp_compare_bundle.txt compares it with the bundle branch.
- stopped_add4_5da4cfa1/: the ADD4 run on 5da4cfa1, stopped by PID at the director's decision when the test_tmp102 Timer fix changed the fingerprint; no row had finished.
- env_line1-4.txt: tool versions of each line; logs/: the eight row logs.
