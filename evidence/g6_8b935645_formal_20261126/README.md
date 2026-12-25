# G6: pe_su formal on a clean copy of 8b935645 (kept as the record; the reference run is f835a385)

- `formal_batch_{su,su_line,su_pins,su_hm,pad}.out`: `tools/formal_batch.sh <copy> su su_line su_pins=60 su_hm pad` on a clean `git worktree --detach` copy of 8b935645 (G6: start pattern and quiet watch on page 3), 2026-11-26 07:50 KST onward, Yosys 0.55, MemoryMax 40G, nice 19. Logs in `logs/*_20261126_07505[01]` of this folder (stamped, src_dirty n).
  - SU_ALL, SUL_ALL, SUP_ALL (60 steps), SUH_ALL and PAD_ALL PASS.
- f835a385 changed the quiet flag compare (== to >=) right after; by the director's decision (2026-11-26 08:50) the reference formal evidence is the full rerun on f835a385, and this run is kept as the record.
