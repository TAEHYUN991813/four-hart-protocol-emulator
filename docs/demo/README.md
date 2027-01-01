<!-- 브라우저에서 여는 시연 여섯 쪽(index.html, program.html, draw.html, protocols.html, gates.html, by_ear.html)의 설명: 여는 법, 무엇이 들어 있는지, 모형이 칩과 같은지 확인하는 법, 다시 만드는 법 -->
# Demo: the chip in your browser

| Page | What you do |
|---|---|
| **[Make up a protocol](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/by_ear.html)** ([by_ear.html](by_ear.html)) | you set the rules of a protocol; the chip hears eight messages, a program in the page finds the rules, and the chip then speaks and understands your protocol |
| **[Hide two numbers](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** ([index.html](index.html)) | you are the host and keep two numbers secret; the chip finds them |
| **[Change the program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)** ([program.html](program.html)) | you change a line of a UART, LED, I2C or SPI program and see what the other side makes of it |
| **[Draw your own protocol](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/draw.html)** ([draw.html](draw.html)) | you draw how a 0 and a 1 look on a wire; the page writes the program, the chip sends your text with it, and a reader reads the wire |
| **[See 48 protocols](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html)** ([protocols.html](protocols.html)) | you pick a protocol; the chip speaks it, and you see its pins and what sigrok, a public program for logic analyzers, reads from them |
| **[Run the finished layout](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/gates.html)** ([gates.html](gates.html)) | you run the gates of the final layout, see which ones switch, break one, and see what the other side then reads |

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

## Draw your own protocol

![The page. On the left a 0 and a 1 are drawn as six steps each, high or low, with buttons to flip a step. On the right the line The reader got Hello, the five letters with their bits, and the wire with the same shapes in the same colors. Below it the program that the page wrote.](draw.png)

You make up a line code: the steps of a 0 and of a 1, a start, an end, how long a step lasts, and where the line rests. \
At every click the page writes the program for this drawing, loads it into the chip, and the chip sends your text. \
A reader then gets the wire and the drawing, but not the program and not the text, and says what it reads.

Four drawings are ready: a made-up code, the code of WS2812B LEDs, the NEC code of infrared remotes without its carrier, and DALI, a bus for lamps. \
The link that the page copies holds the whole drawing.

| Part | Where it comes from |
|---|---|
| the chip | the same translation as on the first page |
| the program | [`pegen.js`](src/draw/pegen.js), [`tools/pegen.py`](../../tools/pegen.py) written again in JavaScript, and the assembler of the second page. The test compares it with the original on 607 drawings, among them the three in [`firmware/gen`](../../firmware/gen) |
| the reader | [`reader.js`](src/draw/reader.js), written by hand. It measures the wire in steps and looks for every message that gives exactly these levels |
| the drawings, the link, one run | [`codes.js`](src/draw/codes.js), with the computer and the clock of the second page |
| the page | [`page.html`](src/draw/page.html) and [`page.js`](src/draw/page.js), written by hand |

If two messages give the same wire, the page says why, and offers a change of the drawing that helps. \
Example: a 0 is one high step and one low step, and a 1 is one high step and three low steps. \
The line also rests low, so the last bit of the message cannot be told. \
One high step at the end makes it readable; the NEC code has this step.

What you can draw: sending, on one wire, with the 8 bits of each letter. \
A step lasts a whole number of 40 ns. \
The least is 280 to 400 ns, depending on the drawing, because the chip fetches the next bit in the last step of a bit.

## See 48 protocols

![The page with a button for each of the 48 protocols. All are marked green: each ran in the browser and gave the recorded outputs. I2C is chosen. Below are its two wires, and under them the boxes with the words of sigrok: write to address 2A, then the bytes 03, C1 and C2. A line says that every change the chip made equals the recording.](protocols.png)

[sigrok](https://sigrok.org) is a public program that reads the wires between other chips and says what was sent. 60 of its decoders read wires directly, and this chip speaks 48 of them ([the list of all 60](../../heldout/sigrok_list/README.md)). Press a button, and the chip runs the program of that protocol. The page draws the pins while they are computed and puts the words of sigrok under them.

| Part | Where it comes from |
|---|---|
| the chip | the same translation as on the first page. Its outputs are computed while you watch |
| the program | the `.pe` file that the page names. The computer loads it through the pins, as in the test. Four tests set one constant of the program to another value; the page says which |
| the computer and the other device | a recording. [`record.sh`](src/protocols/record.sh) runs one test of this repository for each protocol in Verilator, and [`rec.v`](src/protocols/rec.v) writes down all pins. The other side does not react to what happens in the browser |
| the boxes | made before, by `sigrok-cli` 0.7.2 from the pins of the same recording ([`make.js`](src/protocols/make.js)). sigrok does not run in the page |
| the comparison | [`play.js`](src/protocols/play.js) gives the chip only the recorded inputs and compares its 24 outputs with the recording at every half clock (10 ns). After one difference the page says where it is, and takes the boxes away |
| the list and its texts | [`catalog.js`](src/protocols/catalog.js), written by hand |
| the page | [`page.html`](src/protocols/page.html) and [`page.js`](src/protocols/page.js), written by hand |

To see that the comparison can fail, press "Flip one bit of the program".

## Run the finished layout

![The page after a run with one broken cell. On the left the die to scale, with five memories and the cells in the colors of their blocks; the cells that switch are bright, and a red ring marks the broken one, a flip-flop. On the right the two wires of a UART and what the terminal read: Hallo instead of Hello.](gates.png)

Four programs are ready: a UART, an I2C temperature sensor, an SPI flash memory and a strip of LEDs. The page computes the logic of the final layout cell by cell: 45,300 cells, without delays. A cell lights up, where it stands on the die, when its output changes. Press a cell to see what it is and how often it switched. Hold its output at 0 or 1, and the program runs again on the broken chip.

| Part | Where it comes from |
|---|---|
| the gates | [`gl/`](../../gl/tt_um_taehyun9999_protocol_emulator.v), the netlist that the layout tools wrote together with the GDSII file. [`tools/gl2js.py`](../../tools/gl2js.py) turns it into tables: the kind of each cell, and which cell drives each input |
| what a cell does | a truth table for each of the 48 kinds of cells. `python3 tools/gl2js.py --check-cells <folder>` compares them with the Verilog of the PDK for all inputs |
| the computation | [`gates.js`](src/gates/gates.js). A cell is computed again only when one of its inputs has changed. The 1,069 buffers and inverters of the clock tree change at every edge and are followed only once. The memories are written after the simulation model in [`macro/`](../../macro). There are no delays in it; the timing was checked by the flow's own analysis |
| where a cell stands | [`die.json`](src/gates/die.json), read from the DEF and LEF files of the layout by [`make_die.py`](src/gates/make_die.py) |
| the color of a cell | the block that its output wire is named after, by the rule of the [picture of the die](../fig/src/die/die_map.py). A wire without such a name takes the block to which most of the cells that it drives belong |
| the chip beside it | the same translation of the Verilog source as on the first page. It gets the same inputs, and the page compares the 24 outputs of the two at every half clock |
| the programs, the wires, the devices | those of the second page |
| the cells to try | [`run.js`](src/gates/run.js), with what the other side reads after each. We held the flip-flops of the byte queues and the pins, and the buffers of the clock tree, and took cells whose effect is easy to see |
| the page | [`page.html`](src/gates/page.html), [`page.js`](src/gates/page.js) and [`die.js`](src/gates/die.js), written by hand |

A count is the number of times that an output had another value after the chip had settled. Short pulses that the delays of gates can make are not in it.

### Are the gates computed right?

The recorded inputs of the fourth page went into the gate model, and its 24 outputs were compared with the recordings, which come from a simulation of the Verilog. In all 48 recordings, 30,320,849 clocks, they were the same at every half clock ([result of each recording](../../evidence/demo_gates_8c316b21_20261228/result.tsv), [how it was done and what it does not show](../../evidence/demo_gates_8c316b21_20261228/summary.md)).

To see that the comparison notices a wrong netlist, one cell was changed in each of 12 copies: another kind of gate, two inputs exchanged, an output stuck at 0 or 1, a flip-flop on another wire. The cells were drawn at random. All 12 were reported: 7 by the first 15 recordings, and 5, in parts of the chip that send nothing to the pins in those 15, by tests of these parts ([planted.tsv](../../evidence/demo_gates_8c316b21_20261228/planted.tsv)).

```sh
node docs/demo/src/gates/compare.js              # 15 recordings, about a minute; with all: 48, about 8 min
node docs/demo/src/gates/compare.js --control    # the 12 changes, about 3 min
```

## Make up a protocol

![The page after a run. The device's eight messages as the chip heard them, the rules that the program found beside the rules that were set, line by line the same, and the letters of Hello in the signal that the chip then sent.](by_ear.png)

You choose the shape of the bits, their time, their order, a number to XOR every byte with, a check, and a start signal. The learner gets the recordings of the chip and the bytes of the eight messages, and nothing else. A run takes about 10 seconds. [How it works, and the test with drawn protocols](../../examples/by_ear/README.md).

| Part | Where it comes from |
|---|---|
| the chip | the same translation as on the first page. It records with its own [capture](../capture.md); one core speaks and the other understands |
| the device, the learner, the maker of the two programs | [`device.js`](src/by_ear/device.js), [`learn.js`](src/by_ear/learn.js) and [`program.js`](src/by_ear/program.js), the files of [`examples/by_ear`](../../examples/by_ear) written again in JavaScript. For 300 drawn protocols they gave the same answers |
| the host of the chip, and one run | [`chip.js`](src/by_ear/chip.js) and [`run.js`](src/by_ear/run.js), written by hand. The chip model is called only with its pins |
| the page | [`page.html`](src/by_ear/page.html), [`page.js`](src/by_ear/page.js) and [`parts.js`](src/by_ear/parts.js), written by hand |

## Is the model the chip?

This part is about the translation of the source, which all six pages use. Yes, as far as we could compare them. The recorded inputs of 132 tests, 190 million clocks, went into the model and into the Verilog in a simulator (Verilator). The 24 outputs (`uo_out`, `uio_out`, `uio_oe`) were the same at every half clock ([result of each test](../../evidence/demo_model_8c316b21_20261225/result.tsv)). To see that the comparison notices a wrong chip, we planted one bug in each of 6 copies of the Verilog: it reported all 6 ([how it was done](../../evidence/demo_model_8c316b21_20261225/summary.md)).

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
python3 tools/build_demo.py            # all six pages; needs yosys, about 20 s
python3 tools/build_demo.py --check    # do the files in the repository come from these sources?
node docs/demo/src/test.js             # first page: six settings without a browser, about 20 s
node docs/demo/src/program/test.js     # second page: the assembler, every program and every change, about 10 s
node docs/demo/src/draw/test.js        # third page: the generator, 60 of them on the chip, planted errors, about 25 s
node docs/demo/src/protocols/test.js   # fourth page: every recording, and each program again with one wrong bit, about 7 min
node docs/demo/src/gates/test.js       # fifth page: every program, and every cell to try with what is then read, about 20 s
node docs/demo/src/by_ear/test_page.js  # sixth page: its first protocol, 18 drawn ones, planted errors, about 1.5 min
node docs/demo/src/by_ear/test_port.js  # sixth page: its four programs against those of examples/by_ear, about 1.5 min
```

The files were made with Yosys 0.69. Another version can order the cells in another way; `--check` then reports a difference although the model behaves the same.

The recordings of the fourth page are made in two steps:

```sh
docs/demo/src/protocols/record.sh rec      # runs the 48 tests; needs cocotb and Verilator, about 45 min
node docs/demo/src/protocols/make.js rec   # writes recordings.js; needs sigrok-cli 0.7.2
```

The memory models are from the IHP Open PDK (Copyright IHP PDK Authors, Apache License 2.0), see [`THIRD_PARTY.md`](../../THIRD_PARTY.md).
