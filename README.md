![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/gds.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/test.yaml/badge.svg?branch=submission) ![](https://github.com/TAEHYUN991813/four-hart-protocol-emulator/actions/workflows/docs.yaml/badge.svg?branch=submission)

# Four-Hart Protocol Emulator

**A chip with four small processors, called harts. Every bus protocol is a program that you load. When the chip plays a device, it can also find out when the host reads each bit.** \
An entry to the Jane Street Protocol Emulator ASIC Competition, made for [Tiny Tapeout](https://tinytapeout.com). It runs in an FPGA today; there is no silicon yet.

**[The whole story in ten minutes](docs/writeup.md)** | **[Try it in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)** | **[Video, two minutes](https://taehyun991813.github.io/four-hart-protocol-emulator/#video)** | **[Every claim and its evidence](docs/submission.md)**

![Three numbered steps from left to right. 1: a PC or a microcontroller loads a protocol over SPI into the program memory of the chip. 2: four harts, tiny CPUs, run it and set or read eight pins, 40 ns per instruction. 3: the other device on those pins, SPI, I2C, CAN and more, sees a real bus. Below the harts are four helpers that the program sets up: Protocol Block, edge launcher, delay lines and capture memory.](docs/fig/chip1_flow.png)

- **Flexible.** In simulation the same circuit runs all nine protocols that the competition names. No block is made for one protocol. With the circuit frozen, a public random number chose 14 more protocols from our list. For 12 others, which did not exist, it chose only the features. All 26 run, with new programs only.
- **Special.** A probe on the wires shows the edges, but not when the other side reads a bit. This chip finds the moment. It plays a device and moves its answer earlier or later, until the host reads a wrong bit ([how](#how-the-chip-finds-when-the-other-side-reads)). The SD card driver of Zephyr, an operating system for small devices, needed no change for this. On most SPI and I2C hosts a small program of ours must run.
- **Useful.** The chip tunes itself to its host. As an SPI device over real wires it was then right up to 5.5 MHz, the fastest clock that we tried. Our best program without edge launcher and search was right up to 4.5 MHz.
- **On real wires.** The chip, in an FPGA, ran 19 known protocols with a microcontroller (five of the nine among them), and eight of the 12 that did not exist before. USB failed on our damaged board ([what failed](#not-done-and-what-failed)).

## A protocol is a program

This is the sending half of a UART, [`firmware/uart.pe`](firmware/uart.pe), and below it the wire:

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

Each line is one instruction and takes 40 ns; `twait` waits for an exact moment, so all bits have the same length. **[Change this program in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html)**.

## Can it run a protocol that it was not designed for?

Yes, so far. We knew the nine protocols while we built the chip, so a public random number chose others. Twelve did not exist before: the number chose only their features, and they were made in this way:

![Five numbered steps from left to right. The circuit is frozen before step 1. 1: a public random number draws the features: speed, codes, checks and special rules. 2: AI agent A writes the protocol; it sees one page of limits, not the chip. 3: AI agent B writes the tests; it sees the protocol and the test bench. Then the tests are frozen. 4: AI agent C writes the program; it sees the protocol, the tests and the chip's manual. 5: all tests run again on the frozen circuit, and they must notice mistakes planted on purpose.](docs/fig/invented_flow.png)

| Protocols | How they were chosen | Result |
|---|---|---|
| **12 that did not exist** | One for each kind of wiring in [our table](heldout/invented/features.tsv). For example [Slowtail](heldout/invented/inv_w2/spec.md): one wire each way, 800 ns a bit, and a time stamp in each frame. Its author, an AI agent, knew only [one page of limits](heldout/invented/limits.md) of the chip | All 12 pass in simulation, after 27 to 94 minutes of programming, eleven of them when all tests ran for the first time ([all twelve](heldout/invented/README.md), [an example](heldout/invented/example/README.md)). **Eight also ran on real wires** with a microcontroller. Other agents wrote the microcontroller's programs from the texts, without seeing the chip's; one who knew these built the bench and later changed some waits. 4,000 exchanges, none wrong ([how](docs/board/README.md#protocols-that-did-not-exist-on-real-wires)) |
| **14 from our list of <!-- num:heldout_candidates -->28<!-- /num -->** | Two random draws: a pager code, the PlayStation controller, the Amiga keyboard, TCP over Ethernet and ten more | All 14 pass in simulation. Seven failed at first: four times our program was wrong, three times our test ([every failure](docs/flexibility.md)). Five also ran on real wires ([evidence](evidence/board_g474_lottery_c16c4d8b_20261226/summary.md)) |

![Vivado's logic analyzer shows the two wires of Slowtail, one of the twelve protocols that did not exist. The microcontroller asks with the letters J a n e, and the chip answers with S t r e e t. Each frame also carries the time since the last reset, 3.0 seconds, and a check.](docs/board/vivado_v4_slowtail.png)

Slowtail on real wires, recorded in Vivado; the words are ours. The microcontroller asks, and the chip answers. The two rows below the waves were added: the same recording, read by the rules of the text.

**A real CAN bus found a mistake** that our simulations had not shown: our program always let the other side go first. A new program repaired it ([how](docs/can.md#a-node-that-starts-first-2026-12-26)).

**Try your own protocol.** You write a page or two of text, your coding agent writes the tests and the program, and one command gives the verdict ([how](docs/your_protocol/README.md)). In [our trial](evidence/your_protocol_trial_8c316b21_20261227/README.md) an AI agent in the role of a judge made up a hard one: four wires each way and no clock. The program took 30 minutes, and all ten tests pass.

**What this does not show:**

- **High speed.** The page of limits keeps two changes 200 ns apart, and the shortest bit of the twelve lasts 800 ns. TCP over Ethernet, from our list, is faster, but it uses an Ethernet program that we had before. A test with bits of 110 to 210 ns is not finished ([rules](heldout/invented_fast/README.md)).
- **That every rule is kept.** Three of the 12 programs break a rule of their protocol that no test checks ([which](heldout/invented/README.md#results)).
- **That the list was new to us.** We knew the 28 while we finished the circuit. After the first draw the circuit got [four small additions](docs/revisions.md#the-steps); none of the 14 uses them. The 12 came later.

**What it cannot run.** Protocols faster than its 50 MHz clock, such as high-speed USB or gigabit Ethernet. RS-485 and CAN need a transceiver ([limits](docs/overview.md#12-limits-and-known-issues)).

**[See 48 protocols in your browser](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html),** read by [sigrok](https://sigrok.org), a public program for logic analyzers.

[![The page: a table of buttons, one for each of the 48 protocols, in six groups from chips on a board to debugging and codes. All are marked green. I2C is chosen: below are its two wires, and under them the boxes with the words of sigrok, address write 2A, data write 03, C1 and C2.](docs/demo/protocols.png)](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html)

The repository has [<!-- num:docs_protocol_pages -->99<!-- /num --> protocol pages](docs/protocols.md), each with its program and its tests ([add your own](docs/first_protocol/README.md)).

## The nine protocols that the competition names

The last column is the same circuit in an FPGA, unless it names an earlier version. A host starts a transfer; a device answers.

| Protocol | The chip is | Fastest in simulation | On real wires |
|---|---|---|---|
| [UART](docs/uart.md) | sender and receiver | 3.125 Mbaud | 18,400,000 characters, up to 3.125 Mbaud, none wrong ([one of two later eight-hour runs had errors](#not-done-and-what-failed)) |
| [SPI](docs/spi.md) | host or device | as host 25 MHz; as device 5.9 MHz, after [a search](#how-the-chip-finds-when-the-other-side-reads) | as device: 40,000 transfers at 1.125 MHz, none wrong; up to 5.5 MHz after the search |
| [I2C](docs/i2c.md) | host, device or listener | 1 MHz, with clock stretching | 7,000 messages, up to 417 kHz, none wrong |
| [CAN 2.0](docs/can.md) | a full node | 500 kbit/s | 35,100 frames, up to 500 kbit/s, none wrong |
| [USB](docs/usb_fs.md) | device | 12 Mbit/s | **failed** on our damaged board; an earlier version worked with a PC |
| [Ethernet, 10BASE-T](docs/ethernet_pb.md) | sender and receiver | 10 Mbit/s | not run; an earlier version, which had an Ethernet circuit, sent 50 of 50 frames to a PC |
| [SWD](docs/swd.md) | host or device | device 1.2 MHz | an earlier version read the ID of a microcontroller, and gave its own ID to an ST-LINK |
| [JTAG](docs/jtag.md) | host or device | host 3.125 MHz | an earlier version read two IDs of a microcontroller; one is not the value in its manual |
| [PS/2](docs/ps2.md) | host or device | 16.7 kHz, the limit of the standard | keyboard: 6,000 key codes, none wrong |

**Also on real wires:** SMBus, LIN, smart card, DMX512, Modbus, encoder and servo signals (only sent), SWO and I2S (only received), and from our list M-Bus, SeaTalk, HDQ, the DS1302 clock chip and the PlayStation controller.

The partner was a microcontroller, an STM32G474. Its hardware checks parity, CRC and acknowledge, and cannot share a mistake with our programs. Our own test code checks the rest, for example on PS/2 ([every run](docs/board/README.md#judged-by-hardware-that-is-not-ours), [the nine, one by one](docs/brief.md)).

## How the chip finds when the other side reads

For each clock the device puts one bit on the data line, and the host reads the line once. At which moment? That depends on the host, its settings and the wires. A probe does not show it, and a data sheet gives only limits that fit every chip of a type.

![Four replies of the chip under the host's clock, each changing from bit 1 to bit 2 at another moment. The time from the host's read of bit 1, the early end, to its read of bit 2, the late end, is shaded and called the window. A reply that changes inside the window is read right; one that changes before or after it is read wrong.](docs/fig/fig00_claim.png)

**The method.** The chip answers again and again. Each time it changes the data line at another moment, even before the clock edge. The changes that are read right form the window. It begins when the host has read one bit, and ends when it reads the next. So its two ends are the moments that we want. One search takes 48 rounds, about 20 ms: first in steps of 80 ns, then in steps of 20 ns around the two ends.

[![A recording of the page. Two numbers are hidden. The chip moves the change of its reply through 48 positions; the page marks each one as read right or wrong. Then the chip's two answers appear beside the secret numbers, each 5 ns off.](docs/demo/search.gif)](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/)

**How the chip knows what was read.** CAN and SD card hosts repeat a transfer that went wrong. On I2C, and on SPI with most hosts, a small program of ours on the host sends back what it read.

**Is the answer right?** In the first two rows the host drew a random moment, printed only its SHA-256 hash, and showed the moment after the chip's answer. Two fixed delays, from wires, pins and the host's read path, were measured first in 64 open trials and are taken off.

| Host | Trials | How far off |
|---|---|---|
| **[A microcontroller with a secret](docs/board/README.md#known-answer-the-host-hides-its-timing-the-chip-finds-it),** over real wires | 10,000, of them 612 with a false hash | 6 ns on average, 29 ns at worst; all 612 noticed |
| **The same,** but it reads close to the rise of the clock, as most SPI hosts do | 5,000 | 26 ns on average, 85 ns at worst. The error is at the late end only: a change just after the read is still read right |
| **[CAN](docs/board/README.md#on-can-the-other-side-needs-no-program), [I2C](docs/board/README.md#the-same-search-on-i2c) and [SPI](evidence/board_ps_spi_v2_27f8cb46_20261225/summary.md) controllers** of the AMD Zynq around our FPGA, without wires, with AMD's drivers | CAN and I2C: 7,200 each, at 72 settings; SPI: 2 clock speeds | CAN: within 56 ns of its setting. I2C, SPI: within 20 ns of a slow sweep in which the host judged every step |
| **[SD card host](evidence/board_sdcard_c16c4d8b_20261226/summary.md):** Zephyr's driver, unchanged, over real wires; the card speaks SPI | 3 clock speeds | within 20 ns of what our own host program found, every byte right |
| **[UART of the STM32G474](docs/board/README.md#when-a-uart-receiver-reads-a-bit),** its manual says when | 320 reads, both ends of each | all 640 within 40 ns of the manual |

![Left: the first run, 10,000 trials on the FPGA board, the host's secret moment of the read against the chip's answer; the answers lie along the line of an exact answer. Right: answer minus secret. In the first run the answers are 6 ns off on average, as often too early as too late. In the second run, with reads close to the rise of the host's clock, they are 26 ns off on average, most of them too late.](docs/fig/fig_two_sealed_runs.png)

**What is it good for?** The edge launcher can answer before the clock edge, and that makes the chip faster. The search finds the right setting, so nobody has to tune it by hand. Without both, the first wrong reads came at 2.25 MHz when a program waits for the clock edge, at 4.5 MHz when it answers half a bit early, and at 5.0 MHz when the chip's shifter circuit does that ([evidence](evidence/board_selftune_c16c4d8b_20261226/README.md), [table](docs/writeup.md#what-it-is-good-for)).

**What is new?** A device that finds when its own host reads, on SPI, I2C or an SD card, on real hardware. We found this nowhere else ([what we searched](docs/novelty.md#the-measuring-idea)). Moving an edge until something fails is old: test equipment, CAN tools and two other entries do it, one of them on a board and more finely than we do.

**UART receivers, too.** The chip also found [when a UART receiver reads](docs/board/README.md#when-a-uart-receiver-reads-a-bit), for the FT4232H, a USB serial converter whose data sheet does not say it: it samples the line 10 times in each bit, and sample 5, 40 % into the bit, decides. Another entry finds such a moment in simulation.

**Limits.** The host's clock must run evenly. The 15,000 trials ran at 0.6 to 1.1 MHz. On I2C we found the read moment only of the Zynq's controller; over real wires we found how early the host allows a change ([why](docs/board/README.md#another-i2c-host-over-real-wires)). **[More in the longer text](docs/writeup.md)**

## How it is built

![Simplified block diagram, from left to right: your PC or microcontroller, SPI, the host link, the two cores, the pin logic and the eight pins. Each core has a program memory and two harts. Four helpers have numbers. 1: a Protocol Block in each core, the one in core 1 a smaller copy. 2: the edge launcher and 4: the capture memory, both at the pin logic. 3: the delay lines between the pin logic and the pins.](docs/fig/chip_helpers.png)

A hart runs one instruction every 40 ns. For what is faster, four helpers (yellow) stand beside the harts ([every block and path](docs/architecture.md)). The **Protocol Block** sends and receives the bits of a frame by itself; the program sets the stuffing, the line code and the CRC. In simulation it runs USB and Ethernet, and SPI at 25 MHz; a hart alone reaches about 3 MHz. It replaced four special circuits of earlier versions ([the steps](docs/revisions.md#the-steps)). The smaller one, in core 1, shifts bits but builds no frames.

The **edge launcher** predicts the next clock edge of the other side, so that the search can change a pin before it. A program that waits for the edge comes too late for that; one that counts clocks can do it, but needs two harts. The **delay lines** move a change on four pins in steps of about 1 ns, and the **capture memory** records 512 pin changes with their times.

**Four protocols at the same time.** One hart searched while the others ran UART, I2C and DShot600, a protocol for motors: in simulation no edge moved ([evidence](evidence/search_beside_three_20261226/README.md)). On the board we ran three at a time, the search beside UART and I2C: the answer was the same within 20 ns ([record](evidence/board_search_beside_c16c4d8b_20261226/summary.md)).

![The pins during one reply of the search, 61 microseconds, simulated. Hart 0 plays an SPI device on P0 to P3 and searches. At the same time hart 1 sends on a UART line, hart 2 runs an I2C controller, and hart 3 sends a DShot600 frame. Every edge on P4 to P7 comes at the same clock as without the search, and every reply edge on P1 as when hart 0 runs alone.](docs/fig/wave_search_beside.png)

**Why not the PIO of an RP2040?** It has a faster clock, eight state machines and DMA, and it could run the search too. Here the chip itself does stuffing, line codes and CRC, by rules that the program sets, and a launcher predicts the next clock edge ([comparison](docs/faq.md#2-how-is-this-different-from-the-rp2040-pio-or-tis-pru)).

![The final layout, 1.72 mm by 0.71 mm: five memories along the lower edge, and above and between them every flip-flop in the color of its block. The edge launcher, near the upper edge, is small.](docs/fig/fig17_die.png)

The final layout: IHP sg13cmos5l, 8x4 tiles, 50 MHz ([full description](docs/overview.md)).

## How it was tested

| Question | Answer |
|---|---|
| Do the tests pass? | <!-- num:sub_reg_tests -->1,473<!-- /num --> tests in <!-- num:sub_reg_runs -->239<!-- /num --> simulation runs: none fails, <!-- num:sub_reg_skip -->38<!-- /num --> are skipped for stated reasons ([evidence](evidence/regression_r6_8c316b21_20261225), [238 of the runs again on GitHub](evidence/ci_test_all_51777783606)) |
| Would they see a mistake? | We changed the circuit at random in <!-- num:mut5v4_valid -->1,650<!-- /num --> ways, one at a time. The tests caught <!-- num:mut5v4_killed -->1,363<!-- /num -->, and further tests caught <!-- num:mut5v4_later_caught -->200<!-- /num --> more. Of the others, <!-- num:mut5v4_same_all -->75<!-- /num --> are proven to change nothing, and <!-- num:mut5v4_unused -->4<!-- /num --> are in a module that the chip does not use. The last <!-- num:mut5v4_open -->8<!-- /num --> change a detail that no document of ours describes, so we count them as open ([record](docs/mutation.md#fifth-campaign-v4-src-8c316b21)). All <!-- num:sub_controls_caught -->477<!-- /num --> mistakes that we planted ourselves were found ([evidence](evidence/controls_e80d7aa8_20261225)). In a harder trial the tests were written before the programs: they found 30 of 46 planted mistakes, and later tests the rest ([second draw](docs/flexibility.md#second-draw-round-4-in-the-records)) |
| Do others understand the chip? | 48 of the 60 wire decoders of sigrok read what the chip sends; seven of these protocols do not run at their own speed ([all 60](heldout/sigrok_list/README.md)) |
| Does the circuit work in hardware? | We played 180 simulated tests into an FPGA. 175 gave the right outputs. The other five count as failed: both sides drive one pin at once, which this replay cannot show ([evidence](docs/submission.md#8-the-design-runs-on-an-fpga-at-50-mhz)) |
| What is formally proved? | Harts cannot disturb each other, except through what they share. No protocol pin is driven before a program starts. After a reset, the netlist of the final layout does the same as the source, both without the memories ([verification](docs/verification.md#proved-not-proved-and-tried-to-break)) |
| Does it fit? | Yes: 81 % of the area is filled, and the timing holds at 50 MHz ([layout](docs/overview.md#11-physical-implementation)). The Tiny Tapeout flow passes, with precheck and gate-level test ([official](evidence/official_ci_submission_20261226/README.md)) |

We wrote down what a hardware run had to show before it started, and a public service stamped the text. For short runs its proof is dated after the run; there the order rests on our word ([how](docs/verification.md#time-stamps-of-the-records)).

## Not done, and what failed

- **No silicon.** Every hardware result comes from an FPGA. On silicon the delays of pins and wires must be measured again.
- **Three small defects in the circuit,** found after the freeze. In rare cases a pin write undoes a launch, a short pin conflict goes unreported, or one bit is wrong after a very short select pulse. No program here is affected, and all three can be avoided ([errata](docs/errata.md)).
- **USB.** A PC noticed the submitted version but could not read it: one USB line rose too late. Our FPGA is damaged, which is the likely cause, not proved. An earlier version worked before the damage ([record](evidence/board_usb_reenum2_29a6e79a_20261225/summary.md)).
- **Five of 550.** In eight hours with eleven protocols, five of 550 test runs had lost or wrong UART or SPI data ([record](evidence/board_g474_soak_c16c4d8b_20261226/summary.md#the-rows-that-failed)). Our test bench is the likely cause, not proved. A second run without the likely causes had no error in 550 test runs ([record](evidence/board_g474_soak2_c16c4d8b_20261226/summary.md)). This proves no cause: the five came in two of ten rounds, so even with nothing corrected about one run in nine is clean by chance. The five errors stand.
- **An SD card host that pauses.** Without DMA, Zephyr's driver pauses after every byte, and then the search did not work: at one clock speed the driver had to read most blocks twice, at two others the chip found no moment. The files were still right ([record](evidence/board_sdcard_fix_c16c4d8b_20261227/summary.md#rows-that-did-not-pass)). In simulation, pauses of about 100 ns even let a few wrong blocks pass as right ([record](evidence/board_sdcard_c16c4d8b_20261226/summary.md#what-this-run-does-not-show)).
- **Few finished products.** Besides the microcontroller, the submitted version met only five parts of the FPGA board: a USB serial converter and four I2C parts ([record](evidence/board_parts_8c316b21_20261227/summary.md)). A PC and an ST-LINK worked only with earlier versions.
- **More failures,** also of earlier versions: [the longer tour](docs/tour.md#not-done-and-what-failed), [every known limit](docs/overview.md#12-limits-and-known-issues).

## The chip in an FPGA, seen in Vivado

Vivado, the design tool of the FPGA, shows the submitted version here, at 50 MHz and in the colors of the layout above.

<img src="docs/board/vivado_v4_device.png" width="620" alt="The Vivado window with the submitted version inside the FPGA. On the left the list of its blocks. In the middle the FPGA, with the blocks of the chip in color: the two cores, their two Protocol Blocks, the memories and, small and red, the launcher; beside them Vivado's own logic analyzer. Below, the timing summary: all timing constraints are met, with 4.019 ns to spare at 50 MHz.">

Vivado also records the pins. Here the chip is an SPI device and answers one transfer of 40 clocks. A program that waits for the clock edge answers 100 ns after it. After 35 clocks the edge launcher has learned the clock; told to aim at the edge itself, it answers within 20 ns ([about both screens](docs/board/README.md#the-submitted-version-seen-in-vivado)).

![The Vivado window with a recording of one SPI transfer of 40 clocks: chip select, clock and data of the host, and the data of the chip. Two parts are enlarged. In the first, the data of the chip changes 100 ns after the falling clock edge. In the second, near the end, it changes 20 ns after it.](docs/board/vivado_v4_launcher.png)

Here the same version talks to a microcontroller over wires. The rows below the signals are what sigrok reads in the same recording ([the files](evidence/board_recordings_c16c4d8b_20261227)).

<table>
<tr><td width="50%" valign="top"><b>UART</b>, 1 Mbaud: the chip sends each byte back<br><img src="docs/board/vivado_v4_uart.png" width="384" alt="Vivado recording of the UART lines to and from the chip, with the bytes that sigrok reads: the chip returns each byte it gets"></td><td width="50%" valign="top"><b>I2C</b>, 417 kHz: the microcontroller reads from the chip<br><img src="docs/board/vivado_v4_i2c.png" width="384" alt="Vivado recording of I2C clock and data, with the address and the bytes that sigrok reads"></td></tr>
<tr><td width="50%" valign="top"><b>SPI</b>, 4.5 MHz, <b>before the search</b>: the chip waits for the clock to fall and answers 120 ns after it. <code>BF 9E 1F 7E</code> should come back, but the microcontroller reads when the clock rises, and then the wire shows <code>1F CE 1F 3E</code><br><img src="docs/board/vivado_v4_spi_fall.png" width="384" alt="Vivado recording of an SPI transfer: the chip's data change 120 ns after the falling clock edge, too late for the microcontroller"></td><td width="50%" valign="top"><b>After the search</b> it answers 60 ns before the clock falls. <code>C9 F6 F1 1C</code> comes back right<br><img src="docs/board/vivado_v4_spi_tuned.png" width="384" alt="Vivado recording of the same SPI transfer after the search: the chip's data change 60 ns before the falling clock edge, and the microcontroller reads them right"></td></tr>
<tr><td width="50%" valign="top"><b>SD card</b>: the driver asks for block 65, and the chip answers: <code>HELLO</code><br><img src="docs/board/vivado_v4_sd.png" width="384" alt="Vivado recording of an SD card read over SPI: the first bytes of the block that the chip sends, which spell HELLO"></td><td width="50%" valign="top"><b>CAN</b>, 500 kbit/s: the chip acknowledges a frame<br><img src="docs/board/vivado_v4_can.png" width="384" alt="Vivado recording of the start of a CAN frame, with the identifier, the length and the first bytes that sigrok reads"></td></tr>
</table>

<details>
<summary><b>Earlier versions: SWD, USB and Ethernet.</b> For each the wiring, the recording in Vivado, and what the other side saw (open here)</summary>

| [SWD](docs/overview.md#swd-the-chip-reads-an-stm32g474): the chip reads a microcontroller | [USB](docs/overview.md#usb-a-pc-enumerates-the-chip): a PC recognizes the chip | [Ethernet](docs/overview.md#10base-t-a-pc-network-card-receives-the-chip): a PC receives frames |
|---|---|---|
| <img src="docs/board/setup_swd.png" width="270" alt="SWD setup: this chip, in an FPGA board (ZCU104), sends the clock from J55-5 to PA14 of an STM32 and shares the data wire between J55-7 and PA13, with a 1.5 kOhm pull-up."> | <img src="docs/board/setup_usb.png" width="270" alt="USB setup: this chip, in an FPGA board (ZCU104), is a low-speed USB device. J55-5 (D+) and J55-7 (D-) each go through 220 ohm, with 220 pF to ground, to a PC behind a USB hub; D- has a 1.5 kOhm pull-up."> | <img src="docs/board/setup_eth.png" width="270" alt="10BASE-T setup: this chip, in an FPGA board (ZCU104), sends TD+ from J55-1 and TD- from J55-3, each through 33 ohm and 0.1 uF in series, to pins 3 and 6 of an RJ45 plug and a PC network card."> |
| <img src="docs/board/swd_host_ila.png" width="270" alt="Vivado ILA of an SWD read by the chip"> | <img src="docs/board/usb_ila.png" width="270" alt="Vivado ILA of a USB transaction"> | <img src="docs/board/eth_ila.png" width="270" alt="Vivado ILA of a 10BASE-T frame"> |
| <img src="docs/board/swd_host_cubeprogrammer.png" width="270" alt="STM32CubeProgrammer reads the same ID, 0x20036469, at 0xE0042000"> | <img src="docs/board/usb_wireshark.png" width="270" alt="Wireshark on the PC shows the device descriptor that the chip sent"> | <img src="docs/board/eth_wireshark.png" width="270" alt="Wireshark on the PC shows 20 UDP frames from the chip"> |

[More, with CAN and SPI](docs/board/README.md#setups-and-screens-of-earlier-versions).

</details>

## Try it

**In your browser:** [hide two numbers and let the chip find them](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/), [change a program](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/program.html), or [see 48 protocols](https://taehyun991813.github.io/four-hart-protocol-emulator/demo/protocols.html). All three run the chip's Verilog, translated to JavaScript.

**On your computer:**

```sh
git clone --depth 1 https://github.com/TAEHYUN991813/four-hart-protocol-emulator    # about 160 MB
cd four-hart-protocol-emulator

# one second, only Python: open the 10,000 secrets and count the trials again
E=evidence/board_known_answer_c16c4d8b_20261225
python3 $E/tools/recount.py $E/run/run_main/vcp.txt.gz

# under a minute, only Python: count the main numbers of this page again from the logs
python3 tools/recheck.py

# simulate the chip (Ubuntu 22.04 or 24.04)
sudo apt-get install -y git make python3 python3-pip python3-venv iverilog
python3 -m venv ~/pe-venv && . ~/pe-venv/bin/activate
pip install -r test/requirements.txt
python3 tools/ci_shards.py run test_su    # the tests of the Protocol Block, about two minutes
(cd test && make -B)                      # the chip's main test, 19 tests, about 14 minutes
```

[Every claim, with its command and its time](docs/claims.md).

## More

[Every page, in groups](docs/README.md) | [a longer tour](docs/tour.md) | [questions and answers](docs/faq.md) | [how AI tools were used](docs/ai-use.md)

Apache License 2.0 ([`LICENSE`](LICENSE)). [Third-party files](THIRD_PARTY.md). [Local paths and names removed for publication](REDACTIONS.md).
