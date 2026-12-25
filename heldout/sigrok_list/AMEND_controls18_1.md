# Amendment 1 to PLAN_controls18.md (written after the bug files, before any bug run)

ir_nec: its test (test_pegen.py `test_pegen_nec`) never reads firmware/gen/nec_ir.pe; it builds the firmware at test time from
firmware/gen/nec_ir.json with tools/pegen.py (test/test_pegen.py lines 41-49). A bug copied over the .pe cannot reach the test.

1. fw/ir_nec_ctl_bug.pe (one changed line, LSB first -> MSB first) stays in the folder and is reported as
   "does not reach the test"; it is not counted as a control either way.
2. fw/ir_nec_ctl_bug.json is a copy of firmware/gen/nec_ir.json with one field changed: `one` [1,0,0,0] -> [1,0,0]
   (a logic 1 is 1+2 units of 562.5 us instead of 1+3). Chosen from the NEC envelope in the spec's own name field, not from
   the test; the test's own negative check is a different change (order msb). ctl18.py copies it over firmware/gen/nec_ir.json
   in the run's copy (one added line, marked AMEND_controls18_1). Run once, counted CAUGHT / NOT_CAUGHT as in section 3.
3. Everything else in PLAN_controls18.md is unchanged. ctl18.py's new hash is in SHA256SUMS_controls18_amend1.txt.
