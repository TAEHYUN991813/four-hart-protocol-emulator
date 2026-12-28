# Chip-level por formal on a clean copy of 1e06c8ca (the two pulse fixes): POR_ALL PASS

- `formal_batch_por.out`: `tools/formal_batch.sh <copy> por` on a clean `git worktree --detach` copy of 1e06c8ca, 2026-11-26 15:28 KST onward, Yosys 0.55, MemoryMax 60G, nice 19. Logs in `logs/por_20261126_152801` (stamped, src_dirty n).
- **POR_ALL PASS**: POR_KIND PASS (k-induction depth 2, 41 s), POR_PDR PASS (130 s), POR_BMC PASS depth 14 (37 s), POR_REACH PASS (175 s), POR_REACH_MBIST PASS (180 s), planted bugs 36 of 36 caught.
