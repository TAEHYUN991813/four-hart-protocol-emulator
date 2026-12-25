# Frame-rule loop fix: pe_su and pe_frule formal on a clean copy of 80dbade1

- `formal_batch_{su,su_line,su_pins,su_hm,pad,frule}.out`: `tools/formal_batch.sh <copy> su su_line su_pins=60 su_hm pad frule` on a clean `git worktree --detach` copy of 80dbade1 (fr_rq: the frame-rule rearm taken one clock later), 2026-11-26 05:27 KST onward, Yosys 0.55 (yowasp, 04_LOCAL_FLOW/venv), MemoryMax 40G, nice 19. Logs in `formal/logs/{su,su_line,su_pins,su_hm,pad,frule}_20261126_052729` (stamped, src_dirty n).
  - SU_ALL, SUL_ALL, SUP_ALL (60 steps), SUH_ALL, PAD_ALL and FR_ALL PASS (FR: pe_frule unchanged by the fix; the run shows its proofs still hold next to the new pe_su).
- These proofs are per module: the loop itself (pe_su -> pe_frule -> pe_su) is caught by `tools/loop_check.py` on the top (80dbade1 PASS, 2050ed26 to 8101a224 FAIL) and by hard_gate item 10 on a layout run, not by them.
