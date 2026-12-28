# G4 follow-up done: chip-wide formal on a clean copy of e675104c (src equal to ba4a7119)

- `formal_batch_{por,coreiso,iso}.out`: `tools/formal_batch.sh <copy> por coreiso iso` on a clean `git worktree --detach` copy of e675104c, 2026-11-25 07:48 KST onward, MemoryMax 60G, nice 19. The logs are in `formal/logs/{por,coreiso,iso}_20261125_074843` (stamped, src_dirty n).
  - POR_ALL PASS: KIND depth 2 (49 s), PDR (202 s), BMC 14, two reach checks; planted bugs 36 of 36.
  - CORE_ISO_ALL PASS (bounded: BMC 42 clocks from reset, no unbounded proof), reach 38 clocks; planted bugs 6 of 6.
  - ISO_ALL PASS: KIND depth 4, PDR, BMC 12, reach; planted bugs 13 of 13.
- Kept apart from evidence/g4end_1374127b_20261125 (the G4 stage end).
