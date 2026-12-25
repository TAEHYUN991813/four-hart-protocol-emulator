# Chip-level formal on a clean copy of 85e8a8c3 (record): POR FAIL, coreiso, iso, pad PASS

- `formal_batch_{por,coreiso,iso,pad}.out`: `tools/formal_batch.sh <copy> por coreiso iso pad` on a clean `git worktree --detach` copy of 85e8a8c3, 2026-11-26 09:21 KST onward, Yosys 0.55. Logs in `logs/*_20261126_092102` (stamped, src_dirty n).
- **POR_ALL FAIL**: POR_KIND FAIL (k-induction depth 2, assert 619: no CTRL write -> su_oe 0), POR_PDR FAIL/TIMEOUT (3632 s); POR_BMC 14, POR_REACH, POR_REACH_MBIST PASS; planted bugs caught.
  - Cause (counterexample VCD): the pulse sub-module (G8, 79bb1d32) drove the lanes in the soft reset clock. Fixed by f68dbbba; the second counterexample (pulse with the unit off) by 1e06c8ca, whose clean-copy run passes (evidence/por_1e06c8ca_formal_20261126).
- CORE_ISO_ALL PASS (bounded: BMC from reset), ISO_ALL PASS, PAD_ALL PASS.
