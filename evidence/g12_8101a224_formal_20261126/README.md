# G12 hookup: pe_su formal on a clean copy of 8101a224

- `formal_batch_{su,su_line,su_pins,su_hm,pad}.out`: `tools/formal_batch.sh <copy> su su_line su_pins=60 su_hm pad` on a clean `git worktree --detach` copy of 8101a224 (the lane pair and symbol link), 2026-11-26 04:46 KST onward, Yosys 0.55 (yowasp, 04_LOCAL_FLOW/venv), MemoryMax 40G, nice 19. Logs in `logs/{su,su_line,su_pins,su_hm,pad}_20261126_044601` of this folder (stamped, src_dirty n; kept here, not in formal/logs, because they read the src of 8101a224).
  - SU_ALL PASS: KIND depth 4, BMC 20, BMC with stuffing 20; planted bugs 13 of 13 (mutant 6 with the sed fixed in 8101a224; it had not applied since 2050ed26).
  - SUL_ALL PASS, SUP_ALL PASS (60 steps), SUH_ALL PASS (stuffing 24, unit 14), PAD_ALL PASS.
- The hart writes of these models are free inputs, so SLNK (page 2 sel 27) may be on in the proofs: the pad rule and the bit-timing properties hold with the pair and the symbol link.
- Note: 8101a224 still has the frame-rule combinational loop of 2050ed26 (fixed in 80dbade1); these single-module proofs do not include pe_frule, so they neither see nor depend on it.
