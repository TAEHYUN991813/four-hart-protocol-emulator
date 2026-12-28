# demo_gates_8c316b21_20261228

The page [`docs/demo/gates.html`](../../docs/demo/gates.html) computes the netlist of the final layout gate by gate in a browser ([what is in it](../../docs/demo/README.md#run-the-finished-layout)). This folder asks whether it computes the gates right. It checks the page; no claim about the chip rests on it.

| Question | Result |
|---|---|
| Do the gates and the Verilog source give the same outputs? | **48 of 48 recordings SAME**: the 24 output bits (`uo_out`, `uio_out`, `uio_oe`) at every half clock, 30,320,849 clocks, 253,252 changes of an output ([result.tsv](result.tsv)) |
| Does the comparison notice a wrong netlist? | **12 of 12 planted changes noticed**: 7 by the first 15 recordings, 5 by tests of the part that was changed ([planted.tsv](planted.tsv)) |
| Does each kind of cell do what the PDK says? | **48 kinds of cells, 435 values, PASS**: every combination of inputs against the Verilog of the PDK, in Icarus Verilog 14.0 (devel) |

| File | md5 |
|---|---|
| the netlist, `gl/tt_um_taehyun9999_protocol_emulator.v` | `4ea9936daf2a317227903dccd9ae67ff` |
| the DEF of the final layout, from which the places of the cells come (not in this repository; listed in [`artifacts.md5`](../physical_v4_9cae4381_20261223/artifacts.md5)) | `8adde378922998842668d94684df5cc3` |

## How

1. Inputs and expected outputs. The recordings of [`docs/demo/protocols.html`](../../docs/demo/protocols.html): one test of this repository for each of 48 protocols, run on the Verilog source (`8c316b21`) in Verilator 5.053 ([how they were made](../demo_protocols_8c316b21_20261227/summary.md)).
2. Gates. [`tools/gl2js.py`](../../tools/gl2js.py) turns the netlist into tables, and [`gates.js`](../../docs/demo/src/gates/gates.js) computes them. Both are in the page as they were compared here.
3. [`compare.js`](../../docs/demo/src/gates/compare.js) gives the gates the recorded inputs only, and compares the 24 outputs at every half clock.

```sh
node docs/demo/src/gates/compare.js all          # the 48 recordings
node docs/demo/src/gates/compare.js --control    # the planted changes, with the first 15 recordings
python3 tools/gl2js.py --check-cells <folder>    # the kinds of cells; the folder verilog/ of the standard cells in the PDK
```

The page itself was run in Firefox 161: the four programs on the whole netlist, and again with each of the eight cells that the page offers to break. On the whole netlist all 24 outputs were those of the source at every half clock; with each broken cell the other side read something else, and the page named the first clock with a difference. It was also run in Chrome 146, there with the UART and the LED strip. Safari and phones were not tried.

Planted changes: one cell of a copy of the netlist becomes another kind of gate, gets two inputs exchanged, has its output stuck at 0 or 1, or takes its input from another wire. The 12 cells were drawn at random from those that switch in the first 15 recordings, and written down before the first run. `first_half_clock` in the table is the first one with another output.

Five of the 12 were not noticed by the first 15 recordings: there the changed cell switches, but its part of the chip (the edge launcher, a CRC, a shared memory, the pulse generator) sends nothing to the pins. These five were noticed by tests of those parts instead, marked `test` in the table. They are four of the 132 tests of [`demo_model_8c316b21_20261225`](../demo_model_8c316b21_20261225/summary.md), chosen after the first run. For the cell `_36494_` 59 of these tests were played until one noticed it. The other 33 recordings were not played to the end with these five.

## What it does not show

- Delays of the cells. The gates are computed without them; the timing was checked by the flow's own analysis.
- Unknown values: a register or a memory that was never written starts at 0.
- Inputs that none of the 48 recordings uses.
