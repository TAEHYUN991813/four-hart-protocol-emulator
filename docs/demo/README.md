<!-- 브라우저에서 여는 시연 두 쪽(index.html, program.html)의 설명: 여는 법, 무엇이 들어 있는지, 모형이 칩과 같은지 확인하는 법, 다시 만드는 법 -->
# Demo: the chip in your browser

| Page | What you do |
|---|---|
| **[Hide two numbers](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** ([index.html](index.html)) | you are the host and keep two numbers secret; the chip finds them |
| **[Change the program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)** ([program.html](program.html)) | you change a line of a UART, LED, I2C or SPI program and see what the other side makes of it |

The links open the pages. You can also download a file and open it: each is one file and needs no network and no installation. (GitHub shows the source of an HTML file, not the page; the workflow [`site`](../../.github/workflows/site.yaml) puts them on GitHub Pages.)

## Hide two numbers

![A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off.](search.gif)

A recording of one search with two numbers that the page picked. Each of the 48 tries is shown for 0.15 s. It begins with the end of the search, so that a still copy shows the result.

You play the SPI host and hide two numbers: how long one of your bits lasts, and when you read the chip's reply. The chip sees only its pins. It moves its reply, gets back what the host read, and finds both numbers. One search takes 270,000 to 430,000 clocks of the chip, 5 to 40 seconds in a browser.

### What runs in the page

| Part | Where it comes from |
|---|---|
| the chip | `src/` and the memory models of `macro/`, translated into JavaScript by [`tools/rtl2js.py`](../../tools/rtl2js.py). Nothing in it is written by hand for this chip |
| the program in the chip | [`spi_device_pel_auto2.pe`](../../fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe), the program of the board runs |
| the host with its two secrets, the wires, the loader | [`docs/demo/src/host.js`](src/host.js), written by hand. The chip model is called only with its pins, `chip.settle(ui_in, uio_in, rst_n)` |
| the page | [`docs/demo/src/page.html`](src/page.html) and [`docs/demo/src/page.js`](src/page.js), written by hand |

The answer is computed from the first and the last position that were read right and two fixed delays of the simulation, the mean of 24 other settings.

## Change the program

![The page with the program of the LED strip. The button Lowest bit first has changed one line of the program. On the right the wire with its pulses and the bytes that the LEDs read, and below it the strip, which shows other colors than the computer sent.](program.png)

Five programs are ready: a UART, a strip of WS2812B LEDs, an I2C temperature sensor, an SPI flash memory, and two square waves. For each there are three changes to try, and you can type your own. Each run takes about a second.

| Part | Where it comes from |
|---|---|
| the chip | the same translation as on the first page |
| the assembler | [`asm.js`](src/program/asm.js), [`tools/peasm.py`](../../tools/peasm.py) written again in JavaScript. It gives the same words for every `.pe` file of this repository |
| the programs and the changes | [`programs.js`](src/program/programs.js). The first four give the same words as [`uart.pe`](../../firmware/uart.pe), [`ws2812.pe`](../../firmware/ws2812.pe), [`i2c_master.pe`](../../firmware/i2c_master.pe) and [`spi_master.pe`](../../firmware/spi_master.pe) |
| the computer, the wires, the four devices | [`bench.js`](src/program/bench.js), written by hand. The devices are models: they show what a real one would read, not how a real one behaves at its limits |
| the page | [`page.html`](src/program/page.html) and [`page.js`](src/program/page.js), written by hand |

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
python3 tools/build_demo.py            # both pages; needs yosys, about 15 s
python3 tools/build_demo.py --check    # do the files in the repository come from these sources?
node docs/demo/src/test.js             # first page: six settings without a browser, about 20 s
node docs/demo/src/program/test.js     # second page: the assembler, every program and every change, about 10 s
```

The files were made with Yosys 0.69. Another version can order the cells in another way; `--check` then reports a difference although the model behaves the same.

The memory models are from the IHP Open PDK (Copyright IHP PDK Authors, Apache License 2.0), see [`THIRD_PARTY.md`](../../THIRD_PARTY.md).
