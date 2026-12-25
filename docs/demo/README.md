<!-- 브라우저에서 여는 시연 docs/demo/index.html 의 설명: 여는 법, 무엇이 들어 있는지, 모형이 칩과 같은지 확인하는 법, 다시 만드는 법 -->
# Demo: hide two numbers from the chip, in your browser

[Open it here](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/), or download [index.html](index.html) and open it. It is one file and needs no network and no installation. (GitHub shows the source of an HTML file, not the page; the workflow [`site`](../../.github/workflows/site.yaml) puts the page on GitHub Pages.)

![A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off.](search.gif)

A recording of one search with two numbers that the page picked. Each of the 48 tries is shown for 0.15 s. It begins with the end of the search, so that a still copy shows the result.

You play the SPI host and hide two numbers: how long one of your bits lasts, and when you read the chip's reply. The chip sees only its pins. It moves its reply, gets back what the host read, and finds both numbers. One search takes 270,000 to 430,000 clocks of the chip, 5 to 40 seconds in a browser.

## What runs in the page

| Part | Where it comes from |
|---|---|
| the chip | `src/` and the memory models of `macro/`, translated into JavaScript by [`tools/rtl2js.py`](../../tools/rtl2js.py). Nothing in it is written by hand for this chip |
| the program in the chip | [`spi_device_pel_auto2.pe`](../../fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe), the program of the board runs |
| the host with its two secrets, the wires, the loader | [`docs/demo/src/host.js`](src/host.js), written by hand. The chip model is called only with its pins, `chip.settle(ui_in, uio_in, rst_n)` |
| the page | [`docs/demo/src/page.html`](src/page.html) and [`docs/demo/src/page.js`](src/page.js), written by hand |

The answer is computed from the first and the last position that were read right and two fixed delays of the simulation, the mean of 24 other settings.

## Is the model the chip?

Yes, as far as we could compare them. The recorded inputs of 132 tests, 190 million clocks, went into the model and into the Verilog in a simulator (Verilator). The 24 outputs (`uo_out`, `uio_out`, `uio_oe`) were the same at every half clock ([result of each test](../../evidence/demo_model_8c316b21_20261225/result.tsv)). To see that the comparison notices a wrong chip, we planted one bug in each of 6 copies of the Verilog: it reported all 6 ([how it was done](../../evidence/demo_model_8c316b21_20261225/summary.md)).

You can compare it with any test of this repository. A test leaves a waveform; the tool feeds the recorded inputs into the model and compares the outputs before every edge of the clock:

```sh
(cd test && make -B)                                          # or any other test
fst2vcd -f test/tb.fst | node docs/demo/src/compare_vcd.js    # fst2vcd comes with GTKWave
```

What the model leaves out:

- Delays inside a clock. The [fine delay lines](../dly.md) are plain wires, as in the FPGA build, so a program that measures them reads other values than in a simulation with delays.
- Unknown values. A register that was never written starts at 0.

The same trial with the Verilog itself, in the simulator of the main test: `python3 tools/sealed_demo.py`.

## Build it again

```sh
python3 tools/build_demo.py            # needs yosys, about 15 s
python3 tools/build_demo.py --check    # does the file in the repository come from these sources?
node docs/demo/src/test.js             # six settings without a browser, about 20 s
```

The file was made with Yosys 0.69. Another version can order the cells in another way; `--check` then reports a difference although the model behaves the same.

The memory models are from the IHP Open PDK (Copyright IHP PDK Authors, Apache License 2.0), see [`THIRD_PARTY.md`](../../THIRD_PARTY.md).
