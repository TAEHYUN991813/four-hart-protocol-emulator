# G6 with the QIET compare fix: pe_su formal on a clean copy of f835a385 (reference run)

- `formal_batch_{su,su_line,su_pins,su_hm,pad}.out`: `tools/formal_batch.sh <copy> su su_line su_pins=60 su_hm pad` on a clean `git worktree --detach` copy of f835a385 (G6 and the quiet flag set when the count reaches QIET or more), 2026-11-26 07:57 KST onward, Yosys 0.55, MemoryMax 40G, nice 19. Logs in `logs/*_20261126_075747` of this folder (stamped, src_dirty n).
  - SU_ALL, SUL_ALL, SUP_ALL (60 steps), SUH_ALL and PAD_ALL PASS.
- The director chose a full rerun on f835a385 over a partial one (2026-11-26 08:50): this is the reference run for G6; evidence/g6_8b935645_formal_20261126 is kept as the record.
