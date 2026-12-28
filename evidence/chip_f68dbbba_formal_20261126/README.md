# Chip-level and Protocol Block formal on a clean copy of f68dbbba (record): seven groups PASS; POR

- `formal_batch_*.out`: `tools/formal_batch.sh <copy> por coreiso iso pad su su_line su_pins su_hm` on a clean `git worktree --detach` copy of f68dbbba (the first pulse fix, soft reset), 2026-11-26 14:28 KST onward, Yosys 0.55. Logs in `logs/*_20261126_142814` (stamped, src_dirty n).
- POR: POR_BMC 14, POR_REACH, POR_REACH_MBIST PASS. The k-induction and PDR do not prove it on this commit, because the pulse sub-module can drive the lanes with the unit off (no CTRL write), reachable from reset (ABC bmc3 from reset breaks assert 619 at clock 50). The run of record for POR is on 1e06c8ca (evidence/por_1e06c8ca_formal_20261126).
- CORE_ISO_ALL PASS (bounded), ISO_ALL, PAD_ALL, SU_ALL, SUL_ALL, SUP_ALL, SUH_ALL PASS.
