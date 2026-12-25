# Round 4: how the outcome is measured, addition 1

Written on 2026-12-23 at 10:31 KST. At this time `runs/` was empty (no final run of any pick) and no firmware session had reported a result. The session of amiga_kbd had written a failure note at 10:05, which the coordinator had not read. This addition only makes RULE_final_run_r4.md stricter; it changes none of its rules.

1. The first complete final run of a pick counts. A later run never replaces it.
2. A run may be repeated only if it gave no test result: JUDGE_ERROR, or NO_SUMMARY because the machine stopped it (killed, out of memory, disk full). The reason is written down before the repeat.
3. Every run is listed in the result, also the ones that did not count.
4. If a module is run one test at a time, the set of tests must be exactly the tests of the frozen test file, each once. A missing test means there is no final result, not a pass.
5. All runs that make up one final result are of the same firmware commit and the same test commit.
6. A test that a run reports as SKIP is not a pass.
7. If a test is corrected after the first count (judge_rules_blind4.md), the run on the corrected test is a separate line. The first count stays in the column "Outcome by the frozen tests".
