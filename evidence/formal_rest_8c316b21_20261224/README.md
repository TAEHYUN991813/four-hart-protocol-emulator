# The other 20 formal scripts on the RTL in `src/` (v4, `8c316b21`)

`formal/` has 30 `run_formal*.sh` scripts. Ten of them have a v4 record already: [formal_src_8c316b21_20261223](../formal_src_8c316b21_20261223) and [formal_iso_pel_v4_20261224](../formal_iso_pel_v4_20261224). This folder holds the other 20, run on a copy of commit `446a7aa7` (src tree `8c316b21`, formal tree `aa4c38bf`) with no change to the RTL, the properties or the scripts (`tree.sha256`, 341 files, the same for every run below). Between `446a7aa7` and the commit that adds this folder, `src/` is unchanged and in `formal/` only `formal/README.md` changed (`git diff --stat 446a7aa7 <the commit that adds this folder> -- formal`: 1 file); the 20 scripts and their property files are the same.

Every run was registered before it started, and each registration is stamped (`registration/`, with `.ots`). The first one, `PREREG_formal_rest_v4.md` of 2026-12-24 04:55:14, fixed the 20 scripts, their default arguments, the judge and the prediction (all 20 PASS). Its addenda, written after results of earlier runs had been seen, added runs with a longer limit, with other solvers or tool versions and with the induction split into parts. The judge is unchanged.

## Judge

`judge.py`, the same for every run: exit code 0, the script's own last line `<NAME>_ALL PASS` (`FIFO_MUTANTS PASS` for fifo), and no line with FAIL, ERROR, SURVIVED, NOT_APPLIED, SED_ERROR, YOSYS_ERR or MISSING.

## Results

17 of the 20 scripts pass as whole scripts under `judge.py`; the table names the run that gives each result. The first run, on linux-mini with Yosys 0.55, z3 4.15.4 and a limit of 3600 s per step, gave a pass for 10 of the 20; the results of the others come from the later runs. The other three, `su`, `su_rxn` and `su_adv0`, are proved in parts and not as one run of their script. No property has a counterexample.

| Script | Run | Planted bugs caught | Note |
|---|---|---|---|
| su_rxgate | first | 3 | |
| su_pdbl | first | 2 | |
| pelper | first | 3 | |
| pulse | first | 9 | |
| sym | first | 10 | |
| pad | first | 4 | |
| frule | first | 8 | |
| fifo | first | 4 | |
| tickgen | first | 11 | |
| shm | first | 9 of 10 | three UNDECIDED lines, each allowed by the registered script: `SHM_IND` (no induction up to depth 16), `SHM_PDR` (no proof in 1800 s; its BMC result stands), MUTANT 4 (known). As registered, a bounded check, not a proof |
| su_line | ADD1 | 17 | |
| su_rbp | ADD1 | 3 | |
| capture | ADD2b | 19 of 19 | Yosys 0.55; one planted bug needs a trace of more than 500 clocks |
| su_pins | ADD5 | 4 of 4 | bitwuzla; BMC 60 steps |
| su_fast | ADD5 | 13 of 13 | bitwuzla |
| su_ctlrej | ADD8 | | bitwuzla |
| su_hm | ADD8 | 4 of 4 | bitwuzla; BMC 24 and 14 |

**The three scripts proved in parts.** The induction step is split by property and by case (ADD6, ADD7, ADD9, ADD10, ADD11), with bitwuzla, and every part is unsat. The BMC, cover and planted-bug steps pass in ADD8. There the induction step was cut by hand, so `judge.py` does not count any of the three as a whole script.

| Script | Induction | BMC, cover and planted bugs |
|---|---|---|
| su | 50 of 52 properties unsat (ADD6); property 23 split into 768 cases, all unsat; property 25 into 768 cases, all unsat: 702 by themselves and 66 through all their children (3,516 children), none open (ADD9, ADD11) | BMC 20 and stuffing BMC 20; 15 of 15 planted bugs caught |
| su_rxn | 25 of 26 properties unsat (ADD6); property 18 split into 1,248 cases, all unsat (ADD7) | BMC depth 16 and cover; 3 of 3 planted bugs caught |
| su_adv0 | su with ADV 0: 50 of 52 properties unsat at once, 23 and 25 split into 768 cases each, all unsat, and the cover queries that check that the split leaves no case out are unsat for both; su_pins and su_hm with ADV 0 pass (ADD10) | BMC 20 and stuffing BMC 20, su_hm 24 and 14, su_pins 60; every planted bug caught as registered |

## What this does not show

- A proof made with a longer limit or with another solver is a proof with that limit and that solver.
- The runs are on different machines.
- During the first run only the schedule changed: six to nine at a time from 05:18, proof processes moved between cores at 05:29 and 05:50, and twelve of them stopped with SIGSTOP for about 10 s at 05:47 and continued. The copy, the arguments and the judge did not change.

## Files

- `README.md`, `judge.py`, `jobs.txt` and `jobs_add1.txt` (the job lists), `tree.sha256` (the 341 files of the copy).
- `registration/`: every registration and its correction (`PREREG_*.md`) with the `SHA256SUMS_*.txt` they were stamped through and the `.ots` proofs, original names.
- `runs/<run>.tar.xz`: one archive per run (first, add1 to add11, and the copies fetched from linux-mini): each script's output and exit code, the tool logs, `run.log`, the run's own scripts and result tables. `shm` of the first run and the scripts of ADD5 and ADD8 ended after their archives had been made: their finished outputs and exit codes are in `runs/finished_outputs.tar.xz`. Not kept: the Yosys caches, the copied tree (see `tree.sha256`) and the solver binary. In `add11.tar.xz` the login and address of a remote machine in `pull.sh` are replaced by `<user>@<remote>`; the original's sha256 is in `runs/redacted_originals.sha256`. The branch history was rewritten so that the unredacted archive is in no commit: in the commits from the one that added this folder to the one that redacted the archive, `runs/add11.tar.xz` is the redacted archive, so in those commits `evidence/MANIFEST.sha256` and the receipt disagree with that one file.
- `queries.sha256`: the sha256 of every SMT-LIB query of the split runs (4,575); the queries are not kept (size) and are made again by the generator in each run's archive (`split_ind.py`, `gen_cases.py`, `gen_cases_su.py`, `solve25.py`).
