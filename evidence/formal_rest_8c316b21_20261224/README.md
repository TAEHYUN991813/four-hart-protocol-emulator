# The other 20 formal scripts on the RTL in `src/` (v4, `8c316b21`)

`formal/` has 30 `run_formal*.sh` scripts. Ten of them have a v4 record already: [formal_src_8c316b21_20261223](../formal_src_8c316b21_20261223) and [formal_iso_pel_v4_20261224](../formal_iso_pel_v4_20261224). This folder holds the other 20, run on a copy of commit `446a7aa7` (src tree `8c316b21`, formal tree `aa4c38bf`) with no change to the RTL, the properties or the scripts (`tree.sha256`, 341 files, the same for every run below). Between `446a7aa7` and the commit that adds this folder, `src/` is unchanged and in `formal/` only `formal/README.md` changed (`git diff --stat 446a7aa7 <the commit that adds this folder> -- formal`: 1 file); the 20 scripts and their property files are the same.

Every run was registered before it started, and each registration is stamped (`prereg/`, with `.ots`):

| Registration | Written | What it adds |
|---|---|---|
| `PREREG_formal_rest_v4.md` | 2026-12-24 04:55:14 | the 20 scripts, default arguments, the judge, the prediction (all 20 PASS) |
| `PREREG_formal_rest_v4_ADD1.md` | 04:57:59 | run again the three that ended in a tool crash (`Bus error`) before any check |
| `PREREG_formal_rest_v4_ADD2.md` | 06:16:31 | run again, with a longer limit only, the proofs stopped at their time limit |
| `PREREG_formal_rest_v4_ADD2_fix.md` | 06:16:44 | takes back a wrong sentence of ADD2 about the judge; the judge is unchanged |
| `PREREG_formal_rest_v4_ADD2b.md` | 06:17:58 | the capture rerun with Yosys 0.55, because `/usr/bin/yosys` 0.9 lacks `dffunmap` |
| `PREREG_ADD3_solvers.md` | 06:49:44 | the two k-induction models stopped at the limit, also with bitwuzla, yices and boolector |
| `PREREG_ADD4_bmc_solvers.md` | 07:14:21 | the BMC of su_rxn (depth 16), not waiting for its induction, with the other three solvers |
| `PREREG_ADD5_scripts_bitwuzla.md` | 07:16:24 | su_pins and su_fast (BMC only), the whole scripts with default arguments, only the solver changed to bitwuzla |
| `PREREG_ADD6_split_induction.md` | 07:24:08 | the k-induction (depth 4) of su and su_rxn split into one problem per property, with bitwuzla |
| `PREREG_ADD7_case_split.md` | 07:30:19 | the induction of su_rxn property 18 (shadow == held) split into cases |
| `PREREG_ADD8_scripts_bitwuzla.md` | 07:30:19 | su, su_rxn, su_ctlrej, su_adv0 and su_hm, the whole scripts with default arguments, only the solver changed to bitwuzla |
| `PREREG_ADD9_*.md` | 07:34:51 | the induction of su properties 23 and 25 split into cases |
| `PREREG_ADD10_*.md` | 07:37:08 | the three parts of `run_formal_su_adv0.sh` (su, su_hm, su_pins with ADV 0) run separately |
| `PREREG_ADD11_adaptive_split.md` | 08:38:24 | su property 25: only the cases stopped at their 900 s limit are split further |
| `PREREG_ADD11_fix.md` | 08:38:59 | corrects one wrong sentence of ADD11 (its control sentence) before the run |

## Judge

`judge.py`, the same for every run: exit code 0, the script's own last line `<NAME>_ALL PASS` (`FIFO_MUTANTS PASS` for fifo), and no line with FAIL, ERROR, SURVIVED, NOT_APPLIED, SED_ERROR, YOSYS_ERR or MISSING. A first result is never replaced: a rerun is a second row beside it.

## Results

First run: linux-mini, cores 8 to 23, six at a time, Yosys 0.55, z3 4.15.4, limit 3600 s per step. Reruns as their registrations say.

| Script | First result | Why it was not PASS | Rerun | Rerun result |
|---|---|---|---|---|
| su_rxgate | PASS (04:59), 3 planted bugs caught | | | |
| su_pdbl | PASS (05:00), 2 caught | | | |
| pelper | PASS (05:25), 3 caught | | | |
| pulse | PASS (05:25), 9 caught | | | |
| sym | PASS (05:28), 10 caught | | | |
| pad | PASS (05:28), 4 caught | | | |
| frule | PASS (05:53), 8 caught | | | |
| fifo | PASS (05:53), 4 caught | | | |
| tickgen | PASS (06:07), 11 caught | | | |
| su_line | FAIL (04:56), `YOSYS_ERR` | yowasp-yosys died with `Bus error` while reading the design; no property was checked | ADD1, same machine and arguments, at most two at a time | PASS (06:20), 17 caught |
| su_rbp | FAIL (04:56), `YOSYS_ERR` | as su_line | ADD1 | PASS (06:21), 3 caught |
| su_hm | FAIL (04:56), `YOSYS_ERR` | as su_line | ADD1; ADD8: the whole script with bitwuzla | ADD1 (z3): stopped by hand, no verdict (08:20:25), in its planted-bug stage, its two BMC steps having already ended ERROR at their limit. ADD8 (bitwuzla): PASS (08:15), BMC 24 and 14, 4 of 4 caught |
| capture | FAIL (05:52) | the proof and its three reachability traces PASS; planted bug 14 (`deep_on ? 9'd511` to `9'd510`) SURVIVED; it needs a trace of more than 500 clocks. ADD2 guessed the `dprove -T 600` limit; the rerun took 291 s in all, so it was caught within the original limit, and the first result is put down to the machine's speed and load and the other `yosys-abc`, without telling which ([NOTE_cause_add1.md](NOTE_cause_add1.md), 06:23) | ADD2 (06:16): fpga-work with `/usr/bin/yosys` 0.9, the planted-bug limit 7200 s (`run_formal_capture_long.sh`, one line changed); ADD2b (06:18): the same with Yosys 0.55 | ADD2: tool error, rc 2 (`CAPTURE yosys ERROR`: Yosys 0.9 has no `dffunmap`; no proof started; `add2/out/capture.yosys09_rc2.out`). ADD2b: PASS (06:22), 19 of 19 caught. Three attempts in all: FAIL, tool error, PASS |
| su_pins | FAIL (06:18), `SUP_BMC ERROR steps=60` | the BMC reached step 27 of 60 at the 3600 s limit; its 4 planted bugs caught | ADD2 rule: depth 60, limit 28800 s; ADD5: the whole script with bitwuzla (07:16:33) | ADD2 (z3, 28800 s): stopped by hand, no verdict (07:34:51). ADD5 (bitwuzla): PASS (07:22), `SUP_ALL PASS`, BMC 60 steps, 4 of 4 caught |
| su | stopped by hand, no verdict (08:20:25, z3, in its planted-bug stage); its `SU_KIND` had stopped at the 3600 s limit (ERROR, no Status line, no counterexample) | `SU_KIND` ERROR: smtbmc stopped at 3600 s, no Status line, no counterexample | ADD2: z3 5.3.3, limit 28800 s; ADD3: the same model with three other solvers | ADD2 (z3): stopped by hand, no verdict (07:34:51). ADD3: stopped by hand, no verdict (07:30:50). ADD6: 50 of 52 properties unsat, 23 and 25 left (ADD9). ADD8 (bitwuzla): FAIL (08:02, rc 1): `SU_KIND` ERROR because it was cut by hand at 07:41 (not a limit); `SU_BMC` 20 and `SU_BMC_STUFF` 20 PASS, 15 of 15 planted bugs caught. The induction is left to the split cases: property 23 split into 768 cases, all unsat (ADD9, 08:35:15); property 25: 768 cases, all unsat (ADD9 and ADD11): 702 unsat by themselves and 66 through all their children (3,516 children), none open, no child at its limit; the 70 cases whose first result was the time limit keep that first result (`SU_P25_SPLIT PASS`, `runs/add11.tar.xz`, `result_final_20261224/`). So, as for su_rxn and su_adv0, every part passed in pieces while the registered script ended FAIL |
| su_rxn | FAIL (07:10), rc 1 | `SUX_KIND` and its BMC stopped at the 3600 s limit; COVER PASS, 3 of 3 planted bugs caught, no counterexample | ADD2; ADD3; ADD4 (the BMC, depth 16, with three solvers) | ADD2 (z3): stopped by hand, no verdict (07:34:51). ADD3: stopped by hand, no verdict. ADD4: bitwuzla and boolector PASSED the BMC (depth 16) in about 3 minutes. ADD6: 25 of 26 properties unsat, 18 left. ADD7: property 18 split into 1,248 cases, all unsat; with ADD6, all 26 induction properties are unsat. ADD8 (bitwuzla): FAIL (07:44, rc 1): `SUX_KIND` ERROR because it was cut by hand at 07:41 (not a limit); `SUX_BMC` depth 16, `SUX_COVER` and 3 of 3 planted bugs pass. So the script's three parts are proved in three pieces (the induction split by property and by case in ADD6 and ADD7, the BMC, cover and planted bugs in ADD8); the registered script did not pass as one run |
| su_fast | stopped by hand, no verdict (08:20:25, z3); its `SUF_BMC_F2F3` had stopped at the 3600 s limit | `SUF_BMC_F2F3` ERROR, stopped at 3600 s | ADD2: limit 28800 s; ADD5: the whole script with bitwuzla (07:16:33) | ADD2 (z3, 28800 s): stopped by hand, no verdict (07:34:51). ADD5 (bitwuzla): PASS (07:31), `SUF_ALL PASS`, all 11 planted bugs caught |
| su_adv0 | stopped by hand, no verdict (07:47:54, z3, after 2 h 52 min, in the induction of su, step 2; `rc 143` in run.log is the signal) |  | ADD8: the whole script with bitwuzla (its KIND step cut by hand at 07:41); ADD10: its three parts separately | ADD10 su_pins (ADV 0): PASS (07:41), `SUP_ALL PASS`. ADD10 su (ADV 0), split induction: 50 of 52 properties unsat at once, 23 and 25 split into 768 cases each, all unsat (08:58:49), and the cover queries that check the split leaves no case out are unsat for both (`runs/add10_fetched.tar.xz`, `result_adv0_*.tsv`). So, as for su_rxn, every part passed in pieces while the registered script ended FAIL. ADD10 su_hm (ADV 0): PASS (08:40). ADD8 (bitwuzla): FAIL (08:42): the BMC of su (20) and its stuffing BMC (20), su_hm 24 and 14, su_pins 60 all PASS and every planted bug caught as registered, but `SU_KIND` was cut by hand, so `SU_ADV0_ALL FAIL` (the script does not return the failure as its exit code; the `rc 0` in run.log is not a verdict) |
| su_ctlrej | stopped by hand, no verdict (07:47:54, z3, after 2 h 47 min, cover check near step 33; `rc 143` in run.log is the signal) |  | ADD8: the whole script with bitwuzla | PASS (07:36), `SUC_ALL PASS` |
| shm | PASS (08:00), 9 planted bugs caught; three UNDECIDED lines, each allowed by the registered script: `SHM_IND` (no induction up to depth 16), `SHM_PDR` (no proof in 1800 s; its BMC result stands), MUTANT 4 (known). As registered, a bounded check, not a proof |  |  |  |

Counted by `judge.py`, unchanged, over every run folder (a script counts once if any of its registered runs passes): 17 of 20 scripts PASS as whole scripts (first run 9: su_rxgate, su_pdbl, pelper, pulse, sym, pad, frule, fifo, tickgen, then shm; ADD1: su_line, su_rbp; ADD2b: capture; ADD5: su_pins, su_fast; ADD8: su_ctlrej, su_hm). The other three, su, su_rxn and su_adv0, never passed as one run: their induction step was split by property and by case (ADD6, ADD7, ADD9, ADD10, ADD11) and every piece is unsat, and their BMC, cover and planted-bug steps pass in ADD8, but `judge.py` gives each script FAIL. No property has a counterexample.

ADD3 (other solvers on the `su` and `su_rxn` models): all six were stopped by hand at 07:30:50 with no result. Their `rc 0` lines in `run.log` are the exit codes of the wrapper, not of the solvers ([NOTE_cause_add1.md](NOTE_cause_add1.md)), so they are not PASS. ADD6 to ADD11 are in the rows above. As with ADD3 and ADD4, a split or single-solver result does not by itself make a script PASS; only a run of the whole script under the judge does.

## What this does not show

- A script stopped at a limit and then passed with a longer one is a proof with that longer limit; the first result stays FAIL in this table.
- The first run and the reruns are on different machines and, for the z3 reruns, a different z3 (4.15.4 and 5.3.3).
- The `Bus error`: ADD1 guessed six runs sharing one empty `XDG_CACHE_HOME`; it was then reproduced: overwriting the yowasp cache file in place while a run reads it gives rc 135 (SIGBUS) 2 of 2, leaving it or renaming it gives rc 0 (`cache_overwrite.sh`, `cache_overwrite.result.txt`, [NOTE_cause_add1.md](NOTE_cause_add1.md)).
- During the first run only the schedule changed, as the NOTE records: six to nine at a time from 05:18, proof processes moved between cores at 05:29 and 05:50, and twelve of them stopped with SIGSTOP for about 10 s at 05:47 and continued. The copy, the arguments and the judge did not change.

## Files

- `README.md`, `NOTE_cause_add1.md` (the director's running notes: causes, schedule changes, every run stopped by hand), `judge.py`, `jobs.txt` and `jobs_add1.txt` (the job lists), `tree.sha256` (the 341 files of the copy).
- `registration/`: every registration and its correction (`PREREG_*.md`) with the `SHA256SUMS_*.txt` they were stamped through and the `.ots` proofs, original names.
- `runs/<run>.tar.xz`: one archive per run (first, add1 to add11, and the copies fetched from linux-mini): each script's output and exit code, the tool logs, `run.log`, the run's own scripts and result tables. Not kept: the Yosys caches, the copied tree (see `tree.sha256`) and the solver binary. In `add11.tar.xz` the login and address of a remote machine in `pull.sh` are replaced by `<user>@<remote>`; the original's sha256 is in `runs/redacted_originals.sha256`. The branch history was rewritten so that the unredacted archive is in no commit: in the commits from the one that added this folder to the one that redacted the archive, `runs/add11.tar.xz` is the redacted archive, so in those commits `evidence/MANIFEST.sha256` and the receipt disagree with that one file.
- `queries.sha256`: the sha256 of every SMT-LIB query of the split runs (4,575); the queries are not kept (size) and are made again by the generator in each run's archive (`split_ind.py`, `gen_cases.py`, `gen_cases_su.py`, `solve25.py`).
