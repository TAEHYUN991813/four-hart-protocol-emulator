# mutation_equiv_recheck_20261227

The fifth mutation campaign ([mutation_v4_042dc351_20261227](../mutation_v4_042dc351_20261227/README.md)) counted 19 mutants as equivalent: each changes the RTL but not what the chip does. The formal check `tools/mutation/mutequiv.py` had said so. On 2026-12-27 a new test failed on one of them. Here all 19 are checked again with a second tool.

| Result | Mutants |
|---|---:|
| equivalent, proved for every input sequence | 16 |
| **not equivalent** | **3**: `pe_progmem_001`, `pe_dly_000`, `pe_dly_003` |

| File | What it is |
|---|---|
| [equiv_recheck.tsv](equiv_recheck.tsv) | one line for each mutant: the change, the new result, how it was reached, and for the three why the first check had missed it and which test shows the difference |
| [seq_equiv.py](seq_equiv.py) | the second tool. It starts at the reset and follows any number of clocks (Yosys and ABC) |
| [mutequiv.py](mutequiv.py), [mutequiv.diff](mutequiv.diff) | the first tool, corrected, and what changed. The corrected version is also the one in `tools/mutation/` now; the campaign's own copy is in `run/mut_tools/` of its folder |
| [controls.txt](controls.txt) | both tools on mutants that are known to be the same or different |
| [earlier_campaigns.tsv](earlier_campaigns.tsv) | the labels of the four earlier campaigns that could have the same mistake. None changes a score |
| [recount.txt](recount.txt) | the counts of the campaign with the three labels withdrawn |
| [logs/](logs) | the proofs, and the three tests on the original and on the mutant (in the first lines of three logs the mail address of the author of Yosys is left out) |

What was wrong in the first check: [docs/mutation.md](../../docs/mutation.md#wrong-labels-fifth-campaign).

Run it again. It needs Yosys with `yosys-abc`; `OSS` is the folder of the OSS CAD Suite. All 19 take about 20 minutes on four processor cores. The four mutants of this example take less than a minute; the last line is `RECHECK PASS`:

```sh
OSS=$HOME/oss-cad-suite ONLY="pe_progmem_001 pe_dly_000 pe_dly_line_003 pe_core_099" \
  bash evidence/mutation_equiv_recheck_20261227/run_recheck.sh . /tmp/recheck
```
