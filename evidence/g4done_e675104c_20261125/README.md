# G4 follow-up done: chip-wide formal on a clean copy of e675104c (src equal to ba4a7119)

- `formal_batch_{por,coreiso,iso}.out`: `tools/formal_batch.sh <copy> por coreiso iso` on a clean `git worktree --detach` copy of e675104c, 2026-11-25 07:48 KST onward, MemoryMax 60G, nice 19. The logs are in `formal/logs/{por,coreiso,iso}_20261125_074843` (stamped, src_dirty n).
  - POR_ALL PASS: KIND depth 2 (49 s), PDR (202 s), BMC 14, two reach checks; planted bugs 36 of 36.
  - CORE_ISO_ALL PASS (bounded: BMC 42 clocks from reset, no unbounded proof), reach 38 clocks; planted bugs 6 of 6.
  - ISO_ALL PASS: KIND depth 4, PDR, BMC 12, reach; planted bugs 13 of 13.
- `ba4a7119_por_kind_fail/`: the same POR run on a clean copy of ba4a7119 (2026-11-25 07:40): POR_KIND FAIL (k-induction depth 2) while POR_PDR PASS (203 s) and POR_BMC 14 PASS. The property holds (PDR is unbounded); the induction was weak because the invariant did not include the new FF hm_f. e675104c adds `probe su_hmf dut.u_su.hm_f` and `!su_hmf` to the invariant in formal/pe_por_props.sv (formal only, src unchanged), and POR_KIND passes above. Kept as the record of why e675104c changed the formal.
- Kept apart from evidence/g4end_1374127b_20261125 (the G4 stage end).
