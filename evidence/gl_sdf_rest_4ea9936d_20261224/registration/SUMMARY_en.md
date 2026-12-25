<!-- English summary of the registration(s) in this folder, written 2026-12-24 after the results; the stamped Korean originals are unchanged and are the record -->
# Summary: the USB output enable rule (usb_oe_rule/DECISION_*.md) and PREREG_sdf_v4_ADD3.md

**What was registered first:** gate-level runs of the v4 netlist (MD5 `4ea9936d`) with the SDF of each corner (`PREREG_sdf_v4.md`), with the USB turnaround judge of `test_usb_fs.py` and `test_usb_pb_fw.py` as it was (the old rule: the D+ output enable must not come after the start of packet).

**First result:** G6, G7, G8 FAIL under the old rule in some responses.

**What changed after results were seen:**
- `DECISION_oe_rule_director.md` (first decision) set a new rule R2 on the difference of the two enables; `DECISION_oe_rule_director_A1.md` (14:09, before the gate runs of the fixed test had any result) found that R2 fails on the unchanged v4 RTL itself (D- is enabled exactly 20 ns before D+ in all 56 responses while it drives the idle level), withdrew it and set R2: the first changes of D+ and D- made by the chip in one response must lie within TFST (14 ns), the width of SE0/SE1 seen on the bus; a planted 14,001 ps difference is caught, 14,000 ps is not. The enable difference is logged, not judged; the old rule is still computed and logged per response. A2 (16:24) and A3 (16:29) read the measurement runs as they ended and change neither the rule nor the counting conditions.
- `PREREG_sdf_v4_ADD3.md` (sub3, 14:20): the nine runs G6, G7, G8 in three corners again with the two fixed test files (sha256 `3825d7db…`, `4ae99db8…`), which count only under the conditions of the decision; and the three T1 runs again under the right test names (T1fix). ADD3 was stamped at 14:21:40, after its runs had started at 14:14:36; the rule and the fixed files were stamped before.

**Verdict** (`../README.md`): G6, G7, G8 PASS under the corrected rule, smallest margin 2.0 ps; the first FAIL under the old rule is kept.
