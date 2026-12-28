# Hart isolation and the launcher proved again on the v4 RTL (2026-12-24)

The repository's earlier evidence for hart isolation (`formal/logs/iso_20261120_044547`) and for the launcher was made on an older `src/` (`333edc3a`). Since then `src/pe_core.v` gained a path by which the launcher writes a hart's output enable bits (`pel_fire_oe`, lines 984 to 986), which is state the isolation property compares. The two scripts were therefore run again, unchanged, on a `git archive` copy of commit 88ddbe43 (`src/` tree 8c316b21ae05f4262fd10074bb8f46d7e16cbb9e, the v4 RTL; `formal/` and `macro/` of the same commit, checked equal file by file). The copy itself is not kept here. Tools: YoWASP Yosys 0.55, Z3 5.3.3, yosys-abc. Registration before the run: `registration/PREREG_iso_pel_v4.md` (03:01:37) and its addendum ADD1, with their hash lists and OpenTimestamps proofs. Verdict rule: exit 0, none of FAIL, SURVIVED, NOT_APPLIED, SED_ERROR, YOSYS_ERR, ERROR in the output, and every planted bug caught.

**Hart isolation** (`formal/run_formal_iso.sh 12 7200`, 03:42:56 to 04:39:19, `iso.out`, `logs/iso_*`): PASS. k-induction without a depth bound PASS (induction at step 3); PDR without a depth bound PASS (42 s); BMC from reset 12 steps PASS; reachability (hart 1 can in fact differ) PASS; 13 of 13 planted bugs caught.

**Launcher** (`formal/run_formal_pel.sh` with a time limit of 7200 s, `pel_add1.out`, `logs_add1/`, 03:46:13 to 03:59:33): PASS. k-induction PASS, BMC 24 steps PASS in 787 s, 8 of 8 planted bugs caught. The limit is that of ADD1. It was raised from 900 s after a run with 900 s had been seen, in which the BMC reached step 20 without a counterexample (`pel.out`); ADD1 was stamped before the run with 7200 s started. Only the limit differs.

**Added control C1** (outside the scripts, `c1_pe_core.diff`, `logs_c1/`): a copy whose launcher writes mix the other hart's enable bit 0 into the enable bit it sets (`src/pe_core.v` lines 985 and 986). The same k-induction fails on the assertion at `formal/pe_core_iso_props.sv:276` (04:39:32), so a fault on the added `pel_fire_oe` path is caught by this proof. It is a failure of the induction; a counterexample reachable from reset was not searched for.

**Scope.** The isolation proved here is between the two harts inside one core. Effects through the shared launcher, the reference pin (pin, polarity, output enable) and the delay registers are outside it (shared on purpose, `docs/architecture.md`), and so is the relation between the two cores.

Predictions of the registration: both PASS and C1 caught, isolation 30 to 60 minutes (56), launcher under 2 minutes (03:46:13 to 03:59:33).

Files: `run.sh` (the runner), `run.log`, `run_add1.log`, `iso.out`, `pel.out`, `pel_add1.out`, `logs/`, `logs_add1/`, `logs_c1/` (the scripts' logs; logs over 200 KB are xz-compressed), `c1_pe_core.diff`, `registration/`.
