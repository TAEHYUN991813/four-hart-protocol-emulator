# How far off a UART sender may be, and why one test fails under Verilator only

`test_uart_rate_tolerance` sends characters to the UART receiver of `firmware/uart_gen.pe` with bits that are too short or too long, and requires that 3 and 4 % off still works. It passes in the regression, which runs on Icarus Verilog. It fails in the coverage runs, which use Verilator because Icarus does not measure coverage. This folder shows why.

**The -4 % of the test lies exactly at the limit of the receiver.** At 45 measured points the two simulators give the same verdict 44 times. They differ at the one point where the sender is at the limit and its first edge falls at the same instant as a clock edge of the chip.

| Bit time of the sender | Icarus Verilog 11.0 | Verilator 5.053 |
|---|---|---|
| 1,922 ns (-3.9 %) | 15 of 15 pass | 15 of 15 pass |
| 1,920 ns (-4.0 %) | 15 of 15 pass | 14 of 15 pass, phase 0 fails |
| 1,918 ns (-4.1 %) | 0 of 15 pass | 0 of 15 pass |

- The setting is the one of the test: 8 data bits, even parity, one stop bit, 50 ticks of 40 ns (2,000 ns) for a bit, the characters `55 00 f0 0f` back to back. The chip sends nothing.
- The phase is the time from the moment the receiver is ready to the sender's first edge. Fifteen phases between 0 and 39.9 ns were tried; the test uses four (0, 10, 20 and 30 ns).
- At -4.0 % a bit lasts exactly 96 clocks of 20 ns. When the first edge falls on a clock edge, all the others do too. Which of two events at the same instant comes first is not defined: each simulator picks one, and a real input flip-flop may take the old or the new value. At the limit that one clock decides.
- 0.1 ns to either side (phases 39.9 and 0.1 ns) the receiver passes in both simulators.
- The failing run reports a framing error at the third character (`ff 01 f0`): the receiver looked at the stop bit after it had ended.

So the limit for a fast sender is -4.0 % in this format, with nothing to spare; -3.9 % is the value to plan with. The other side was not measured again: in the regression +5 % passes and +6 % fails.

The two limits also show where the receiver looks. It samples the stop bit 10.5 set bit times after the start edge, plus its own delay, and the stop bit ends 11 sender bit times after that edge. The limit between 1,918 and 1,920 ns puts the delay at 98 to 120 ns, two to three ticks, with the input synchronizer included.

The coverage run of 2026-11-20 had the same failure with the same ten verdicts (`logs/test_uart.log`, lines 125 to 134, in [`logs.tar.xz`](../coverage_verilator_int8_20261120/logs.tar.xz)): ±3 %, +4 % and +5 % passed.

## Files

- `test_uart_limit.py`: the test of this folder. It uses the bench of `test/test_uart.py` unchanged.
- `limit_icarus.log`, `limit_verilator.log`: one line for each point, with the distance of the first edge from the clock edge, the received bytes and the verdict.

Both ran on 2026-12-25 on a copy of commit `e80d7aa8`, whose `src/` is `8c316b21`, the submitted circuit. `firmware/uart_gen.pe` and `test/test_uart.py` have not changed since. To repeat it, copy `test_uart_limit.py` into `test/` and run there:

```sh
export PCTS=-3.9,-4,-4.1 PHASES=0,0.1,1,5,10,15,19,19.9,20,20.1,25,30,35,39,39.9
make FST=-none COCOTB_TEST_MODULES=test_uart_limit
make SIM=verilator FST= EXTRA_ARGS="--timing -Wno-fatal -Wno-lint -Wno-style" SIM_BUILD=sim_build_v COCOTB_TEST_MODULES=test_uart_limit
```
