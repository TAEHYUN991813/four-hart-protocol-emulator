# Problems (specification against tests)

No frozen test contradicts the specification.

One difference between the reference model and the specification, which no frozen test can notice:

- Specification: section 8, "A command counts for an answer if sent completely at least 2 ms before the first REQ change of the pushed
  frame and nothing blocked it during those 2 ms; else it counts only for later answers", and Q1 in section 11.
- Model: frozen/node_inv_ra.py, line 23 (pace "mid": command=5) and the two lines that wait for `self.t["command"]`: a payload or a
  fault that 4B sets free counts 5 us later, so a POLL 200 us after the closing frame already gets the new DATA with the new fault.
- Seen with extra/test_extra_ra.py, test_blocked_counts_later: `./run model` fails with "R10: symbol 1 (H0 low) of fetched frame 5,
  IDLE S=1 E=0: D3..D0 are 0001, not 0100" (out/1226T052148Z_model_test_extra_ra.log). My program passes it on the chip
  (out/1226T034554Z_sim_test_extra_ra.log).
- The frozen partner never polls that early (partner_inv_ra.py, `_settle`), so both ways pass the frozen tests. My program follows
  the specification, with 1.9 ms for the 2 ms.
