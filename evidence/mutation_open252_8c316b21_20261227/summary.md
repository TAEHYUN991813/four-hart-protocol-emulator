# mutation_open252_8c316b21_20261227

The registered run of the fifth mutation campaign ([mutation_v4_042dc351_20261227](../mutation_v4_042dc351_20261227/README.md)) stopped with 252 mutants undecided. Each had survived the 107 to 385 cases that had run on it, of 1,373; the others had not run. Here each of the 252 gets a result, on the submitted RTL (`src/` tree `8c316b21`), 2026-12-27. RTL simulation and proofs only: nothing here ran on the gate netlist or on the FPGA.

| Result | Mutants | How |
|---|---:|---|
| caught by a new test | 162 | the test passes on `src/` and fails on the mutant in an assertion of its own ([tests/](tests), [logs/](logs)) |
| caught by a test that we already had | 26 | 18 tests of `test/`; none of them had run on its mutant in the campaign |
| no effect, proven | 56 | equivalence proofs of the whole chip with `step_equiv.py` ([proofs.tsv](proofs.tsv)). For 35 it is the only tool. For the other 21 a simpler one had given the result first: `sec.py` (19, the changed module alone) or `sec3.py` (2, the whole chip) |
| open | 8 | a new test shows the difference at the pins, but no document says which behavior is right ([results.tsv](results.tsv), column `note`) |

What the new tests look at, and the count of all 1,650 mutants of the campaign: [docs/mutation.md](../../docs/mutation.md#the-252-undecided-survivors-fifth-campaign).

| File | What it is |
|---|---|
| [results.tsv](results.tsv) | one line for each of the 252: the change, the result, how it was reached, and the computer (A, B or C) |
| [tests/reasons.tsv](tests/reasons.tsv) | for each of the 196 mutants that a test shows: the test, and what the change does |
| [tests/documents.tsv](tests/documents.tsv) | for each of the 170 mutants of a new test: the sentence that the test rests on, with its file and line in commit `35c455d0`. The eight open ones have none |
| [pins.tsv](pins.tsv) | when a pin of the original and of the mutant first differ in the same test |
| [proofs.tsv](proofs.tsv), [controls.tsv](controls.tsv) | the 56 proofs, and the 59 controls of two proof tools |
| [RULES.md](RULES.md), `RULES_ADD1.md` to `RULES_ADD6.md` | the rules and six additions, in Korean, with their OpenTimestamps proofs (`.ots`). They name the scripts with their sha256. RULES.md and additions 2 to 6 also say what had already run when they were written |
| [tools/](tools), [specs/](specs), [run/](run) | the proof tools, what they need for each mutant, and the scripts that ran everything |
| [logs/](logs) | each test on the original (`original/`), each of the 196 mutants in its test (`mutants/`), and the new tests on the original in Verilator |
| [tests/campaign_tests.tsv](tests/campaign_tests.tsv) | the 210 tests that were the first to catch the 1,363 mutants of the registered run, by what they look at |
| [errata3.md](errata3.md) | the note behind [erratum 3](../../docs/errata.md#3-after-a-very-short-select-pulse-one-bit-can-be-wrong), which came out of this work |

## What the results say

- **Caught** means that one test fails, in an assertion of its own. A timeout or an error of the test program does not count here. (In the registered run, 48 of the 1,363 were caught by a timeout.) All runs that count are in Icarus Verilog, with the mutant as the only change. For 187 of the 188, a pin is 0 in one run and 1 in the other while everything that the test drives is still the same. `pe_pblock_226` removes a reset value; there the pin only shows an unknown value (`x`).
- **No effect, proven** holds from the first rising clock edge with the reset on: from there no input sequence makes a pin of the changed RTL differ from the original. The proofs have no limit on the length of a run. `step_equiv.py` makes two formulas for each mutant, and we gave all 112 to two other solvers too. `iprove` of ABC found no counterexample in any of them. Yices found none in 110, and for the other two (one of `pe_hostif_059`, one of `pe_mbist_col_021`) it had no answer after 900 seconds.
- **Open values.** The RTL leaves some values free, for example what a selection gives outside its range. The proof tools read them as 0. In the netlist that they use these are 34 bits, in the original and in each of the 56 mutants, and no net is without a driver (`setundef -undriven -zero` changed none). So `open_values.py` compares the chip with a copy in which every free value is an input that may change at any time. For the original and for all 56 mutants the two are equal: no free value reaches a register, a memory access or a pin.
- **Open.** RULES.md asks that a new test looks at a behavior that a document promises. When all tests had run, we looked for that sentence for each of the 170 mutants. For eight there is none, so we do not count them as caught.

## The controls

- `step_equiv.py` must not call two chips equal when a pin can differ. We tried it on 56 controls: 52 mutants that differ at a pin in a test that sees only the pins, and four of the 56 proofs without a condition that they need. 54 came out as not proven, none as equal. On two the tool stopped with an error, and these count as neither. For `pe_dbg_005` it pairs the registers of the two chips by name, and one register of the mutant has no partner in the original. For `pe_pel_006` Yosys refuses the reset value, which is not constant.
- `sec.py` looks at one module. It ran on 38 of 40 mutants that the campaign had caught, and called one of them equal, `pe_dly_027`. The reason: it takes the delay elements of the delay lines for wires, and then no line ever switches on. So its "equal" counts for no mutant of `pe_dly` (`RULES_ADD2.md`), and none of the 19 is in that module. It also ran on 160 of the 196 mutants that a test shows. There it called five equal, all in `pe_dly`.
- So we proved the 21 mutants of `sec.py` and `sec3.py` once more with `step_equiv.py`, on the whole chip. All 21 came out equal ([proofs.tsv](proofs.tsv), last column; the conditions are in [specs/mk_spec21.py](specs/mk_spec21.py)). For `pe_pblock_465` we had to correct a condition first; until then the tool said "not proven". These proofs came after the results and changed none of them.
- `open_values.py` must notice a free value that reaches a register. In three mutants one does, and none came out as equal.

## What was wrong on the way

- **The first set of controls.** In a first round `step_equiv.py` called one control equal, `project_000`. By the rules nothing of that round counts ([specs/first_run.tsv](specs/first_run.tsv)). The tool was right: a test catches this mutant by reading a register inside the chip, but no pin shows the change. The mistake was in the choice of the controls: "caught by a test" does not mean "differs at a pin". `RULES_ADD6.md` has the new condition, and [specs/dropped.tsv](specs/dropped.tsv) says why each replaced control went. Then the 35 proofs that the tool had to make and all 56 controls ran from the start.
- **Eight failures that were no assertion.** In the last run all 196 mutants failed, but seven ended in a `ValueError` (an unknown value at a pin) and one in the time limit of its test. By the rules these eight did not count. We wrote six more tests, which first fill the register or the memory with a known value, or count the frames. The original passes them, and the eight mutants fail in an assertion (`RULES_ADD6.md`, section 6).
- **The open values.** `RULES_ADD4.md` says that the netlist has none. That count had looked at the wrong module. `RULES_ADD5.md` corrects it and makes the rule stricter: a mutant counts as "no effect, proven" only when `open_values.py` finds it equal too.
- **A search that we stopped.** We first simulated many mutants at once in Verilator, to find the tests that matter. We stopped it when every mutant had a result or a running proof. By then it had caught 16 of its 40 planted controls, and our rules ask for 36. So "no difference seen" in these runs is not used for any result. A test that it pointed to counts only through its own run in Icarus.
- One of those controls, `pe_pblock_508`, is caught in Icarus and not in Verilator. Its test changes an input exactly at a clock edge ([logs/pe_pblock_508.txt](logs/pe_pblock_508.txt)).

## Not done

- The gate netlist and the FPGA.
- The campaign's cases that had not run on the 252. Some of them may catch some of the 162 too.
- The new tests on the campaign's other mutants. They were written with these 252 in view, so the numbers say little about other faults.

## Notes

- Computers A, B and C had the same versions: Icarus Verilog 11.0, Verilator 5.053 (development version), Yosys 0.69+156, cocotb 2.0.1.
- In the logs, `<run>`, `<home>` and `<venv>` stand for folders of these computers. The two lines about a syntax error at the top of a log come from `make`, which prints the test filter through the shell; they do not touch the test.
- The campaign's README counts 211 killing cases, `campaign_tests.tsv` 210: one had caught only `pe_dly_021`, by a timeout that was not confirmed.
- Seven files that the rules list are not here: `run/collect.sh` and `run/sync3.sh` only copy files between our computers, four lists of cases (`run/cases*.json`) belong to the search that we stopped, and `seq_equiv.py` is in [mutation_equiv_recheck_20261227](../mutation_equiv_recheck_20261227/summary.md).

Run a sample again: five caught mutants, two proofs, one control, and the open values of the original. It takes about two and a half minutes on four processor cores and needs `iverilog`, cocotb 2.0.1, Yosys with `yosys-abc`, and 500 MB of disk; `OSS` is the folder of the OSS CAD Suite. The last line is `OPEN252 PASS`. With `ONLY="id id .."` it takes other mutants, with `ONLY=all` all of them (some hours):

```sh
OSS=$HOME/oss-cad-suite bash evidence/mutation_open252_8c316b21_20261227/run_check.sh . /tmp/open252
```
