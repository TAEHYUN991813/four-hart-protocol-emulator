# Chip-level and Protocol Block formal on a clean copy of f68dbbba (record): POR FAIL, the other seven PASS

- `formal_batch_*.out`: `tools/formal_batch.sh <copy> por coreiso iso pad su su_line su_pins su_hm` on a clean `git worktree --detach` copy of f68dbbba (the first pulse fix, soft reset), 2026-11-26 14:28 KST onward, Yosys 0.55. Logs in `logs/*_20261126_142814` (stamped, src_dirty n).
- **POR_ALL FAIL**: POR_KIND FAIL (k-induction depth 2, 77 s, asserts 619 and 620), POR_PDR FAIL/TIMEOUT (3636 s); POR_BMC 14, POR_REACH, POR_REACH_MBIST PASS.
  - Cause: the pulse sub-module drove the lanes with the unit off (no CTRL write), reachable from reset (ABC bmc3 from reset breaks assert 619 at clock 50); fixed by 1e06c8ca, whose clean-copy run passes (evidence/por_1e06c8ca_formal_20261126). llm-wiki concepts/jane-pulse-soft-reset-por-kind.md.
- CORE_ISO_ALL PASS (bounded), ISO_ALL, PAD_ALL, SU_ALL, SUL_ALL, SUP_ALL, SUH_ALL PASS.
