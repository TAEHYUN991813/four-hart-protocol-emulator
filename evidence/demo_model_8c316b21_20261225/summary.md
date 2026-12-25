# demo_model_8c316b21_20261225

The chip model inside [`docs/demo/index.html`](../../docs/demo/index.html) is the Verilog of `src/` (`8c316b21`), translated to JavaScript by [`tools/rtl2js.py`](../../tools/rtl2js.py). This run asks whether the model does the same as the Verilog. It checks the demo; no other claim of the repository rests on the model.

| Question | Result |
|---|---|
| Do the model and the Verilog give the same outputs? | **132 of 132 tests SAME**: the 24 output bits (`uo_out`, `uio_out`, `uio_oe`) at every half clock, 189,510,137 clocks, 1,100,241 changes of an output ([result.tsv](result.tsv)) |
| Does the comparison notice a wrong chip? | **6 of 6 planted bugs noticed** ([planted.tsv](planted.tsv)) |

## How

1. Inputs. 132 tables of recorded inputs (`ui_in`, the driven bits of `uio_in`, and which bits are driven). They are the tables that were also played into the FPGA in [`board_v4_8ead8296_20261223`](../board_v4_8ead8296_20261223/summary.md): each is what the test bench of one cocotb test did at the pins.
2. Verilog side. [`tb_half.v`](tools/tb_half.v) plays a table into `src/` in Verilator 5.053 and writes a line whenever an output bit differs from the half clock before:

       verilator --binary --timing -O3 --x-assign fast --x-initial fast --noassert -DFUNCTIONAL -DSYNTHESIS \
         -Isrc -Wno-fatal -Wno-lint -Wno-style --top-module tb_half tb_half.v src/project.v src/pe_*.v \
         <the three memory models of macro/ that tools/rtl2js.py reads>

3. Model side. [`play_half.js`](tools/play_half.js) plays the same table into the model and writes the same lines.
4. [`cmp_all.py`](tools/cmp_all.py) compares the two files byte by byte.

The two sides read the same Verilog with two different programs: Verilator, and Yosys 0.69 for the translation. The model that was compared is byte for byte the first script of `docs/demo/index.html` below its first line (SHA-256 `101ab589937eb770921fb928c365473bcb423c7fb7ea11f5289216942262cc4a`).

Planted bugs: [`planted.py`](tools/planted.py) changes one line of a copy of `src/`, translates the copy and plays recorded tests into it. The bugs and the tests were written down before the first run. An earlier attempt changed one random operator of the JavaScript instead; the first 6 copies gave the same outputs in 3 short tests, because the changed expressions had the same value in all of them or worked in a unit that these tests do not use. It was given up for bugs in named blocks and tests that use these blocks.

## What it does not show

- Delays inside a clock: both sides were built with `-DSYNTHESIS`, which makes the fine delay lines plain wires, as in the FPGA.
- Unknown values: a register that was never written starts at 0 on both sides.
- Inputs that none of the 132 tests uses.

The tables are not in this folder (127 MB). The comparison can be made with any test of the repository instead: `docs/demo/src/compare_vcd.js`, see [docs/demo/README.md](../../docs/demo/README.md#is-the-model-the-chip).
