# Why two tests fail under Verilator only

`test_1553_rt_mode_codes` and `test_first_clock_exposure` pass in the regression, which runs on Icarus Verilog. They fail in the coverage runs, which use Verilator because Icarus does not measure coverage. This folder shows why. In both cases the two simulators treat something differently that the Verilog language leaves open or that a simulator without unknown values cannot show; the circuit behaves the same.

## `test_1553_rt_mode_codes` (module `test_mil1553`): two events at the same instant

The chip answers twelve commands on a MIL-STD-1553 bus, and the test asks that the response time is the same for all of them, within 0.045 us. The bench changes the bus at exactly the instant of a clock edge of the chip. Which of the two comes first is not defined, so the chip sees the edge in this clock or in the next.

With every edge of the bus moved off the clock edge, both simulators give the same three response times and the test passes:

| Bus edge after the clock edge | Icarus Verilog 11.0 | Verilator 5.053 |
|---|---|---|
| 0 ns, as in the test | 6.04, 6.06, 6.08 us: pass | 6.00, 6.04, 6.06 us: **fail**, 0.06 us apart |
| 5 ns | 6.035, 6.055, 6.075 us: pass | the same, pass |
| 9 ns | 6.031, 6.051, 6.071 us: pass | the same, pass |
| 13 ns | 6.027, 6.047, 6.067 us: pass | the same, pass |

## `test_first_clock_exposure` (module `test_reset_release`): memory that was never written

The test lists the registers that leave their reset value at the first clock edges after a reset and compares the list with [docs/reset_clock.md](../../docs/reset_clock.md). One of them is `u_core1.ins`, the instruction register of core 1. At the first edge it takes the first word of the program memory, and in this test nobody has written that memory.

- Icarus gives a word that was never written as X (unknown). The register goes from its reset value 0 to X, so it is on the list.
- Verilator has no X here and gives 0. The register stays at its reset value, so it is not on the list, and the test fails.
- `u_core.ins` of core 0 changes in both: it reads `0001000010000000`.

On the chip the first word of an unwritten memory has some value that nobody knows, so the register belongs on the list, as the test and the page say.

## Files

- `test_vl_cause.py`: the experiment. It uses the tests of `test/test_mil1553.py` and `test/test_reset_release.py` and only delays the bench's bus by `OFF_NS`.
- `verilator_<n>ns.log`, `icarus_<n>ns.log`: the output of each run. The run with 0 ns also reads the two instruction registers; it runs the 1553 test twice because the module imports it under two names. `results.txt`: the lines that count.
- `run_verilator.sh`, `run_icarus.sh`: how they were run; the paths are those of the author's machines.

All ran on 2026-12-25 on copies of commit `404b7953` (Verilator) and `d5b7c23a` (Icarus), whose `src/` is `8c316b21`, the submitted circuit, with the same `test/` and `firmware/`. To repeat it, copy `test_vl_cause.py` into `test/` and run there:

```sh
OFF_NS=5 make COCOTB_TEST_MODULES=test_vl_cause COCOTB_TEST_FILTER=test_1553
OFF_NS=5 make SIM=verilator FST= EXTRA_ARGS="--timing -Wno-fatal -Wno-lint -Wno-style" SIM_BUILD=sim_build_v COCOTB_TEST_MODULES=test_vl_cause COCOTB_TEST_FILTER=test_1553
```
