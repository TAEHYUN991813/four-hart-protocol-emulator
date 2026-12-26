# errata_8c316b21_20261227

Tests of the two known defects of the submitted circuit ([docs/errata.md](../../docs/errata.md)), run on 2026-12-27 in Icarus Verilog 11.0.

| Test | The submitted circuit | A corrected copy |
|---|---|---|
| **1. A `.h` write undoes an open-drain launch** (`test_erratum_pel_h.py`) | [log](log_pel_h_submitted.txt) | [log](log_pel_h_corrected.txt), [change](corrected_pel_h.diff) |
| `test_erratum_is_present`: the hart that armed the launch writes another pin with `high.h`, at 12 moments around the launch. In the clock of the launch the write undoes the launch after one clock; at the other moments the launch lasts. Harts 0 to 3 | PASS | FAIL, as it should |
| `test_workaround_plain_write`: the same with `high`; every launch lasts | PASS | PASS |
| `test_workaround_other_hart`: another hart armed the launch, and `high.h` stays; every launch lasts | PASS | PASS |
| **2. A conflict during the read of the flags** (`test_erratum_cont_r.py`) | [log](log_cont_r_submitted.txt) | [log](log_cont_r_corrected.txt), [change](corrected_cont_r.diff) |
| `test_erratum_is_present`: 25 conflicts of 8 clocks, at 25 moments around a read of one flag byte. The 10 that begin and end while the byte is on its way are in neither this read nor the next; all others are. The command alone clears a flag | PASS | FAIL, as it should |
| `test_workaround`: 25 conflicts that end before the read, and one that outlasts it; all are reported | PASS | PASS |

The tests named `test_erratum_is_present` pass while the defect is there. The corrected copies only show that the tests see the defects. They are not the submitted circuit, and no other test was run on them.

Run them again from the root of the repository (about 4 minutes):

```sh
E=$PWD/evidence/errata_8c316b21_20261227; cd test
PYTHONPATH=$E make -B NODUMP=1 COCOTB_TEST_MODULES=test_erratum_pel_h
PYTHONPATH=$E make -B WAND=1 NODUMP=1 COCOTB_TEST_MODULES=test_erratum_cont_r
```

The logs are without the lines of the compiler.
