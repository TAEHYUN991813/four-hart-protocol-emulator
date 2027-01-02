![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/gds.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/test.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/docs.yaml/badge.svg?branch=submission)

# Four-Hart Protocol Emulator

**This chip has four small processors, called harts, which set and read eight pins. A bus protocol is a program that you load into them.**

An entry to the Jane Street Protocol Emulator ASIC Competition, made for [Tiny Tapeout](https://tinytapeout.com). \
The circuit runs in an FPGA at 50 MHz.

**[The whole story in ten minutes](docs/writeup.md)** | **[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** | **[Video, two minutes](https://taehyun991813.github.io/four-hart-protocol-emulator/#video)** | **[Every claim and its evidence](docs/submission.md)**

## New protocols, the same circuit

Besides the nine protocols that the competition names, the chip runs 31 others. \
Each time the circuit was frozen first. \
Then a public random number picked 14 protocols from our list. \
It also picked the features of 17 new ones that did not exist before. \
All 31 pass their tests in simulation, with new programs only.

| Protocols | Pass in simulation | Ran over real wires |
|---|---|---|
| **The 9 that the competition names** | all 9 | [all 9](#the-nine-protocols-that-the-competition-names) |
| **14 from our list of <!-- num:heldout_candidates -->28<!-- /num -->,** such as the PlayStation controller ([all](docs/flexibility.md)) | all 14 | [5](evidence/board_g474_lottery_c16c4d8b_20261226/summary.md) |
| **12 that did not exist,** each made up for this test ([all twelve](heldout/invented/README.md)) | all 12 | [8](docs/board/README.md#protocols-that-did-not-exist-on-real-wires) |
| **5 that did not exist and are faster,** with bits or clocks of 120 to 340 ns ([all five](heldout/invented_fast/README.md)) | all 5 | no; [the inputs of their tests were played into the FPGA](docs/board/README.md#faster-protocols-that-did-not-exist-replayed) |

The submitted circuit was fixed before 23 of the 31 were drawn. \
The first eight were drawn on an earlier version; their programs use none of the four small additions made since, and pass on the submitted circuit too ([versions](docs/revisions.md#the-steps)).

**See it change:** [three devices in one chip, and two of them change](#three-devices-in-one-chip-and-two-of-them-change) | [it learns a protocol by listening](#it-learns-a-protocol-by-listening) | [draw your own protocol in the browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/draw.html)

## It learns a protocol by listening

A device speaks a protocol that the chip has never met. \
The chip records eight of its messages. \
A program on the PC finds the rules in that record and writes the chip's programs. \
Then the chip speaks to the device and understands it:

![Four steps. 1, listen: the device sends eight messages, and the chip records the wire. 2, learn: a program finds the rules, such as the time of one bit and the check at the end. 3, speak: the chip sends eight new messages, and the device reads them all. 4, understand: the chip reads a new message of the device and refuses a damaged one.](examples/by_ear/by_ear.png)

The program knows the bytes inside the eight messages and a [list of possible rules](examples/by_ear/rules.md). It is not told which of them this device uses. \
A public random number drew 1,000 protocols from that list after our programs were frozen. \
This worked for **997 of 1,000** in simulation, and for **997 of 1,000** on real wires, against a microcontroller ([119 of them only to understand](examples/by_ear/README.md#on-real-wires)). \
For the others it answered "not sure" (3 in simulation and 3 on the wires); it was never wrong. \
[See how it works](examples/by_ear/README.md), or [make up your own rules in the browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/by_ear.html) and watch the chip find them.

## A device that finds when its host reads

**In the place of a device, the chip finds the moments at which its host reads each bit.** \
A probe cannot show them: it shows when a line changes, not when somebody reads it. \
The chip answers again and again, and each time it changes the data line at another moment. \
After each try it learns whether the host read it right: the host sends back what it read, or repeats what failed. \
The answers that are read right form a window, and its two ends are the moments when the host reads.

<img src="docs/site/assets/hero_en.png" width="667" alt="Seven tries, one below the other, under the host's clock. In each try the chip changes its reply from bit 1 to bit 2 one step later. Two red lines mark the moments when the host reads bit 1 and bit 2. The first try changes before the first line and the last one after the second line: both are read wrong. The five changes between the lines are read right.">

**In 9,388 trials with a host that kept its moment secret, the answers were 6 ns off on average;** when the host read close to the rise of the clock, as most SPI hosts do, 26 ns. \
Two fixed delays, measured before, are subtracted. \
**[The rules, fixed before the first secret was opened](evidence/board_known_answer_c16c4d8b_20261225/registration/SUMMARY_en.md)** | **[The raw record](evidence/board_known_answer_c16c4d8b_20261225/run/run_main)** | [How it was checked](#is-the-answer-true)

## How it is built

![Simplified block diagram, from left to right: your PC or microcontroller, SPI, the host link, the two cores, the pin logic and the eight pins. Each core has a program memory, a shared memory and two harts. Four helpers have numbers. 1: a Protocol Block in each core, the one in core 1 a smaller copy. 2: the edge launcher and 4: the capture memory, both at the pin logic. 3: the delay lines between the pin logic and the pins. Each helper names its job: the Protocol Block moves the bits of fast buses, the edge launcher predicts the next clock edge, the delay lines shift an edge in steps of about 1 ns, and the capture memory writes down pin changes.](docs/fig/chip_helpers.png)

IHP sg13cmos5l, 8x4 tiles, 50 MHz; 1.72 mm by 0.71 mm, 81 % filled; each core has room for 1,024 instructions and 1 KB of data ([full description](docs/overview.md)).

Each hart runs one instruction every 40 ns, whatever the others do. \
No block is made for one protocol; four helpers (yellow) serve the programs:

1. The **Protocol Blocks** move the bits of fast buses, such as USB and Ethernet, by rules that the program sets.
2. The **edge launcher** changes a pin a chosen time before or after the next edge of the other side's clock.
3. The **delay lines** move a change in steps of about 1 ns (in simulation).
4. The **capture memory** records 512 pin changes with their times.

[Compared with the PIO of an RP2040](docs/faq.md#2-how-is-this-different-from-the-rp2040-pio-or-tis-pru), the nearest well-known circuit: PIO has a faster clock and DMA, but it cannot add, and its four state machines share 32 instructions.

## What the search is good for, and how it was checked

**What is it good for?** Some hosts cannot be changed, and a timing that fits one can fail with the next. \
These three show by themselves that they read a bit wrong, and that is enough for the chip:

- The **SD card** driver of Zephyr, a public operating system, asks for the block again.
- The **CAN** controller of an AMD processor sends its frame again.
- **OpenOCD**, a program that debugs microcontrollers, sends one more reset.

Most SPI and I2C hosts need a small program of ours, which sends back what it read ([each host, and how far off](docs/writeup.md#is-the-answer-true)).

**With and without the search,** each row on the same wires:

| Host | The chip waits for the clock to fall | One early setting, chosen by hand | The chip searches first |
|---|---|---|---|
| OpenOCD over [JTAG](evidence/board_dapjfind_c16c4d8b_20261227/summary.md) at 1.70 MHz, starts | 0 of 100 right | 50 of 50 right | 100 of 100 right |
| SPI host that reads when the clock rises, 1.125 to 5.5 MHz | [at 3.0 and 4.5 MHz](evidence/board_selftune_c16c4d8b_20261226/README.md) none right | 12,000 of 12,000 right | [612,000 of 612,000 right](evidence/board_spi_phase_c16c4d8b_20261227/README.md) |
| SPI host that reads half a bit later, 1.125 to 5.5 MHz | not run | 0 of 12,000 right | 612,000 of 612,000 right |

If you know the host, a fixed setting can be enough; the search does without that knowledge.

**How can it change the line *before* a clock edge?** The edge launcher predicts the edge. \
A longer program can do the same: at 0.6 to 1.1 MHz each of the two was right in all of its 5,000 hidden settings. \
The launcher shrinks it from 751 words on two harts to 274 words on one ([comparison](docs/overview.md#with-and-without-the-launcher)).

After a search the chip was right as an SPI device up to 5.5 MHz, the fastest clock that we tried; three programs that wait for a clock edge made their first errors at 2.25, 4.5 and 5.0 MHz ([table](docs/writeup.md#what-it-is-good-for)).

![Two Vivado recordings of the same SPI transfer at 4.5 MHz, a few clocks each. Left, before the search: the chip changes its data 120 ns after the clock falls, just after the microcontroller reads at the rising edge, so it reads 1F CE 1F 3E instead of BF 9E 1F 7E. Right, after the search: the chip changes its data 60 ns before the clock falls, long before the next read, and C9 F6 F1 1C comes back right.](docs/board/vivado_v4_search.png)

SPI at 4.5 MHz, recorded in Vivado: before the search the chip's bit (MISO) comes after the host has read, and after the search 60 ns *before* the clock falls. \
The times are those at the pins; the logic analyzer shows MISO 20 ns later.

<a href="https://taehyun991813.github.io/four-hart-protocol-emulator/demo/"><img src="docs/demo/search.gif" width="620" alt="A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off."></a>

[The same search in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/): you hide two numbers, and the simulated chip finds both.

**Is it new?** Moving an edge until something fails is an old idea, and other entries do it too. \
Among the entries that we read, we found none that does it in the device's place, on real hardware, on both sides of the clock edge, by its own judgement and checked against hidden answers ([the nearest ones, compared](docs/novelty.md#the-measuring-idea)).

### Is the answer true?

A microcontroller chose its read moment at random, printed a hash of it, and after the chip's answer the moment itself ([both runs](docs/board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it)):

| 10,000 trials over real wires, the read not close to the rise of the clock | 5,000 more, the read close to the rise of the clock |
|---|---|
| 6 ns off on average, 29 ns at worst | 26 ns off on average, 85 ns at worst |

In 612 of the 10,000 the hash was false on purpose, and all 612 were noticed; the other 9,388 give the 6 ns. \
Two fixed delays, of wires, pins and host, are subtracted; they were measured before, in 64 open trials.

## A protocol is a program

A PC or a microcontroller loads a program into the chip over SPI. \
This is the sending half of a UART, [`firmware/uart.pe`](firmware/uart.pe):

```asm
        high TX             ; the line rests high
tx:     rxb r0              ; wait for a byte from the computer
        tset BIT            ; from here on, count bit times of 2 us
        low TX              ; the start bit
        ldi r1, 8
txbit:  twait               ; wait for the end of this bit time
        shout.lsb r0, TX    ; put the next bit on the pin, lowest first
        djnz r1, txbit      ; eight times
        twait
        high TX             ; the stop bit
        twait
        jmp tx
```

![The sending half of the UART program above the letter H on the wire. The instruction low TX makes the start bit, shout.lsb makes the eight data bits 0 0 0 1 0 0 1 0, and high TX makes the stop bit. Every bit lasts 2 microseconds, the time that twait waits for.](docs/fig/wave_uart_send.png)

`twait` waits for an exact moment, so all bits have the same length ([change this program in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)).

The assembler turns each line into one 16-bit word, and the host writes the words into the chip's program memory. \
Most instructions are those of any small processor, such as this addition; a few more change a pin or wait ([every instruction, with an example that runs](docs/instructions/README.md)):

![The line add r0, r4 becomes the word 0x4101: 0100 means ALU, 000 is r0, 100 is r4, 001 means add. The host writes the word to address 6 of the program memory. When a hart runs it, the ALU adds 100 and 200: r0 = 44 and C = 1, which is 300.](docs/fig/word_fields.png)

The whole UART takes 23 instructions, a USB device 657, and [a small web server](docs/board/README.md#a-web-page-for-chrome) 886.

## Three devices in one chip, and two of them change

An I2C bus connects a computer with small parts, such as a thermometer or a memory. \
Here one chip takes the place of three such parts at the same time. \
Then two of them turn into another part, and the thermometer goes on answering:

![Three scenes. 1, before: the chip is a thermometer, a port expander and a memory. 2, the change, 1.7 ms: the thermometer stays, and a new program is loaded in the place of the other two. 3, after: the chip is a thermometer and a power supply. In each scene the computer on the I2C bus asks for the temperature and gets 23.5 degrees.](examples/three_devices/overview.png)

In simulation we made this change 31 times, and all 365 temperature reads were right. \
With a reset of the chip instead, 22 of 23 were lost or wrong. \
The chip has two cores, each with its own program memory, so one gets a new program while the other works ([run it, and how it works](examples/three_devices/README.md)).

## Can it run a protocol that it was not designed for?

Of the 31 protocols that a public random number chose, 17 had not existed before. \
For these 17 the public random number drew only the features, and AI agents made the rest in this way, with 10 to 94 minutes of programming for each:

![Five numbered steps from left to right. The circuit is frozen before step 1. 1: a public random number draws the features: speed, codes, checks and special rules. 2: AI agent A writes the protocol; it sees one page of limits, not the chip. 3: AI agent B writes the tests; it sees the protocol and the test bench. Then the tests are frozen. 4: AI agent C writes the program; it sees the protocol, the tests and the chip's manual. 5: all tests run again on the frozen circuit, and they must notice mistakes planted on purpose.](docs/fig/invented_flow.png)

**Eight of them met a partner over wires.** Other agents wrote its side from the text alone, and in 4,000 exchanges the chip always did what the text says ([results](heldout/invented/README.md#second-tests)). \
In [Slowtail](heldout/invented/inv_w2/spec.md) the microcontroller asks with `Jane`, and the chip answers `Street`:

![Vivado's logic analyzer shows the two wires of Slowtail, one of the twelve protocols that did not exist. The microcontroller asks with the letters J a n e, and the chip answers with S t r e e t. Each frame also carries the time since the last reset, 3.0 seconds, and a check.](docs/board/vivado_v4_slowtail.png)

**Draw your own, in your browser.** You make up how a 0 and a 1 look on one wire, and the chip sends. \
The page writes the program, the simulated chip sends your text with it, and a reader reads it back from the wire. \
The reader gets only the wire and your drawing:

<a href="https://taehyun991813.github.io/four-hart-protocol-emulator/demo/draw.html"><img src="docs/demo/draw.png" width="620" alt="The page Draw your own protocol. On the left a drawn 0 and a drawn 1, each six steps long, high or low. On the right the wire that the simulated chip made, and above it what the reader read from it: Hello."></a>

**Have your own protocol written.** You write a page or two of text, your coding agent writes the tests and the program, and one command judges them ([how](docs/your_protocol/README.md), [an example, with 30 minutes of programming](evidence/your_protocol_trial_8c316b21_20261227/README.md)). \
See also our [<!-- num:docs_protocol_pages -->99<!-- /num --> protocol pages](docs/protocols.md).

## The nine protocols that the competition names

A host starts a transfer; a device answers.

| Protocol | The chip is | Fastest in simulation | On real wires |
|---|---|---|---|
| [UART](docs/uart.md) | sender and receiver | 3.125 Mbaud | 18,400,000 characters, up to 3.125 Mbaud, none wrong |
| [SPI](docs/spi.md) | host or device | [as host 25 MHz](docs/pblock.md#protocols-and-speeds), as device 5.9 MHz | as device: 40,000 transfers at 1.125 MHz, none wrong; up to 5.5 MHz with the edge launcher |
| [I2C](docs/i2c.md) | host, device or listener | 1 MHz, with clock stretching | 7,000 messages, up to 417 kHz, none wrong |
| [CAN 2.0](docs/can.md) | a full node | 500 kbit/s | 35,100 frames, up to 500 kbit/s, none wrong |
| [PS/2](docs/ps2.md) | host or device | 16.7 kHz, the limit of the standard | keyboard: 6,000 key codes, none wrong |
| [SWD](docs/swd.md) | host or device | [device 1.2 MHz](docs/swd.md#measured-speed) | as device: 100,005 transfers, up to 0.96 MHz, none wrong |
| [JTAG](docs/jtag.md) | host or device | host 3.125 MHz | as device: 60,056 scans, up to 1.14 MHz, none wrong |
| [USB](docs/usb_fs.md) | device | 12 Mbit/s | [a PC found it in 3 of 3 runs](evidence/board_usb_kd240_f5010159_20261228/summary.md) at 12 Mbit/s and read 6,003 reports, none lost |
| [Ethernet, 10BASE-T](docs/ethernet_pb.md) | sender and receiver | 10 Mbit/s | [a PC's own TCP/IP](evidence/board_kd240_tcp_8d3493e8_20261228/summary.md): 1,000 of 1,000 pings answered, 300 of 300 TCP connections right |

The partner was a microcontroller, whose own circuits check parity, CRC and acknowledge; for USB and Ethernet it was a PC. \
For SWD and JTAG it ran ARM's own probe program, with OpenOCD on the PC, neither changed ([every run](docs/board/README.md), [the nine, one by one](docs/brief.md)). \
The microcontroller also met the chip in [nine more known protocols](docs/board/README.md#judged-by-hardware-that-is-not-ours), such as SMBus, LIN and Modbus, and in [five that the lottery chose](docs/board/README.md#protocols-from-the-lottery-and-ps2).

## How it was tested

| Question | Answer |
|---|---|
| What is proved? | Each of the 65,536 instruction words does what the manual says, from any state ([proof](evidence/isa_proof_8c316b21_20261227/README.md)).<br>Harts cannot disturb each other, except through what they share.<br>After a reset, the final netlist does the same as the source, with the memories left out of both ([verification](docs/verification.md#proved-not-proved-and-tried-to-break)) |
| Would the tests see a mistake? | We changed the circuit at random in <!-- num:mut5v4_valid -->1,650<!-- /num --> ways, one at a time.<br>The tests caught 1,563; 79 change nothing, and <!-- num:mut5v4_open -->8<!-- /num --> are open ([record](docs/mutation.md#fifth-campaign-v4-src-8c316b21)).<br>All <!-- num:sub_controls_caught -->477<!-- /num --> mistakes that we planted ourselves were found ([evidence](evidence/controls_e80d7aa8_20261225)) |
| Do the tests pass? | <!-- num:sub_reg_tests -->1,473<!-- /num --> tests in <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs: none fails, <!-- num:sub_reg_skip -->38<!-- /num --> are skipped, with reasons ([evidence](evidence/regression_r6_8c316b21_20261225), [238 of the runs again on GitHub](evidence/ci_test_all_51777783606)) |
| Do others understand the chip? | 48 of the 60 wire decoders of [sigrok](https://sigrok.org), a public program for logic analyzers, read what the chip sends ([all 60](heldout/sigrok_list/README.md)) |
| Does the chip understand others? | Other people recorded the wires of sensors, memories, remote controls and other devices.<br>Of 255 such recordings the simulated chip reads 248 exactly as sigrok does ([how, and the other seven](examples/recordings/README.md)) |
| Does the circuit work in hardware? | We played 340 simulated tests into an FPGA.<br>335 gave the right outputs; in the other five both sides drive one pin, which a replay cannot show ([evidence](docs/submission.md#8-the-design-runs-on-an-fpga-at-50-mhz)) |
| Does it fit? | Yes: 81 % of the area is filled, and the timing holds at 50 MHz ([layout](docs/overview.md#11-physical-implementation)).<br>The Tiny Tapeout flow passes ([official](evidence/official_ci_submission_20261226/README.md)) |

What a hardware run had to show was written down and time-stamped before it started ([how](docs/verification.md#time-stamps-of-the-records)).

## Try it

**In your browser:** [make up a protocol and let the chip learn it by listening](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/by_ear.html), [hide two numbers and let the chip find them](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/), [change a program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html), [draw your own protocol](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/draw.html), [see 48 protocols](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html), or [run the finished layout and break a gate](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/gates.html).

<a href="https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html"><img src="docs/demo/protocols_top.png" width="620" alt="The page: a table of buttons, one for each of the 48 protocols, in six groups from chips on a board to debugging and codes. All are marked green, and a line below says that 48 of 48 ran in the browser and gave the recorded outputs."></a>

The first five pages run the chip's Verilog, the last one its 45,300 cells. \
Here one stored bit is held at 0, and the terminal reads "Hallo":

<a href="https://taehyun991813.github.io/four-hart-protocol-emulator/demo/gates.html"><img src="docs/demo/gates.png" width="620" alt="The page after a run with one broken cell. On the left the die to scale, with five memories and the cells in the colors of their blocks; the cells that switch are bright, and a red ring marks the broken one. On the right the two wires of a UART and what the terminal read: Hallo instead of Hello."></a>

**On your computer:**

```sh
# download: about 170 MB
git clone --depth 1 https://github.com/TAEHYUN991813/four-hart-protocol-emulator
cd four-hart-protocol-emulator

# under a minute, only Python: count the main numbers of this page again from the logs
python3 tools/recheck.py

# simulate the chip (Ubuntu 22.04 or 24.04)
sudo apt-get install -y git make python3 python3-pip python3-venv iverilog
python3 -m venv ~/pe-venv && . ~/pe-venv/bin/activate
pip install -r test/requirements.txt
(cd test && make -B)                      # the chip's main test, 19 tests, 3 to 17 minutes
```

[More commands, one for each claim, with the time each takes](docs/claims.md).

## The chip in an FPGA, seen in Vivado

<img src="docs/fig/fig17_die.png" width="620" alt="The final layout, 1.72 mm by 0.71 mm: five memories along the lower edge, and above and between them every flip-flop in the color of its block. The edge launcher, near the upper edge, is small.">

The final layout above and the same version in Vivado, the design tool of the FPGA, in the same colors ([about these screens](docs/board/README.md#the-submitted-version-seen-in-vivado)):

In the FPGA it meets 50 MHz with 4.0 ns to spare.

<img src="docs/board/vivado_v4_device.png" width="620" alt="The Vivado window with the submitted version inside the FPGA. On the left the list of its blocks. In the middle the FPGA, with the blocks of the chip in color: the two cores, their two Protocol Blocks, the memories and, small and red, the launcher; beside them Vivado's own logic analyzer. Below, the timing summary: all timing constraints are met, with 4.019 ns to spare at 50 MHz.">

The edge launcher at work: at first the program answers 100 ns after the clock edge. \
After 35 clocks the launcher has learned the clock, aims at the edge itself, and answers within 20 ns.

![Two enlarged parts of one SPI transfer, recorded in Vivado: the clock of the host (SCK) and the data of the chip (MISO). Left, at first: the data changes 100 ns after the falling clock edge. Right, after 35 clocks: it changes 20 ns after it.](docs/board/vivado_v4_launcher.png)

The same version talks to a microcontroller; the rows below the signals are what sigrok reads ([the files](evidence/board_recordings_c16c4d8b_20261227)).

<table>
<tr><td width="50%" valign="top"><b>UART</b>, 1 Mbaud: the chip sends each byte back<br><img src="docs/board/vivado_v4_uart.png" width="384" alt="Vivado recording of the UART lines to and from the chip, with the bytes that sigrok reads: the chip returns each byte it gets"></td><td width="50%" valign="top"><b>I2C</b>, 417 kHz: the microcontroller reads from the chip<br><img src="docs/board/vivado_v4_i2c.png" width="384" alt="Vivado recording of I2C clock and data, with the address and the bytes that sigrok reads"></td></tr>
<tr><td width="50%" valign="top"><b>SD card</b>: the driver asks for block 65, and the chip answers: <code>HELLO</code><br><img src="docs/board/vivado_v4_sd.png" width="384" alt="Vivado recording of an SD card read over SPI: the first bytes of the block that the chip sends, which spell HELLO"></td><td width="50%" valign="top"><b>CAN</b>, 500 kbit/s: the chip acknowledges a frame<br><img src="docs/board/vivado_v4_can.png" width="384" alt="Vivado recording of the start of a CAN frame, with the identifier, the length and the first bytes that sigrok reads"></td></tr>
<tr><td width="50%" valign="top"><b>SWD</b>, 538 kHz: ARM's probe program asks for the ID, and the chip answers (<a href="evidence/board_recordings_dap_c16c4d8b_20261227">files</a>)<br><img src="docs/board/vivado_v4_swd.png" width="384" alt="Vivado recording of the two SWD wires, clock and data. Below them what they say: the debugger asks A5, the chip answers OK and 0BB11477"></td><td width="50%" valign="top"><b>JTAG</b>, 1.1 MHz: the same question over JTAG<br><img src="docs/board/vivado_v4_jtag.png" width="384" alt="Vivado recording of the four JTAG wires. Below them what they say: the debugger resets the chip's test port, and the chip sends 4BA00477"></td></tr>
</table>

Over an Ethernet cable it answers a PC, whose frames Wireshark shows ([the files](evidence/board_kd240_tcp_8d3493e8_20261228/screens)).

<table>
<tr><td width="50%" valign="top"><b>Ethernet</b>, 10 Mbit/s: the PC pings, and the chip answers<br><img src="docs/board/vivado_v4_ping.png" width="384" alt="Vivado recording of the receive line and of TD+ and TD-: a ping from the PC, and right after it the answer of the chip"></td><td width="50%" valign="top"><b>TCP</b>: the PC connects, sends data and gets the same data back.<br>In the black row the PC sends its last frame again, because the chip holds one frame at a time<br><img src="docs/board/wireshark_v4_tcp.png" width="384" alt="Wireshark on the PC: a TCP connection from the first frame to the last; the chip sends the data back"></td></tr>
</table>

<details>
<summary><b>Earlier versions: SWD, USB and Ethernet,</b> with the wiring, the recording in Vivado, and what the other side saw</summary>

| [SWD](docs/board/earlier_versions.md#swd-the-chip-reads-an-stm32g474): the chip reads a microcontroller | [USB](docs/board/earlier_versions.md#usb-a-pc-enumerates-the-chip): a PC recognizes the chip | [Ethernet](docs/board/earlier_versions.md#10base-t-a-pc-network-card-receives-the-chip): a PC receives frames |
|---|---|---|
| <img src="docs/board/setup_swd.png" width="270" alt="SWD setup: this chip, in an FPGA board (ZCU104), sends the clock from J55-5 to PA14 of an STM32 and shares the data wire between J55-7 and PA13, with a 1.5 kOhm pull-up."> | <img src="docs/board/setup_usb.png" width="270" alt="USB setup: this chip, in an FPGA board (ZCU104), is a low-speed USB device.<br>J55-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up."> | <img src="docs/board/setup_eth.png" width="270" alt="10BASE-T setup: this chip, in an FPGA board (ZCU104), sends TD+ from J55-1 and TD- from J55-3, each through 33 ohm and 0.1 uF in series, to pins 3 and 6 of an RJ45 plug and a PC network card."> |
| <img src="docs/board/swd_host_ila.png" width="270" alt="Vivado ILA of an SWD read by the chip"> | <img src="docs/board/usb_ila.png" width="270" alt="Vivado ILA of a USB transaction"> | <img src="docs/board/eth_ila.png" width="270" alt="Vivado ILA of a 10BASE-T frame"> |
| <img src="docs/board/swd_host_cubeprogrammer.png" width="270" alt="STM32CubeProgrammer reads the same ID, 0x20036469, at 0xE0042000"> | <img src="docs/board/usb_wireshark.png" width="270" alt="Wireshark on the PC shows the device descriptor that the chip sent"> | <img src="docs/board/eth_wireshark.png" width="270" alt="Wireshark on the PC shows 20 UDP frames from the chip"> |

[More, with CAN and SPI](docs/board/README.md#setups-and-screens-of-earlier-versions).

</details>

## More

[Every page, in groups](docs/README.md) | [questions and answers](docs/faq.md) | [how AI tools were used](docs/ai-use.md)

Apache License 2.0 ([`LICENSE`](LICENSE)). \
[Third-party files](THIRD_PARTY.md). \
[Local paths and names removed for publication](REDACTIONS.md).
