<!-- English summary of the registration(s) in this folder, written 2026-12-24 after the results; the stamped Korean originals are unchanged and are the record -->
# Summary: PREREG_gl_mutants_4ea9936d_sub2.md (and ADD1) and DECISION_undecided_director.md (and ADD1)

**What was registered:** 15 one-cell mutants of the v4 netlist (MD5 `4ea9936d`), cells picked by the same script as for v2 and fixed before any result, each run through the same sequential equivalence proof (`run_equiv_gl_mutants.sh`, `MUT_TIMEOUT` 14,400 s, BMC 900 s). A mutant counts as caught when the script says KILLED-CEX.

**Criterion** (the director, 2026-12-23 21:49): the 14 mutants other than `swap_shmwe` must all be KILLED-CEX by the script.

**First result:** 12 KILLED-CEX, 3 KILLED-UNDECIDED (`swap_shmwe`, `and_or_shm1we`, `swap_shmaddr0`; lemmas proved, main proof undecided, no counterexample in the BMC): 12 of 14, not met.

**What changed after results were seen** (`DECISION_undecided_director.md`, 23:28, before any deeper search had a result): `and_or_shm1we` and `swap_shmaddr0` also count as caught if a concrete input sequence from reset, within the input constraints, drives the output of the same miter to 1, found either by a deeper BMC (10,800 s) or by replaying the input pins of an RTL simulation into the miter. The kind of evidence asked for (a counterexample from reset) is not lowered; the old rule also asked that this tool find it in the set time.

**Verdict** (`../../README.md` line 11): 14 of 14 under the replay rule (script 12, replay 2); `swap_shmwe` kept apart; its rerun and that of `and_or_shm1we` ended KILLED-UNDECIDED after the items were judged.
