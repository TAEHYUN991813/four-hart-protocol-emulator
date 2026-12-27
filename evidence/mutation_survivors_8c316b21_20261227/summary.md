# mutation_survivors_8c316b21_20261227

The fifth mutation campaign ([mutation_v4_042dc351_20261227](../mutation_v4_042dc351_20261227/README.md)) left 16 mutants that had survived although there was no case left to run on them. Here each of them is settled, on the submitted RTL (`src/` tree `8c316b21`), 2026-12-27. RTL simulation and proofs; nothing here ran on the gate netlist or on the FPGA.

| Result | Mutants | How |
|---|---:|---|
| not in the chip | 4 | no module below the top level is a `pe_ffmem` ([list](proofs/logs/chip_modules.txt)) |
| no effect at the pins | 3 | one by comparing the netlists ([log](proofs/logs/chip_netlist.txt)), two by k-induction ([`pe_sym_002`](proofs/logs/pe_sym_002/induction.log), [`pe_pulse_004`](proofs/logs/pe_pulse_004/induction.log)) |
| caught by a new test | 9 | nine tests in five files ([`tests/`](tests)); each passes on `src/` and fails on its mutants ([`logs/`](logs)) |

- `survivors.tsv`: one line for each mutant, with the change and the file that shows the result.
- What each change breaks: [docs/mutation.md](../../docs/mutation.md#the-16-survivors-with-no-case-left-to-run-fifth-campaign).
- The method can fail: with a planted fault that matters, the proof tool finds a difference (`proofs/logs/ctl_*`), and without the removal of dead logic the netlist comparison reports one.

Run all of it again, about two minutes on three processor cores. It needs `iverilog`, cocotb 2.0.1, Yosys with `yosys-smtbmc`, and Z3. The last line is `SURVIVORS PASS`:

```sh
evidence/mutation_survivors_8c316b21_20261227/run_survivors.sh . /tmp/survivors
```

## Beside a pending launch

We also asked what else can happen while a launch waits ([`beside/test_pel_overlaps.py`](beside/test_pel_overlaps.py)). The sweeps go clock by clock from 14 clocks before the launch to 14 after it.

| While an open-drain launch is pending | Result |
|---|---|
| its hart is stopped (run bit), harts 0 to 3 | the launch still fires, as documented |
| its hart stands at a breakpoint, takes a single step, or runs an injected plain pin write, harts 0 and 3 | the launch fires and stays |
| the same with an injected `.h` pin write | in the clock of the launch it undoes the launch: [erratum 1](../../docs/errata.md#1-a-h-pin-write-can-undo-an-open-drain-launch) holds for injected instructions too |
| soft reset | the launch is dropped, and the kind of the next one is back to the default |
| another `pelsel` (same hart, neighbor, other core) | the pending launch keeps its kind |
| all four harts read the period estimate (`pelper`) | 120 launch times are the same as without the reads |

All six tests pass on the submitted RTL ([log](beside/log_overlaps_submitted.txt)). In a copy with [four planted faults](beside/planted_four_faults.diff) the four tests that should fail do ([log](beside/log_overlaps_planted.txt)).

## Delay lines and the pin conflict flags

A [conflict flag](../../docs/architecture.md#pin-contention-flags) compares what the chip drives with what comes back. So a long way back sets a flag without a conflict. Here only the chip drives P1, and the delay lines are set to every value from 0 to 46 taps (0.77 ns a tap in the RTL model). The table gives the first tap at which a flag appears; from there on every setting has it.

| Line outside the chip | Delay lines on | A pin that a hart changes (limit: 2 clocks, 40 ns) | A Protocol Block with half-clock units (limit: 1.5 clocks, 30 ns) |
|---|---|---:|---:|
| 5 ns | output, or input | 46 | 33 |
| 5 ns | both, the same number of taps | 23 | 17 |
| 25 ns | output, or input | 20 | 7 |
| 25 ns | both, the same number of taps | 10 | 4 |

Each value is the first tap at which line and taps together exceed the limit. Test: [`beside/test_delay_flag_limit.py`](beside/test_delay_flag_limit.py), logs beside it.
