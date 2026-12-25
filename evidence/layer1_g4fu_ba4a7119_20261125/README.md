# Layer-1 checks of the G4 follow-up (ba4a7119)

Run with `layer1.sh` (the checklist of plan section 9, layer 1) on the int9_line working tree just before ba4a7119 was committed, 2026-11-25 03:05 to 06:05. Later edits before the commit touched only FORMAL-only lines of src/pe_su.v (dbg_hmf, dbg_hmc), formal wrappers and scripts, and docs/su.md; the files the simulations read are those of ba4a7119. The formal results of ba4a7119 are the stamped runs in formal/logs/*_<clean copy> of the evidence commit.

- `test_logs.tar.xz`, `test_summary.txt`: test_su 18/18, test_su_line 9/9, test_su_usb_ref 4/4, test_su_model 1/1, test_su_pinchk 3/3 (Makefile.su); test_su_chip 10/10, test_dly 11/11 (2 skipped), test_reset_release 4/4, test_dual_role 10/10, test_status_ext 2/2, test_tickgen_chip 5/5, test_iss_diff 5/5 (Makefile).
- `controls_su.txt`, `controls_su_logs.tar.xz`: `bash test/controls_su.sh 3`, CONTROLS_SU_ALL PASS 25 of 25.
- `controls_chip.txt`, `controls_chip_cmd.txt`, `controls_chip_logs.tar.xz`: `bash test/controls.sh 4 '<selection in controls_chip_cmd.txt>'`, CONTROLS_ALL PASS 12 of 12.
- `ctl_apply.txt` (rc 0), `evidence_check.txt` (EVIDENCE_CHECK PASS 1890 files at that time).
