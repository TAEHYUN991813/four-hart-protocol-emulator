# Chip-level formal on a clean copy of 85e8a8c3 (record): coreiso, iso, pad and POR

- `formal_batch_{por,coreiso,iso,pad}.out`: `tools/formal_batch.sh <copy> por coreiso iso pad` on a clean `git worktree --detach` copy of 85e8a8c3, 2026-11-26 09:21 KST onward, Yosys 0.55. Logs in `logs/*_20261126_092102` (stamped, src_dirty n).
- POR: POR_BMC 14, POR_REACH, POR_REACH_MBIST PASS; planted bugs caught. The k-induction and PDR do not prove it on this commit, because the pulse sub-module (G8, 79bb1d32) can drive the lanes in the soft reset clock. The run of record for POR is on 1e06c8ca (evidence/por_1e06c8ca_formal_20261126).
- CORE_ISO_ALL PASS (bounded: BMC from reset), ISO_ALL PASS, PAD_ALL PASS.
