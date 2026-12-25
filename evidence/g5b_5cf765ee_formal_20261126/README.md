# G5-b: pe_su formal on a clean copy of 5cf765ee

- `formal_batch_{su,su_line,su_pins,su_hm,pad}.out`: `tools/formal_batch.sh <copy> su su_line su_pins=60 su_hm pad` on a clean `git worktree --detach` copy of 5cf765ee (EDGE emode 3, edge-resynchronized sampling), 2026-11-26 06:14 KST onward, Yosys 0.55 (04_LOCAL_FLOW/venv yowasp), MemoryMax 40G, nice 19. Logs in `logs/*_20261126_061436` of this folder (stamped, src_dirty n; here and not in formal/logs because they read the src of 5cf765ee).
  - SU_ALL, SUL_ALL, SUP_ALL (60 steps), SUH_ALL and PAD_ALL PASS.
- 5cf765ee still has the two emode 3 defects fixed in 0836fb81 (DIVI 0 bit length 768, a bit sampled at the frame end taken as data); these proofs do not reach emode 3 (its settings are free inputs, but no property is about its samples), so they neither see nor depend on them. The fixed design's run is in evidence/g5bfix_17af48b9_formal_20261126.
