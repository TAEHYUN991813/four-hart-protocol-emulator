# Sub-module formal runs made before their commit (2026-11-25), kept for the record

These three folders came into `formal/logs/` with the merges of the parallel branches
par/g8_pulse (474b9d77), par/g10_frule (8ee0a59d) and par/g12_sym (838ec55e). Each run read
an src with uncommitted changes (the new module was not committed yet; `src_stamp.txt` says
`src_dirty: y`), so `tools/evidence_check.py` failed on them at aa6fc4ba (3 errors).

They were run again on a clean `git worktree --detach` copy of aa6fc4ba (2026-11-25 22:34 to
22:40 KST): `formal/logs/pulse_20261125_223432`, `frule_20261125_223441`,
`sym_20261125_223745` (src_dirty n). Same verdicts:
- pulse: PULSE_KIND PASS (k-induction depth 4), PULSE_BMC PASS depth 24, planted bugs 9 of 9.
- frule: FR_PDR PASS, FR_BMC PASS depth 20, FR_BMC_LANE PASS depth 20, planted bugs 8 of 8.
- sym: SYM_KIND PASS (k-induction depth 4), SYM_BMC PASS depth 24, planted bugs 6 of 6.
