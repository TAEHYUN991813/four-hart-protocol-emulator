<!-- English summary of the registration(s) in this folder, written 2026-12-24 after the results; the stamped Korean originals are unchanged and are the record -->
# Summary: PREREG_r3_full.md and ADD1 to ADD8

**What was registered** (`PREREG_r3_full.md`, 2026-12-23 21:17, before any result): every cocotb run of the integration commit `1eecfff2` (`src/` `8c316b21`), 208 runs, 1,296 tests, 38 expected skips, and the 73 frozen tests of the fourth blind round on the same tree plus their 48 files (`eb4ff994`). Copies made with `git archive`, tree hashes checked before the start.

**Criteria** (all four must hold):
1. every run: make status 0, the test names equal to `expected_tests.tsv`, every expected pass passes, every expected skip skips, no FAIL;
2. the 187 runs marked to load firmware print at least one FWLOAD line naming a firmware file of the tree or test text;
3. the 73 blind tests: one test, one pass, seeds as registered;
4. `tools/sim_gap_check.py` passes without the catch-all `* until` line.

**What changed after results were seen:**
- ADD2 (21:24, after 4 results): the expected column of criterion 2 was wrong (made from file names in test sources, docstrings included); a criterion 2' was written beside it.
- ADD3 (21:29, the director's decision, after 13 ended runs): criterion 2 is scored as registered and stays NOT MET; 2' made strict (every FWLOAD line naming one file has that file's sha256; other names are test text); the overall verdict is taken under 1, 2', 3 and 4.
- ADD4/ADD5: the 64 boundary tests of the blind round were added, then withdrawn into their own registration (x64). ADD1, ADD6 to ADD8: start time, machines, slots and runners only; targets, expected values, criteria and the prediction unchanged.

**Verdict** (`../README.md`): PASS under 1, 2', 3, 4; registered criterion 2 not met in 17 runs.
