# G5-b boundary fix and structural check: pe_su formal on a clean copy of 17af48b9

- `formal_batch_{su,su_line,su_pins,su_hm,pad}.out`: `tools/formal_batch.sh <copy> su su_line su_pins=60 su_hm pad` on a clean `git worktree --detach` copy of 17af48b9 (src as 0836fb81: emode 3 DIVI 0 = 256, no data bit at the frame end; bf253564 changed tests only), 2026-11-26 06:48 KST onward, Yosys 0.55, MemoryMax 40G, nice 19. Logs in `logs/*_20261126_064824` of this folder (stamped, src_dirty n).
  - SU_ALL, SUL_ALL, SUP_ALL (60 steps), SUH_ALL and PAD_ALL PASS.
